import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, ChevronDown, RefreshCw, Send } from "lucide-react";
import { Suspense, lazy, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { DemoDataLabel } from "../components/DeveloperTools";
import { SlideOverDrawer } from "../components/SlideOverDrawer";
import { EmptyState, NoticeBanner, StatusPill } from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { useWorkspaceAccount } from "../context/WorkspaceAccountContext";
import { useAuth } from "../context/AuthContext";
import { usePreferences } from "../context/PreferencesContext";
import { hasEntitlement, useBilling } from "../hooks/useBilling";
import { apiRequest, makeIdempotencyKey } from "../lib/api";
import { queryKeys } from "../lib/queryClient";
import type {
  AttributionRefreshResponse,
  AttributionSettings,
  AttributionSummaryResponse,
  AwsAccount,
  OwnerMapping,
  OwnerResourcesResponse,
  OwnersListResponse,
} from "../types/api";

const OwnerCharts = lazy(() =>
  import("../components/OwnerCharts").then((m) => ({ default: m.OwnerCharts })),
);

export function OwnersPage() {
  const { user } = useAuth();
  const canAct = user?.role === "owner" || user?.role === "admin";
  const { data: billing } = useBilling();
  const digestAllowed = hasEntitlement(billing, "weekly_digests");
  const { accounts: globalAccounts, selectedAccountId } = useWorkspaceAccount();
  const { density } = usePreferences();
  const qc = useQueryClient();

  const [activeOwner, setActiveOwner] = useState<string | null>(null);
  const [showTrendsAndRules, setShowTrendsAndRules] = useState(false);

  const [tagKeysInput, setTagKeysInput] = useState("Owner, CreatedBy, Team");
  const [cloudtrailEnabled, setCloudtrailEnabled] = useState(true);
  const [athenaEnabled, setAthenaEnabled] = useState(false);

  const accountsQuery = useQuery({
    queryKey: queryKeys.accounts,
    queryFn: ({ signal }) => apiRequest<AwsAccount[]>("/accounts", { signal }),
  });

  const connectedAccounts = useMemo(
    () => (accountsQuery.data ?? globalAccounts).filter((a) => a.status !== "pending"),
    [accountsQuery.data, globalAccounts],
  );

  const activeAccountId = useMemo(() => {
    if (selectedAccountId && connectedAccounts.some((a) => a.id === selectedAccountId)) {
      return selectedAccountId;
    }
    return connectedAccounts[0]?.id ?? "";
  }, [selectedAccountId, connectedAccounts]);

  const ownersQuery = useQuery({
    queryKey: queryKeys.owners(activeAccountId),
    enabled: Boolean(activeAccountId),
    queryFn: ({ signal }) =>
      apiRequest<OwnersListResponse>(`/accounts/${activeAccountId}/owners?limit=200`, { signal }),
  });

  const summaryQuery = useQuery({
    queryKey: queryKeys.attributionSummary(activeAccountId),
    enabled: Boolean(activeAccountId),
    queryFn: ({ signal }) =>
      apiRequest<AttributionSummaryResponse>(`/accounts/${activeAccountId}/attribution/summary`, {
        signal,
      }),
  });

  const settingsQuery = useQuery({
    queryKey: queryKeys.attributionSettings(activeAccountId),
    enabled: Boolean(activeAccountId && showTrendsAndRules),
    queryFn: ({ signal }) =>
      apiRequest<AttributionSettings>(`/accounts/${activeAccountId}/attribution/settings`, {
        signal,
      }),
  });

  const mappingsQuery = useQuery({
    queryKey: queryKeys.ownerMappings(activeAccountId),
    enabled: Boolean(activeAccountId && showTrendsAndRules),
    queryFn: ({ signal }) =>
      apiRequest<OwnerMapping[]>(`/accounts/${activeAccountId}/owner-mappings`, { signal }),
  });

  const ownerResourcesQuery = useQuery({
    queryKey: queryKeys.ownerResources(activeAccountId, activeOwner ?? "", 0),
    enabled: Boolean(activeAccountId && activeOwner),
    queryFn: ({ signal }) =>
      apiRequest<OwnerResourcesResponse>(
        `/accounts/${activeAccountId}/owners/${encodeURIComponent(activeOwner!)}/resources?limit=50&offset=0`,
        { signal },
      ),
  });

  useEffect(() => {
    if (settingsQuery.data) {
      setTagKeysInput(settingsQuery.data.tag_keys.join(", "));
      setCloudtrailEnabled(settingsQuery.data.cloudtrail_enabled);
      setAthenaEnabled(settingsQuery.data.athena_enabled);
    }
  }, [settingsQuery.data]);

  const refreshMutation = useMutation({
    mutationFn: () =>
      apiRequest<AttributionRefreshResponse>(
        `/accounts/${activeAccountId}/attribution/refresh`,
        {
          method: "POST",
          idempotencyKey: makeIdempotencyKey(),
          body: JSON.stringify({}),
        },
      ),
    onSuccess: (res) => {
      toast.success(`Refreshed attribution: ${res.resources_inventoried} resources indexed`);
      void qc.invalidateQueries({ queryKey: queryKeys.owners(activeAccountId) });
      void qc.invalidateQueries({ queryKey: queryKeys.attributionSummary(activeAccountId) });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Refresh failed");
    },
  });

  const digestMutation = useMutation({
    mutationFn: () =>
      apiRequest<{ owners_notified: number; deliveries_sent: number; total_waste_usd: string }>(
        `/accounts/${activeAccountId}/attribution/send-digest`,
        {
          method: "POST",
          idempotencyKey: makeIdempotencyKey(),
          body: JSON.stringify({ include_unattributed: false }),
        },
      ),
    onSuccess: (res) => {
      toast.success(`Sent cost digest to ${res.owners_notified} owner(s)`);
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Failed to send digest");
    },
  });

  const saveSettingsMutation = useMutation({
    mutationFn: () => {
      const parsed = tagKeysInput
        .split(",")
        .map((k) => k.trim())
        .filter(Boolean);
      return apiRequest<AttributionSettings>(`/accounts/${activeAccountId}/attribution/settings`, {
        method: "PUT",
        idempotencyKey: makeIdempotencyKey(),
        body: JSON.stringify({
          tag_keys: parsed.length > 0 ? parsed : ["Owner", "CreatedBy", "Team"],
          cloudtrail_enabled: cloudtrailEnabled,
          athena_enabled: athenaEnabled,
        }),
      });
    },
    onSuccess: () => {
      toast.success("Attribution rules saved");
      void qc.invalidateQueries({ queryKey: queryKeys.attributionSettings(activeAccountId) });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not save rules");
    },
  });

  const owners = ownersQuery.data?.items ?? [];
  const summary = summaryQuery.data;
  const unattributedItem = owners.find((o) => o.owner.toLowerCase() === "unattributed");
  const hasDemoAccount = connectedAccounts.some((a) => a.name.includes("(Demo data)"));

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-semibold tracking-tight text-foreground">
              Cost by Owner
            </h1>
            {hasDemoAccount && <DemoDataLabel />}
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Ranked estimated monthly spend and waste attributed by AWS tags and CloudTrail creator.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {canAct && activeAccountId && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              loading={refreshMutation.isPending}
              onClick={() => refreshMutation.mutate()}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Refresh attribution
            </Button>
          )}
          <Link
            to="/findings"
            className="text-xs font-medium text-primary hover:underline px-2 py-1.5"
          >
            Back to Findings
          </Link>
        </div>
      </div>

      {!activeAccountId ? (
        <EmptyState
          title="No connected AWS account"
          description="Connect an AWS account first to see estimated spend by team and owner."
          action={
            <Link
              to="/accounts"
              className="cg-btn-primary inline-flex items-center px-4 py-2 text-sm font-medium text-primary-foreground"
            >
              Go to Accounts
            </Link>
          }
        />
      ) : (
        <>
          {/* Highlighted Unattributed Warning Banner with fix-it steps */}
          {unattributedItem && Number(unattributedItem.estimated_monthly_cost_usd) > 0 && (
            <div className="cg-card p-4 border-warning/45 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-start gap-3">
                <AlertCircle className="h-5 w-5 text-warning shrink-0 mt-0.5" aria-hidden="true" />
                <div>
                  <div className="text-sm font-semibold text-foreground">
                    ${Number(unattributedItem.estimated_monthly_cost_usd).toFixed(2)}/mo unattributed (
                    {Number(unattributedItem.share_pct).toFixed(1)}% of spend)
                  </div>
                  <p className="text-xs text-muted-foreground mt-0.5">
                    Add an <code className="font-mono text-foreground">Owner</code> or{" "}
                    <code className="font-mono text-foreground">Team</code> tag on those resources,
                    or inspect them to identify who launched them.
                  </p>
                </div>
              </div>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => setActiveOwner(unattributedItem.owner)}
              >
                Inspect unattributed
              </Button>
            </div>
          )}

          {ownersQuery.isError && (
            <NoticeBanner
              tone="error"
              message={
                ownersQuery.error instanceof Error
                  ? ownersQuery.error.message
                  : "Could not load owner costs. Retry in a moment."
              }
            />
          )}

          {/* Ranked Owner List */}
          {ownersQuery.isLoading ? (
            <div className="cg-card h-64 cg-skeleton-shimmer" />
          ) : owners.length === 0 ? (
            <EmptyState
              title="No attributed resources yet"
              description="Run Refresh attribution to classify resources by AWS tags and CloudTrail creator."
            />
          ) : (
            <div className="cg-card overflow-hidden">
              <div data-density={density} className="cg-table-wrap">
                <table className="cg-table">
                  <thead>
                    <tr>
                      <th>Owner</th>
                      <th className="text-right">Resources</th>
                      <th className="text-right">Est. Cost / mo</th>
                      <th className="text-right">Waste / mo</th>
                      <th className="w-48">Share</th>
                      <th className="text-right">Inspect</th>
                    </tr>
                  </thead>
                  <tbody>
                    {owners.map((o) => {
                      const isUnattributed = o.owner.toLowerCase() === "unattributed";
                      const share = Math.min(100, Math.max(0, Number(o.share_pct)));
                      return (
                        <tr
                          key={o.owner}
                          onClick={() => setActiveOwner(o.owner)}
                          className={`cursor-pointer ${
                            isUnattributed ? "bg-warning/5 hover:bg-warning/10" : ""
                          }`}
                        >
                          <td>
                            <div className="flex items-center gap-2">
                              <span
                                className={`font-medium ${
                                  isUnattributed ? "text-warning" : "text-foreground"
                                }`}
                              >
                                {o.owner}
                              </span>
                              {isUnattributed && <StatusPill label="Needs tag" tone="amber" />}
                            </div>
                          </td>
                          <td className="text-right tabular-nums text-xs text-muted-foreground">
                            {o.resource_count}
                          </td>
                          <td className="text-right font-semibold text-foreground tabular-nums">
                            ${Number(o.estimated_monthly_cost_usd).toFixed(2)}
                          </td>
                          <td className="text-right font-semibold text-primary tabular-nums">
                            ${Number(o.waste_monthly_cost_usd).toFixed(2)}
                          </td>
                          <td>
                            <div className="flex items-center gap-2.5">
                              <div className="h-2 flex-1 rounded-full bg-muted overflow-hidden">
                                <div
                                  className={`h-full rounded-full ${
                                    isUnattributed ? "bg-warning" : "bg-primary"
                                  }`}
                                  style={{ width: `${Math.max(share, 3)}%` }}
                                />
                              </div>
                              <span className="text-xs text-muted-foreground tabular-nums w-11 text-right">
                                {share.toFixed(1)}%
                              </span>
                            </div>
                          </td>
                          <td
                            className="text-right"
                            onClick={(e) => {
                              e.stopPropagation();
                              setActiveOwner(o.owner);
                            }}
                          >
                            <Button type="button" variant="secondary" size="sm">
                              Resources
                            </Button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Progressive disclosure: Trends, Tag Rules, Alias Mappings & Digest */}
          <div className="cg-card p-4 space-y-4">
            <button
              type="button"
              onClick={() => setShowTrendsAndRules((v) => !v)}
              aria-expanded={showTrendsAndRules}
              className="flex w-full items-center justify-between text-sm font-semibold text-foreground cursor-pointer"
            >
              <span>
                Trends, tag rules & weekly owner digest
                {summary ? ` (${Number(summary.attributed_pct).toFixed(0)}% attributed)` : ""}
              </span>
              <ChevronDown
                className={`h-4 w-4 text-muted-foreground transition-transform ${
                  showTrendsAndRules ? "rotate-180" : ""
                }`}
                aria-hidden="true"
              />
            </button>

            {showTrendsAndRules && (
              <div className="space-y-6 pt-2 border-t border-border">
                <Suspense fallback={<div className="h-64 rounded-[var(--radius-md)] cg-skeleton-shimmer" />}>
                  <OwnerCharts owners={owners} />
                </Suspense>

                {canAct && (
                  <div className="grid grid-cols-1 gap-5 lg:grid-cols-2 border-t border-border pt-4">
                    <div className="space-y-3">
                      <h3 className="text-sm font-semibold text-foreground">Tag priority & sources</h3>
                      <label className="block text-xs text-muted-foreground space-y-1">
                        <span>Tag keys checked in order</span>
                        <input
                          type="text"
                          value={tagKeysInput}
                          onChange={(e) => setTagKeysInput(e.target.value)}
                          className="cg-input w-full px-3 py-1.5 text-sm text-foreground"
                        />
                      </label>
                      <div className="flex flex-wrap gap-4 text-xs text-muted-foreground">
                        <label className="inline-flex items-center gap-2 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={cloudtrailEnabled}
                            onChange={(e) => setCloudtrailEnabled(e.target.checked)}
                          />
                          <span>CloudTrail LookupEvents fallback</span>
                        </label>
                        <label className="inline-flex items-center gap-2 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={athenaEnabled}
                            onChange={(e) => setAthenaEnabled(e.target.checked)}
                          />
                          <span>Athena CUR billing join</span>
                        </label>
                      </div>
                      <div className="flex items-center gap-2">
                        <Button
                          type="button"
                          variant="primary"
                          size="sm"
                          loading={saveSettingsMutation.isPending}
                          onClick={() => saveSettingsMutation.mutate()}
                        >
                          Save rules
                        </Button>
                        <Button
                          type="button"
                          variant="secondary"
                          size="sm"
                          disabled={!digestAllowed}
                          loading={digestMutation.isPending}
                          onClick={() => digestMutation.mutate()}
                        >
                          <Send className="h-3.5 w-3.5" aria-hidden="true" />
                          {digestAllowed ? "Send digest now" : "Send digest (Team plan)"}
                        </Button>
                        {!digestAllowed && (
                          <Link
                            to="/billing?plan=team"
                            className="text-xs font-medium text-primary hover:underline"
                          >
                            Upgrade
                          </Link>
                        )}
                      </div>
                    </div>

                    <div className="space-y-2">
                      <h3 className="text-sm font-semibold text-foreground">
                        IAM alias mappings ({mappingsQuery.data?.length ?? 0})
                      </h3>
                      {(mappingsQuery.data ?? []).length === 0 ? (
                        <p className="text-xs text-muted-foreground">
                          No manual IAM username-to-team overrides configured for this account.
                        </p>
                      ) : (
                        <ul className="divide-y divide-border rounded-[var(--radius-md)] border border-border text-xs">
                          {(mappingsQuery.data ?? []).map((m) => (
                            <li key={m.id} className="px-3 py-2 flex items-center justify-between">
                              <span className="font-mono text-muted-foreground">{m.raw_identity}</span>
                              <span className="font-medium text-foreground">
                                {m.display_name}
                                {m.team ? ` (${m.team})` : ""}
                              </span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </>
      )}

      {/* Owner Resources Slide-Over Drawer */}
      <SlideOverDrawer
        open={Boolean(activeOwner)}
        onClose={() => setActiveOwner(null)}
        title={activeOwner ?? "Owner resources"}
        subtitle="Resources attributed to this owner"
      >
        {ownerResourcesQuery.isLoading ? (
          <div className="h-32 cg-skeleton-shimmer rounded-[var(--radius-md)]" />
        ) : (ownerResourcesQuery.data?.items ?? []).length === 0 ? (
          <p className="text-sm text-muted-foreground">No inventoried resources for this owner.</p>
        ) : (
          <ul className="divide-y divide-border">
            {(ownerResourcesQuery.data?.items ?? []).map((res) => (
              <li key={res.id} className="py-3 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-medium text-foreground">
                    {res.resource_id}
                  </span>
                  <span className="text-xs font-semibold text-foreground tabular-nums">
                    ${Number(res.estimated_monthly_cost_usd).toFixed(2)}/mo
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
                  <span>
                    {res.resource_type} • {res.region} • {res.method} ({res.confidence})
                  </span>
                  {Number(res.waste_monthly_cost_usd) > 0 && (
                    <span className="text-primary font-medium tabular-nums">
                      ${Number(res.waste_monthly_cost_usd).toFixed(2)} waste
                    </span>
                  )}
                </div>
                {res.findings.length > 0 && (
                  <div className="pt-1 flex flex-wrap gap-1.5">
                    {res.findings.map((lf) => (
                      <Link
                        key={lf.id}
                        to={`/findings/${lf.id}`}
                        className="text-xs text-primary hover:underline"
                      >
                        Review finding (${Number(lf.estimated_monthly_savings_usd).toFixed(2)}/mo)
                      </Link>
                    ))}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </SlideOverDrawer>
    </div>
  );
}
