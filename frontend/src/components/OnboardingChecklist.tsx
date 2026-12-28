import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Cloud, Database, ExternalLink, Play, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { COPY } from "../content/copyDeck";
import { CfnTroubleButton } from "./CfnTroubleshootingDrawer";
import { useWorkspaceAccount } from "../context/WorkspaceAccountContext";
import { apiRequest, makeIdempotencyKey } from "../lib/api";
import { queryKeys } from "../lib/queryClient";
import type { AwsAccount, DashboardOverview, ScanJob } from "../types/api";
import { Button } from "./ui/Button";

interface OnboardingChecklistProps {
  accounts: AwsAccount[];
  overview: DashboardOverview;
  canAct: boolean;
  onSampleLoaded?: (accountId: string) => void;
}

export function OnboardingChecklist({
  accounts,
  overview,
  canAct,
  onSampleLoaded,
}: OnboardingChecklistProps) {
  const qc = useQueryClient();
  const { setSelectedAccountId } = useWorkspaceAccount();
  const [dismissed, setDismissed] = useState(false);

  const hasConnectedAccount = accounts.some((a) => a.status === "connected");
  const hasScan = overview.trends.length > 0 || overview.open_findings_count > 0;
  const hasReviewedFindings =
    overview.open_findings_count > 0 || Number(overview.savings_realized_usd) > 0;
  const allComplete = hasConnectedAccount && hasScan && hasReviewedFindings;

  const sampleMutation = useMutation({
    mutationFn: () =>
      apiRequest<AwsAccount>("/accounts/sample-data", {
        method: "POST",
        idempotencyKey: makeIdempotencyKey(),
      }),
    onSuccess: async (resp) => {
      toast.success(`Demo workspace "${resp.name}" loaded.`);
      await Promise.all([
        qc.invalidateQueries({ queryKey: queryKeys.accounts }),
        qc.invalidateQueries({ queryKey: queryKeys.overview }),
        qc.invalidateQueries({ queryKey: ["findings"] }),
        qc.invalidateQueries({ queryKey: queryKeys.scans }),
      ]);
      setSelectedAccountId(resp.id);
      onSampleLoaded?.(resp.id);
    },
    onError: (e) => toast.error(e instanceof Error ? e.message : "Could not load demo workspace."),
  });

  const firstConnected = accounts.find((a) => a.status === "connected");
  const quickScanMutation = useMutation({
    mutationFn: (accountId: string) =>
      apiRequest<ScanJob>("/scans", {
        method: "POST",
        idempotencyKey: makeIdempotencyKey(),
        body: JSON.stringify({ aws_account_id: accountId }),
      }),
    onSuccess: (job) => {
      toast.success(`Scan ${job.id.slice(0, 8)} queued. Regions are scanning in the background.`);
      void qc.invalidateQueries({ queryKey: queryKeys.scans });
      void qc.invalidateQueries({ queryKey: queryKeys.overview });
    },
    onError: (e) => toast.error(e instanceof Error ? e.message : "Could not queue first scan."),
  });

  if (dismissed || (allComplete && accounts.length > 0)) {
    return null;
  }

  return (
    <section
      aria-label="Getting started onboarding checklist"
      className="cg-card border-secondary bg-accent/25 p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-accent border border-primary/40 px-3 py-0.5 text-[11px] font-semibold text-accent-foreground">
            {COPY.onboarding.eyebrow}
          </span>
          <h2 className="mt-2 text-lg font-semibold text-foreground">{COPY.onboarding.title}</h2>
          <p className="mt-1 text-sm text-muted-foreground">{COPY.onboarding.subtitle}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!hasConnectedAccount && canAct && (
            <Button
              type="button"
              variant="secondary"
              loading={sampleMutation.isPending}
              loadingText="Loading demo..."
              icon={<Database className="h-4 w-4" aria-hidden="true" />}
              onClick={() => sampleMutation.mutate()}
            >
              {COPY.onboarding.sampleCta}
            </Button>
          )}
          {hasConnectedAccount && (
            <button
              type="button"
              onClick={() => setDismissed(true)}
              className="min-h-[36px] rounded-full px-3 text-xs font-medium text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
            >
              Hide checklist
            </button>
          )}
        </div>
      </div>

      <ol className="mt-4 grid gap-3 md:grid-cols-3">
        <li
          className={`rounded-[var(--radius-md)] border p-3.5 ${
            hasConnectedAccount ? "border-primary/45 bg-accent/45" : "border-border bg-card"
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Step 1</span>
            {hasConnectedAccount ? (
              <CheckCircle2 className="h-4 w-4 text-primary" aria-label="Completed" />
            ) : (
              <Cloud className="h-4 w-4 text-primary" aria-hidden="true" />
            )}
          </div>
          <p className="mt-1.5 text-sm font-semibold text-foreground">{COPY.onboarding.steps[0].title}</p>
          <p className="mt-1 text-xs text-muted-foreground">{COPY.onboarding.steps[0].detail}</p>
          {!hasConnectedAccount && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <Link
                to="/accounts"
                className="inline-flex min-h-[36px] items-center gap-1.5 text-xs font-semibold text-primary hover:underline"
              >
                Connect via CloudFormation
                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
              <CfnTroubleButton />
            </div>
          )}
        </li>

        <li
          className={`rounded-[var(--radius-md)] border p-3.5 ${
            hasScan ? "border-primary/45 bg-accent/45" : "border-border bg-card"
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Step 2</span>
            {hasScan ? (
              <CheckCircle2 className="h-4 w-4 text-primary" aria-label="Completed" />
            ) : (
              <Play className="h-4 w-4 text-primary" aria-hidden="true" />
            )}
          </div>
          <p className="mt-1.5 text-sm font-semibold text-foreground">{COPY.onboarding.steps[1].title}</p>
          <p className="mt-1 text-xs text-muted-foreground">{COPY.onboarding.steps[1].detail}</p>
          {hasConnectedAccount && !hasScan && canAct && firstConnected && (
            <div className="mt-3">
              <Button
                type="button"
                variant="primary"
                size="sm"
                loading={quickScanMutation.isPending}
                loadingText="Queuing scan..."
                icon={<Play className="h-3.5 w-3.5" aria-hidden="true" />}
                onClick={() => quickScanMutation.mutate(firstConnected.id)}
              >
                Run first scan
              </Button>
            </div>
          )}
        </li>

        <li
          className={`rounded-[var(--radius-md)] border p-3.5 ${
            hasReviewedFindings ? "border-primary/45 bg-accent/45" : "border-border bg-card"
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Step 3</span>
            {hasReviewedFindings ? (
              <CheckCircle2 className="h-4 w-4 text-primary" aria-label="Completed" />
            ) : (
              <ShieldCheck className="h-4 w-4 text-primary" aria-hidden="true" />
            )}
          </div>
          <p className="mt-1.5 text-sm font-semibold text-foreground">{COPY.onboarding.steps[2].title}</p>
          <p className="mt-1 text-xs text-muted-foreground">{COPY.onboarding.steps[2].detail}</p>
          <Link
            to="/findings"
            className="mt-3 inline-flex min-h-[36px] items-center gap-1.5 text-xs font-semibold text-primary hover:underline"
          >
            Open Findings Queue
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </li>
      </ol>
    </section>
  );
}
