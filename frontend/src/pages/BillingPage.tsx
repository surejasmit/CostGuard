import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, CreditCard, ExternalLink, LifeBuoy, Lock, Mail, RefreshCw, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { SettingsShell } from "../components/SettingsShell";
import { ConfirmDialog, NoticeBanner, StatusPill } from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { useBilling } from "../hooks/useBilling";
import { apiRequest } from "../lib/api";
import { formatExactTime } from "../lib/format";
import { queryKeys } from "../lib/queryClient";
import type {
  BillingCurrency,
  BillingCycle,
  BillingPlanCatalogItem,
  BillingPlanTier,
  BillingSupportCategory,
  BillingSupportQueryItem,
  CancelSubscriptionResponse,
  CreateSubscriptionResponse,
  SyncSubscriptionResponse,
  VerifyPaymentResponse,
} from "../types/api";

interface RazorpayCheckoutSuccess {
  razorpay_payment_id: string;
  razorpay_subscription_id: string;
  razorpay_signature: string;
}

interface RazorpayInstance {
  open: () => void;
  on: (event: string, cb: (payload: { error?: { description?: string } }) => void) => void;
}

interface RazorpayConstructor {
  new (options: Record<string, unknown>): RazorpayInstance;
}

declare global {
  interface Window {
    Razorpay?: RazorpayConstructor;
  }
}

let checkoutScriptPromise: Promise<RazorpayConstructor> | null = null;

function loadRazorpayCheckout(): Promise<RazorpayConstructor> {
  if (typeof window !== "undefined" && window.Razorpay) {
    return Promise.resolve(window.Razorpay);
  }
  if (checkoutScriptPromise) return checkoutScriptPromise;

  checkoutScriptPromise = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.async = true;
    script.onload = () => {
      if (window.Razorpay) {
        resolve(window.Razorpay);
      } else {
        checkoutScriptPromise = null;
        reject(new Error("Razorpay Checkout initialized without constructor."));
      }
    };
    script.onerror = () => {
      checkoutScriptPromise = null;
      reject(new Error("Unable to load Razorpay Checkout script. Check network access."));
    };
    document.body.appendChild(script);
  });
  return checkoutScriptPromise;
}

function getRazorpayThemeColor(): string | undefined {
  if (typeof document === "undefined") return undefined;
  const raw = getComputedStyle(document.documentElement).getPropertyValue("--primary").trim();
  return raw.startsWith("#") ? raw : undefined;
}

function formatMoney(amount: number, currency: BillingCurrency): string {
  return new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en-US", {
    style: "currency",
    currency,
    maximumFractionDigits: 0,
  }).format(amount);
}

function statusPillTone(status: string): "lime" | "amber" | "rose" | "neutral" {
  if (status === "active") return "lime";
  if (status === "cancelled" || status === "pending") return "amber";
  if (status === "halted" || status === "expired") return "rose";
  return "neutral";
}

function statusLabel(status: string): string {
  const map: Record<string, string> = {
    free: "Free tier",
    created: "Checkout pending",
    active: "Active",
    pending: "Payment retrying",
    halted: "Paused (payment failed)",
    cancelled: "Cancelled (ends at cycle end)",
    completed: "Completed",
    expired: "Expired",
  };
  return map[status] ?? status;
}

function queryStatusTone(status: string): "lime" | "amber" | "rose" | "neutral" {
  if (status === "resolved") return "lime";
  if (status === "open" || status === "in_review") return "amber";
  return "neutral";
}

function queryStatusLabel(status: string): string {
  const map: Record<string, string> = {
    open: "Open",
    in_review: "In review",
    resolved: "Resolved",
  };
  return map[status] ?? status;
}

function emailDeliveryTone(status: string): "lime" | "amber" | "rose" | "neutral" {
  if (status === "sent") return "lime";
  if (status === "failed") return "rose";
  return "neutral";
}

