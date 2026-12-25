import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  Download,
  Info,
  Play,
  Search,
  Terminal,
} from "lucide-react";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { CopyButton, RelativeTime } from "../components/DeveloperTools";
import { SlideOverDrawer } from "../components/SlideOverDrawer";
import { EmptyState, NoticeBanner, StatusPill, TableSkeleton } from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { useAuth } from "../context/AuthContext";
import { usePreferences } from "../context/PreferencesContext";
import { useWorkspaceAccount } from "../context/WorkspaceAccountContext";
import {
  buildActivityLogEvents,
  formatLogfmtValue,
  type ActivityLogEvent,
  type LogLevel,
} from "../lib/activityLogFormat";
import { apiRequest, makeIdempotencyKey } from "../lib/api";
import { exportToCsv, formatExactTime, formatRelativeTime } from "../lib/format";
import { queryKeys } from "../lib/queryClient";
import type { AuditLogEntry, ScanJob } from "../types/api";

export type ActivityTypeFilter = "all" | "scans" | "audit" | "remediations" | "failures";
type DateWindow = "all" | "24h" | "7d" | "30d";
type TimeFormat = "utc" | "relative";

function resultTone(result: string, isFailure: boolean): "lime" | "amber" | "rose" | "neutral" {
  if (isFailure) return "rose";
  if (
    result === "completed" ||
    result === "success" ||
    result === "succeeded" ||
    result === "connected"
  ) {
    return "lime";
  }
  if (result === "running" || result === "pending" || result === "partial") return "amber";
  return "neutral";
}

