import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, CheckCircle2, Play, Plus } from "lucide-react";
import { Suspense, lazy, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { DemoDataLabel, RelativeTime } from "../components/DeveloperTools";
import { FindingDrawer } from "../components/FindingDrawer";
import { OnboardingChecklist } from "../components/OnboardingChecklist";
import { EmptyState, NoticeBanner, StatusPill, riskLevelTone } from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { useWorkspaceAccount } from "../context/WorkspaceAccountContext";
import { useAuth } from "../context/AuthContext";
import { apiRequest, makeIdempotencyKey } from "../lib/api";
import { formatPlainIssue } from "../lib/plainLanguage";
import { queryKeys } from "../lib/queryClient";
import type { DashboardOverview, Finding, FindingListResponse, ScanJob } from "../types/api";

const OverviewTrendChart = lazy(() =>
  import("../components/OverviewTrendChart").then((m) => ({ default: m.OverviewTrendChart })),
);

type ChartRange = "7d" | "14d" | "all";

export function DashboardPage() {
  const { user } = useAuth();
  const canAct = user?.role === "owner" || user?.role === "admin";
  const { accounts, selectedAccountId } = useWorkspaceAccount();
  const qc = useQueryClient();

  const [chartRange, setChartRange] = useState<ChartRange>("all");
  const [activeFinding, setActiveFinding] = useState<Finding | null>(null);

  const overviewQuery = useQuery({
    queryKey: queryKeys.overviewScoped(selectedAccountId || "all"),
    queryFn: ({ signal }) => {
      const params = selectedAccountId ? `?aws_account_id=${selectedAccountId}` : "";
      return apiRequest<DashboardOverview>(`/dashboard/overview${params}`, { signal });
    },
  });

  const topFindingsQuery = useQuery({
    queryKey: ["overview-top-findings", selectedAccountId],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({
        status: "open",
        sort_by: "savings_desc",
        limit: "5",
      });
      if (selectedAccountId) params.set("aws_account_id", selectedAccountId);
      return apiRequest<FindingListResponse>(`/findings?${params.toString()}`, { signal });
    },
  });

  const scansQuery = useQuery({
    queryKey: queryKeys.scans,
    queryFn: ({ signal }) => apiRequest<ScanJob[]>("/scans", { signal }),
  });

  const scanMutation = useMutation({
    mutationFn: (accountId: string) =>
      apiRequest<ScanJob>("/scans", {
        method: "POST",
        idempotencyKey: makeIdempotencyKey(),
        body: JSON.stringify({ aws_account_id: accountId }),
      }),
    onSuccess: (job) => {
      toast.success(
        `Scan ${job.status}: ${job.findings_count} findings ($${Number(
          job.total_monthly_savings_usd,
        ).toFixed(2)}/mo)`,
      );
      void qc.invalidateQueries({ queryKey: ["overview"] });
      void qc.invalidateQueries({ queryKey: ["overview-top-findings"] });
      void qc.invalidateQueries({ queryKey: queryKeys.scans });
      void qc.invalidateQueries({ queryKey: ["findings"] });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Scan failed to start");
    },
  });

  const data = overviewQuery.data;
  const topFindings = topFindingsQuery.data?.items ?? [];

  const latestScan = useMemo(() => {
    const scans = scansQuery.data ?? [];
    if (!selectedAccountId) return scans[0] ?? null;
    return scans.find((s) => s.aws_account_id === selectedAccountId) ?? scans[0] ?? null;
  }, [scansQuery.data, selectedAccountId]);

  const filteredTrends = useMemo(() => {
    const trends = data?.trends ?? [];
    if (chartRange === "7d") return trends.slice(-7);
    if (chartRange === "14d") return trends.slice(-14);
    return trends;
  }, [data?.trends, chartRange]);

  const scanTargetId = selectedAccountId || accounts[0]?.id;
  const hasDemoAccount = accounts.some((a) => a.name.includes("(Demo data)"));

  const isLoading = overviewQuery.isLoading || topFindingsQuery.isLoading;

  return (
    <div className="space-y-6">
      {/* Header: title, 1-line context, single primary action */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-semibold tracking-tight text-foreground">Overview</h1>
            {hasDemoAccount && <DemoDataLabel />}
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Monthly AWS waste, realized savings, and the highest-impact items to review first.
          </p>
        </div>

        {canAct &&
          (accounts.length > 0 && scanTargetId ? (
            <Button
              type="button"
              variant="primary"
              loading={scanMutation.isPending}
              loadingText="Scanning..."
              onClick={() => scanMutation.mutate(scanTargetId)}
            >
              <Play className="h-4 w-4" aria-hidden="true" />
              Run scan
            </Button>
          ) : (
            <Link
              to="/accounts"
              className="cg-btn-primary inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-primary-foreground"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Connect account
            </Link>
          ))}
      </div>

      {overviewQuery.isError && (
        <NoticeBanner
          tone="error"
          message={
            overviewQuery.error instanceof Error
              ? overviewQuery.error.message
              : "Could not load overview. Check your connection and retry."
          }
        />
      )}

      {/* Checklist appears only while setup is incomplete */}
      {data && <OnboardingChecklist accounts={accounts} overview={data} canAct={canAct} />}

      {/* Top Strip: 4 clickable answer-first KPIs */}
      {isLoading || !data ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="cg-card p-4 h-24 cg-skeleton-shimmer" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Link
            to="/findings?status=open"
            className="cg-card p-4 block hover:border-primary/60 transition-colors focus-visible:outline-none"
          >
            <div className="text-xs font-medium text-muted-foreground">Monthly waste found</div>
            <div className="mt-1.5 text-2xl font-semibold tracking-tight text-foreground tabular-nums">
              ${Number(data.total_monthly_waste_usd).toFixed(2)}
            </div>
            <div className="mt-1 text-xs text-muted-foreground">
              {data.open_findings_count} open finding{data.open_findings_count === 1 ? "" : "s"}
            </div>
          </Link>

          <Link
            to="/findings?status=remediated"
            className="cg-card p-4 block hover:border-primary/60 transition-colors focus-visible:outline-none"
          >
            <div className="text-xs font-medium text-muted-foreground">Savings realized</div>
            <div className="mt-1.5 text-2xl font-semibold tracking-tight text-primary tabular-nums">
              ${Number(data.savings_realized_usd).toFixed(2)}
              <span className="text-xs font-normal text-muted-foreground">/mo</span>
            </div>
            <div className="mt-1 text-xs text-muted-foreground">From approved fixes</div>
          </Link>

          <Link
            to="/findings?tab=approvals"
            className="cg-card p-4 block hover:border-primary/60 transition-colors focus-visible:outline-none"
          >
            <div className="text-xs font-medium text-muted-foreground">Waiting for approval</div>
            <div className="mt-1.5 text-2xl font-semibold tracking-tight text-foreground tabular-nums">
              {data.pending_approvals_count}
            </div>
            <div className="mt-1 text-xs text-muted-foreground">
              {data.pending_approvals_count > 0 ? "Review queued fixes" : "Queue is clear"}
            </div>
          </Link>

          <Link
            to="/activity?type=scans"
            className="cg-card p-4 block hover:border-primary/60 transition-colors focus-visible:outline-none"
          >
            <div className="text-xs font-medium text-muted-foreground">Last scan</div>
            <div className="mt-1.5 flex items-center gap-2 text-lg font-semibold tracking-tight text-foreground">
              {latestScan ? (
                <RelativeTime
                  value={latestScan.completed_at ?? latestScan.started_at ?? latestScan.created_at}
                />
              ) : (
                <span>Not run yet</span>
              )}
            </div>
            <div className="mt-1 flex items-center gap-2 text-xs text-muted-foreground">
              {latestScan ? (
                <StatusPill
                  label={latestScan.status}
                  tone={
                    latestScan.status === "completed"
                      ? "lime"
                      : latestScan.status === "failed"
                        ? "rose"
                        : "amber"
                  }
                />
              ) : (
                <span>{data.connected_accounts_count} connected account(s)</span>
              )}
            </div>
          </Link>
        </div>
      )}

      {/* Main Content: Do this next (top 5) + Single Trend Chart */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Top 5 "Do this next" ranked recommendations */}
        <section className="cg-card p-5 lg:col-span-7 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between gap-2 pb-3 border-b border-border">
              <div>
                <h2 className="text-base font-semibold text-foreground">Do this next</h2>
                <p className="text-xs text-muted-foreground">
                  Top open recommendations ranked by monthly savings.
                </p>
              </div>
              <Link
                to="/findings"
                className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
              >
                All findings
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>

            {accounts.length === 0 ? (
              <EmptyState
                title="No AWS account connected yet"
                description="Connect your first read-only IAM role to scan for idle AWS spend."
                action={
                  canAct ? (
                    <Link
                      to="/accounts"
                      className="cg-btn-primary inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-primary-foreground"
                    >
                      Connect AWS account
                    </Link>
                  ) : undefined
                }
              />
            ) : topFindings.length === 0 ? (
              <div className="py-10 text-center space-y-2">
                <CheckCircle2 className="h-8 w-8 text-primary mx-auto" aria-hidden="true" />
                <div className="text-sm font-semibold text-foreground">All clear</div>
                <p className="text-xs text-muted-foreground max-w-sm mx-auto">
                  No open cost findings require your review right now
                  {latestScan ? (
                    <>
                      {" "}
                      (last scanned{" "}
                      <RelativeTime
                        value={
                          latestScan.completed_at ?? latestScan.started_at ?? latestScan.created_at
                        }
                      />
                      ).
                    </>
                  ) : (
                    "."
                  )}
                </p>
              </div>
            ) : (
              <ul className="divide-y divide-border" aria-label="Top recommended fixes">
                {topFindings.map((f) => (
                  <li
                    key={f.id}
                    className="py-3 flex flex-wrap sm:flex-nowrap items-center justify-between gap-3"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-mono text-xs font-medium text-foreground truncate">
                          {f.resource_id}
                        </span>
                        <span className="text-xs text-muted-foreground">{f.region}</span>
                        <StatusPill label={f.risk_level} tone={riskLevelTone(f.risk_level)} />
                      </div>
                      <p className="mt-0.5 text-sm text-muted-foreground truncate">
                        {formatPlainIssue(f)}
                      </p>
                    </div>

                    <div className="flex items-center gap-3 shrink-0">
                      <div className="text-right tabular-nums">
                        <div className="text-sm font-semibold text-primary">
                          ${Number(f.estimated_monthly_savings_usd).toFixed(2)}
                        </div>
                        <div className="text-[11px] text-muted-foreground">per month</div>
                      </div>
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        onClick={() => setActiveFinding(f)}
                      >
                        Review
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        {/* Single Trend Chart with range selector */}
        <section className="cg-card p-5 lg:col-span-5">
          <div className="flex items-center justify-between gap-2 pb-3 mb-3 border-b border-border">
            <div>
              <h2 className="text-base font-semibold text-foreground">Waste trend</h2>
              <p className="text-xs text-muted-foreground">Monthly detected spend across scans</p>
            </div>
            <div className="inline-flex rounded-[var(--radius-sm)] border border-border bg-background p-0.5">
              {(["7d", "14d", "all"] as ChartRange[]).map((range) => (
                <button
                  key={range}
                  type="button"
                  onClick={() => setChartRange(range)}
                  aria-pressed={chartRange === range}
                  className={`px-2 py-1 text-xs font-medium rounded-[var(--radius-sm)] transition-colors cursor-pointer ${
                    chartRange === range
                      ? "bg-muted text-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {range === "all" ? "All" : range}
                </button>
              ))}
            </div>
          </div>

          <Suspense
            fallback={<div className="h-[220px] rounded-[var(--radius-md)] cg-skeleton-shimmer" />}
          >
            <OverviewTrendChart trends={filteredTrends} />
          </Suspense>
        </section>
      </div>

      {/* 1-click Review Drawer (approve in 3 clicks total from Overview) */}
      <FindingDrawer finding={activeFinding} onClose={() => setActiveFinding(null)} />
    </div>
  );
}
