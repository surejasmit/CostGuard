import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Play } from "lucide-react";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { CopyButton, RelativeTime } from "../components/DeveloperTools";
import { SlideOverDrawer } from "../components/SlideOverDrawer";
import { EmptyState, NoticeBanner, StatusPill, TableSkeleton } from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { useWorkspaceAccount } from "../context/WorkspaceAccountContext";
import { useAuth } from "../context/AuthContext";
import { usePreferences } from "../context/PreferencesContext";
import { apiRequest, makeIdempotencyKey } from "../lib/api";
import { exportToCsv } from "../lib/format";
import { queryKeys } from "../lib/queryClient";
import type { AuditLogEntry, ScanJob } from "../types/api";

export type ActivityTypeFilter = "all" | "scans" | "audit" | "remediations" | "failures";
type DateWindow = "all" | "24h" | "7d" | "30d";

interface ActivityEvent {
  id: string;
  kind: "scan" | "audit";
  timestamp: string;
  actor: string;
  action: string;
  target: string;
  result: string;
  isFailure: boolean;
  summary: string;
  raw: ScanJob | AuditLogEntry;
}

function resultTone(result: string, isFailure: boolean): "lime" | "amber" | "rose" | "neutral" {
  if (isFailure) return "rose";
  if (result === "completed" || result === "success" || result === "succeeded" || result === "connected") {
    return "lime";
  }
  if (result === "running" || result === "pending" || result === "partial") return "amber";
  return "neutral";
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
  const [selectedEvent, setSelectedEvent] = useState<ActivityEvent | null>(null);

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
    queryFn: ({ signal }) => apiRequest<{ items: AuditLogEntry[] }>("/audit-logs", { signal }),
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

  const mergedEvents = useMemo<ActivityEvent[]>(() => {
    const out: ActivityEvent[] = [];

    for (const s of scansQuery.data ?? []) {
      const isFailure = s.status === "failed" || s.status === "partial";
      const acctName = accountNameById.get(s.aws_account_id) ?? s.aws_account_id.slice(0, 8);
      out.push({
        id: `scan-${s.id}`,
        kind: "scan",
        timestamp: s.completed_at ?? s.started_at ?? s.created_at,
        actor: s.trigger === "scheduled" ? "Scheduler" : "Manual trigger",
        action: `AWS scan (${s.regions_scanned.length || 1} regions)`,
        target: acctName,
        result: s.status,
        isFailure,
        summary:
          s.error_message ||
          `${s.findings_count} findings ($${Number(s.total_monthly_savings_usd).toFixed(2)}/mo)`,
        raw: s,
      });
    }

    for (const a of auditQuery.data?.items ?? []) {
      const isFailure = a.status === "failed" || a.status === "error" || a.status === "rejected";
      out.push({
        id: `audit-${a.id}`,
        kind: "audit",
        timestamp: a.created_at,
        actor: a.actor_user_id ? `User ${a.actor_user_id.slice(0, 8)}` : "System",
        action: a.action.replaceAll(".", " "),
        target: `${a.target_type}:${a.target_id.slice(0, 12)}`,
        result: a.status,
        isFailure,
        summary: typeof a.details?.reason === "string" ? a.details.reason : a.target_id,
        raw: a,
      });
    }

    out.sort((x, y) => new Date(y.timestamp).getTime() - new Date(x.timestamp).getTime());
    return out;
  }, [scansQuery.data, auditQuery.data?.items, accountNameById]);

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

    return mergedEvents.filter((ev) => {
      if (cutoffMs !== null && now - new Date(ev.timestamp).getTime() > cutoffMs) {
        return false;
      }
      if (typeFilter === "scans") return ev.kind === "scan";
      if (typeFilter === "audit") return ev.kind === "audit";
      if (typeFilter === "remediations") return ev.action.includes("remediat");
      if (typeFilter === "failures") return ev.isFailure;
      return true;
    });
  }, [mergedEvents, typeFilter, dateWindow]);

  const scanTargetId = selectedAccountId || accounts[0]?.id;

  const handleFilterChange = (next: ActivityTypeFilter) => {
    setTypeFilter(next);
    const params = new URLSearchParams(searchParams);
    if (next === "all") params.delete("type");
    else params.set("type", next);
    setSearchParams(params, { replace: true });
  };

  const handleExport = () => {
    exportToCsv(
      "costguard-activity.csv",
      ["When", "Who or What", "Action", "Target", "Result", "Details"],
      filteredEvents.map((e) => [
        e.timestamp,
        e.actor,
        e.action,
        e.target,
        e.result,
        e.summary,
      ]),
    );
  };

  const isLoading = scansQuery.isLoading || auditQuery.isLoading;

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Activity</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Unified log of AWS scans, remediation actions, and account configuration changes.
          </p>
        </div>

        <div className="flex items-center gap-2">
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

      {/* Simple filters */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              { id: "all", label: "All activity" },
              { id: "scans", label: "Scans" },
              { id: "remediations", label: "Remediations" },
              { id: "failures", label: "Failures only" },
            ] as { id: ActivityTypeFilter; label: string }[]
          ).map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => handleFilterChange(f.id)}
              aria-pressed={typeFilter === f.id}
              className={`px-3 py-1.5 text-xs font-medium rounded-full border transition-colors cursor-pointer ${
                typeFilter === f.id
                  ? "border-primary/50 bg-primary/10 text-primary"
                  : "border-border bg-card text-muted-foreground hover:text-foreground"
              }`}
            >
              {f.label}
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

      {(scansQuery.isError || auditQuery.isError) && (
        <NoticeBanner
          tone="error"
          message="Could not load full activity timeline. Retry in a moment or check account permissions."
        />
      )}

      {isLoading ? (
        <TableSkeleton rows={6} />
      ) : filteredEvents.length === 0 ? (
        <EmptyState
          title="No matching activity"
          description="Events appear here automatically when scans run or team members update findings and policies."
        />
      ) : (
        <div className="cg-card overflow-hidden">
          <div data-density={density} className="cg-table-wrap max-h-[68vh]">
            <table className="cg-table">
              <thead>
                <tr>
                  <th>When</th>
                  <th>Who or what</th>
                  <th>Action</th>
                  <th>Target</th>
                  <th>Result</th>
                </tr>
              </thead>
              <tbody>
                {filteredEvents.map((ev) => (
                  <tr
                    key={ev.id}
                    onClick={() => setSelectedEvent(ev)}
                    className={`cursor-pointer ${
                      ev.isFailure ? "bg-destructive/5 hover:bg-destructive/10" : ""
                    }`}
                  >
                    <td className="text-xs text-muted-foreground whitespace-nowrap">
                      <RelativeTime value={ev.timestamp} />
                    </td>
                    <td className="text-xs text-muted-foreground whitespace-nowrap">{ev.actor}</td>
                    <td>
                      <div className="text-sm font-medium text-foreground">{ev.action}</div>
                      {ev.isFailure && (
                        <div className="text-xs text-destructive mt-0.5 line-clamp-1">
                          {ev.summary}
                        </div>
                      )}
                    </td>
                    <td className="font-mono text-xs text-muted-foreground">{ev.target}</td>
                    <td>
                      <StatusPill
                        label={ev.result}
                        tone={resultTone(ev.result, ev.isFailure)}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <SlideOverDrawer
        open={Boolean(selectedEvent)}
        onClose={() => setSelectedEvent(null)}
        title={selectedEvent?.action ?? "Event details"}
        subtitle={selectedEvent ? `${selectedEvent.actor} • ${selectedEvent.target}` : undefined}
      >
        {selectedEvent && (
          <div className="space-y-4">
            <div className="flex items-center justify-between gap-3 border-b border-border pb-3">
              <StatusPill
                label={selectedEvent.result}
                tone={resultTone(selectedEvent.result, selectedEvent.isFailure)}
              />
              <RelativeTime value={selectedEvent.timestamp} className="text-xs text-muted-foreground" />
            </div>

            <div className="space-y-1.5 text-sm">
              <div className="text-xs font-medium text-muted-foreground">Summary</div>
              <p className="text-foreground">{selectedEvent.summary}</p>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-muted-foreground">Raw payload</span>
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