function LevelTag({ level }: { level: LogLevel }) {
  if (level === "ERROR") {
    return (
      <span className="inline-flex items-center gap-1 rounded-[var(--radius-sm)] border border-destructive/45 bg-muted px-1.5 py-0.5 font-mono text-[10px] font-semibold text-destructive whitespace-nowrap">
        <AlertCircle className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
        ERROR
      </span>
    );
  }
  if (level === "WARN") {
    return (
      <span className="inline-flex items-center gap-1 rounded-[var(--radius-sm)] border border-warning/45 bg-muted px-1.5 py-0.5 font-mono text-[10px] font-semibold text-warning whitespace-nowrap">
        <AlertTriangle className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
        WARN
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-[var(--radius-sm)] border border-primary/40 bg-accent px-1.5 py-0.5 font-mono text-[10px] font-semibold text-accent-foreground whitespace-nowrap">
      <Info className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
      INFO
    </span>
  );
}

function normalizeAuditItems(payload: { items?: AuditLogEntry[] } | AuditLogEntry[] | undefined): AuditLogEntry[] {
  if (!payload) return [];
  if (Array.isArray(payload)) return payload;
  return Array.isArray(payload.items) ? payload.items : [];
}

export function ActivityPage({ defaultFilter = "all" }: { defaultFilter?: ActivityTypeFilter }) {
  const { user } = useAuth();
  const canAct = user?.role === "owner" || user?.role === "admin";
  const { accounts, selectedAccountId } = useWorkspaceAccount();
  const { density } = usePreferences();
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();

  const initialType = (searchParams.get("type") as ActivityTypeFilter | null) ?? defaultFilter;
  const [typeFilter, setTypeFilter] = useState<ActivityTypeFilter>(initialType);
  const [dateWindow, setDateWindow] = useState<DateWindow>("all");
  const [timeFormat, setTimeFormat] = useState<TimeFormat>("utc");
  const [searchQuery, setSearchQuery] = useState("");
  const [expandedIds, setExpandedIds] = useState<Set<string>>(() => new Set());
  const [selectedEvent, setSelectedEvent] = useState<ActivityLogEvent | null>(null);

  const scansQuery = useQuery({
    queryKey: queryKeys.scans,
    queryFn: ({ signal }) => apiRequest<ScanJob[]>("/scans", { signal }),
    refetchInterval: (query) => {
      const list = query.state.data ?? [];
      return list.some((s) => s.status === "pending" || s.status === "running") ? 3000 : false;
    },
  });

  const auditQuery = useQuery({
    queryKey: queryKeys.auditLogs(""),
    queryFn: ({ signal }) =>
      apiRequest<{ items?: AuditLogEntry[] } | AuditLogEntry[]>("/audit-logs", { signal }),
  });

  const scanMutation = useMutation({
    mutationFn: (accountId: string) =>
      apiRequest<ScanJob>("/scans", {
        method: "POST",
        idempotencyKey: makeIdempotencyKey(),
        body: JSON.stringify({ aws_account_id: accountId }),
      }),
    onSuccess: (job) => {
      toast.success(`Scan ${job.status}: ${job.findings_count} findings`);
      void qc.invalidateQueries({ queryKey: queryKeys.scans });
      void qc.invalidateQueries({ queryKey: queryKeys.auditLogs("") });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not start scan");
    },
  });

  const accountNameById = useMemo(
    () => new Map(accounts.map((a) => [a.id, a.name])),
    [accounts],
  );

  const auditItems = useMemo(() => normalizeAuditItems(auditQuery.data), [auditQuery.data]);

  const mergedEvents = useMemo(
    () => buildActivityLogEvents(scansQuery.data ?? [], auditItems, accountNameById),
    [scansQuery.data, auditItems, accountNameById],
  );

  const filteredEvents = useMemo(() => {
    const now = Date.now();
    const cutoffMs =
      dateWindow === "24h"
        ? 86_400_000
        : dateWindow === "7d"
          ? 7 * 86_400_000
          : dateWindow === "30d"
            ? 30 * 86_400_000
            : null;
    const q = searchQuery.trim().toLowerCase();

    return mergedEvents.filter((ev) => {
      if (cutoffMs !== null && now - new Date(ev.timestamp).getTime() > cutoffMs) {
        return false;
      }
      if (typeFilter === "scans" && ev.kind !== "scan") return false;
      if (typeFilter === "audit" && ev.kind !== "audit") return false;
      if (typeFilter === "remediations" && !ev.action.toLowerCase().includes("remediat")) {
        return false;
      }
      if (typeFilter === "failures" && !ev.isFailure) return false;
      if (q && !ev.searchableText.includes(q)) return false;
      return true;
    });
  }, [mergedEvents, typeFilter, dateWindow, searchQuery]);

  const errorCount = useMemo(
    () => filteredEvents.filter((e) => e.isFailure).length,
    [filteredEvents],
  );

  const allExpanded =
    filteredEvents.length > 0 && filteredEvents.every((ev) => expandedIds.has(ev.id));

  const scanTargetId = selectedAccountId || accounts[0]?.id;

  const handleFilterChange = (next: ActivityTypeFilter) => {
    setTypeFilter(next);
    const params = new URLSearchParams(searchParams);
    if (next === "all") params.delete("type");
    else params.set("type", next);
    setSearchParams(params, { replace: true });
  };

  const toggleRowExpanded = (id: string) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleExpandAll = () => {
    if (allExpanded) {
      setExpandedIds(new Set());
    } else {
      setExpandedIds(new Set(filteredEvents.map((e) => e.id)));
    }
  };

  const handleExport = () => {
    exportToCsv(
      "costguard-activity-logs.csv",
      ["UTC Timestamp", "Level", "Stream", "Actor", "Action", "Target", "Status", "Structured Line"],
      filteredEvents.map((e) => [
        e.utcStamp,
        e.level,
        e.stream,
        e.actor,
        e.action,
        e.target,
        e.result,
        e.rawLogLine,
      ]),
    );
  };

  const isLoading = scansQuery.isLoading || auditQuery.isLoading;
  const rowPadY = density === "dense" ? "py-2" : "py-2.5";

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Activity</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Structured execution stream for AWS scans, EC2/EBS remediations, and IAM audit events.
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={handleExport}
            disabled={filteredEvents.length === 0}
          >
            <Download className="h-4 w-4" aria-hidden="true" />
            Export CSV
          </Button>
          {canAct && scanTargetId && (
            <Button
              type="button"
              variant="primary"
              size="sm"
              loading={scanMutation.isPending}
              onClick={() => scanMutation.mutate(scanTargetId)}
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              Run scan
            </Button>
          )}
        </div>
      </div>

      {/* Log stream query & filter toolbar */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              { id: "all", label: "All streams" },
              { id: "scans", label: "aws.scan" },
              { id: "remediations", label: "ec2.remediation" },
              { id: "audit", label: "Audit" },
              { id: "failures", label: "Errors only" },
            ] as { id: ActivityTypeFilter; label: string }[]
          ).map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => handleFilterChange(f.id)}
              aria-pressed={typeFilter === f.id}
              className={`px-3 py-1.5 font-mono text-xs font-medium rounded-full border transition-colors cursor-pointer ${
                typeFilter === f.id
                  ? "border-primary/50 bg-accent text-accent-foreground"
                  : "border-border bg-card text-muted-foreground hover:text-foreground"
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="relative w-full sm:w-64 min-w-0">
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter logs (i-..., vol-..., region)"
              aria-label="Filter log events"
              className="cg-input w-full pl-8 pr-2.5 py-1.5 font-mono text-xs"
            />
          </label>

          <div
            className="inline-flex rounded-[var(--radius-md)] border border-border bg-card p-0.5"
            role="group"
            aria-label="Timestamp format"
          >
            {(
              [
                { id: "utc", label: "UTC ISO" },
                { id: "relative", label: "Relative" },
              ] as { id: TimeFormat; label: string }[]
            ).map((mode) => (
              <button
                key={mode.id}
                type="button"
                onClick={() => setTimeFormat(mode.id)}
                aria-pressed={timeFormat === mode.id}
                className={`px-2 py-1 font-mono text-[11px] rounded-[var(--radius-sm)] transition-colors cursor-pointer ${
                  timeFormat === mode.id
                    ? "bg-muted text-foreground font-semibold"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {mode.label}
              </button>
            ))}
          </div>

          <select
            aria-label="Filter by date range"
            value={dateWindow}
            onChange={(e) => setDateWindow(e.target.value as DateWindow)}
            className="cg-input px-2.5 py-1.5 text-xs"
          >
            <option value="all">All dates</option>
            <option value="24h">Last 24 hours</option>
            <option value="7d">Last 7 days</option>
            <option value="30d">Last 30 days</option>
          </select>
        </div>
      </div>

      {(scansQuery.isError || auditQuery.isError) && (
        <NoticeBanner
          tone="error"
          message="Could not load full activity stream. Retry in a moment or check account permissions."
        />
      )}

      {isLoading ? (
        <TableSkeleton rows={6} />
      ) : filteredEvents.length === 0 ? (
        <EmptyState
          title="No matching log events"
          description="Events appear here automatically when AWS scans run, EC2/EBS remediations execute, or IAM audit records are emitted."
        />
      ) : (
        <section
          aria-label="CloudWatch-style activity log stream"
          className="cg-card overflow-hidden"
        >
          {/* Log stream chrome header */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-muted/50 px-3.5 py-2">
            <div className="flex flex-wrap items-center gap-2.5 min-w-0 font-mono text-xs">
              <span className="inline-flex items-center gap-1.5 text-foreground font-semibold">
                <Terminal className="h-3.5 w-3.5 text-primary shrink-0" aria-hidden="true" />
                <span className="truncate">/aws/costguard/activity-stream</span>
              </span>
              <span className="text-muted-foreground tabular-nums">
                {filteredEvents.length} {filteredEvents.length === 1 ? "event" : "events"}
              </span>
              {errorCount > 0 && (
                <span className="rounded-[var(--radius-sm)] border border-destructive/40 bg-muted px-1.5 py-0.5 text-[10px] font-semibold text-destructive tabular-nums">
                  {errorCount} error{errorCount === 1 ? "" : "s"}
                </span>
              )}
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={toggleExpandAll}
                className="rounded-[var(--radius-sm)] border border-border bg-card px-2 py-1 font-mono text-[11px] font-medium text-muted-foreground hover:border-input hover:text-foreground transition-colors cursor-pointer"
              >
                {allExpanded ? "Collapse all" : "Expand all"}
              </button>
              <CopyButton
                value={filteredEvents.map((e) => e.rawLogLine).join("\n")}
                label="Copy stream"
              />
            </div>
          </div>

          {/* Column header */}
          <div className="hidden lg:grid lg:grid-cols-[24px_196px_74px_138px_minmax(0,1fr)_68px] lg:gap-3 border-b border-border bg-background/60 px-3.5 py-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
            <span aria-hidden="true" />
            <span>Timestamp</span>
            <span>Level</span>
            <span>Stream</span>
            <span>Message (key=value)</span>
            <span className="text-right">Event</span>
          </div>

          {/* Log entries */}
          <div className="divide-y divide-border max-h-[68vh] overflow-y-auto">
            {filteredEvents.map((ev) => {
              const isOpen = expandedIds.has(ev.id);
              const borderAccent =
                ev.level === "ERROR"
                  ? "border-l-2 border-l-destructive bg-destructive/5"
                  : ev.level === "WARN"
                    ? "border-l-2 border-l-warning"
                    : "border-l-2 border-l-transparent";

              return (
                <div key={ev.id} className={borderAccent}>
                  <div
                    role="button"
                    tabIndex={0}
                    aria-expanded={isOpen}
                    onClick={() => toggleRowExpanded(ev.id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        toggleRowExpanded(ev.id);
                      }
                    }}
                    className={`w-full text-left px-3.5 ${rowPadY} grid grid-cols-[minmax(0,1fr)_auto] gap-x-2 gap-y-1.5 lg:grid-cols-[24px_196px_74px_138px_minmax(0,1fr)_68px] lg:items-start lg:gap-3 hover:bg-muted/45 transition-colors cursor-pointer focus-visible:outline-2 focus-visible:outline-ring focus-visible:outline-offset-[-2px]`}
                  >
                    {/* Mobile metadata header row / desktop grid cells */}
                    <div className="col-start-1 row-start-1 flex flex-wrap items-center gap-2 lg:contents">
                      <span className="inline-flex h-5 w-5 items-center justify-center text-muted-foreground shrink-0">
                        {isOpen ? (
                          <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                        ) : (
                          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                        )}
                      </span>

                      <span
                        title={`${formatExactTime(ev.timestamp)} (${formatRelativeTime(ev.timestamp)})`}
                        className="font-mono text-[11px] leading-5 text-muted-foreground tabular-nums whitespace-nowrap"
                      >
                        {timeFormat === "utc" ? (
                          ev.utcStamp
                        ) : (
                          <RelativeTime value={ev.timestamp} />
                        )}
                      </span>

                      <div className="shrink-0">
                        <LevelTag level={ev.level} />
                      </div>

                      <span className="font-mono text-[11px] leading-5 text-primary font-medium truncate">
                        [{ev.stream}]
                      </span>
                    </div>

                    {/* Structured logfmt key=value body */}
                    <div className="col-span-2 lg:col-span-1 min-w-0 font-mono text-xs leading-5 flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5 break-words">
                      {ev.fields.map((field) => (
                        <span key={`${ev.id}-${field.key}`} className="max-w-full break-all sm:break-words">
                          <span className="text-muted-foreground">{field.key}=</span>
                          <span
                            className={
                              field.isError
                                ? "text-destructive font-semibold"
                                : field.key === "target" || field.key === "account"
                                  ? "text-foreground font-medium"
                                  : "text-foreground"
                            }
                          >
                            {formatLogfmtValue(field.value)}
                          </span>
                        </span>
                      ))}
                    </div>

                    {/* Single responsive Inspect button (top-right on mobile, last column on desktop) */}
                    <div className="col-start-2 row-start-1 justify-self-end lg:col-auto lg:row-auto lg:flex lg:justify-end">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedEvent(ev);
                        }}
                        className="rounded-[var(--radius-sm)] border border-border bg-card px-2 py-0.5 font-mono text-[11px] font-medium text-muted-foreground hover:border-input hover:text-foreground transition-colors cursor-pointer"
                      >
                        Inspect
                      </button>
                    </div>
                  </div>

                  {/* Inline expanded CloudWatch-style structured fields + JSON */}
                  {isOpen && (
                    <div className="border-t border-border bg-background/75 px-3.5 py-3 lg:pl-11 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-sm)] border border-border bg-card px-3 py-2">
                        <code className="font-mono text-[11px] text-foreground break-all">
                          {ev.rawLogLine}
                        </code>
                        <CopyButton value={ev.rawLogLine} label="Copy line" />
                      </div>

                      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
                        <div className="lg:col-span-6 rounded-[var(--radius-sm)] border border-border bg-card overflow-hidden">
                          <div className="border-b border-border bg-muted/40 px-3 py-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                            Parsed fields
                          </div>
                          <dl className="divide-y divide-border font-mono text-xs">
                            <div className="flex items-start justify-between gap-3 px-3 py-1.5">
                              <dt className="text-muted-foreground shrink-0">@timestamp</dt>
                              <dd className="text-foreground text-right break-all">{ev.utcStamp}</dd>
                            </div>
                            <div className="flex items-start justify-between gap-3 px-3 py-1.5">
                              <dt className="text-muted-foreground shrink-0">@logStream</dt>
                              <dd className="text-foreground text-right break-all">{ev.stream}</dd>
                            </div>
                            {ev.fields.map((f) => (
                              <div
                                key={`${ev.id}-kv-${f.key}`}
                                className="flex items-start justify-between gap-3 px-3 py-1.5"
                              >
                                <dt className="text-muted-foreground shrink-0">{f.key}</dt>
                                <dd
                                  className={`text-right break-all ${
                                    f.isError ? "text-destructive font-semibold" : "text-foreground"
                                  }`}
                                >
                                  {f.value}
                                </dd>
                              </div>
                            ))}
                          </dl>
                        </div>

                        <div className="lg:col-span-6 flex flex-col rounded-[var(--radius-sm)] border border-border bg-card overflow-hidden">
                          <div className="flex items-center justify-between border-b border-border bg-muted/40 px-3 py-1.5">
                            <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                              Event JSON
                            </span>
                            <CopyButton
                              value={JSON.stringify(ev.raw, null, 2)}
                              label="Copy JSON"
                            />
                          </div>
                          <pre className="p-3 font-mono text-[11px] leading-relaxed text-muted-foreground overflow-x-auto">
                            {JSON.stringify(ev.raw, null, 2)}
                          </pre>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      <SlideOverDrawer
        open={Boolean(selectedEvent)}
        onClose={() => setSelectedEvent(null)}
        title={selectedEvent ? `[${selectedEvent.stream}] ${selectedEvent.action}` : "Event details"}
        subtitle={selectedEvent ? `${selectedEvent.actor} • ${selectedEvent.target}` : undefined}
      >
        {selectedEvent && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
              <div className="flex items-center gap-2">
                <LevelTag level={selectedEvent.level} />
                <StatusPill
                  label={selectedEvent.result}
                  tone={resultTone(selectedEvent.result, selectedEvent.isFailure)}
                />
              </div>
              <span className="font-mono text-xs text-muted-foreground">
                {selectedEvent.utcStamp}
              </span>
            </div>

            <div className="space-y-1.5 text-sm">
              <div className="text-xs font-medium text-muted-foreground">Structured log line</div>
              <div className="flex items-start justify-between gap-2 rounded-[var(--radius-md)] border border-border bg-background p-3">
                <code className="font-mono text-xs text-foreground break-all">
                  {selectedEvent.rawLogLine}
                </code>
                <CopyButton value={selectedEvent.rawLogLine} label="Copy log line" />
              </div>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-muted-foreground">Raw event JSON</span>
                <CopyButton
                  value={JSON.stringify(selectedEvent.raw, null, 2)}
                  label="Copy JSON"
                />
              </div>
              <pre className="rounded-[var(--radius-md)] border border-border bg-background p-3 text-xs font-mono text-muted-foreground overflow-x-auto">
                {JSON.stringify(selectedEvent.raw, null, 2)}
              </pre>
            </div>
          </div>
        )}
      </SlideOverDrawer>
    </div>
  );
}
