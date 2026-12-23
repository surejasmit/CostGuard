import { useQuery } from "@tanstack/react-query";
import { useVirtualizer } from "@tanstack/react-virtual";
import { Download, Rows3, Rows4 } from "lucide-react";
import { useDeferredValue, useEffect, useId, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { CopyButton, RelativeTime } from "../components/DeveloperTools";
import { EmptyState, NoticeBanner, StatusPill, TableSkeleton } from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { usePreferences } from "../context/PreferencesContext";
import { apiRequest } from "../lib/api";
import { exportToCsv } from "../lib/format";
import { queryKeys } from "../lib/queryClient";
import type { AuditLogEntry } from "../types/api";

export function AuditLogPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { density, toggleDensity } = usePreferences();
  const [actionInput, setActionInput] = useState(searchParams.get("action") ?? "");
  const [debouncedAction, setDebouncedAction] = useState(searchParams.get("action") ?? "");
  const headingId = useId();
  const filterId = useId();
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const t = window.setTimeout(() => {
      const trimmed = actionInput.trim();
      setDebouncedAction(trimmed);
      setSearchParams(trimmed ? { action: trimmed } : {}, { replace: true });
    }, 280);
    return () => window.clearTimeout(t);
  }, [actionInput, setSearchParams]);

  const deferredAction = useDeferredValue(debouncedAction);

  const auditQuery = useQuery({
    queryKey: queryKeys.auditLogs(deferredAction),
    queryFn: ({ signal }) => {
      const qs = deferredAction ? `?action=${encodeURIComponent(deferredAction)}` : "";
      return apiRequest<{ items: AuditLogEntry[] }>(`/audit-logs${qs}`, { signal });
    },
  });

  const entries = auditQuery.data?.items ?? [];
  const useVirtual = entries.length > 40;
  const rowVirtualizer = useVirtualizer({
    count: useVirtual ? entries.length : 0,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => (density === "dense" ? 42 : 52),
    overscan: 8,
  });

  const handleExportCsv = () => {
    exportToCsv(
      "costguard-audit-log.csv",
      ["Timestamp", "Action", "Target Type", "Target ID", "Status", "Details"],
      entries.map((e) => [
        e.created_at,
        e.action,
        e.target_type,
        e.target_id,
        e.status,
        JSON.stringify(e.details),
      ]),
    );
    toast.success(`Exported ${entries.length} audit event(s)`);
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 id={headingId} className="text-2xl font-bold tracking-tight text-foreground">
            Immutable Audit Log
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Append-only trail of account connections, scans, policy changes, approvals, and AWS operations.
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-2">
          <div>
            <label htmlFor={filterId} className="block text-[11px] font-medium text-muted-foreground mb-1">
              Filter Exact Action
            </label>
            <input
              id={filterId}
              value={actionInput}
              onChange={(e) => setActionInput(e.target.value)}
              placeholder="e.g. scan.completed"
              className="cg-input min-h-[36px] px-3 py-1.5 text-xs font-mono w-64 max-w-full"
            />
          </div>
          <Button
            variant="secondary"
            size="sm"
            onClick={toggleDensity}
            icon={
              density === "dense" ? (
                <Rows3 className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <Rows4 className="h-3.5 w-3.5" aria-hidden="true" />
              )
            }
          >
            {density === "dense" ? "Dense" : "Comfortable"}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={entries.length === 0}
            onClick={handleExportCsv}
            icon={<Download className="h-3.5 w-3.5" aria-hidden="true" />}
          >
            Export CSV
          </Button>
        </div>
      </header>

      {auditQuery.isError && (
        <NoticeBanner
          tone="error"
          message={
            auditQuery.error instanceof Error ? auditQuery.error.message : "Failed to load audit log"
          }
          action={
            <Button size="sm" variant="secondary" onClick={() => void auditQuery.refetch()}>
              Retry
            </Button>
          }
        />
      )}

      {auditQuery.isPending ? (
        <TableSkeleton rows={6} />
      ) : entries.length === 0 ? (
        <EmptyState
          title="No audit events found"
          description={
            deferredAction
              ? `No audit events match action "${deferredAction}".`
              : "Actions performed in CostGuard will be recorded here."
          }
          action={
            deferredAction ? (
              <Button size="sm" variant="secondary" onClick={() => setActionInput("")}>
                Clear Filter
              </Button>
            ) : undefined
          }
        />
      ) : (
        <section aria-label="Audit log entries" className="cg-card overflow-hidden">
          <div
            ref={scrollRef}
            tabIndex={0}
            role="region"
            aria-labelledby={headingId}
            className="cg-table-wrap max-h-[680px]"
          >
            <table className="cg-table cg-table-responsive text-sm" data-density={density}>
              <caption>Immutable audit events across accounts, scans, and remediations</caption>
              <thead>
                <tr className="text-left text-xs font-medium text-muted-foreground border-b border-border">
                  <th className="p-3.5">Time</th>
                  <th className="p-3.5">Action</th>
                  <th className="p-3.5">Target</th>
                  <th className="p-3.5">Status</th>
                  <th className="p-3.5">Details</th>
                </tr>
              </thead>
              <tbody
                className="divide-y divide-border"
                style={
                  useVirtual
                    ? { height: `${rowVirtualizer.getTotalSize()}px`, position: "relative" }
                    : undefined
                }
              >
                {(useVirtual
                  ? rowVirtualizer.getVirtualItems().map((v) => entries[v.index])
                  : entries
                ).map((e) => (
                  <tr key={e.id}>
                    <th
                      scope="row"
                      data-label="Time"
                      className="p-3.5 text-xs text-muted-foreground whitespace-nowrap text-left font-normal"
                    >
                      <RelativeTime value={e.created_at} />
                    </th>
                    <td data-label="Action" className="p-3.5 font-mono text-xs font-medium text-primary">
                      {e.action}
                    </td>
                    <td data-label="Target" className="p-3.5 text-xs text-foreground">
                      <span className="text-muted-foreground">{e.target_type}</span> ·{" "}
                      <span className="inline-flex items-center gap-1 font-mono">
                        {e.target_id.slice(0, 12)}
                        <CopyButton value={e.target_id} label="Target ID" />
                      </span>
                    </td>
                    <td data-label="Status" className="p-3.5">
                      <StatusPill label={e.status} tone={e.status === "success" ? "lime" : "rose"} />
                    </td>
                    <td data-label="Details" className="p-3.5 font-mono text-xs text-muted-foreground max-w-md truncate">
                      {JSON.stringify(e.details)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
