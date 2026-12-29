import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronDown, Clock, ExternalLink, RotateCcw, ShieldCheck, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { useAuth } from "../context/AuthContext";
import { apiRequest, makeIdempotencyKey } from "../lib/api";
import {
  SUPPORTED_REMEDIATION_ACTIONS,
  formatConsequenceSummary,
  formatPlainSentence,
} from "../lib/plainLanguage";
import { queryKeys } from "../lib/queryClient";
import type { AwsAccount, DryRunResponse, Finding, RemediationJob } from "../types/api";
import { CopyButton, RelativeTime } from "./DeveloperTools";
import { IacDriftNotice, formatIacProviderLabel } from "./IacDriftNotice";
import { PlanGateNotice } from "./PlanGateNotice";
import { SlideOverDrawer } from "./SlideOverDrawer";
import { ConfirmDialog, StatusPill, riskLevelTone } from "./UiPrimitives";
import { Button } from "./ui/Button";
import { hasEntitlement, useBilling } from "../hooks/useBilling";

export function FindingDrawer({
  finding,
  onClose,
}: {
  finding: Finding | null;
  onClose: () => void;
}) {
  const { user } = useAuth();
  const canAct = user?.role === "owner" || user?.role === "admin";
  const { data: billing } = useBilling();
  const approvalAllowed = hasEntitlement(billing, "approval_queue");
  const qc = useQueryClient();
  const [confirmMode, setConfirmMode] = useState<"approve_new" | "approve_job" | "rollback" | null>(
    null,
  );

  const accountsQuery = useQuery({
    queryKey: queryKeys.accounts,
    enabled: Boolean(finding),
    queryFn: ({ signal }) => apiRequest<AwsAccount[]>("/accounts", { signal }),
  });

  const jobsQuery = useQuery({
    queryKey: queryKeys.remediations,
    enabled: Boolean(finding),
    queryFn: ({ signal }) => apiRequest<RemediationJob[]>("/remediations", { signal }),
  });

  const dryRunQuery = useQuery({
    queryKey: ["finding-dry-run", finding?.id],
    enabled: Boolean(
      finding &&
        canAct &&
        finding.status === "open" &&
        SUPPORTED_REMEDIATION_ACTIONS.has(finding.recommended_action),
    ),
    queryFn: ({ signal }) =>
      apiRequest<DryRunResponse>("/remediations/dry-run", {
        method: "POST",
        signal,
        body: JSON.stringify({ finding_id: finding!.id }),
      }).catch(() => null),
  });

  const statusMutation = useMutation({
    mutationFn: ({ target, nextStatus }: { target: Finding; nextStatus: "open" | "ignored" }) =>
      apiRequest<Finding>(`/findings/${target.id}/status`, {
        method: "PATCH",
        idempotencyKey: makeIdempotencyKey(),
        body: JSON.stringify({ status: nextStatus }),
      }),
    onSuccess: (updated, vars) => {
      const undoTo = vars.nextStatus === "ignored" ? "open" : "ignored";
      toast.success(
        vars.nextStatus === "ignored"
          ? `Ignored ${updated.resource_id}`
          : `Reopened ${updated.resource_id}`,
        {
          action: {
            label: "Undo",
            onClick: () => statusMutation.mutate({ target: updated, nextStatus: undoTo }),
          },
        },
      );
      void qc.invalidateQueries({ queryKey: ["findings"] });
      void qc.invalidateQueries({ queryKey: queryKeys.overview });
      onClose();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "Failed to update finding"),
  });

  // 1-click "Approve and fix": requests remediation and immediately approves if pending_approval
  const approveAndFixMutation = useMutation({
    mutationFn: async (target: Finding) => {
      const job = await apiRequest<RemediationJob>(`/remediations/findings/${target.id}/request`, {
        method: "POST",
        idempotencyKey: makeIdempotencyKey(),
      });
      if (job.status === "pending_approval") {
        return apiRequest<RemediationJob>(`/remediations/${job.id}/approve`, {
          method: "POST",
          idempotencyKey: makeIdempotencyKey(),
          body: JSON.stringify({ reason: "Approved in Cloudora review drawer" }),
        });
      }
      return job;
    },
    onSuccess: (job, target) => {
      setConfirmMode(null);
      toast.success(`Fix ${job.status} for ${target.resource_id}`, {
        action:
          job.status === "succeeded"
            ? {
                label: "Undo",
                onClick: () =>
                  jobActionMutation.mutate({ jobId: job.id, action: "rollback" }),
              }
            : undefined,
      });
      void qc.invalidateQueries({ queryKey: queryKeys.remediations });
      void qc.invalidateQueries({ queryKey: ["findings"] });
      void qc.invalidateQueries({ queryKey: queryKeys.overview });
      onClose();
    },
    onError: (err) => {
      setConfirmMode(null);
      toast.error(err instanceof Error ? err.message : "Remediation failed");
    },
  });

  const jobActionMutation = useMutation({
    mutationFn: ({
      jobId,
      action,
    }: {
      jobId: string;
      action: "approve" | "reject" | "rollback";
    }) =>
      apiRequest<RemediationJob>(`/remediations/${jobId}/${action}`, {
        method: "POST",
        idempotencyKey: makeIdempotencyKey(),
        body: action === "rollback" ? undefined : JSON.stringify({ reason: `Drawer ${action}` }),
      }),
    onSuccess: (updated, vars) => {
      setConfirmMode(null);
      toast.success(
        vars.action === "rollback"
          ? `Rolled back ${updated.id.slice(0, 8)}`
          : `Remediation ${updated.status}`,
        {
          action:
            updated.status === "succeeded"
              ? {
                  label: "Undo",
                  onClick: () =>
                    jobActionMutation.mutate({ jobId: updated.id, action: "rollback" }),
                }
              : undefined,
        },
      );
      void qc.invalidateQueries({ queryKey: queryKeys.remediations });
      void qc.invalidateQueries({ queryKey: ["findings"] });
      void qc.invalidateQueries({ queryKey: queryKeys.overview });
      onClose();
    },
    onError: (err) => {
      setConfirmMode(null);
      toast.error(err instanceof Error ? err.message : "Action failed");
    },
  });

  const account = finding
    ? (accountsQuery.data || []).find((a) => a.id === finding.aws_account_id)
    : undefined;
  const linkedJobs = finding
    ? (jobsQuery.data || []).filter((j) => j.finding_id === finding.id)
    : [];
  const pendingJob = linkedJobs.find((j) => j.status === "pending_approval");
  const succeededJob = linkedJobs.find((j) => j.status === "succeeded");
  const failedJob = linkedJobs.find((j) => j.status === "failed");

  const supported = finding
    ? SUPPORTED_REMEDIATION_ACTIONS.has(finding.recommended_action)
    : false;
  const iacManaged = Boolean(finding?.iac_managed);
  const iacLabel = formatIacProviderLabel(finding?.iac_provider);
  const hasRemRole = account ? account.has_remediation_role : false;
  const savingsStr = finding
    ? `$${Number(finding.estimated_monthly_savings_usd).toFixed(2)}/mo`
    : "";

  return (
    <>
      <SlideOverDrawer
        open={finding !== null}
        onClose={onClose}
        title={finding ? finding.resource_id : ""}
        subtitle={
          finding
            ? `${account?.name || "AWS account"} · ${finding.region} · ${finding.resource_type}`
            : undefined
        }
        footer={
          finding && canAct ? (
            <div className="space-y-3">
              <p className="text-xs text-muted-foreground leading-relaxed">
                {formatConsequenceSummary(finding)}
              </p>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  {pendingJob ? (
                    approvalAllowed ? (
                      <>
                        <Button
                          variant="primary"
                          size="sm"
                          icon={<Check className="h-3.5 w-3.5" aria-hidden="true" />}
                          onClick={() => setConfirmMode("approve_job")}
                        >
                          Approve &amp; fix ({savingsStr})
                        </Button>
                        <Button
                          variant="danger"
                          size="sm"
                          loading={jobActionMutation.isPending}
                          icon={<X className="h-3.5 w-3.5" aria-hidden="true" />}
                          onClick={() =>
                            jobActionMutation.mutate({ jobId: pendingJob.id, action: "reject" })
                          }
                        >
                          Reject
                        </Button>
                      </>
                    ) : (
                      <PlanGateNotice
                        compact
                        requiredPlan="Growth"
                        featureName="Remediation approval"
                      />
                    )
                  ) : succeededJob ? (
                    <Button
                      variant="secondary"
                      size="sm"
                      icon={<RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />}
                      onClick={() => setConfirmMode("rollback")}
                    >
                      Undo fix (Rollback)
                    </Button>
                  ) : finding.status === "open" && supported ? (
                    iacManaged ? (
                      <span className="inline-flex items-center min-h-[36px] rounded-full border border-primary/40 bg-card px-3 py-1 text-xs font-semibold text-primary">
                        Fix in {iacLabel}
                      </span>
                    ) : !approvalAllowed ? (
                      <PlanGateNotice
                        compact
                        requiredPlan="Growth"
                        featureName="One-click remediation approvals"
                      />
                    ) : hasRemRole ? (
                      <Button
                        variant="primary"
                        size="sm"
                        icon={<Check className="h-3.5 w-3.5" aria-hidden="true" />}
                        onClick={() => setConfirmMode("approve_new")}
                      >
                        Approve &amp; fix ({savingsStr})
                      </Button>
                    ) : (
                      <Link
                        to="/accounts"
                        onClick={onClose}
                        className="inline-flex items-center gap-1.5 min-h-[36px] px-3.5 py-1.5 rounded-full border border-warning/50 bg-muted text-xs font-semibold text-warning hover:bg-accent"
                      >
                        Enable remediation role
                      </Link>
                    )
                  ) : null}

                  {(finding.status === "open" || finding.status === "ignored") && (
                    <Button
                      variant="secondary"
                      size="sm"
                      loading={statusMutation.isPending}
                      onClick={() =>
                        statusMutation.mutate({
                          target: finding,
                          nextStatus: finding.status === "ignored" ? "open" : "ignored",
                        })
                      }
                    >
                      {finding.status === "ignored" ? "Reopen" : "Ignore"}
                    </Button>
                  )}

                  {finding.status === "open" && (
                    <Button
                      variant="ghost"
                      size="sm"
                      icon={<Clock className="h-3.5 w-3.5" aria-hidden="true" />}
                      onClick={() => {
                        try {
                          const until = Date.now() + 7 * 86400 * 1000;
                          localStorage.setItem(`cg_snooze_${finding.id}`, String(until));
                        } catch {
                          // Ignore storage errors
                        }
                        statusMutation.mutate({ target: finding, nextStatus: "ignored" });
                      }}
                    >
                      Snooze 7d
                    </Button>
                  )}
                </div>

                <Link
                  to={`/findings/${finding.id}`}
                  onClick={onClose}
                  className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
                >
                  Full page <ExternalLink className="h-3 w-3" aria-hidden="true" />
                </Link>
              </div>
            </div>
          ) : finding ? (
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Viewer role: read-only access</span>
              <Link
                to={`/findings/${finding.id}`}
                onClick={onClose}
                className="inline-flex items-center gap-1 text-primary hover:underline"
              >
                Open permalink <ExternalLink className="h-3 w-3" aria-hidden="true" />
              </Link>
            </div>
          ) : null
        }
      >
        {finding && (
          <>
            {/* Plain-language summary */}
            <section className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusPill label={finding.risk_level} tone={riskLevelTone(finding.risk_level)} />
                  <StatusPill
                    label={pendingJob ? "pending approval" : finding.status}
                    tone={pendingJob ? "sky" : finding.status === "open" ? "amber" : "lime"}
                  />
                  {iacManaged && <StatusPill label={iacLabel} tone="sky" />}
                </div>
                <span className="font-mono text-lg font-bold text-primary tabular-nums">
                  {savingsStr}
                </span>
              </div>

              <p className="text-sm font-medium text-foreground leading-relaxed">
                {formatPlainSentence(finding)}
              </p>

              <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <span className="font-mono text-foreground">{finding.resource_id}</span>
                <CopyButton value={finding.resource_id} label="Resource ID" />
                {finding.resource_arn && (
                  <CopyButton value={finding.resource_arn} label="ARN" />
                )}
                <span>·</span>
                <span>Flagged {finding.consecutive_scans} scan(s)</span>
                <span>·</span>
                <span>Seen <RelativeTime value={finding.last_seen_at} /></span>
              </div>
            </section>

            <IacDriftNotice finding={finding} />

            {/* Failed job notice if present */}
            {failedJob?.error_message && (
              <div
                role="alert"
                className="rounded-[var(--radius-md)] border border-destructive/45 bg-muted p-3.5 text-xs text-foreground space-y-1"
              >
                <div className="font-semibold text-destructive">Previous remediation failed</div>
                <p className="text-muted-foreground leading-relaxed">{failedJob.error_message}</p>
              </div>
            )}

            {/* Dry-run preview */}
            <section className="rounded-[var(--radius-md)] border border-border bg-background p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-foreground flex items-center gap-1.5">
                  <ShieldCheck className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                  Dry-Run Preview
                </h3>
                {dryRunQuery.data && (
                  <span className="font-mono text-[11px] text-primary">
                    {dryRunQuery.data.policy_decision.policy_mode.toUpperCase()} policy
                  </span>
                )}
              </div>

              {!supported ? (
                <p className="text-xs text-muted-foreground">
                  Advisory recommendation only. Review tags or database metrics with the resource owner before taking manual action in AWS.
                </p>
              ) : dryRunQuery.isPending ? (
                <div className="space-y-2">
                  <div className="h-4 w-3/4 rounded bg-muted cg-skeleton-shimmer" />
                  <div className="h-4 w-2/3 rounded bg-muted cg-skeleton-shimmer" />
                </div>
              ) : dryRunQuery.data ? (
                <>
                  <ol className="space-y-1.5 text-xs text-foreground">
                    {dryRunQuery.data.execution_plan.steps.map((step, i) => (
                      <li key={step} className="flex items-start gap-2">
                        <span className="font-mono text-[11px] text-primary font-semibold">
                          {i + 1}.
                        </span>
                        <span>{step}</span>
                      </li>
                    ))}
                  </ol>
                  <div className="pt-2 border-t border-border text-[11px] text-muted-foreground flex items-center justify-between">
                    <span>Rollback</span>
                    <span className="font-medium text-foreground">
                      {dryRunQuery.data.execution_plan.supports_rollback
                        ? "Supported via backup snapshot"
                        : "Not reversible"}
                    </span>
                  </div>
                </>
              ) : (
                <p className="text-xs text-muted-foreground">
                  Policy evaluation unavailable for your role.
                </p>
              )}
            </section>

            {/* Expandable Evidence & Tags */}
            <details className="rounded-[var(--radius-md)] border border-border bg-background px-4 py-3 text-xs">
              <summary className="flex items-center justify-between cursor-pointer font-semibold text-foreground list-none">
                <span>Evidence, Tags &amp; Job History</span>
                <ChevronDown className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
              </summary>
              <div className="mt-3 pt-3 border-t border-border space-y-3">
                <div>
                  <div className="text-muted-foreground mb-1.5">Tags</div>
                  {Object.keys(finding.tags).length === 0 ? (
                    <span className="text-muted-foreground">No tags present</span>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {Object.entries(finding.tags).map(([k, v]) => (
                        <span
                          key={k}
                          className="rounded-[var(--radius-sm)] border border-border bg-card px-2 py-0.5 font-mono text-[11px]"
                        >
                          {k}={v}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div>
                  <div className="text-muted-foreground mb-1.5">Scan Evidence</div>
                  <pre className="rounded-[var(--radius-sm)] border border-border bg-card p-2.5 font-mono text-[11px] overflow-x-auto">
                    {JSON.stringify(finding.evidence, null, 2)}
                  </pre>
                </div>

                {linkedJobs.length > 0 && (
                  <div>
                    <div className="text-muted-foreground mb-1.5">Remediation Jobs</div>
                    <ul className="space-y-1.5">
                      {linkedJobs.map((j) => (
                        <li key={j.id} className="flex items-center justify-between gap-2">
                          <span className="font-mono">{j.id.slice(0, 8)} · {j.status}</span>
                          <RelativeTime value={j.created_at} className="text-muted-foreground" />
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </details>
          </>
        )}
      </SlideOverDrawer>

      {finding && (
        <ConfirmDialog
          open={confirmMode !== null}
          onClose={() => setConfirmMode(null)}
          loading={approveAndFixMutation.isPending || jobActionMutation.isPending}
          confirmVariant={confirmMode === "rollback" ? "danger" : "primary"}
          confirmLabel={
            confirmMode === "rollback"
              ? "Restore from backup"
              : `Approve & fix (${savingsStr})`
          }
          title={
            confirmMode === "rollback"
              ? "Confirm Undo / Rollback"
              : "Confirm AWS Remediation"
          }
          description={
            confirmMode === "rollback"
              ? `Restore ${finding.resource_id} from its backup snapshot?`
              : formatConsequenceSummary(finding)
          }
          onConfirm={() => {
            if (confirmMode === "approve_new") {
              approveAndFixMutation.mutate(finding);
            } else if (confirmMode === "approve_job" && pendingJob) {
              jobActionMutation.mutate({ jobId: pendingJob.id, action: "approve" });
            } else if (confirmMode === "rollback" && succeededJob) {
              jobActionMutation.mutate({ jobId: succeededJob.id, action: "rollback" });
            }
          }}
        />
      )}
    </>
  );
}