function emailDeliveryLabel(status: string, supportEmail: string): string {
  if (status === "sent") return `Emailed to ${supportEmail}`;
  if (status === "failed") return "Email failed (ticket saved)";
  if (status === "queued") return "Queued";
  return "Saved";
}

const SUPPORT_CATEGORIES: Array<{ value: BillingSupportCategory; label: string }> = [
  { value: "payment_failed", label: "Payment failed or pending" },
  { value: "plan_not_unlocked", label: "Paid, but plan features not unlocked" },
  { value: "double_charge", label: "Duplicate or unexpected charge" },
  { value: "invoice_refund", label: "Invoice or refund request" },
  { value: "other", label: "Other billing question" },
];

const PLAN_BULLETS: Record<BillingPlanTier, readonly string[]> = {
  starter: [
    "1 connected AWS account (sample data never counts)",
    "All 11 checks across enabled AWS regions",
    "Owner attribution, dry-run preview & 30-day audit log",
  ],
  growth: [
    "Up to 10 connected AWS accounts",
    "Daily/weekly scheduled scans & Slack alerts",
    "Approval queue, guarded AUTO mode & EBS rollback",
  ],
  team: [
    "Unlimited AWS accounts",
    "Owner-scoped policy blast caps & weekly digests",
    "Cost Explorer variance sync & Admin/Viewer roles",
  ],
};

