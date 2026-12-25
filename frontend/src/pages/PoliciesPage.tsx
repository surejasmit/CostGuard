import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Check, ChevronDown, Shield } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { PlanGateNotice } from "../components/PlanGateNotice";
import { ConfirmDialog, NoticeBanner, StatusPill } from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { useAuth } from "../context/AuthContext";
import { hasEntitlement, useBilling } from "../hooks/useBilling";
import { apiRequest } from "../lib/api";
import { POLICY_PHRASES } from "../lib/plainLanguage";
import { queryKeys } from "../lib/queryClient";
import type { PolicyMode, RemediationPolicy } from "../types/api";

const ACTIONS = [
  "delete_volume",
  "stop_instance",
  "release_eip",
  "delete_snapshot",
  "delete_load_balancer",
  "add_s3_lifecycle",
  "abort_multipart_uploads",
];

type PolicyPatch = {
  mode: PolicyMode;
  grace_period_days: number;
  min_consecutive_scans: number;
  allow_medium_high_auto: boolean;
  max_actions_per_run: number;
  max_savings_per_run_usd: string;
  scoped_owners: string[];
  notify_owner_before_auto: boolean;
};

function PolicyRuleRow({
  actionType,
  policy,
  canEdit,
  autoAllowed,
  ownerScopeAllowed,
  onSave,
  saving,
  saved,
}: {
  actionType: string;
  policy: RemediationPolicy;
  canEdit: boolean;
  autoAllowed: boolean;
  ownerScopeAllowed: boolean;
  onSave: (actionType: string, patch: PolicyPatch) => void;
  saving: boolean;
  saved: boolean;
}) {
  const phrase = POLICY_PHRASES[actionType] ?? {
    title: actionType,
    sentencePrefix: actionType,
    sentenceSuffix: "",
    riskNote: "Review policy thresholds before enabling automatic execution.",
    isDestructive: true,
  };

  const [mode, setMode] = useState<PolicyMode>(policy.mode);
  const [graceDays, setGraceDays] = useState(policy.grace_period_days);
  const [minScans, setMinScans] = useState(policy.min_consecutive_scans);
  const [allowMedHigh, setAllowMedHigh] = useState(policy.allow_medium_high_auto);
  const [maxActions, setMaxActions] = useState(policy.max_actions_per_run);
  const [maxUsd, setMaxUsd] = useState(String(policy.max_savings_per_run_usd));
  const [scopedOwners, setScopedOwners] = useState(policy.scoped_owners.join(", "));
  const [notifyOwner, setNotifyOwner] = useState(policy.notify_owner_before_auto);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [confirmAutoOpen, setConfirmAutoOpen] = useState(false);

  const isDirty =
    mode !== policy.mode ||
    graceDays !== policy.grace_period_days ||
    minScans !== policy.min_consecutive_scans ||
    allowMedHigh !== policy.allow_medium_high_auto ||
    maxActions !== policy.max_actions_per_run ||
    maxUsd !== String(policy.max_savings_per_run_usd) ||
    scopedOwners !== policy.scoped_owners.join(", ") ||
    notifyOwner !== policy.notify_owner_before_auto;

  const buildPatch = (overrideMode?: PolicyMode, overrideMedHigh?: boolean): PolicyPatch => ({
    mode: overrideMode ?? mode,
    grace_period_days: Math.max(1, Number(graceDays) || 1),
    min_consecutive_scans: Math.max(1, Number(minScans) || 1),
    allow_medium_high_auto: overrideMedHigh ?? allowMedHigh,
    max_actions_per_run: Math.max(1, Number(maxActions) || 1),
    max_savings_per_run_usd: String(Math.max(1, Number(maxUsd) || 1)),
    scoped_owners: scopedOwners
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean),
    notify_owner_before_auto: notifyOwner,
  });

  const handleSaveClick = () => {
    const escalatingToAuto =
      (mode === "auto" && policy.mode !== "auto") ||
      (allowMedHigh && !policy.allow_medium_high_auto);
    if (escalatingToAuto) {
      setConfirmAutoOpen(true);
      return;
    }
    onSave(actionType, buildPatch());
  };

  return (
    <div className="cg-card p-4 space-y-3">
      {/* Readable Rule Sentence + Status + Save */}
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div className="space-y-1.5 flex-1">
          <div className="flex items-center gap-2 flex-wrap">
            <h2 className="text-sm font-semibold text-foreground">{phrase.title}</h2>
            {mode === "auto" && (
              <StatusPill label="Auto-executes" tone={phrase.isDestructive ? "rose" : "amber"} />
            )}
            {saved && (
              <span className="inline-flex items-center gap-1 text-xs font-medium text-primary">
                <Check className="h-3.5 w-3.5" aria-hidden="true" />
                Saved
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-sm text-muted-foreground leading-relaxed">
            <select
              aria-label={`Rule mode for ${phrase.title}`}
              disabled={!canEdit}
              value={mode}
              onChange={(e) => setMode(e.target.value as PolicyMode)}
              className="cg-input px-2 py-1 text-xs font-semibold text-foreground"
            >
              <option value="off">Do not flag</option>
              <option value="notify">Notify only for</option>
              <option value="approval" disabled={!autoAllowed}>
                {autoAllowed ? "Require approval to" : "Require approval (Growth+)"}
              </option>
              <option value="auto" disabled={!autoAllowed}>
                {autoAllowed ? "Automatically" : "Automatically (Growth+)"}
              </option>
            </select>

            <span>{phrase.sentencePrefix}</span>

            <input
              type="number"
              min={1}
              max={365}
              disabled={!canEdit}
              aria-label={`Idle grace days for ${phrase.title}`}
              value={graceDays}
              onChange={(e) => setGraceDays(Number(e.target.value))}
              className="cg-input w-16 px-2 py-1 text-xs font-semibold text-foreground text-center tabular-nums"
            />

            <span>days{phrase.sentenceSuffix ? `, ${phrase.sentenceSuffix}` : "."}</span>
          </div>
        </div>

        {canEdit && isDirty && (
          <Button type="button" variant="primary" size="sm" loading={saving} onClick={handleSaveClick}>
            Save change
          </Button>
        )}
      </div>

      {/* Progressive Disclosure: Advanced Guardrails */}
      <div className="border-t border-border/60 pt-2">
        <button
          type="button"
          onClick={() => setShowAdvanced((v) => !v)}
          aria-expanded={showAdvanced}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground cursor-pointer select-none"
        >
          <ChevronDown
            className={`h-3.5 w-3.5 transition-transform ${showAdvanced ? "rotate-180" : ""}`}
            aria-hidden="true"
          />
          Advanced guardrails (max {maxActions}/run, ${maxUsd} cap, {minScans} scans)
        </button>

        {showAdvanced && (
          <>
            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
              <label className="space-y-1 text-muted-foreground">
                <span>Min consecutive scans</span>
                <input
                  type="number"
                  min={1}
                  max={20}
                  disabled={!canEdit}
                  value={minScans}
                  onChange={(e) => setMinScans(Number(e.target.value))}
                  className="cg-input w-full px-2.5 py-1.5 text-foreground"
                />
              </label>

              <label className="space-y-1 text-muted-foreground">
                <span>Max actions per run</span>
                <input
                  type="number"
                  min={1}
                  max={500}
                  disabled={!canEdit}
                  value={maxActions}
                  onChange={(e) => setMaxActions(Number(e.target.value))}
                  className="cg-input w-full px-2.5 py-1.5 text-foreground"
                />
              </label>

              <label className="space-y-1 text-muted-foreground">
                <span>Max savings per run (USD)</span>
                <input
                  type="number"
                  min={1}
                  disabled={!canEdit}
                  value={maxUsd}
                  onChange={(e) => setMaxUsd(e.target.value)}
                  className="cg-input w-full px-2.5 py-1.5 text-foreground"
                />
              </label>

              <label className="space-y-1 text-muted-foreground">
                <span>
                  Scoped owners{ownerScopeAllowed ? " (comma-separated)" : " (Team plan)"}
                </span>
                <input
                  type="text"
                  disabled={!canEdit || !ownerScopeAllowed}
                  value={scopedOwners}
                  onChange={(e) => setScopedOwners(e.target.value)}
                  placeholder={ownerScopeAllowed ? "All owners" : "Requires Team plan"}
                  className="cg-input w-full px-2.5 py-1.5 text-foreground"
                />
              </label>
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-5 text-xs text-muted-foreground">
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  disabled={!canEdit}
                  checked={notifyOwner}
                  onChange={(e) => setNotifyOwner(e.target.checked)}
                />
                <span>Notify resource owner before auto-execution</span>
              </label>

              <label className="inline-flex items-center gap-2 cursor-pointer text-warning">
                <input
                  type="checkbox"
                  disabled={!canEdit}
                  checked={allowMedHigh}
                  onChange={(e) => setAllowMedHigh(e.target.checked)}
                />
                <span>Allow medium/high-risk auto execution</span>
              </label>
            </div>
          </>
        )}
      </div>

      <ConfirmDialog
        open={confirmAutoOpen}
        title={`Enable automatic execution for ${phrase.title}?`}
        description={`${phrase.riskNote} Guardrail caps remain active (${maxActions} actions/run, $${maxUsd} monthly cap).`}
        confirmLabel="Confirm automatic rule"
        confirmVariant="danger"
        loading={saving}
        onClose={() => setConfirmAutoOpen(false)}
        onConfirm={() => {
          setConfirmAutoOpen(false);
          onSave(actionType, buildPatch());
        }}
      />
    </div>
  );
}

export function PoliciesPage() {
  const { user } = useAuth();
  const canEdit = user?.role === "owner" || user?.role === "admin";
  const { data: billing } = useBilling();
  const autoAllowed = hasEntitlement(billing, "auto_mode");
  const ownerScopeAllowed = hasEntitlement(billing, "owner_scoped_policies");
  const qc = useQueryClient();
  const [savedAction, setSavedAction] = useState<string | null>(null);

  const policiesQuery = useQuery({
    queryKey: queryKeys.policies,
    queryFn: ({ signal }) => apiRequest<RemediationPolicy[]>("/policies", { signal }),
  });

  const saveMutation = useMutation({
    mutationFn: ({ actionType, updates }: { actionType: string; updates: PolicyPatch }) =>
      apiRequest<RemediationPolicy>(`/policies/${actionType}`, {
        method: "PUT",
        body: JSON.stringify(updates),
      }),
    onSuccess: (_res, vars) => {
      setSavedAction(vars.actionType);
      toast.success("Policy guardrail saved");
      void qc.invalidateQueries({ queryKey: queryKeys.policies });
      window.setTimeout(() => setSavedAction(null), 2000);
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Failed to save policy");
    },
  });

  const policyMap = useMemo(() => {
    const map: Record<string, RemediationPolicy> = {};
    for (const p of policiesQuery.data ?? []) map[p.action_type] = p;
    return map;
  }, [policiesQuery.data]);

  const counts = useMemo(() => {
    const list = policiesQuery.data ?? [];
    return {
      auto: list.filter((p) => p.mode === "auto").length,
      approval: list.filter((p) => p.mode === "approval").length,
      notify: list.filter((p) => p.mode === "notify").length,
      off: list.filter((p) => p.mode === "off").length,
    };
  }, [policiesQuery.data]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">Policies</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Choose which AWS cleanups notify only, require approval, or execute automatically.
        </p>
      </div>

      {/* Clear Dry-Run / Safe-Default Status Banner */}
      <div className="cg-card p-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between border-primary/30">
        <div className="flex items-start gap-3">
          {counts.auto > 0 ? (
            <AlertTriangle className="h-5 w-5 text-warning shrink-0 mt-0.5" aria-hidden="true" />
          ) : (
            <Shield className="h-5 w-5 text-primary shrink-0 mt-0.5" aria-hidden="true" />
          )}
          <div>
            <div className="text-sm font-semibold text-foreground">
              {counts.auto === 0
                ? "Dry-run & approval posture active"
                : `${counts.auto} rule(s) configured for automatic execution`}
            </div>
            <p className="text-xs text-muted-foreground mt-0.5">
              {counts.auto === 0
                ? "Every detected waste item stays read-only until an admin explicitly approves it."
                : "Automatic rules enforce minimum scan age, blast-radius caps, and snapshots before execution."}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs text-muted-foreground shrink-0">
          <StatusPill label={`${counts.approval} approval`} tone="amber" />
          <StatusPill label={`${counts.notify} notify`} tone="neutral" />
          <StatusPill label={`${counts.auto} auto`} tone={counts.auto > 0 ? "rose" : "neutral"} />
        </div>
      </div>

      {!autoAllowed && (
        <PlanGateNotice
          requiredPlan="Growth"
          featureName="Approval queue and guarded AUTO remediation mode"
          description="Starter includes read-only notifications and dry-run plans. Upgrade to enable approval queues and automatic cleanup."
        />
      )}

      {policiesQuery.isError && (
        <NoticeBanner
          tone="error"
          message={
            policiesQuery.error instanceof Error
              ? policiesQuery.error.message
              : "Could not load policies. Refresh to retry."
          }
        />
      )}

      {policiesQuery.isLoading ? (
        <div className="space-y-3">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="cg-card h-24 cg-skeleton-shimmer" />
          ))}
        </div>
      ) : (
        <div className="space-y-3">
          {ACTIONS.map((actionType) => {
            const p = policyMap[actionType];
            if (!p) return null;
            return (
              <PolicyRuleRow
                key={`${p.action_type}-${p.updated_at}`}
                actionType={actionType}
                policy={p}
                canEdit={canEdit}
                autoAllowed={autoAllowed}
                ownerScopeAllowed={ownerScopeAllowed}
                saving={saveMutation.isPending && saveMutation.variables?.actionType === actionType}
                saved={savedAction === actionType}
                onSave={(at, patch) => saveMutation.mutate({ actionType: at, updates: patch })}
              />
            );
          })}
        </div>
      )}
    </div>
  );
}
