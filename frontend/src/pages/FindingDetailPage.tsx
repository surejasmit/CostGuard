import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Eye, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { toast } from "sonner";
import { CopyButton, RelativeTime } from "../components/DeveloperTools";
import { IacDriftNotice, formatIacProviderLabel } from "../components/IacDriftNotice";
import {
  ConfirmDialog,
  NoticeBanner,
  StatusPill,
  TableSkeleton,
  formatPlainActionSummary,
  riskLevelTone,
} from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { useAuth } from "../context/AuthContext";
import { apiRequest, makeIdempotencyKey } from "../lib/api";
import { SUPPORTED_REMEDIATION_ACTIONS } from "../lib/plainLanguage";
import { queryKeys } from "../lib/queryClient";
import type { AwsAccount, DryRunResponse, Finding, RemediationJob } from "../types/api";

export function FindingDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const canAct = user?.role === "owner" || user?.role === "admin";
  const qc = useQueryClient();
  const [confirmOpen, setConfirmOpen] = useState(false);

  const findingQuery = useQuery({
    queryKey: ["finding", id],
    enabled: Boolean(id),
    queryFn: ({ signal }) => apiRequest<Finding>(`/findings/${id}`, { signal }),
  });

  const canPreviewDryRun = Boolean(
    id &&
      canAct &&
      findingQuery.data?.status === "open" &&
      SUPPORTED_REMEDIATION_ACTIONS.has(findingQuery.data.recommended_action)
  );

  const dryRunQuery = useQuery({
    queryKey: ["finding-dry-run", id],
    enabled: canPreviewDryRun,
    queryFn: ({ signal }) =>
      apiRequest<DryRunResponse>("/remediations/dry-run", {
        method: "POST",
        signal,
        body: JSON.stringify({ finding_id: id }),
      }).catch(() => null),
  });

  const jobsQuery = useQuery({
    queryKey: queryKeys.remediations,
    queryFn: ({ signal }) => apiRequest<RemediationJob[]>("/remediations", { signal }),
  });

  const accountsQuery = useQuery({
    queryKey: queryKeys.accounts,
    queryFn: ({ signal }) => apiRequest<AwsAccount[]>("/accounts", { signal }),
  });

  const statusMutation = useMutation({
    mutationFn: (nextStatus: "open" | "ignored") =>
      apiRequest<Finding>(`/findings/${id}/status`, {
        method: "PATCH",
        idempotencyKey: makeIdempotencyKey(),
        body: JSON.stringify({ status: nextStatus }),
      }),
    onSuccess: (updated) => {
      toast.success(`Updated status to ${updated.status}`);
      void qc.invalidateQueries({ queryKey: ["finding", id] });
      void qc.invalidateQueries({ queryKey: ["findings"] });
      void qc.invalidateQueries({ queryKey: queryKeys.overview });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "Failed to update status"),
  });

  const requestRemediationMutation = useMutation({
    mutationFn: () =>
      apiRequest<RemediationJob>(`/remediations/findings/${id}/request`, {
        method: "POST",
        idempotencyKey: makeIdempotencyKey(),
      }),
    onSuccess: (job) => {
      setConfirmOpen(false);
      toast.success(`Remediation job ${job.id.slice(0, 8)} queued (${job.status})`);
      void qc.invalidateQueries({ queryKey: queryKeys.remediations });
    },
    onError: (err) => {
      setConfirmOpen(false);
      toast.error(err instanceof Error ? err.message : "Failed to request remediation");
    },
  });

  if (findingQuery.isPending) {
    return <TableSkeleton rows={6} />;
  }

  if (findingQuery.isError || !findingQuery.data) {
    return (
      <div className="space-y-4">
        <Link
          to="/findings"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-primary hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" /> Back to Findings
        </Link>
        <NoticeBanner
          tone="error"
          message={
            findingQuery.error instanceof Error ? findingQuery.error.message : "Finding not found."
          }
        />
      </div>
    );
  }

  const f = findingQuery.data;
  const account = (accountsQuery.data || []).find((a) => a.id === f.aws_account_id);
  const linkedJobs = (jobsQuery.data || []).filter((j) => j.finding_id === f.id);
  const dryRun = dryRunQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/findings"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" /> Findings &amp; Approvals
        </Link>
        <div className="flex items-center gap-2">
          {canAct && (f.status === "open" || f.status === "ignored") && (
            <Button
              size="sm"
              variant="secondary"
              loading={statusMutation.isPending}
              onClick={() => statusMutation.mutate(f.status === "ignored" ? "open" : "ignored")}
            >
              {f.status === "ignored" ? "Reopen Finding" : "Ignore Finding"}
            </Button>
          )}
          {canAct && f.status === "open" && dryRun && (
            f.iac_managed ? (
              <span className="inline-flex items-center rounded-full border border-primary/40 bg-card px-3 py-1.5 text-xs font-semibold text-primary">
                Fix in {formatIacProviderLabel(f.iac_provider)} (direct delete locked)
              </span>
            ) : (
              <Button
                size="sm"
                variant="primary"
                disabled={!account?.has_remediation_role}
                onClick={() => setConfirmOpen(true)}
              >
                Request Remediation
              </Button>
            )
          )}
        </div>
      </div>

      <header className="cg-card p-5 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1.5 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <StatusPill label={f.risk_level} tone={riskLevelTone(f.risk_level)} />
              <StatusPill label={f.status} tone={f.status === "open" ? "amber" : "lime"} />
              {f.iac_managed && (
                <StatusPill label={formatIacProviderLabel(f.iac_provider)} tone="sky" />
              )}
              <span className="font-mono text-xs text-muted-foreground">{f.resource_type}</span>
              <span className="font-mono text-xs text-muted-foreground">{f.region}</span>
            </div>
            <h1 className="cg-page-title text-foreground break-all flex items-center gap-2">
              <span>{f.resource_id}</span>
              <CopyButton value={f.resource_id} label="Resource ID" />
            </h1>
            {f.resource_arn && (
              <div className="flex flex-wrap items-center gap-2 text-xs font-mono text-muted-foreground break-all">
                <span>{f.resource_arn}</span>
                <CopyButton value={f.resource_arn} label="Resource ARN" />
              </div>
            )}
          </div>

          <div className="text-right shrink-0">
            <div className="text-xs text-muted-foreground">Estimated monthly savings</div>
            <div className="font-mono text-2xl font-bold text-primary tabular-nums">
              ${Number(f.estimated_monthly_savings_usd).toFixed(2)}/mo
            </div>
            <div className="text-xs text-muted-foreground mt-0.5">
              {formatPlainActionSummary(f)}
            </div>
          </div>
        </div>

        <div className="pt-3 border-t border-border grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div>
            <div className="text-muted-foreground">AWS Account</div>
            <div className="font-medium text-foreground mt-0.5">
              {account?.name || f.aws_account_id.slice(0, 8)}
            </div>
          </div>
          <div>
            <div className="text-muted-foreground">Consecutive Scans</div>
            <div className="font-mono font-medium text-foreground mt-0.5">
              {f.consecutive_scans} scan(s)
            </div>
          </div>
          <div>
            <div className="text-muted-foreground">First Flagged</div>
            <div className="text-foreground mt-0.5">
              <RelativeTime value={f.first_seen_at} />
            </div>
          </div>
          <div>
            <div className="text-muted-foreground">Last Verified</div>
            <div className="text-foreground mt-0.5">
              <RelativeTime value={f.last_seen_at} />
            </div>
          </div>
        </div>
      </header>

      <IacDriftNotice finding={f} />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Dry-Run Preview */}
        <section aria-label="Dry-Run Execution Plan" className="lg:col-span-7 cg-card p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Eye className="h-4 w-4 text-primary" aria-hidden="true" />
              <h2 className="text-base font-semibold text-foreground">Dry-Run Execution Plan</h2>
            </div>
            <Button
              size="sm"
              variant="secondary"
              loading={dryRunQuery.isFetching}
              onClick={() => void dryRunQuery.refetch()}
            >
              Re-evaluate
            </Button>
          </div>

          <p className="text-xs text-muted-foreground">{f.reason}</p>

          {dryRun ? (
            <div className="space-y-3">
              <div className="rounded-[var(--radius-md)] border border-border bg-background p-3.5 text-xs space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-muted-foreground">Policy decision</span>
                  <span className="font-mono font-semibold text-primary">
                    {dryRun.policy_decision.outcome} ({dryRun.policy_decision.policy_mode})
                  </span>
                </div>
                <p className="text-foreground">{dryRun.policy_decision.reason}</p>
              </div>
              <ol className="space-y-2 text-xs">
                {dryRun.execution_plan.steps.map((step, i) => (
                  <li
                    key={step}
                    className="flex items-start gap-2.5 rounded-[var(--radius-md)] border border-border bg-background px-3 py-2"
                  >
                    <span className="font-mono text-[11px] font-bold text-primary mt-0.5">
                      0{i + 1}
                    </span>
                    <span className="text-foreground">{step}</span>
                  </li>
                ))}
              </ol>
              <div className="flex items-center justify-between text-xs pt-2 border-t border-border">
                <span className="text-muted-foreground inline-flex items-center gap-1.5">
                  <ShieldCheck className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                  Rollback support
                </span>
                <span className="font-semibold text-foreground">
                  {dryRun.execution_plan.supports_rollback ? "Supported via backup snapshot" : "Advisory only"}
                </span>
              </div>
            </div>
          ) : (
            <div className="rounded-[var(--radius-md)] border border-border bg-background p-4 text-xs text-muted-foreground">
              Advisory finding or viewer role: automated remediation is not active for{" "}
              <code className="font-mono text-foreground">{f.recommended_action}</code>.
            </div>
          )}
        </section>

        {/* Tags & Evidence */}
        <section aria-label="Resource tags and scan evidence" className="lg:col-span-5 cg-card p-5 space-y-4">
          <h2 className="text-base font-semibold text-foreground">Tags &amp; Scan Evidence</h2>
          <div>
            <h3 className="text-xs font-medium text-muted-foreground mb-2">AWS Resource Tags</h3>
            {Object.keys(f.tags).length === 0 ? (
              <p className="text-xs text-muted-foreground">No tags present on this resource.</p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(f.tags).map(([k, v]) => (
                  <span
                    key={k}
                    className="inline-flex items-center gap-1 rounded-[var(--radius-sm)] border border-border bg-background px-2 py-1 font-mono text-[11px] text-foreground"
                  >
                    <span className="text-muted-foreground">{k}=</span>
                    <span>{v}</span>
                  </span>
                ))}
              </div>
            )}
          </div>

          <div>
            <h3 className="text-xs font-medium text-muted-foreground mb-2">Captured Evidence</h3>
            <pre className="rounded-[var(--radius-md)] border border-border bg-background p-3 font-mono text-[11px] text-foreground overflow-x-auto">
              {JSON.stringify(f.evidence, null, 2)}
            </pre>
          </div>
        </section>
      </div>

      {linkedJobs.length > 0 && (
        <section aria-label="Remediation jobs for this finding" className="cg-card p-5 space-y-3">
          <h2 className="text-base font-semibold text-foreground">Linked Remediation History</h2>
          <div className="divide-y divide-border text-xs">
            {linkedJobs.map((j) => (
              <div key={j.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-semibold text-foreground">{j.id.slice(0, 8)}</span>
                    <StatusPill
                      label={j.status}
                      tone={j.status === "succeeded" ? "lime" : j.status === "failed" ? "rose" : "sky"}
                    />
                    <span className="font-mono text-muted-foreground">{j.action_type}</span>
                  </div>
                  <p className="text-muted-foreground">
                    {j.error_message || j.decision_reason || "Queued"}
                  </p>
                </div>
                <RelativeTime value={j.created_at} className="text-muted-foreground" />
              </div>
            ))}
          </div>
        </section>
      )}

      <ConfirmDialog
        open={confirmOpen}
        onClose={() => setConfirmOpen(false)}
        loading={requestRemediationMutation.isPending}
        confirmVariant="danger"
        confirmLabel="Queue Remediation"
        title="Confirm Remediation Request"
        description={`${formatPlainActionSummary(f)} on ${f.resource_id} (${f.region}). This creates an approval-gated remediation job.`}
        onConfirm={() => requestRemediationMutation.mutate()}
      />
    </div>
  );
}