export function BillingPage() {
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();

  const urlPlanRaw = searchParams.get("plan");
  const urlCycleRaw = searchParams.get("cycle");
  const urlCurrencyRaw = searchParams.get("currency");
  const wantsAutoCheckout = searchParams.get("checkout") === "1";

  const [currency, setCurrency] = useState<BillingCurrency>(
    urlCurrencyRaw === "USD" ? "USD" : "INR",
  );
  const [cycle, setCycle] = useState<BillingCycle>(
    urlCycleRaw === "monthly" ? "monthly" : "annual",
  );
  const [processingMsg, setProcessingMsg] = useState<string | null>(null);
  const [cancelConfirmOpen, setCancelConfirmOpen] = useState(false);
  const [launchingPlan, setLaunchingPlan] = useState<BillingPlanTier | null>(null);
  const autoLaunchedRef = useRef(false);
  const [supportCategory, setSupportCategory] = useState<BillingSupportCategory>("payment_failed");
  const [supportPaymentId, setSupportPaymentId] = useState("");
  const [supportSubject, setSupportSubject] = useState("");
  const [supportMessage, setSupportMessage] = useState("");

  const billingQuery = useBilling();
  const billing = billingQuery.data;
  const supportEmail = billing?.support_email || "support@saveyourcred.com";

  const supportQueriesQuery = useQuery({
    queryKey: queryKeys.billingSupportQueries,
    queryFn: ({ signal }) =>
      apiRequest<BillingSupportQueryItem[]>("/billing/support-queries", { signal }),
    staleTime: 15_000,
  });

  const syncMutation = useMutation({
    mutationFn: () =>
      apiRequest<SyncSubscriptionResponse>("/billing/sync", {
        method: "POST",
      }),
    onSuccess: (res) => {
      if (res.unlocked) {
        setProcessingMsg(null);
        toast.success(res.message);
        void qc.invalidateQueries();
      } else {
        toast.info(res.message);
        void billingQuery.refetch();
      }
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Unable to sync payment status");
    },
  });

  const supportMutation = useMutation({
    mutationFn: (payload: {
      category: BillingSupportCategory;
      subject: string;
      message: string;
      razorpay_payment_id?: string;
    }) =>
      apiRequest<BillingSupportQueryItem>("/billing/support-queries", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (created) => {
      setSupportSubject("");
      setSupportMessage("");
      setSupportPaymentId("");
      toast.success(
        created.email_delivery_status === "sent"
          ? `Query #${created.id.slice(0, 8)} sent to ${created.support_email}`
          : `Query #${created.id.slice(0, 8)} saved with status "${created.status}"`,
      );
      void qc.invalidateQueries({ queryKey: queryKeys.billingSupportQueries });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Unable to submit support query");
    },
  });

  // Poll briefly after browser payment handler succeeds; fall back to direct Razorpay sync if webhook lags
  useEffect(() => {
    if (!processingMsg) return;
    let ticks = 0;
    const timer = window.setInterval(() => {
      ticks += 1;
      void billingQuery.refetch().then((res) => {
        if (res.data?.subscription_status === "active" && res.data.effective_plan !== "starter") {
          setProcessingMsg(null);
          toast.success(`${res.data.plan_label} plan unlocked`);
          void qc.invalidateQueries();
        } else if (ticks === 4 || ticks === 10) {
          void apiRequest<SyncSubscriptionResponse>("/billing/sync", { method: "POST" })
            .then((syncRes) => {
              if (syncRes.unlocked) {
                setProcessingMsg(null);
                toast.success(syncRes.message);
                void qc.invalidateQueries();
              }
            })
            .catch(() => undefined);
        }
      });
    }, 2500);
    const stopAfter = window.setTimeout(() => {
      window.clearInterval(timer);
      setProcessingMsg(
        "Confirmation is delayed from Razorpay. Your payment is safe — click Verify with Razorpay now or refresh shortly.",
      );
    }, 45_000);
    return () => {
      window.clearInterval(timer);
      window.clearTimeout(stopAfter);
    };
  }, [processingMsg, billingQuery, qc]);

  const verifyMutation = useMutation({
    mutationFn: (payload: RazorpayCheckoutSuccess) =>
      apiRequest<VerifyPaymentResponse>("/billing/verify", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (res) => {
      setProcessingMsg(res.message);
      toast.success("Payment received. Waiting for Razorpay confirmation webhook...");
      void billingQuery.refetch();
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Payment verification failed");
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () =>
      apiRequest<CancelSubscriptionResponse>("/billing/cancel", {
        method: "POST",
      }),
    onSuccess: (res) => {
      setCancelConfirmOpen(false);
      toast.success(res.message);
      void qc.invalidateQueries({ queryKey: queryKeys.billing });
    },
    onError: (err) => {
      setCancelConfirmOpen(false);
      toast.error(err instanceof Error ? err.message : "Unable to cancel subscription");
    },
  });

  const startCheckout = useCallback(
    async (planTier: "growth" | "team", chosenCycle: BillingCycle, chosenCurrency: BillingCurrency) => {
      if (launchingPlan) return;
      setLaunchingPlan(planTier);
      try {
        const sub = await apiRequest<CreateSubscriptionResponse>("/billing/subscriptions", {
          method: "POST",
          body: JSON.stringify({
            plan: planTier,
            billing_cycle: chosenCycle,
            currency: chosenCurrency,
          }),
        });
        const RazorpayCtor = await loadRazorpayCheckout();
        const themeColor = getRazorpayThemeColor();
        const instance = new RazorpayCtor({
          key: sub.key_id,
          subscription_id: sub.subscription_id,
          name: "Cloudora",
          description: sub.description,
          prefill: {
            name: sub.customer_name,
            email: sub.customer_email,
          },
          notes: {
            plan: sub.plan,
            billing_cycle: sub.billing_cycle,
            currency: sub.currency,
          },
          ...(themeColor ? { theme: { color: themeColor } } : {}),
          handler: (response: RazorpayCheckoutSuccess) => {
            verifyMutation.mutate(response);
          },
          modal: {
            ondismiss: () => {
              toast.info("Checkout closed. Plan features only unlock after confirmed payment.");
            },
          },
        });
        instance.on("payment.failed", (evt) => {
          toast.error(evt.error?.description || "Card/payment attempt failed.");
        });
        instance.open();
      } catch (err) {
        toast.error(err instanceof Error ? err.message : "Unable to start Razorpay checkout");
      } finally {
        setLaunchingPlan(null);
      }
    },
    [launchingPlan, verifyMutation],
  );

  // If user arrived directly from /pricing?plan=growth&cycle=annual&currency=INR&checkout=1
  useEffect(() => {
    if (
      autoLaunchedRef.current ||
      !wantsAutoCheckout ||
      !billing ||
      !billing.is_owner ||
      !billing.razorpay_configured
    ) {
      return;
    }
    if (urlPlanRaw !== "growth" && urlPlanRaw !== "team") return;
    const item = billing.plans.find((p) => p.plan === urlPlanRaw);
    const configuredForCurrency =
      currency === "USD" ? item?.usd_configured : item?.inr_configured;
    if (!configuredForCurrency) return;

    autoLaunchedRef.current = true;
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.delete("checkout");
        return next;
      },
      { replace: true },
    );
    void startCheckout(urlPlanRaw, cycle, currency);
  }, [wantsAutoCheckout, urlPlanRaw, billing, currency, cycle, setSearchParams, startCheckout]);

  const activeCatalogItem = useMemo<BillingPlanCatalogItem | undefined>(() => {
    if (!billing) return undefined;
    return billing.plans.find((p) => p.plan === billing.effective_plan);
  }, [billing]);

  const canCancel = Boolean(
    billing &&
      billing.is_owner &&
      billing.razorpay_subscription_id &&
      ["active", "authenticated", "pending"].includes(billing.subscription_status),
  );

  return (
    <SettingsShell
      title="Settings"
      description="Manage your Cloudora subscription, connected AWS account quota, and Razorpay billing."
    >
      {billingQuery.isError && (
        <NoticeBanner
          tone="error"
          message={
            billingQuery.error instanceof Error
              ? billingQuery.error.message
              : "Could not load billing status."
          }
        />
      )}

      {processingMsg && (
        <div
          role="status"
          className="cg-card border-primary/50 bg-accent/40 p-4 flex flex-wrap items-center justify-between gap-3 text-sm"
        >
          <div>
            <div className="font-semibold text-foreground">Activating your plan</div>
            <p className="text-xs text-muted-foreground mt-0.5">{processingMsg}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {billing?.is_owner && (
              <Button
                type="button"
                variant="primary"
                size="sm"
                loading={syncMutation.isPending}
                loadingText="Checking Razorpay..."
                onClick={() => syncMutation.mutate()}
              >
                Verify with Razorpay now
              </Button>
            )}
            <Button type="button" variant="secondary" size="sm" onClick={() => void billingQuery.refetch()}>
              Refresh status
            </Button>
          </div>
        </div>
      )}

      {billing && billing.subscription_status === "pending" && billing.effective_plan !== "starter" && billing.grace_period_ends_at && (
        <div
          role="status"
          className="cg-card border-warning/50 bg-warning/10 p-4 text-xs text-foreground"
        >
          Renewal payment failed — Razorpay is retrying. Your{" "}
          <span className="font-semibold">{billing.plan_label}</span> access stays active during
          the 3-day grace period until{" "}
          <span className="font-mono">{formatExactTime(billing.grace_period_ends_at)}</span>.
        </div>
      )}

      {billing &&
        ((billing.subscription_status === "pending" && billing.effective_plan === "starter") ||
          billing.subscription_status === "halted") && (
          <NoticeBanner
            tone="error"
            message="Your subscription payment failed or is halted. Paid automation and new remediation requests are paused on Starter limits until a charge succeeds (earlier remediations can still be rolled back)."
          />
        )}

      {billing && !billing.razorpay_configured && (
        <div className="cg-card border-warning/40 p-4 text-xs text-warning">
          {billing.test_mode_only ? (
            <>
              Razorpay Test Mode keys are missing (or live keys were supplied while{" "}
              <code className="font-mono">RAZORPAY_TEST_MODE_ONLY=true</code>). Set{" "}
              <code className="font-mono">RAZORPAY_KEY_ID</code>,{" "}
              <code className="font-mono">RAZORPAY_KEY_SECRET</code>,{" "}
              <code className="font-mono">RAZORPAY_WEBHOOK_SECRET</code>, and set{" "}
              <code className="font-mono">RAZORPAY_TEST_MODE_ONLY=false</code> for Live keys.
            </>
          ) : (
            <>
              Razorpay Live keys are not configured on the backend yet. Add{" "}
              <code className="font-mono">RAZORPAY_KEY_ID</code> ({" "}
              <code className="font-mono">rzp_live_*</code>),{" "}
              <code className="font-mono">RAZORPAY_KEY_SECRET</code>,{" "}
              <code className="font-mono">RAZORPAY_WEBHOOK_SECRET</code>, and Plan IDs in backend
              environment variables.
            </>
          )}
        </div>
      )}

      {/* Current Plan Summary */}
      <section className="cg-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
          <div>
            <h2 className="text-sm font-semibold text-foreground">Current plan</h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              Features unlock strictly after verified Razorpay webhook confirmation
              {billing?.test_mode_only ? " (Test Mode active)" : ""}.
            </p>
          </div>
          {billing && (
            <div className="flex items-center gap-2">
              <StatusPill label={billing.plan_label} tone="lime" />
              <StatusPill
                label={statusLabel(billing.subscription_status)}
                tone={statusPillTone(billing.subscription_status)}
              />
            </div>
          )}
        </div>

        {billingQuery.isError ? (
          <div className="space-y-3">
            <NoticeBanner
              tone="error"
              message={
                billingQuery.error instanceof Error
                  ? `Could not load subscription plans: ${billingQuery.error.message}`
                  : "Could not load subscription plans right now."
              }
            />
            <Button
              type="button"
              variant="secondary"
              size="sm"
              icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => void billingQuery.refetch()}
            >
              Retry loading billing
            </Button>
          </div>
        ) : billingQuery.isLoading || !billing ? (
          <div className="h-24 rounded-[var(--radius-sm)] cg-skeleton-shimmer" />
        ) : (
          <>
            <dl className="grid grid-cols-1 gap-4 sm:grid-cols-3 text-sm">
              <div>
                <dt className="text-xs text-muted-foreground">Active tier</dt>
                <dd className="mt-1 font-semibold text-foreground tabular-nums">
                  {billing.plan_label}
                  {billing.effective_plan !== "starter" && activeCatalogItem
                    ? ` (${formatMoney(
                        currency === "USD"
                          ? billing.billing_cycle === "annual"
                            ? activeCatalogItem.annual_usd_per_month
                            : activeCatalogItem.monthly_usd
                          : billing.billing_cycle === "annual"
                            ? activeCatalogItem.annual_inr_per_month
                            : activeCatalogItem.monthly_inr,
                        currency,
                      )}/mo)`
                    : " (Free)"}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-muted-foreground">
                  {billing.subscription_status === "cancelled"
                    ? "Paid access valid until"
                    : "Next charge date"}
                </dt>
                <dd className="mt-1 font-medium text-foreground tabular-nums">
                  {billing.current_period_end
                    ? formatExactTime(billing.current_period_end)
                    : "No upcoming charge"}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-muted-foreground">AWS account credits used</dt>
                <dd className="mt-1 font-medium text-foreground tabular-nums">
                  {billing.accounts_used} /{" "}
                  {billing.account_limit === null ? "Unlimited" : billing.account_limit}
                  <span className="text-xs text-muted-foreground">
                    {" "}
                    (persists on disconnect · sample excluded)
                  </span>
                </dd>
              </div>
            </dl>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-border text-xs">
              <div className="flex flex-wrap items-center gap-4">
                {!billing.is_owner ? (
                  <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                    <Lock className="h-3.5 w-3.5" aria-hidden="true" />
                    Only the organization Owner can start, change, or cancel subscriptions.
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                    <ShieldCheck className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    Upgrading cancels any active previous subscription automatically.
                  </span>
                )}
                <Link to="/pricing" className="text-primary hover:underline font-medium inline-flex items-center gap-1">
                  Compare full feature matrix
                  <ExternalLink className="h-3 w-3" aria-hidden="true" />
                </Link>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {billing.is_owner &&
                  billing.razorpay_subscription_id &&
                  billing.subscription_status !== "active" && (
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      loading={syncMutation.isPending}
                      loadingText="Checking..."
                      icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
                      onClick={() => syncMutation.mutate()}
                    >
                      Sync payment status
                    </Button>
                  )}
                {canCancel && (
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={() => setCancelConfirmOpen(true)}
                  >
                    Cancel subscription
                  </Button>
                )}
              </div>
            </div>
          </>
        )}
      </section>

      {/* Plan Selection & Checkout */}
      {billing && (
        <section className="cg-card p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
            <div>
              <h2 className="text-sm font-semibold text-foreground">Available plans</h2>
              <p className="text-xs text-muted-foreground mt-0.5">
                Pay in INR (UPI, Netbanking, Cards) or switch to USD for international cards.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div
                role="group"
                aria-label="Currency selector"
                className="inline-flex items-center rounded-full border border-border bg-background p-0.5 text-xs font-medium"
              >
                {(["INR", "USD"] as const).map((code) => (
                  <button
                    key={code}
                    type="button"
                    onClick={() => setCurrency(code)}
                    className={`rounded-full px-3 py-1 transition-colors cursor-pointer ${
                      currency === code
                        ? "bg-primary text-primary-foreground font-semibold"
                        : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    {code === "INR" ? "INR (₹)" : "USD ($)"}
                  </button>
                ))}
              </div>

              <div
                role="group"
                aria-label="Billing cycle selector"
                className="inline-flex items-center rounded-full border border-border bg-background p-0.5 text-xs font-medium"
              >
                {(["monthly", "annual"] as const).map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setCycle(c)}
                    className={`rounded-full px-3 py-1 transition-colors cursor-pointer ${
                      cycle === c
                        ? "bg-muted text-foreground font-semibold"
                        : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    {c === "annual" ? "Annual (-20%)" : "Monthly"}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            {billing.plans.map((plan) => {
              const isCurrent = billing.effective_plan === plan.plan;
              const isHighlighted = urlPlanRaw === plan.plan && !isCurrent;
              const price =
                currency === "USD"
                  ? cycle === "annual"
                    ? plan.annual_usd_per_month
                    : plan.monthly_usd
                  : cycle === "annual"
                    ? plan.annual_inr_per_month
                    : plan.monthly_inr;
              const currencyConfigured =
                currency === "USD" ? plan.usd_configured : plan.inr_configured;

              return (
                <article
                  key={plan.plan}
                  className={`rounded-[var(--radius)] border p-4 flex flex-col justify-between space-y-4 ${
                    isCurrent || isHighlighted
                      ? "border-primary bg-background"
                      : "border-border bg-background/60"
                  }`}
                >
                  <div className="space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-sm font-semibold text-foreground">{plan.label}</h3>
                      {isCurrent && <StatusPill label="Current" tone="lime" />}
                    </div>

                    <div className="flex items-baseline gap-1.5">
                      <span className="text-2xl font-bold text-foreground tabular-nums">
                        {formatMoney(price, currency)}
                      </span>
                      <span className="text-xs text-muted-foreground">/ mo</span>
                    </div>

                    {plan.plan !== "starter" && cycle === "annual" && (
                      <p className="text-[11px] text-muted-foreground">
                        Billed annually (
                        {formatMoney(
                          currency === "USD" ? plan.annual_usd_total : plan.annual_inr_total,
                          currency,
                        )}{" "}
                        / yr)
                      </p>
                    )}

                    <ul className="space-y-2 text-xs text-muted-foreground pt-1">
                      {(plan.bullets?.length ? plan.bullets : PLAN_BULLETS[plan.plan]).map((b) => (
                        <li key={b} className="flex items-start gap-2">
                          <Check className="h-3.5 w-3.5 text-primary shrink-0 mt-0.5" aria-hidden="true" />
                          <span>{b}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <div className="pt-3 border-t border-border">
                    {plan.plan === "starter" ? (
                      <span className="block text-center text-xs text-muted-foreground py-2">
                        {isCurrent ? "Active base plan" : "Cancel paid plan to return to Starter"}
                      </span>
                    ) : (
                      <Button
                        type="button"
                        variant={isCurrent ? "secondary" : "primary"}
                        size="sm"
                        className="w-full"
                        disabled={
                          isCurrent ||
                          !billing.is_owner ||
                          !billing.razorpay_configured ||
                          !currencyConfigured
                        }
                        loading={launchingPlan === plan.plan}
                        loadingText="Opening Checkout..."
                        icon={<CreditCard className="h-3.5 w-3.5" aria-hidden="true" />}
                        onClick={() => void startCheckout(plan.plan as "growth" | "team", cycle, currency)}
                      >
                        {isCurrent
                          ? "Active plan"
                          : !currencyConfigured
                            ? `${currency} plan ID missing`
                            : billing.effective_plan === "team" && plan.plan === "growth"
                              ? "Switch to Growth"
                              : `Upgrade to ${plan.label}`}
                      </Button>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}

      {/* Downgrade / Rollback Guarantee */}
      <section className="cg-card p-5 space-y-2 text-xs text-muted-foreground">
        <h2 className="text-sm font-semibold text-foreground">
          Billing safeguards &amp; rollback guarantee
        </h2>
        <p>
          Invoices and payment receipts are emailed automatically by Razorpay after each confirmed
          charge. If a subscription is cancelled, paid access stays active until the end of the
          already-paid billing period. If a plan downgrades or pauses, all scanned data and audit
          logs remain intact, and you can still roll back any earlier remediation at any time.
        </p>
      </section>

      {/* Payment Support & Query Status */}
      <section className="cg-card p-5 space-y-5" aria-labelledby="payment-support-heading">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-3">
          <div>
            <h2
              id="payment-support-heading"
              className="text-sm font-semibold text-foreground inline-flex items-center gap-2"
            >
              <LifeBuoy className="h-4 w-4 text-primary" aria-hidden="true" />
              Payment &amp; subscription support
            </h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              Facing a payment issue, duplicate charge, or delayed plan unlock? Submit your issue
              below to email{" "}
              <a
                href={`mailto:${supportEmail}`}
                className="font-medium text-primary hover:underline"
              >
                {supportEmail}
              </a>{" "}
              and track your query status here.
            </p>
          </div>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => void supportQueriesQuery.refetch()}
          >
            Refresh queries
          </Button>
        </div>

        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            const cleanSubj = supportSubject.trim();
            const cleanMsg = supportMessage.trim();
            if (cleanSubj.length < 3) {
              toast.error("Enter a short subject (at least 3 characters).");
              return;
            }
            if (cleanMsg.length < 10) {
              toast.error("Describe your payment issue (at least 10 characters).");
              return;
            }
            supportMutation.mutate({
              category: supportCategory,
              subject: cleanSubj,
              message: cleanMsg,
              ...(supportPaymentId.trim() ? { razorpay_payment_id: supportPaymentId.trim() } : {}),
            });
          }}
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5 text-xs">
              <span className="font-medium text-foreground">Issue category</span>
              <select
                value={supportCategory}
                onChange={(e) => setSupportCategory(e.target.value as BillingSupportCategory)}
                className="w-full rounded-[var(--radius-sm)] border border-border bg-background px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/50"
              >
                {SUPPORT_CATEGORIES.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="block space-y-1.5 text-xs">
              <span className="font-medium text-foreground">
                Razorpay Payment ID <span className="text-muted-foreground">(optional)</span>
              </span>
              <input
                type="text"
                value={supportPaymentId}
                onChange={(e) => setSupportPaymentId(e.target.value)}
                maxLength={64}
                placeholder="e.g. pay_Q1abc123XYZ"
                className="w-full rounded-[var(--radius-sm)] border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary/50"
              />
            </label>
          </div>

          <label className="block space-y-1.5 text-xs">
            <span className="font-medium text-foreground">Subject</span>
            <input
              type="text"
              required
              minLength={3}
              maxLength={160}
              value={supportSubject}
              onChange={(e) => setSupportSubject(e.target.value)}
              placeholder="Short summary of your payment or plan issue"
              className="w-full rounded-[var(--radius-sm)] border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary/50"
            />
          </label>

          <label className="block space-y-1.5 text-xs">
            <span className="font-medium text-foreground">Describe your issue</span>
            <textarea
              required
              minLength={10}
              maxLength={4000}
              rows={3}
              value={supportMessage}
              onChange={(e) => setSupportMessage(e.target.value)}
              placeholder="Share what happened, the plan you selected, payment time, or any bank/UPI reference."
              className="w-full rounded-[var(--radius-sm)] border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary/50"
            />
          </label>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-[11px] text-muted-foreground">
              Sends directly to <span className="font-mono text-foreground">{supportEmail}</span>{" "}
              with your account &amp; subscription details attached.
            </span>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              loading={supportMutation.isPending}
              loadingText="Sending query..."
              icon={<Mail className="h-3.5 w-3.5" aria-hidden="true" />}
            >
              Submit payment query
            </Button>
          </div>
        </form>

        <div className="border-t border-border pt-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Submitted payment queries &amp; status
            </h3>
            {supportQueriesQuery.data && (
              <span className="text-[11px] text-muted-foreground">
                {supportQueriesQuery.data.length}{" "}
                {supportQueriesQuery.data.length === 1 ? "query" : "queries"}
              </span>
            )}
          </div>

          {supportQueriesQuery.isLoading ? (
            <div className="h-16 rounded-[var(--radius-sm)] cg-skeleton-shimmer" />
          ) : !supportQueriesQuery.data?.length ? (
            <p className="text-xs text-muted-foreground">
              No payment support queries submitted yet.
            </p>
          ) : (
            <ul className="space-y-2.5">
              {supportQueriesQuery.data.map((item) => (
                <li
                  key={item.id}
                  className="rounded-[var(--radius-sm)] border border-border bg-background/70 p-3.5 space-y-2"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="space-y-0.5">
                      <div className="text-xs font-semibold text-foreground">{item.subject}</div>
                      <div className="text-[11px] text-muted-foreground">
                        Ticket <span className="font-mono">#{item.id.slice(0, 8)}</span> ·{" "}
                        {item.category.replace(/_/g, " ")} ·{" "}
                        {formatExactTime(item.created_at)}
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <StatusPill
                        label={queryStatusLabel(item.status)}
                        tone={queryStatusTone(item.status)}
                      />
                      <StatusPill
                        label={emailDeliveryLabel(item.email_delivery_status, item.support_email)}
                        tone={emailDeliveryTone(item.email_delivery_status)}
                      />
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground whitespace-pre-line">
                    {item.message}
                  </p>
                  {(item.razorpay_payment_id || item.razorpay_subscription_id) && (
                    <div className="flex flex-wrap gap-3 text-[11px] text-muted-foreground font-mono">
                      {item.razorpay_payment_id && <span>Payment: {item.razorpay_payment_id}</span>}
                      {item.razorpay_subscription_id && (
                        <span>Subscription: {item.razorpay_subscription_id}</span>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <ConfirmDialog
        open={cancelConfirmOpen}
        onClose={() => setCancelConfirmOpen(false)}
        loading={cancelMutation.isPending}
        title="Cancel subscription at period end?"
        description={`Paid features (${billing?.plan_label}) will remain active until ${
          billing?.current_period_end
            ? formatExactTime(billing.current_period_end)
            : "the end of the current period"
        }. Existing AWS data is preserved and earlier remediations remain rollback-eligible.`}
        confirmLabel="Cancel at period end"
        confirmVariant="danger"
        onConfirm={() => cancelMutation.mutate()}
      />
    </SettingsShell>
  );
}
