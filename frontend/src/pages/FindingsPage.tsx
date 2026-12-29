import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useVirtualizer } from "@tanstack/react-virtual";
import {
  Check,
  Columns3,
  Download,
  MoreHorizontal,
  RotateCcw,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { CopyButton, DemoDataLabel, RelativeTime } from "../components/DeveloperTools";
import { FindingDrawer } from "../components/FindingDrawer";
import { formatIacProviderLabel } from "../components/IacDriftNotice";
import {
  ConfirmDialog,
  EmptyState,
  NoticeBanner,
  StatusPill,
  TableSkeleton,
  riskLevelTone,
} from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { useWorkspaceAccount } from "../context/WorkspaceAccountContext";
import { useAuth } from "../context/AuthContext";
import { usePreferences } from "../context/PreferencesContext";
import { apiRequest, makeIdempotencyKey } from "../lib/api";
import { exportToCsv } from "../lib/format";
import { formatPlainIssue } from "../lib/plainLanguage";
import { queryKeys } from "../lib/queryClient";
import type { AwsAccount, Finding, FindingListResponse, RemediationJob } from "../types/api";

type ActiveTab = "findings" | "approvals";

const PAGE_LIMIT = 50;

const RESOURCE_TYPE_OPTIONS = [
  { value: "", label: "All types" },
  { value: "ebs_volume", label: "EBS Volume" },
  { value: "ec2_instance", label: "EC2 Instance" },
  { value: "elastic_ip", label: "Elastic IP" },
  { value: "ebs_snapshot", label: "EBS Snapshot" },
  { value: "nat_gateway", label: "NAT Gateway" },
  { value: "load_balancer", label: "Load Balancer" },
  { value: "rds_instance", label: "RDS Instance" },
  { value: "s3_bucket", label: "S3 Bucket" },
  { value: "ami", label: "AMI" },
];

type ExtraColumn = "type" | "tags" | "scans" | "last_seen";

const EXTRA_COLUMN_LABELS: Record<ExtraColumn, string> = {
  type: "Resource type",
  tags: "Tags",
  scans: "Scans seen",
  last_seen: "Last seen",
};

function statusTone(status: string): "neutral" | "lime" | "amber" | "rose" {
  if (status === "remediated" || status === "succeeded") return "lime";
  if (status === "pending_approval" || status === "approved") return "amber";
  if (status === "failed" || status === "rejected") return "rose";
  return "neutral";
}

export function FindingsPage() {
  const { user } = useAuth();
  const canAct = user?.role === "owner" || user?.role === "admin";
  const { selectedAccountId, setSelectedAccountId, accounts } = useWorkspaceAccount();
  const { density, setDensity } = usePreferences();
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();

  const initialTab: ActiveTab = searchParams.get("tab") === "approvals" ? "approvals" : "findings";
  const [tab, setTab] = useState<ActiveTab>(initialTab);
  const [statusFilter, setStatusFilter] = useState(searchParams.get("status") ?? "open");
  const [typeFilter, setTypeFilter] = useState(searchParams.get("type") ?? "");
  const [riskFilter, setRiskFilter] = useState(searchParams.get("risk") ?? "");
  const [sortBy, setSortBy] = useState(searchParams.get("sort") ?? "savings_desc");
  const [searchText, setSearchText] = useState(searchParams.get("q") ?? "");
  const [minSavings, setMinSavings] = useState(
    searchParams.get("view") === "high_impact" ? 50 : 0,
  );
  const [offset, setOffset] = useState(0);

  const [showFiltersPanel, setShowFiltersPanel] = useState(false);
  const [showColumnsPanel, setShowColumnsPanel] = useState(false);
  const [extraCols, setExtraCols] = useState<Set<ExtraColumn>>(new Set());

  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [activeFinding, setActiveFinding] = useState<Finding | null>(null);
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);
  const [focusedRowIdx, setFocusedRowIdx] = useState<number>(-1);

  const [bulkConfirmOpen, setBulkConfirmOpen] = useState(false);
  const [jobConfirm, setJobConfirm] = useState<{
    job: RemediationJob;
    action: "approve" | "reject" | "rollback";
  } | null>(null);

  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const urlTab = searchParams.get("tab");
    setTab(urlTab === "approvals" ? "approvals" : "findings");
    const urlStatus = searchParams.get("status");
    if (urlStatus !== null) setStatusFilter(urlStatus);
    const urlType = searchParams.get("type");
    if (urlType !== null) setTypeFilter(urlType);
    const urlRisk = searchParams.get("risk");
    if (urlRisk !== null) setRiskFilter(urlRisk);
    const urlSort = searchParams.get("sort");
    if (urlSort !== null) setSortBy(urlSort);
    const urlQ = searchParams.get("q");
    if (urlQ !== null) setSearchText(urlQ);
    if (searchParams.get("view") === "high_impact") setMinSavings(50);
  }, [searchParams]);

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

  const updateUrlFilter = (updates: Record<string, string | null>) => {
    const params = new URLSearchParams(searchParams);
    for (const [key, val] of Object.entries(updates)) {
      if (!val) params.delete(key);
      else params.set(key, val);
    }
    setSearchParams(params, { replace: true });
  };

  const filterKey = useMemo(() => {
    const p = new URLSearchParams();
    if (selectedAccountId) p.set("aws_account_id", selectedAccountId);
    if (statusFilter && statusFilter !== "all") p.set("status", statusFilter);
    if (typeFilter) p.set("resource_type", typeFilter);
    if (riskFilter) p.set("risk_level", riskFilter);
    p.set("sort_by", sortBy);
    p.set("limit", String(PAGE_LIMIT));
    p.set("offset", String(offset));
    return p.toString();
  }, [selectedAccountId, statusFilter, typeFilter, riskFilter, sortBy, offset]);

  const findingsCacheKey = useMemo(
    () =>
      [
        ...queryKeys.findings({ status: statusFilter, risk: riskFilter, type: typeFilter }),
        selectedAccountId,
        sortBy,
        offset,
      ] as const,
    [statusFilter, riskFilter, typeFilter, selectedAccountId, sortBy, offset],
  );

  const findingsQuery = useQuery({
    queryKey: findingsCacheKey,
    queryFn: ({ signal }) =>
      apiRequest<FindingListResponse>(`/findings?${filterKey}`, { signal }),
  });

  const jobsQuery = useQuery({
    queryKey: queryKeys.remediations,
    queryFn: ({ signal }) => apiRequest<RemediationJob[]>("/remediations", { signal }),
  });

  const accountById = useMemo(
    () => new Map<string, AwsAccount>(accounts.map((a) => [a.id, a])),
    [accounts],
  );

  const jobs = jobsQuery.data ?? [];
  const pendingJobs = useMemo(
    () => jobs.filter((j) => j.status === "pending_approval"),
    [jobs],
  );

  const jobByFindingId = useMemo(() => {
    const map = new Map<string, RemediationJob>();
    for (const j of jobs) {
      if (!map.has(j.finding_id)) map.set(j.finding_id, j);
    }
    return map;
  }, [jobs]);

  const visibleFindings = useMemo(() => {
    let items = findingsQuery.data?.items ?? [];
    if (minSavings > 0) {
      items = items.filter((f) => Number(f.estimated_monthly_savings_usd) >= minSavings);
    }
    if (searchText.trim()) {
      const q = searchText.trim().toLowerCase();
      items = items.filter(
        (f) =>
          f.resource_id.toLowerCase().includes(q) ||
          f.region.toLowerCase().includes(q) ||
          f.reason.toLowerCase().includes(q) ||
          formatPlainIssue(f).toLowerCase().includes(q) ||
          (f.tags?.Owner && f.tags.Owner.toLowerCase().includes(q)) ||
          (f.tags?.Team && f.tags.Team.toLowerCase().includes(q)),
      );
    }
    return items;
  }, [findingsQuery.data?.items, minSavings, searchText]);

  const findingById = useMemo(
    () => new Map<string, Finding>((findingsQuery.data?.items ?? []).map((f) => [f.id, f])),
    [findingsQuery.data?.items],
  );

  const totalFindings = findingsQuery.data?.total ?? 0;

  const statusMutation = useMutation({
    mutationFn: ({ finding, nextStatus }: { finding: Finding; nextStatus: "open" | "ignored" }) =>
      apiRequest<Finding>(`/findings/${finding.id}/status`, {
        method: "PATCH",
        idempotencyKey: makeIdempotencyKey(),
        body: JSON.stringify({ status: nextStatus }),
      }),
    onMutate: async ({ finding, nextStatus }) => {
      await qc.cancelQueries({ queryKey: findingsCacheKey });
      const prev = qc.getQueryData<FindingListResponse>(findingsCacheKey);
      if (prev) {
        qc.setQueryData<FindingListResponse>(findingsCacheKey, {
          ...prev,
          items: prev.items.map((item) =>
            item.id === finding.id ? { ...item, status: nextStatus } : item,
          ),
        });
      }
      return { prev };
    },
    onError: (err, _vars, ctx) => {
      if (ctx?.prev) qc.setQueryData(findingsCacheKey, ctx.prev);
      toast.error(err instanceof Error ? err.message : "Failed to update finding");
    },
    onSuccess: (updated, vars) => {
      const undoTo = vars.nextStatus === "ignored" ? "open" : "ignored";
      toast.success(
        vars.nextStatus === "ignored"
          ? `Ignored ${updated.resource_id}`
          : `Reopened ${updated.resource_id}`,
        {
          action: {
            label: "Undo",
            onClick: () => statusMutation.mutate({ finding: updated, nextStatus: undoTo }),
          },
        },
      );
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["findings"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  const bulkStatusMutation = useMutation({
    mutationFn: ({ ids, nextStatus }: { ids: string[]; nextStatus: "open" | "ignored" }) =>
      apiRequest<{ updated_count: number; status: string }>("/findings/bulk-status", {
        method: "PATCH",
        idempotencyKey: makeIdempotencyKey(),
        body: JSON.stringify({ finding_ids: ids, status: nextStatus }),
      }),
    onSuccess: (res, vars) => {
      setSelectedIds(new Set());
      setBulkConfirmOpen(false);
      toast.success(`Updated ${res.updated_count} finding(s) to ${vars.nextStatus}`);
      void qc.invalidateQueries({ queryKey: ["findings"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Bulk update failed");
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
        body:
          action === "rollback"
            ? undefined
            : JSON.stringify({ reason: `User ${action} in Approvals queue` }),
      }),
    onSuccess: (job, vars) => {
      setJobConfirm(null);
      if (vars.action === "approve") {
        toast.success(`Approved remediation (${job.status})`, {
          action:
            job.status === "succeeded"
              ? {
                  label: "Undo fix",
                  onClick: () => jobActionMutation.mutate({ jobId: job.id, action: "rollback" }),
                }
              : undefined,
        });
      } else if (vars.action === "rollback") {
        toast.success("Rollback completed; resource restored.");
      } else {
        toast.success("Remediation request rejected.");
      }
      void qc.invalidateQueries({ queryKey: queryKeys.remediations });
      void qc.invalidateQueries({ queryKey: ["findings"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
    onError: (err) => {
      setJobConfirm(null);
      toast.error(err instanceof Error ? err.message : "Remediation action failed");
    },
  });

  // Keyboard navigation on rows (J / K / X / Enter / A)
  useEffect(() => {
    if (tab !== "findings") return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (activeFinding || bulkConfirmOpen || jobConfirm) return;
      const target = e.target as HTMLElement | null;
      const tag = target?.tagName?.toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select" || target?.isContentEditable) {
        return;
      }
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (visibleFindings.length === 0) return;

      if (e.key === "j") {
        e.preventDefault();
        setFocusedRowIdx((prev) => Math.min(visibleFindings.length - 1, Math.max(0, prev + 1)));
      } else if (e.key === "k") {
        e.preventDefault();
        setFocusedRowIdx((prev) => Math.max(0, prev - 1));
      } else if (e.key === "Enter" || e.key === "a") {
        if (focusedRowIdx >= 0 && focusedRowIdx < visibleFindings.length) {
          e.preventDefault();
          setActiveFinding(visibleFindings[focusedRowIdx]);
        }
      } else if (e.key === "x" && canAct) {
        if (focusedRowIdx >= 0 && focusedRowIdx < visibleFindings.length) {
          e.preventDefault();
          const id = visibleFindings[focusedRowIdx].id;
          setSelectedIds((prev) => {
            const next = new Set(prev);
            if (next.has(id)) next.delete(id);
            else next.add(id);
            return next;
          });
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [tab, visibleFindings, focusedRowIdx, activeFinding, bulkConfirmOpen, jobConfirm, canAct]);

  const useVirtual = visibleFindings.length > 40;
  const rowVirtualizer = useVirtualizer({
    count: useVirtual ? visibleFindings.length : 0,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => (density === "dense" ? 44 : 56),
    overscan: 8,
  });

  const switchTab = (next: ActiveTab) => {
    setTab(next);
    const params = new URLSearchParams(searchParams);
    if (next === "approvals") params.set("tab", "approvals");
    else params.delete("tab");
    setSearchParams(params, { replace: true });
  };

  const applySavedView = (view: "all_open" | "high_impact" | "remediated" | "ignored") => {
    setOffset(0);
    setTypeFilter("");
    setRiskFilter("");
    if (view === "all_open") {
      setStatusFilter("open");
      setMinSavings(0);
      updateUrlFilter({ status: "open", type: null, risk: null, view: null });
    } else if (view === "high_impact") {
      setStatusFilter("open");
      setMinSavings(50);
      updateUrlFilter({ status: "open", type: null, risk: null, view: "high_impact" });
    } else if (view === "remediated") {
      setStatusFilter("remediated");
      setMinSavings(0);
      updateUrlFilter({ status: "remediated", type: null, risk: null, view: null });
    } else {
      setStatusFilter("ignored");
      setMinSavings(0);
      updateUrlFilter({ status: "ignored", type: null, risk: null, view: null });
    }
  };

  const toggleExtraCol = (col: ExtraColumn) => {
    setExtraCols((prev) => {
      const next = new Set(prev);
      if (next.has(col)) next.delete(col);
      else next.add(col);
      return next;
    });
  };

  const handleExportCsv = () => {
    exportToCsv(
      "costguard-findings.csv",
      ["Resource ID", "Issue", "Type", "Region", "Savings $/mo", "Risk", "Status", "Account"],
      visibleFindings.map((f) => [
        f.resource_id,
        formatPlainIssue(f),
        f.resource_type,
        f.region,
        Number(f.estimated_monthly_savings_usd).toFixed(2),
        f.risk_level,
        f.status,
        accountById.get(f.aws_account_id)?.name ?? f.aws_account_id,
      ]),
    );
  };

  const allSelected =
    visibleFindings.length > 0 && visibleFindings.every((f) => selectedIds.has(f.id));
  const hasDemoAccount = accounts.some((a) => a.name.includes("(Demo data)"));

  return (
    <div className="space-y-5">
      {/* Header + 1 secondary utility action */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="cg-page-title text-foreground">Findings</h1>
            {hasDemoAccount && <DemoDataLabel />}
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Click any finding to inspect evidence, preview dry run, and approve or ignore.
          </p>
        </div>

        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={handleExportCsv}
          disabled={visibleFindings.length === 0}
        >
          <Download className="h-4 w-4" aria-hidden="true" />
          Export CSV
        </Button>
      </div>

      {/* Top Navigation Tabs within Findings */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-2">
        <div className="flex items-center gap-1" role="tablist" aria-label="Findings views">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "findings"}
            onClick={() => switchTab("findings")}
            className={`px-3 py-1.5 text-sm font-medium rounded-[var(--radius-md)] transition-colors cursor-pointer ${
              tab === "findings"
                ? "bg-muted text-foreground"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            All Findings
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "approvals"}
            onClick={() => switchTab("approvals")}
            className={`inline-flex items-center gap-2 px-3 py-1.5 text-sm font-medium rounded-[var(--radius-md)] transition-colors cursor-pointer ${
              tab === "approvals"
                ? "bg-muted text-foreground"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            Approvals
            {pendingJobs.length > 0 && (
              <span className="rounded-full bg-warning/20 text-warning px-2 py-0.5 text-xs font-semibold tabular-nums">
                {pendingJobs.length}
              </span>
            )}
          </button>
          <Link
            to="/owners"
            className="px-3 py-1.5 text-sm font-medium rounded-[var(--radius-md)] text-muted-foreground hover:text-foreground transition-colors"
          >
            By Owner
          </Link>
        </div>

        {/* Saved view pills */}
        {tab === "findings" && (
          <div className="flex items-center gap-1.5 flex-wrap">
            {[
              {
                id: "all_open" as const,
                label: "Open",
                active: statusFilter === "open" && minSavings === 0,
              },
              {
                id: "high_impact" as const,
                label: "High impact ($50+)",
                active: statusFilter === "open" && minSavings === 50,
              },
              {
                id: "remediated" as const,
                label: "Fixed",
                active: statusFilter === "remediated",
              },
              {
                id: "ignored" as const,
                label: "Ignored",
                active: statusFilter === "ignored",
              },
            ].map((v) => (
              <button
                key={v.id}
                type="button"
                onClick={() => applySavedView(v.id)}
                aria-pressed={v.active}
                className={`px-2.5 py-1 text-xs font-medium rounded-full border transition-colors cursor-pointer ${
                  v.active
                    ? "border-primary/50 bg-primary/10 text-primary"
                    : "border-border bg-card text-muted-foreground hover:text-foreground"
                }`}
              >
                {v.label}
              </button>
            ))}
          </div>
        )}
      </div>

      {tab === "findings" ? (
        <>
          {/* Filter Bar: Search + 3 core filters + Progressive disclosure triggers */}
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative flex-1 min-w-[200px] max-w-xs">
              <Search
                className="h-3.5 w-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                aria-hidden="true"
              />
              <input
                type="search"
                value={searchText}
                onChange={(e) => {
                  const val = e.target.value;
                  setSearchText(val);
                  updateUrlFilter({ q: val.trim() ? val : null });
                }}
                placeholder="Search ID, region, owner..."
                aria-label="Search findings"
                className="cg-input w-full pl-8 pr-3 py-1.5 text-sm"
              />
            </div>

            <select
              value={statusFilter}
              onChange={(e) => {
                const val = e.target.value;
                setOffset(0);
                setStatusFilter(val);
                setMinSavings(0);
                updateUrlFilter({ status: val, view: null });
              }}
              aria-label="Filter by status"
              className="cg-input px-2.5 py-1.5 text-sm"
            >
              <option value="open">Status: Open</option>
              <option value="remediated">Status: Fixed</option>
              <option value="ignored">Status: Ignored</option>
              <option value="all">Status: All</option>
            </select>

            <select
              value={typeFilter}
              onChange={(e) => {
                const val = e.target.value;
                setOffset(0);
                setTypeFilter(val);
                updateUrlFilter({ type: val || null });
              }}
              aria-label="Filter by resource type"
              className="cg-input px-2.5 py-1.5 text-sm"
            >
              {RESOURCE_TYPE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>

            <select
              value={selectedAccountId}
              onChange={(e) => {
                setOffset(0);
                setSelectedAccountId(e.target.value);
              }}
              aria-label="Filter by AWS account"
              className="cg-input px-2.5 py-1.5 text-sm"
            >
              <option value="">All accounts</option>
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={() => {
                setShowFiltersPanel((v) => !v);
                setShowColumnsPanel(false);
              }}
              aria-expanded={showFiltersPanel}
              className="inline-flex items-center gap-1.5 rounded-[var(--radius-md)] border border-input bg-card px-3 py-1.5 text-xs font-medium text-muted-foreground hover:text-foreground transition-colors cursor-pointer"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
              Filters
            </button>

            <button
              type="button"
              onClick={() => {
                setShowColumnsPanel((v) => !v);
                setShowFiltersPanel(false);
              }}
              aria-expanded={showColumnsPanel}
              className="inline-flex items-center gap-1.5 rounded-[var(--radius-md)] border border-input bg-card px-3 py-1.5 text-xs font-medium text-muted-foreground hover:text-foreground transition-colors cursor-pointer"
            >
              <Columns3 className="h-3.5 w-3.5" aria-hidden="true" />
              Columns
            </button>
          </div>

          {/* Progressive disclosure: Advanced filters */}
          {showFiltersPanel && (
            <div className="cg-card p-3 flex flex-wrap items-center gap-4 text-xs">
              <label className="flex items-center gap-2 text-muted-foreground">
                Risk
                <select
                  value={riskFilter}
                  onChange={(e) => {
                    const val = e.target.value;
                    setOffset(0);
                    setRiskFilter(val);
                    updateUrlFilter({ risk: val || null });
                  }}
                  className="cg-input px-2 py-1 text-xs"
                >
                  <option value="">Any risk</option>
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
              </label>

              <label className="flex items-center gap-2 text-muted-foreground">
                Sort by
                <select
                  value={sortBy}
                  onChange={(e) => {
                    const val = e.target.value;
                    setSortBy(val);
                    updateUrlFilter({ sort: val === "savings_desc" ? null : val });
                  }}
                  className="cg-input px-2 py-1 text-xs"
                >
                  <option value="savings_desc">Highest savings</option>
                  <option value="risk_desc">Highest risk</option>
                  <option value="detected_desc">Most recent</option>
                </select>
              </label>

              <div className="flex items-center gap-2 text-muted-foreground">
                Row density
                <button
                  type="button"
                  onClick={() => setDensity(density === "dense" ? "comfortable" : "dense")}
                  className="rounded-[var(--radius-sm)] border border-input bg-background px-2 py-1 text-foreground hover:border-primary/60 cursor-pointer"
                >
                  {density === "dense" ? "Compact" : "Comfortable"}
                </button>
              </div>
            </div>
          )}

          {/* Progressive disclosure: Column Picker */}
          {showColumnsPanel && (
            <div className="cg-card p-3 flex flex-wrap items-center gap-3 text-xs">
              <span className="text-muted-foreground font-medium">Optional columns:</span>
              {(Object.keys(EXTRA_COLUMN_LABELS) as ExtraColumn[]).map((col) => (
                <label
                  key={col}
                  className="inline-flex items-center gap-1.5 text-foreground cursor-pointer"
                >
                  <input
                    type="checkbox"
                    checked={extraCols.has(col)}
                    onChange={() => toggleExtraCol(col)}
                    className="rounded border-input bg-background text-primary"
                  />
                  {EXTRA_COLUMN_LABELS[col]}
                </label>
              ))}
            </div>
          )}

          {/* Contextual Bulk Action Bar (appears only on row selection) */}
          {canAct && selectedIds.size > 0 && (
            <div
              role="region"
              aria-label="Bulk selection actions"
              className="cg-card p-3 border-primary/40 flex flex-wrap items-center justify-between gap-3"
            >
              <span className="text-sm font-medium text-foreground">
                {selectedIds.size} selected
              </span>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => setBulkConfirmOpen(true)}
                  loading={bulkStatusMutation.isPending}
                >
                  Ignore selected
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() =>
                    bulkStatusMutation.mutate({
                      ids: Array.from(selectedIds),
                      nextStatus: "open",
                    })
                  }
                >
                  Reopen selected
                </Button>
                <button
                  type="button"
                  onClick={() => setSelectedIds(new Set())}
                  className="text-xs text-muted-foreground hover:text-foreground px-2 py-1 cursor-pointer"
                >
                  Clear
                </button>
              </div>
            </div>
          )}

          {/* Main 6-Column Clean Table */}
          {findingsQuery.isLoading ? (
            <TableSkeleton rows={6} />
          ) : findingsQuery.isError ? (
            <NoticeBanner
              tone="error"
              message={
                findingsQuery.error instanceof Error
                  ? findingsQuery.error.message
                  : "Could not load findings. Retry in a moment."
              }
            />
          ) : visibleFindings.length === 0 ? (
            <EmptyState
              title="No matching findings"
              description="Adjust filters or run a new scan from Overview to check connected AWS accounts."
              action={
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setSearchText("");
                    setStatusFilter("open");
                    setTypeFilter("");
                    setRiskFilter("");
                    setMinSavings(0);
                  }}
                >
                  Reset filters
                </Button>
              }
            />
          ) : (
            <section aria-label="Waste findings table" className="cg-card overflow-hidden">
              <div
                ref={scrollRef}
                data-density={density}
                className="cg-table-wrap max-h-[68vh]"
              >
                <table className="cg-table">
                  <thead>
                    <tr>
                      {canAct && (
                        <th className="w-10">
                          <input
                            type="checkbox"
                            aria-label="Select all visible findings"
                            checked={allSelected}
                            onChange={(e) => {
                              if (e.target.checked) {
                                setSelectedIds(new Set(visibleFindings.map((f) => f.id)));
                              } else {
                                setSelectedIds(new Set());
                              }
                            }}
                          />
                        </th>
                      )}
                      <th>Resource</th>
                      <th>Issue</th>
                      {extraCols.has("type") && <th>Type</th>}
                      <th>Region</th>
                      {extraCols.has("tags") && <th>Tags</th>}
                      {extraCols.has("scans") && <th className="text-right">Scans</th>}
                      {extraCols.has("last_seen") && <th>Last seen</th>}
                      <th className="text-right">Savings / mo</th>
                      <th>Risk</th>
                      <th>Status</th>
                      <th className="text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {useVirtual && rowVirtualizer.getVirtualItems().length > 0 && (
                      <tr style={{ height: rowVirtualizer.getVirtualItems()[0].start }}>
                        <td colSpan={12} className="p-0 border-0" />
                      </tr>
                    )}

                    {(useVirtual
                      ? rowVirtualizer.getVirtualItems().map((vi) => ({
                          f: visibleFindings[vi.index],
                          idx: vi.index,
                        }))
                      : visibleFindings.map((f, idx) => ({ f, idx }))
                    ).map(({ f, idx }) => {
                      const linkedJob = jobByFindingId.get(f.id);
                      const isFocused = focusedRowIdx === idx;
                      return (
                        <tr
                          key={f.id}
                          onClick={() => {
                            setFocusedRowIdx(idx);
                            setActiveFinding(f);
                          }}
                          className={`cursor-pointer ${
                            isFocused ? "bg-muted/80 outline outline-1 outline-primary/50" : ""
                          }`}
                        >
                          {canAct && (
                            <td onClick={(e) => e.stopPropagation()}>
                              <input
                                type="checkbox"
                                aria-label={`Select ${f.resource_id}`}
                                checked={selectedIds.has(f.id)}
                                onChange={(e) => {
                                  setSelectedIds((prev) => {
                                    const next = new Set(prev);
                                    if (e.target.checked) next.add(f.id);
                                    else next.delete(f.id);
                                    return next;
                                  });
                                }}
                              />
                            </td>
                          )}

                          <td>
                            <div className="flex items-center gap-1.5 flex-wrap">
                              <span className="font-mono text-xs font-medium text-foreground">
                                {f.resource_id}
                              </span>
                              {f.iac_managed && (
                                <StatusPill
                                  label={formatIacProviderLabel(f.iac_provider)}
                                  tone="sky"
                                />
                              )}
                              <CopyButton value={f.resource_id} label="Copy resource ID" />
                            </div>
                          </td>

                          <td className="max-w-xs">
                            <span className="text-sm text-foreground line-clamp-1">
                              {formatPlainIssue(f)}
                            </span>
                          </td>

                          {extraCols.has("type") && (
                            <td className="text-xs text-muted-foreground">{f.resource_type}</td>
                          )}

                          <td className="text-xs text-muted-foreground whitespace-nowrap">
                            {f.region}
                          </td>

                          {extraCols.has("tags") && (
                            <td className="text-xs text-muted-foreground max-w-[160px] truncate">
                              {f.tags && Object.keys(f.tags).length > 0
                                ? Object.entries(f.tags)
                                    .slice(0, 2)
                                    .map(([k, v]) => `${k}=${v}`)
                                    .join(", ")
                                : "None"}
                            </td>
                          )}

                          {extraCols.has("scans") && (
                            <td className="text-right tabular-nums text-xs text-muted-foreground">
                              {f.consecutive_scans}
                            </td>
                          )}

                          {extraCols.has("last_seen") && (
                            <td className="text-xs text-muted-foreground whitespace-nowrap">
                              <RelativeTime value={f.last_seen_at} />
                            </td>
                          )}

                          <td className="text-right font-semibold text-primary tabular-nums whitespace-nowrap">
                            ${Number(f.estimated_monthly_savings_usd).toFixed(2)}
                          </td>

                          <td>
                            <StatusPill label={f.risk_level} tone={riskLevelTone(f.risk_level)} />
                          </td>

                          <td>
                            <StatusPill
                              label={
                                linkedJob?.status === "pending_approval"
                                  ? "pending approval"
                                  : f.status
                              }
                              tone={
                                linkedJob?.status === "pending_approval"
                                  ? "amber"
                                  : statusTone(f.status)
                              }
                            />
                          </td>

                          <td
                            className="text-right whitespace-nowrap"
                            onClick={(e) => e.stopPropagation()}
                          >
                            <div className="inline-flex items-center gap-1 relative" data-row-menu="">
                              <Button
                                type="button"
                                variant="secondary"
                                size="sm"
                                onClick={() => setActiveFinding(f)}
                              >
                                {canAct ? "Review" : "View"}
                              </Button>

                              <button
                                type="button"
                                aria-label={`More actions for ${f.resource_id}`}
                                aria-expanded={openMenuId === f.id}
                                onClick={() =>
                                  setOpenMenuId((cur) => (cur === f.id ? null : f.id))
                                }
                                className="inline-flex h-8 w-8 items-center justify-center rounded-[var(--radius-sm)] border border-transparent text-muted-foreground hover:border-border hover:text-foreground cursor-pointer"
                              >
                                <MoreHorizontal className="h-4 w-4" aria-hidden="true" />
                              </button>

                              {openMenuId === f.id && (
                                <div className="absolute right-0 top-9 z-20 w-44 rounded-[var(--radius-md)] border border-border bg-popover p-1 text-left shadow-lg">
                                  <Link
                                    to={`/findings/${f.id}`}
                                    className="block rounded-[var(--radius-sm)] px-2.5 py-1.5 text-xs text-foreground hover:bg-muted"
                                  >
                                    Open full page
                                  </Link>
                                  {canAct && f.status === "open" && (
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setOpenMenuId(null);
                                        statusMutation.mutate({
                                          finding: f,
                                          nextStatus: "ignored",
                                        });
                                      }}
                                      className="w-full text-left rounded-[var(--radius-sm)] px-2.5 py-1.5 text-xs text-foreground hover:bg-muted cursor-pointer"
                                    >
                                      Ignore finding
                                    </button>
                                  )}
                                  {canAct && f.status === "ignored" && (
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setOpenMenuId(null);
                                        statusMutation.mutate({
                                          finding: f,
                                          nextStatus: "open",
                                        });
                                      }}
                                      className="w-full text-left rounded-[var(--radius-sm)] px-2.5 py-1.5 text-xs text-foreground hover:bg-muted cursor-pointer"
                                    >
                                      Reopen finding
                                    </button>
                                  )}
                                </div>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}

                    {useVirtual && rowVirtualizer.getVirtualItems().length > 0 && (
                      <tr
                        style={{
                          height:
                            rowVirtualizer.getTotalSize() -
                            rowVirtualizer.getVirtualItems()[
                              rowVirtualizer.getVirtualItems().length - 1
                            ].end,
                        }}
                      >
                        <td colSpan={12} className="p-0 border-0" />
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>

              {/* Pagination footer */}
              {totalFindings > PAGE_LIMIT && (
                <div className="flex items-center justify-between border-t border-border px-4 py-2.5 text-xs text-muted-foreground">
                  <span>
                    Showing {offset + 1}–{Math.min(offset + PAGE_LIMIT, totalFindings)} of{" "}
                    {totalFindings}
                  </span>
                  <div className="flex items-center gap-2">
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      disabled={offset === 0}
                      onClick={() => setOffset(Math.max(0, offset - PAGE_LIMIT))}
                    >
                      Previous
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      disabled={offset + PAGE_LIMIT >= totalFindings}
                      onClick={() => setOffset(offset + PAGE_LIMIT)}
                    >
                      Next
                    </Button>
                  </div>
                </div>
              )}
            </section>
          )}
        </>
      ) : (
        /* Approvals & Remediation History Queue */
        <section className="space-y-4">
          {jobsQuery.isLoading ? (
            <TableSkeleton rows={4} />
          ) : jobs.length === 0 ? (
            <EmptyState
              title="No remediation requests yet"
              description="Review an open finding and choose Approve & fix to queue a safe action."
              action={
                <Button type="button" variant="secondary" size="sm" onClick={() => switchTab("findings")}>
                  View open findings
                </Button>
              }
            />
          ) : (
            <div className="cg-card overflow-hidden">
              <div data-density={density} className="cg-table-wrap">
                <table className="cg-table">
                  <thead>
                    <tr>
                      <th>Action</th>
                      <th>Requested</th>
                      <th className="text-right">Savings / mo</th>
                      <th>Status</th>
                      <th className="text-right">Decision</th>
                    </tr>
                  </thead>
                  <tbody>
                    {jobs.map((job) => {
                      const linkedFinding = findingById.get(job.finding_id);
                      const savingsLabel = linkedFinding
                        ? `$${Number(linkedFinding.estimated_monthly_savings_usd).toFixed(2)}`
                        : "—";
                      return (
                        <tr key={job.id} className={job.status === "failed" ? "bg-destructive/5" : ""}>
                          <td>
                            <Link
                              to={`/findings/${job.finding_id}`}
                              className="font-mono text-xs font-medium text-foreground hover:text-primary"
                            >
                              {job.action_type}
                            </Link>
                            {job.error_message && (
                              <p className="mt-0.5 text-xs text-destructive">{job.error_message}</p>
                            )}
                          </td>
                          <td className="text-xs text-muted-foreground whitespace-nowrap">
                            <RelativeTime value={job.created_at} />
                          </td>
                          <td className="text-right font-semibold text-primary tabular-nums">
                            {savingsLabel}
                          </td>
                          <td>
                            <StatusPill label={job.status} tone={statusTone(job.status)} />
                          </td>
                          <td className="text-right whitespace-nowrap">
                            {canAct && job.status === "pending_approval" && (
                              <div className="inline-flex items-center gap-1.5">
                                <Button
                                  type="button"
                                  variant="primary"
                                  size="sm"
                                  onClick={() => setJobConfirm({ job, action: "approve" })}
                                >
                                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                                  Approve
                                </Button>
                                <Button
                                  type="button"
                                  variant="secondary"
                                  size="sm"
                                  onClick={() => setJobConfirm({ job, action: "reject" })}
                                >
                                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                                  Reject
                                </Button>
                              </div>
                            )}
                            {canAct && job.status === "succeeded" && (
                              <Button
                                type="button"
                                variant="secondary"
                                size="sm"
                                onClick={() => setJobConfirm({ job, action: "rollback" })}
                              >
                                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                                Undo fix
                              </Button>
                            )}
                            {(!canAct ||
                              (job.status !== "pending_approval" && job.status !== "succeeded")) && (
                              <Link
                                to={`/findings/${job.finding_id}`}
                                className="text-xs font-medium text-muted-foreground hover:text-foreground"
                              >
                                Details
                              </Link>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </section>
      )}

      {/* Slide-over Review Drawer */}
      <FindingDrawer finding={activeFinding} onClose={() => setActiveFinding(null)} />

      {/* Bulk Ignore Confirmation */}
      <ConfirmDialog
        open={bulkConfirmOpen}
        title={`Ignore ${selectedIds.size} finding(s)?`}
        description="Ignored findings leave your open waste list and can be reopened anytime from the Ignored view."
        confirmLabel="Ignore findings"
        confirmVariant="primary"
        loading={bulkStatusMutation.isPending}
        onClose={() => setBulkConfirmOpen(false)}
        onConfirm={() =>
          bulkStatusMutation.mutate({
            ids: Array.from(selectedIds),
            nextStatus: "ignored",
          })
        }
      />

      {/* Remediation Job Confirmation */}
      <ConfirmDialog
        open={Boolean(jobConfirm)}
        title={
          jobConfirm?.action === "approve"
            ? `Approve ${jobConfirm.job.action_type}?`
            : jobConfirm?.action === "rollback"
              ? `Undo ${jobConfirm.job.action_type}?`
              : "Reject remediation request?"
        }
        description={
          jobConfirm?.action === "approve"
            ? `Executes ${jobConfirm.job.action_type}. Snapshots are created automatically when required for rollback.`
            : jobConfirm?.action === "rollback"
              ? "Restores the previous resource state using the stored backup metadata."
              : "Cancels this queued remediation request."
        }
        confirmLabel={
          jobConfirm?.action === "approve"
            ? "Approve & execute"
            : jobConfirm?.action === "rollback"
              ? "Undo & restore"
              : "Reject request"
        }
        confirmVariant={jobConfirm?.action === "approve" ? "danger" : "primary"}
        loading={jobActionMutation.isPending}
        onClose={() => setJobConfirm(null)}
        onConfirm={() => {
          if (jobConfirm) {
            jobActionMutation.mutate({
              jobId: jobConfirm.job.id,
              action: jobConfirm.action,
            });
          }
        }}
      />
    </div>
  );
}
