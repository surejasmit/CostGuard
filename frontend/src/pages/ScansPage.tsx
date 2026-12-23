import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, Play, RefreshCw } from "lucide-react";
import { useEffect, useId, useState } from "react";
import { toast } from "sonner";
import {
  EmptyState,
  NoticeBanner,
  StatusPill,
  TableSkeleton,
  WastedResourcesPanel,
} from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { useAuth } from "../context/AuthContext";
import { useWorkspaceAccount } from "../context/WorkspaceAccountContext";
import { apiRequest, makeIdempotencyKey } from "../lib/api";
import { queryKeys } from "../lib/queryClient";
import type { AwsAccount, FindingListResponse, ScanJob } from "../types/api";

export function ScansPage() {
  const { user } = useAuth();
  const { selectedAccountId } = useWorkspaceAccount();
  const canRun = user?.role === "owner" || user?.role === "admin";
  const qc = useQueryClient();

  const [selectedAccount, setSelectedAccount] = useState<string>(selectedAccountId);
  const [trackedScanId, setTrackedScanId] = useState<string | null>(null);
  const [inspectedScan, setInspectedScan] = useState<ScanJob | null>(null);

  const headingId = useId();
  const accountSelectId = useId();

  const scansQuery = useQuery({
    queryKey: queryKeys.scans,
    queryFn: ({ signal }) => apiRequest<ScanJob[]>("/scans", { signal }),
    refetchInterval: (query) => {
      const items = query.state.data || [];
      return items.some((s) => s.status === "pending" || s.status === "running") ? 3000 : false;
    },
  });

  const accountsQuery = useQuery({
    queryKey: queryKeys.accounts,
    queryFn: ({ signal }) => apiRequest<AwsAccount[]>("/accounts", { signal }),
  });

  const scans = scansQuery.data ?? [];
  const accounts = accountsQuery.data ?? [];

  useEffect(() => {
    if (!selectedAccount && accounts.length > 0) {
      const connected = accounts.find((a) => a.status === "connected") || accounts[0];
      setSelectedAccount(connected.id);
    }
  }, [accounts, selectedAccount]);

  useEffect(() => {
    if (!inspectedScan && scans.length > 0) {
      const latestDone = scans.find((s) => s.status === "completed" || s.status === "partial");
      if (latestDone) setInspectedScan(latestDone);
    }
  }, [scans, inspectedScan]);

  useEffect(() => {
    if (!trackedScanId) return;
    const tracked = scans.find((s) => s.id === trackedScanId);
    if (!tracked) return;
    if (tracked.status === "completed" || tracked.status === "partial") {
      setTrackedScanId(null);
      setInspectedScan(tracked);
      toast.success(
        `Scan ${tracked.id.slice(0, 8)} finished: ${tracked.findings_count} finding(s), $${Number(tracked.total_monthly_savings_usd).toFixed(2)}/mo waste.`,
      );
      void qc.invalidateQueries({ queryKey: queryKeys.overview });
      void qc.invalidateQueries({ queryKey: ["findings"] });
    } else if (tracked.status === "failed") {
      setTrackedScanId(null);
      toast.error(tracked.error_message || `Scan ${tracked.id.slice(0, 8)} failed.`);
    }
  }, [scans, trackedScanId, qc]);

  const inspectedFindingsQuery = useQuery({
    queryKey: ["findings", "scan-inspect", inspectedScan?.aws_account_id],
    enabled: Boolean(inspectedScan),
    queryFn: ({ signal }) =>
      apiRequest<FindingListResponse>(
        `/findings?aws_account_id=${encodeURIComponent(inspectedScan!.aws_account_id)}&status=open&sort_by=savings_desc`,
        { signal },
      ),
  });

  const triggerMutation = useMutation({
    mutationFn: (accountId: string) =>
      apiRequest<ScanJob>("/scans", {
        method: "POST",
        idempotencyKey: makeIdempotencyKey(),
        body: JSON.stringify({ aws_account_id: accountId }),
      }),
    onSuccess: (job) => {
      setTrackedScanId(job.id);
      toast.success(`Scan ${job.id.slice(0, 8)} queued (scanning AWS regions in background)`);
      void qc.invalidateQueries({ queryKey: queryKeys.scans });
    },
    onError: (e) => toast.error(e instanceof Error ? e.message : "Failed to start scan"),
  });

  const statusTone = (status: string) =>
    status === "completed"
      ? "lime"
      : status === "partial"
        ? "amber"
        : status === "running" || status === "pending"
          ? "sky"
          : status === "failed"
            ? "rose"
            : "neutral";

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 id={headingId} className="text-2xl font-bold tracking-tight text-foreground">
            Scan History
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Manual and scheduled multi-region AWS scans. Full 17-region scans finish in ~60–95s.
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-2.5">
          {canRun && accounts.length > 0 && (
            <>
              <div>
                <label htmlFor={accountSelectId} className="block text-xs font-medium text-foreground mb-1">
                  Target Account
                </label>
                <select
                  id={accountSelectId}
                  value={selectedAccount}
                  onChange={(e) => setSelectedAccount(e.target.value)}
                  className="cg-input min-h-[40px] px-3 py-1.5 rounded-[var(--radius-sm)] text-xs"
                >
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
              </div>
              <Button
                variant="primary"
                loading={triggerMutation.isPending}
                loadingText="Starting..."
                icon={<Play className="h-3.5 w-3.5" aria-hidden="true" />}
                onClick={() => selectedAccount && triggerMutation.mutate(selectedAccount)}
              >
                Scan Now
              </Button>
            </>
          )}
          <Button
            variant="secondary"
            loading={scansQuery.isFetching}
            loadingText="Refreshing..."
            icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => void scansQuery.refetch()}
          >
            Refresh
          </Button>
        </div>
      </header>

      {scansQuery.isError && (
        <NoticeBanner
          tone="error"
          message={scansQuery.error instanceof Error ? scansQuery.error.message : "Failed to load scans"}
          action={
            <Button size="sm" variant="secondary" onClick={() => void scansQuery.refetch()}>
              Retry
            </Button>
          }
        />
      )}

      {scansQuery.isPending ? (
        <TableSkeleton rows={5} />
      ) : scans.length === 0 ? (
        <EmptyState
          title="No scans run yet"
          description="Select a connected AWS account above and click Scan Now to detect wasted resources."
        />
      ) : (
        <section aria-label="Scan history table" className="cg-card overflow-hidden">
          <div tabIndex={0} role="region" aria-labelledby={headingId} className="cg-table-wrap">
            <table className="cg-table cg-table-responsive text-sm">
              <caption>Multi-region AWS scan job runs and findings summaries</caption>
              <thead>
                <tr className="text-left text-xs font-medium text-muted-foreground border-b border-border">
                  <th className="p-3.5">Scan ID</th>
                  <th className="p-3.5">Trigger</th>
                  <th className="p-3.5">Status</th>
                  <th className="p-3.5">Regions</th>
                  <th className="p-3.5 text-right">Findings</th>
                  <th className="p-3.5 text-right">Monthly Waste</th>
                  <th className="p-3.5">Timestamp</th>
                  <th className="p-3.5 text-right">Resources</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {scans.map((s) => (
                  <tr key={s.id}>
                    <th scope="row" data-label="Scan ID" className="p-3.5 font-mono text-xs text-left font-normal text-foreground">
                      {s.id.slice(0, 8)}
                    </th>
                    <td data-label="Trigger" className="p-3.5 font-mono text-xs uppercase text-foreground">
                      {s.trigger}
                    </td>
                    <td data-label="Status" className="p-3.5">
                      <StatusPill label={s.status} tone={statusTone(s.status)} />
                      {s.error_message && (
                        <div className="text-xs text-destructive mt-1">{s.error_message}</div>
                      )}
                    </td>
                    <td data-label="Regions" className="p-3.5 font-mono text-xs text-muted-foreground">
                      {s.regions_scanned.length > 0 ? `${s.regions_scanned.length} region(s)` : "—"}
                    </td>
                    <td data-label="Findings" className="p-3.5 text-right font-mono tabular-nums text-foreground">
                      {s.findings_count}
                    </td>
                    <td
                      data-label="Monthly Waste"
                      className="p-3.5 text-right font-mono text-primary font-semibold tabular-nums"
                    >
                      ${Number(s.total_monthly_savings_usd).toFixed(2)}
                    </td>
                    <td data-label="Timestamp" className="p-3.5 text-xs text-muted-foreground whitespace-nowrap">
                      {new Date(s.created_at).toLocaleString()}
                    </td>
                    <td data-label="Resources" className="p-3.5 text-right whitespace-nowrap">
                      {(s.status === "completed" || s.status === "partial") && (
                        <Button
                          size="sm"
                          variant={inspectedScan?.id === s.id ? "primary" : "secondary"}
                          icon={<Eye className="h-3.5 w-3.5" aria-hidden="true" />}
                          onClick={() => setInspectedScan(s)}
                        >
                          View
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {inspectedScan && (
        <WastedResourcesPanel
          title={`Wasted Resources Found — Scan ${inspectedScan.id.slice(0, 8)}`}
          findings={inspectedFindingsQuery.data?.items ?? []}
          loading={inspectedFindingsQuery.isPending}
        />
      )}
    </div>
  );
}
