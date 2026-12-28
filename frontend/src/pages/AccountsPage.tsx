import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  ChevronRight,
  ExternalLink,
  HelpCircle,
  MoreHorizontal,
  Play,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { CopyButton, DemoDataLabel, RelativeTime } from "../components/DeveloperTools";
import { CfnTroubleshootingDrawer } from "../components/CfnTroubleshootingDrawer";
import { PlanGateNotice } from "../components/PlanGateNotice";
import { SlideOverDrawer } from "../components/SlideOverDrawer";
import { ConfirmDialog, NoticeBanner, StatusPill } from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { useAuth } from "../context/AuthContext";
import { useBilling } from "../hooks/useBilling";
import { apiRequest, makeIdempotencyKey } from "../lib/api";
import { queryKeys } from "../lib/queryClient";
import type {
  AwsAccount,
  OnboardingInitResponse,
  RemediationSetupResponse,
  ScanJob,
  VerifyAccountResponse,
} from "../types/api";

const ROLE_ARN_REGEX = /^arn:aws:iam::\d{12}:role\/[\w+=,.@-]{1,64}$/;

function accountStatusTone(status: AwsAccount["status"]): "lime" | "amber" | "rose" {
  if (status === "connected") return "lime";
  if (status === "error") return "rose";
  return "amber";
}

