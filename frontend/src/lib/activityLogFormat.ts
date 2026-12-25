import type { AuditLogEntry, ScanJob } from "../types/api";

export type LogLevel = "INFO" | "WARN" | "ERROR";

export interface LogField {
  key: string;
  value: string;
  isError?: boolean;
}

export interface ActivityLogEvent {
  id: string;
  kind: "scan" | "audit";
  timestamp: string;
  utcStamp: string;
  level: LogLevel;
  stream: string;
  actor: string;
  action: string;
  target: string;
  result: string;
  isFailure: boolean;
  summary: string;
  fields: LogField[];
  rawLogLine: string;
  searchableText: string;
  raw: ScanJob | AuditLogEntry;
}

/** Format an ISO or date string into an explicit UTC ISO-8601 timestamp (`YYYY-MM-DD HH:mm:ss.SSS UTC`). */
export function formatUtcLogTimestamp(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const iso = date.toISOString();
  return `${iso.slice(0, 10)} ${iso.slice(11, 23)} UTC`;
}

/** Quote logfmt values containing whitespace, quotes, or equals signs. */
export function formatLogfmtValue(raw: unknown): string {
  if (raw === null || raw === undefined) return "null";
  if (Array.isArray(raw)) {
    return raw.map((item) => String(item)).join(",") || "[]";
  }
  if (typeof raw === "object") {
    return JSON.stringify(raw);
  }
  const str = String(raw);
  if (str.length === 0) return '""';
  if (/[\s"=]/.test(str)) {
    return `"${str.replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"`;
  }
  return str;
}

function deriveAuditStream(action: string, targetType: string): string {
  const lower = `${action}.${targetType}`.toLowerCase();
  if (lower.includes("remediat") || lower.includes("ec2") || lower.includes("ebs")) {
    return "ec2.remediation";
  }
  if (lower.includes("account") || lower.includes("sts") || lower.includes("iam")) {
    return "iam.sts";
  }
  if (lower.includes("policy")) return "policy.guard";
  if (lower.includes("billing") || lower.includes("sub")) return "billing.webhook";
  if (lower.includes("auth") || lower.includes("user") || lower.includes("session")) {
    return "auth.audit";
  }
  if (lower.includes("scan")) return "aws.scan";
  return "system.audit";
}

function computeDurationSeconds(start: string | null, end: string | null): string | null {
  if (!start || !end) return null;
  const s = new Date(start).getTime();
  const e = new Date(end).getTime();
  if (Number.isNaN(s) || Number.isNaN(e) || e < s) return null;
  return ((e - s) / 1000).toFixed(1);
}

function buildScanLogEvent(s: ScanJob, accountLabel: string): ActivityLogEvent {
  const isFailure = s.status === "failed" || s.status === "partial";
  const level: LogLevel =
    s.status === "failed" ? "ERROR" : s.status === "partial" ? "WARN" : "INFO";
  const timestamp = s.completed_at ?? s.started_at ?? s.created_at;
  const utcStamp = formatUtcLogTimestamp(timestamp);
  const actor = s.trigger === "scheduled" ? "eventbridge-scheduler" : "manual-trigger";
  const durationSec = computeDurationSeconds(s.started_at, s.completed_at);

  const fields: LogField[] = [
    { key: "event", value: "aws.scan" },
    { key: "account", value: accountLabel },
    { key: "trigger", value: s.trigger },
    { key: "status", value: s.status, isError: isFailure },
    {
      key: "regions",
      value: s.regions_scanned.length > 0 ? s.regions_scanned.join(",") : "default",
    },
    { key: "findings", value: String(s.findings_count) },
    { key: "est_waste_usd", value: Number(s.total_monthly_savings_usd).toFixed(2) },
  ];

  if (durationSec !== null) {
    fields.push({ key: "duration_s", value: durationSec });
  }
  if (s.error_message) {
    fields.push({ key: "error", value: s.error_message, isError: true });
  }
  const regionErrEntries = Object.entries(s.region_errors ?? {});
  if (regionErrEntries.length > 0) {
    fields.push({
      key: "region_errors",
      value: regionErrEntries.map(([r, msg]) => `${r}:${msg}`).join("; "),
      isError: true,
    });
  }

  const logfmtPairs = fields.map((f) => `${f.key}=${formatLogfmtValue(f.value)}`).join(" ");
  const rawLogLine = `${utcStamp} ${level} [aws.scan] ${logfmtPairs} scan_id=${s.id}`;
  const summary =
    s.error_message ||
    `${s.findings_count} findings ($${Number(s.total_monthly_savings_usd).toFixed(2)}/mo)`;

  return {
    id: `scan-${s.id}`,
    kind: "scan",
    timestamp,
    utcStamp,
    level,
    stream: "aws.scan",
    actor,
    action: `AWS scan (${s.regions_scanned.length || 1} regions)`,
    target: accountLabel,
    result: s.status,
    isFailure,
    summary,
    fields,
    rawLogLine,
    searchableText: `${rawLogLine} ${summary}`.toLowerCase(),
    raw: s,
  };
}

function buildAuditLogEvent(a: AuditLogEntry): ActivityLogEvent {
  const normalizedStatus = a.status.toLowerCase();
  const isFailure =
    normalizedStatus === "failed" ||
    normalizedStatus === "error" ||
    normalizedStatus === "rejected";
  const level: LogLevel = isFailure
    ? "ERROR"
    : normalizedStatus === "warning" || normalizedStatus === "pending_approval"
      ? "WARN"
      : "INFO";
  const utcStamp = formatUtcLogTimestamp(a.created_at);
  const stream = deriveAuditStream(a.action, a.target_type);
  const actor = a.actor_user_id ? `user:${a.actor_user_id.slice(0, 8)}` : "system";
  const fullTarget = `${a.target_type}:${a.target_id}`;

  const fields: LogField[] = [
    { key: "event", value: a.action },
    { key: "actor", value: actor },
    { key: "target", value: fullTarget },
    { key: "status", value: a.status, isError: isFailure },
  ];

  const details = a.details ?? {};
  for (const key of Object.keys(details).sort()) {
    const val = details[key];
    if (val === undefined || val === null || val === "") continue;
    const isErrField = key === "error" || key === "reason" ? isFailure : false;
    fields.push({
      key,
      value: typeof val === "object" ? JSON.stringify(val) : String(val),
      isError: isErrField,
    });
  }

  const logfmtPairs = fields.map((f) => `${f.key}=${formatLogfmtValue(f.value)}`).join(" ");
  const rawLogLine = `${utcStamp} ${level} [${stream}] ${logfmtPairs} event_id=${a.id}`;
  const summary =
    typeof details.reason === "string"
      ? details.reason
      : typeof details.error === "string"
        ? details.error
        : fullTarget;

  return {
    id: `audit-${a.id}`,
    kind: "audit",
    timestamp: a.created_at,
    utcStamp,
    level,
    stream,
    actor,
    action: a.action,
    target: fullTarget,
    result: a.status,
    isFailure,
    summary,
    fields,
    rawLogLine,
    searchableText: `${rawLogLine} ${summary}`.toLowerCase(),
    raw: a,
  };
}

/** Merge scan jobs and audit log records into descending chronological structured log entries. */
export function buildActivityLogEvents(
  scans: ScanJob[],
  auditLogs: AuditLogEntry[],
  accountNameById: Map<string, string>,
): ActivityLogEvent[] {
  const out: ActivityLogEvent[] = [];

  for (const s of scans) {
    const acctName = accountNameById.get(s.aws_account_id) ?? s.aws_account_id.slice(0, 8);
    out.push(buildScanLogEvent(s, acctName));
  }

  for (const a of auditLogs) {
    out.push(buildAuditLogEvent(a));
  }

  out.sort((x, y) => new Date(y.timestamp).getTime() - new Date(x.timestamp).getTime());
  return out;
}