export function AccountsPage() {
  const { user } = useAuth();
  const canAct = user?.role === "owner" || user?.role === "admin";
  const qc = useQueryClient();

  const [wizardOpen, setWizardOpen] = useState(false);
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [name, setName] = useState("");
  const [enableRem, setEnableRem] = useState(false);
  const [onboarding, setOnboarding] = useState<OnboardingInitResponse | null>(null);
  const [roleArn, setRoleArn] = useState("");
  const [remRoleArn, setRemRoleArn] = useState("");
  const [wizardErr, setWizardErr] = useState<string | null>(null);

  const [openMenuId, setOpenMenuId] = useState<string | null>(null);
  const [resumingId, setResumingId] = useState<string | null>(null);
  const [activeScanId, setActiveScanId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<AwsAccount | null>(null);
  const [remSetup, setRemSetup] = useState<RemediationSetupResponse | null>(null);
  const [attachRemArn, setAttachRemArn] = useState("");
  const [troubleOpen, setTroubleOpen] = useState(false);

  const accountsQuery = useQuery({
    queryKey: queryKeys.accounts,
    queryFn: ({ signal }) => apiRequest<AwsAccount[]>("/accounts", { signal }),
  });

  const activeScanQuery = useQuery({
    queryKey: ["scan", activeScanId],
    enabled: Boolean(activeScanId),
    queryFn: ({ signal }) => apiRequest<ScanJob>(`/scans/${activeScanId}`, { signal }),
    refetchInterval: (q) => {
      const st = q.state.data?.status;
      return st === "pending" || st === "running" ? 3000 : false;
    },
  });

  useEffect(() => {
    const job = activeScanQuery.data;
    if (!job) return;
    if (job.status === "completed") {
      setActiveScanId(null);
      toast.success(
        `Scan completed: ${job.findings_count} findings ($${Number(
          job.total_monthly_savings_usd,
        ).toFixed(2)}/mo)`,
      );
      void qc.invalidateQueries({ queryKey: ["findings"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
      void qc.invalidateQueries({ queryKey: queryKeys.scans });
    } else if (job.status === "failed") {
      setActiveScanId(null);
      toast.error(job.error_message || "Scan failed");
    }
  }, [activeScanQuery.data, qc]);

  useEffect(() => {
    if (!openMenuId) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpenMenuId(null);
    };
    const onMouseDown = (e: MouseEvent) => {
      if (!(e.target instanceof Element && e.target.closest("[data-row-menu]"))) {
        setOpenMenuId(null);
      }
    };
    window.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onMouseDown);
    return () => {
      window.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onMouseDown);
    };
  }, [openMenuId]);

  const initMutation = useMutation({
    mutationFn: () =>
      apiRequest<OnboardingInitResponse>("/accounts/onboarding", {
        method: "POST",
        idempotencyKey: makeIdempotencyKey(),
        body: JSON.stringify({ name: name.trim(), enable_remediation: enableRem }),
      }),
    onSuccess: (res) => {
      setWizardErr(null);
      setOnboarding(res);
      setName("");
      setStep(2);
      void qc.invalidateQueries({ queryKey: queryKeys.accounts });
      void qc.invalidateQueries({ queryKey: queryKeys.billing });
    },
    onError: (err) => {
      setWizardErr(err instanceof Error ? err.message : "Could not initialize account");
    },
  });

  const connectMutation = useMutation({
    mutationFn: () => {
      if (!onboarding) throw new Error("Missing onboarding session");
      return apiRequest<{ status: string; error_message: string | null }>(
        `/accounts/${onboarding.account_id}/connect`,
        {
          method: "POST",
          body: JSON.stringify({
            role_arn: roleArn.trim(),
            remediation_role_arn: remRoleArn.trim() || null,
          }),
        },
      );
    },
    onSuccess: (res) => {
      if (res.status === "connected") {
        toast.success("AWS account verified and connected");
        setWizardOpen(false);
        setOnboarding(null);
        setRoleArn("");
        setRemRoleArn("");
        setStep(1);
        setWizardErr(null);
      } else {
        setWizardErr(
          res.error_message ||
            "STS AssumeRole failed. Confirm the External ID matches and the trust policy points to Cloudora.",
        );
      }
      void qc.invalidateQueries({ queryKey: queryKeys.accounts });
      void qc.invalidateQueries({ queryKey: queryKeys.billing });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
    onError: (err) => {
      setWizardErr(err instanceof Error ? err.message : "Verification failed");
    },
  });

  const sampleMutation = useMutation({
    mutationFn: () =>
      apiRequest<AwsAccount>("/accounts/sample-data", {
        method: "POST",
        idempotencyKey: makeIdempotencyKey(),
      }),
    onSuccess: (acct) => {
      toast.success(`Loaded demo account ${acct.name}`);
      void qc.invalidateQueries({ queryKey: queryKeys.accounts });
      void qc.invalidateQueries({ queryKey: ["overview"] });
      void qc.invalidateQueries({ queryKey: ["findings"] });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not create demo account");
    },
  });

  const verifyMutation = useMutation({
    mutationFn: (accountId: string) =>
      apiRequest<{ status: string; error_message: string | null }>(
        `/accounts/${accountId}/verify`,
        { method: "POST" },
      ),
    onSuccess: (res) => {
      if (res.status === "connected") toast.success("IAM role verified");
      else toast.error(res.error_message || "Verification failed");
      void qc.invalidateQueries({ queryKey: queryKeys.accounts });
      void qc.invalidateQueries({ queryKey: queryKeys.billing });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not verify IAM role");
    },
  });

  const scanMutation = useMutation({
    mutationFn: (accountId: string) =>
      apiRequest<ScanJob>("/scans", {
        method: "POST",
        idempotencyKey: makeIdempotencyKey(),
        body: JSON.stringify({ aws_account_id: accountId }),
      }),
    onSuccess: (job) => {
      setActiveScanId(job.id);
      toast.success("Scan started");
      void qc.invalidateQueries({ queryKey: queryKeys.scans });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Scan failed to start");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (accountId: string) =>
      apiRequest(`/accounts/${accountId}`, { method: "DELETE" }),
    onSuccess: () => {
      setDeleteTarget(null);
      toast.success("AWS account disconnected");
      void qc.invalidateQueries({ queryKey: queryKeys.accounts });
      void qc.invalidateQueries({ queryKey: queryKeys.billing });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
    onError: (err) => {
      setDeleteTarget(null);
      toast.error(err instanceof Error ? err.message : "Disconnect failed");
    },
  });

  const attachRemMutation = useMutation({
    mutationFn: ({ accountId, arn }: { accountId: string; arn: string }) =>
      apiRequest<VerifyAccountResponse>(`/accounts/${accountId}/remediation-role`, {
        method: "PATCH",
        body: JSON.stringify({ remediation_role_arn: arn.trim() }),
      }),
    onSuccess: () => {
      setRemSetup(null);
      setAttachRemArn("");
      toast.success("Remediation role attached");
      void qc.invalidateQueries({ queryKey: queryKeys.accounts });
      void qc.invalidateQueries({ queryKey: queryKeys.billing });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Failed to attach remediation role");
    },
  });

  const openRemSetup = async (acct: AwsAccount) => {
    try {
      const setup = await apiRequest<RemediationSetupResponse>(
        `/accounts/${acct.id}/remediation-setup`,
      );
      setRemSetup(setup);
      setAttachRemArn("");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not load remediation setup");
    }
  };

  const resumeSetup = async (acct: AwsAccount, targetStep: 2 | 3 = 2) => {
    setResumingId(acct.id);
    try {
      const res = await apiRequest<OnboardingInitResponse>(
        `/accounts/${acct.id}/onboarding?enable_remediation=${acct.has_remediation_role ? "true" : "false"}`,
      );
      setOnboarding(res);
      setEnableRem(acct.has_remediation_role);
      setRoleArn(acct.role_arn ?? "");
      setRemRoleArn("");
      setWizardErr(null);
      setStep(targetStep);
      setWizardOpen(true);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not resume account setup");
    } finally {
      setResumingId(null);
    }
  };

  const accounts = accountsQuery.data ?? [];
  const { data: billing } = useBilling();
  const atAccountLimit = Boolean(
    billing && billing.account_limit !== null && billing.accounts_used >= billing.account_limit,
  );
  const showWizard = wizardOpen
    ? Boolean(onboarding) || !atAccountLimit
    : accounts.length === 0 && !accountsQuery.isLoading && !atAccountLimit;
  const roleValid = ROLE_ARN_REGEX.test(roleArn.trim());

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="cg-page-title text-foreground">Accounts</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Connected AWS accounts using read-only STS cross-account roles with External IDs.
          </p>
        </div>

        {canAct && !showWizard && !atAccountLimit && (
          <Button
            type="button"
            variant="primary"
            onClick={() => {
              setOnboarding(null);
              setRoleArn("");
              setRemRoleArn("");
              setEnableRem(false);
              setWizardErr(null);
              setStep(1);
              setWizardOpen(true);
            }}
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Connect account
          </Button>
        )}
      </div>

      {atAccountLimit && billing && (
        <PlanGateNotice
          requiredPlan={billing.effective_plan === "growth" ? "Team" : "Growth"}
          featureName={`${billing.plan_label} account limit (${billing.accounts_used}/${billing.account_limit} AWS account credits used)`}
          description="Used account credits remain consumed even if an AWS account is disconnected. Sample demo workspaces never count toward your quota."
        />
      )}

      {/* 3-Step Guided Connect Wizard (shows ONLY the current active step) */}
      {canAct && showWizard && (
        <section className="cg-card p-5 space-y-4 border-primary/35">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
            <div>
              <h2 className="text-base font-semibold text-foreground">Connect AWS account</h2>
              <p className="text-xs text-muted-foreground">
                Step {step} of 3:{" "}
                {step === 1
                  ? "Name account & generate External ID"
                  : step === 2
                    ? "Launch CloudFormation stack in AWS"
                    : "Paste Role ARN & verify"}
              </p>
            </div>
            <div className="flex items-center gap-2">
              {accounts.length === 0 && (
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  loading={sampleMutation.isPending}
                  onClick={() => sampleMutation.mutate()}
                >
                  Load demo data
                </Button>
              )}
              {accounts.length > 0 && (
                <button
                  type="button"
                  onClick={() => setWizardOpen(false)}
                  className="text-xs text-muted-foreground hover:text-foreground px-2 py-1 cursor-pointer"
                >
                  Cancel
                </button>
              )}
            </div>
          </div>

          {wizardErr && <NoticeBanner tone="error" message={wizardErr} />}

          {step === 1 && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!name.trim()) {
                  setWizardErr("Enter an account label.");
                  return;
                }
                setWizardErr(null);
                initMutation.mutate();
              }}
              className="space-y-4 max-w-lg"
            >
              <div>
                <label htmlFor="acct-name" className="block text-xs font-medium text-foreground mb-1">
                  Account label
                </label>
                <input
                  id="acct-name"
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. prod-core or staging-eu"
                  className="cg-input w-full px-3 py-2 text-sm"
                />
              </div>

              <details className="rounded-[var(--radius-md)] border border-border bg-background/60 p-3">
                <summary className="text-xs font-medium text-foreground cursor-pointer select-none">
                  Advanced options (optional remediation permissions)
                </summary>
                <label className="mt-3 flex items-start gap-2.5 text-xs text-muted-foreground cursor-pointer">
                  <input
                    type="checkbox"
                    checked={enableRem}
                    onChange={(e) => setEnableRem(e.target.checked)}
                    className="mt-0.5 rounded border-input bg-background text-primary"
                  />
                  <span>
                    Include an optional remediation role in the template so you can approve 1-click
                    fixes later. Leaving this off keeps Cloudora strictly read-only.
                  </span>
                </label>
              </details>

              <Button
                type="submit"
                variant="primary"
                loading={initMutation.isPending}
                disabled={!name.trim()}
              >
                Continue to Step 2
                <ChevronRight className="h-4 w-4" aria-hidden="true" />
              </Button>
            </form>
          )}

          {step === 2 && onboarding && (
            <div className="space-y-4 max-w-xl">
              <div className="rounded-[var(--radius-md)] border border-border bg-background p-3.5 space-y-2 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-muted-foreground">Account</span>
                  <span className="font-medium text-foreground">{onboarding.name}</span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-muted-foreground">External ID</span>
                  <div className="flex items-center gap-1.5">
                    <code className="font-mono text-foreground">{onboarding.external_id}</code>
                    <CopyButton value={onboarding.external_id} label="Copy External ID" />
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <a
                  href={onboarding.launch_stack_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="cg-btn-primary inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-primary-foreground"
                >
                  Launch CloudFormation Stack
                  <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                </a>
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => {
                    void navigator.clipboard
                      .writeText(onboarding.launch_stack_url)
                      .then(() => toast.success("CloudFormation launch URL copied"))
                      .catch(() => toast.error("Could not copy URL"));
                  }}
                >
                  Copy stack link
                </Button>
                <Button type="button" variant="secondary" onClick={() => setStep(3)}>
                  I created the stack — Verify Role ARN
                  <ChevronRight className="h-4 w-4" aria-hidden="true" />
                </Button>
                <button
                  type="button"
                  onClick={() => setTroubleOpen(true)}
                  className="inline-flex min-h-[44px] items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold text-primary hover:bg-accent/60 hover:underline transition-colors cursor-pointer"
                >
                  <HelpCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
                  Having trouble?
                </button>
              </div>
              <p className="text-xs text-muted-foreground leading-relaxed">
                Open this link while signed in to the target AWS account. If this browser is already
                signed in to a different AWS account, copy the link into an Incognito window or send
                it to that account&apos;s owner.
              </p>
            </div>
          )}

          {step === 3 && onboarding && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!roleValid) {
                  setWizardErr("Enter a valid IAM Role ARN (arn:aws:iam::123456789012:role/...)");
                  return;
                }
                connectMutation.mutate();
              }}
              className="space-y-4 max-w-xl"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-md)] border border-border bg-background px-3 py-2 text-xs">
                <span className="text-muted-foreground">Target workspace label</span>
                <span className="font-medium text-foreground">{onboarding.name}</span>
              </div>
              <div>
                <label htmlFor="role-arn" className="block text-xs font-medium text-foreground mb-1">
                  Read-Only Role ARN (from CloudFormation Outputs tab)
                </label>
                <input
                  id="role-arn"
                  type="text"
                  required
                  value={roleArn}
                  onChange={(e) => {
                    setRoleArn(e.target.value);
                    setWizardErr(null);
                  }}
                  placeholder="arn:aws:iam::123456789012:role/CostGuardReadOnlyRole"
                  className="cg-input w-full px-3 py-2 text-sm font-mono"
                />
              </div>

              {enableRem && (
                <div>
                  <label htmlFor="rem-role-arn" className="block text-xs font-medium text-foreground mb-1">
                    Remediation Role ARN (optional)
                  </label>
                  <input
                    id="rem-role-arn"
                    type="text"
                    value={remRoleArn}
                    onChange={(e) => setRemRoleArn(e.target.value)}
                    placeholder="arn:aws:iam::123456789012:role/CostGuardRemediationRole"
                    className="cg-input w-full px-3 py-2 text-sm font-mono"
                  />
                </div>
              )}

              <div className="flex flex-wrap items-center gap-2.5">
                <Button type="button" variant="secondary" onClick={() => setStep(2)}>
                  Back
                </Button>
                <Button type="submit" variant="primary" loading={connectMutation.isPending}>
                  <Check className="h-4 w-4" aria-hidden="true" />
                  Verify & connect
                </Button>
                <button
                  type="button"
                  onClick={() => setTroubleOpen(true)}
                  className="inline-flex min-h-[44px] items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold text-primary hover:bg-accent/60 hover:underline transition-colors cursor-pointer"
                >
                  <HelpCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
                  Having trouble?
                </button>
              </div>
            </form>
          )}
        </section>
      )}

      {/* Connected Accounts List */}
      {accountsQuery.isLoading ? (
        <div className="cg-card p-6 h-32 cg-skeleton-shimmer" />
      ) : accounts.length === 0 ? null : (
        <div className={openMenuId ? "cg-card" : "cg-card overflow-hidden"}>
          <div className="cg-table-wrap">
            <table className="cg-table cg-table-responsive">
              <thead>
                <tr>
                  <th>Account</th>
                  <th>Status</th>
                  <th>Access mode</th>
                  <th>Last verified</th>
                  <th className="text-right">Action</th>
                </tr>
              </thead>
              <tbody>
                {accounts.map((acct, idx) => {
                  const isInSetupWizard = showWizard && onboarding?.account_id === acct.id;
                  const flipMenuUp = accounts.length > 1 && idx === accounts.length - 1;
                  return (
                  <tr key={acct.id}>
                    <th scope="row" data-label="Account" className="text-left font-normal">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center justify-end sm:justify-start gap-2">
                          <span className="font-medium text-foreground break-words">{acct.name}</span>
                          {acct.name.includes("(Demo data)") && <DemoDataLabel />}
                        </div>
                        <div className="mt-0.5 flex flex-wrap items-center justify-end sm:justify-start gap-1.5 text-xs text-muted-foreground font-mono">
                          <span>
                            {acct.aws_account_id ??
                              (acct.role_arn ? "Pending verification" : "Awaiting Role ARN (Step 2/3)")}
                          </span>
                          {acct.aws_account_id && (
                            <CopyButton value={acct.aws_account_id} label="Copy AWS Account ID" />
                          )}
                        </div>
                        {acct.last_error && acct.status !== "connected" && (
                          <p className="mt-1 text-xs text-destructive break-words">{acct.last_error}</p>
                        )}
                      </div>
                    </th>

                    <td data-label="Status">
                      <StatusPill
                        label={acct.status === "error" ? "Needs attention" : acct.status}
                        tone={accountStatusTone(acct.status)}
                      />
                    </td>

                    <td data-label="Access mode" className="text-xs text-muted-foreground">
                      {acct.has_remediation_role ? "Read + Remediation" : "Read-only"}
                    </td>

                    <td data-label="Last verified" className="text-xs text-muted-foreground whitespace-nowrap">
                      {acct.last_verified_at ? <RelativeTime value={acct.last_verified_at} /> : "Never"}
                    </td>

                    <td data-label="Action" className="text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1.5 relative" data-row-menu="">
                        {canAct && acct.status === "connected" && (
                          <Button
                            type="button"
                            variant="secondary"
                            size="sm"
                            loading={scanMutation.isPending && scanMutation.variables === acct.id}
                            onClick={() => scanMutation.mutate(acct.id)}
                          >
                            <Play className="h-3.5 w-3.5" aria-hidden="true" />
                            Scan now
                          </Button>
                        )}
                        {canAct && acct.status !== "connected" && !acct.role_arn && (
                          isInSetupWizard ? (
                            <Button
                              type="button"
                              variant="secondary"
                              size="sm"
                              onClick={() => setStep(3)}
                            >
                              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                              {step === 3 ? "Finishing above" : "Enter Role ARN"}
                            </Button>
                          ) : (
                            <Button
                              type="button"
                              variant="primary"
                              size="sm"
                              loading={resumingId === acct.id}
                              onClick={() => void resumeSetup(acct, 2)}
                            >
                              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                              Continue setup
                            </Button>
                          )
                        )}
                        {canAct && acct.status !== "connected" && acct.role_arn && (
                          <Button
                            type="button"
                            variant="primary"
                            size="sm"
                            loading={verifyMutation.isPending && verifyMutation.variables === acct.id}
                            onClick={() => verifyMutation.mutate(acct.id)}
                          >
                            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                            Verify role
                          </Button>
                        )}

                        {canAct && (
                          <>
                            <button
                              type="button"
                              aria-label={`Account options for ${acct.name}`}
                              aria-expanded={openMenuId === acct.id}
                              onClick={() =>
                                setOpenMenuId((cur) => (cur === acct.id ? null : acct.id))
                              }
                              className="inline-flex h-8 w-8 items-center justify-center rounded-[var(--radius-sm)] border border-transparent text-muted-foreground hover:border-border hover:text-foreground cursor-pointer"
                            >
                              <MoreHorizontal className="h-4 w-4" aria-hidden="true" />
                            </button>

                            {openMenuId === acct.id && (
                              <div
                                className={`absolute right-0 ${
                                  flipMenuUp ? "bottom-9" : "top-9"
                                } z-20 w-48 rounded-[var(--radius-md)] border border-border bg-popover p-1 text-left shadow-lg`}
                              >
                                {acct.role_arn ? (
                                  <>
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setOpenMenuId(null);
                                        verifyMutation.mutate(acct.id);
                                      }}
                                      className="w-full text-left rounded-[var(--radius-sm)] px-2.5 py-1.5 text-xs text-foreground hover:bg-muted cursor-pointer"
                                    >
                                      Re-verify IAM role
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setOpenMenuId(null);
                                        void resumeSetup(acct, 3);
                                      }}
                                      className="w-full text-left rounded-[var(--radius-sm)] px-2.5 py-1.5 text-xs text-foreground hover:bg-muted cursor-pointer"
                                    >
                                      Update Role ARN
                                    </button>
                                  </>
                                ) : (
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setOpenMenuId(null);
                                      void resumeSetup(acct, 2);
                                    }}
                                    className="w-full text-left rounded-[var(--radius-sm)] px-2.5 py-1.5 text-xs text-foreground hover:bg-muted cursor-pointer"
                                  >
                                    Continue setup
                                  </button>
                                )}
                                <button
                                  type="button"
                                  onClick={() => {
                                    setOpenMenuId(null);
                                    void openRemSetup(acct);
                                  }}
                                  className="w-full text-left rounded-[var(--radius-sm)] px-2.5 py-1.5 text-xs text-foreground hover:bg-muted cursor-pointer"
                                >
                                  Configure remediation role
                                </button>
                                <Link
                                  to={`/findings?aws_account_id=${acct.id}`}
                                  className="block rounded-[var(--radius-sm)] px-2.5 py-1.5 text-xs text-foreground hover:bg-muted"
                                >
                                  View findings
                                </Link>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setOpenMenuId(null);
                                    setDeleteTarget(acct);
                                  }}
                                  className="w-full text-left rounded-[var(--radius-sm)] px-2.5 py-1.5 text-xs text-destructive hover:bg-destructive/10 cursor-pointer flex items-center gap-1.5"
                                >
                                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                                  Disconnect
                                </button>
                              </div>
                            )}
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Remediation Role Side Drawer */}
      <SlideOverDrawer
        open={Boolean(remSetup)}
        onClose={() => setRemSetup(null)}
        title="Remediation role setup"
        subtitle={remSetup?.name}
      >
        {remSetup && (
          <div className="space-y-4">
            <p className="text-sm text-muted-foreground">
              Attaching an optional remediation role enables 1-click approved actions (always with
              dry-run checks and EBS snapshots first).
            </p>
            <div className="rounded-[var(--radius-md)] border border-border bg-background p-3 space-y-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted-foreground">External ID</span>
                <div className="flex items-center gap-1.5">
                  <code className="font-mono text-foreground">{remSetup.external_id}</code>
                  <CopyButton value={remSetup.external_id} label="Copy External ID" />
                </div>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <a
                  href={remSetup.launch_stack_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex min-h-[36px] items-center gap-1.5 text-primary hover:underline font-medium"
                >
                  <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  Open CloudFormation template in AWS
                  <ExternalLink className="h-3 w-3" aria-hidden="true" />
                </a>
                <button
                  type="button"
                  onClick={() => setTroubleOpen(true)}
                  className="inline-flex min-h-[36px] items-center gap-1.5 font-semibold text-primary hover:underline cursor-pointer"
                >
                  <HelpCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  Having trouble?
                </button>
              </div>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!ROLE_ARN_REGEX.test(attachRemArn.trim())) {
                  toast.error("Enter a valid IAM Role ARN");
                  return;
                }
                attachRemMutation.mutate({
                  accountId: remSetup.account_id,
                  arn: attachRemArn,
                });
              }}
              className="space-y-3"
            >
              <div>
                <label htmlFor="attach-rem-arn" className="block text-xs font-medium text-foreground mb-1">
                  Remediation Role ARN
                </label>
                <input
                  id="attach-rem-arn"
                  type="text"
                  required
                  value={attachRemArn}
                  onChange={(e) => setAttachRemArn(e.target.value)}
                  placeholder="arn:aws:iam::123456789012:role/CostGuardRemediationRole"
                  className="cg-input w-full px-3 py-2 text-sm font-mono"
                />
              </div>
              <Button type="submit" variant="primary" loading={attachRemMutation.isPending}>
                Save remediation role
              </Button>
            </form>
          </div>
        )}
      </SlideOverDrawer>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={`Disconnect ${deleteTarget?.name ?? "account"}?`}
        description={
          deleteTarget?.status === "pending"
            ? "Removes this unfinished setup record from Cloudora. Because no AWS account was verified yet, your plan account credit is not deducted."
            : "Removes the account record from Cloudora. Your plan's AWS account credit remains used after disconnecting. You can also delete the IAM role Stack in AWS CloudFormation anytime."
        }
        confirmLabel="Disconnect account"
        confirmVariant="danger"
        loading={deleteMutation.isPending}
        onClose={() => setDeleteTarget(null)}
        onConfirm={() => {
          if (deleteTarget) deleteMutation.mutate(deleteTarget.id);
        }}
      />
      <CfnTroubleshootingDrawer open={troubleOpen} onClose={() => setTroubleOpen(false)} />
    </div>
  );
}
