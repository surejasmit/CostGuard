import { Check, Minus } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { MarketingShell } from "@/components/MarketingChrome";
import { Pricing, type PricingPlan } from "@/components/ui/pricing";
import { hasActiveSessionCookie } from "@/lib/api";
import type { BillingCurrency, BillingCycle } from "@/types/api";
import { COSTGUARD_PRICING_PLANS } from "./LandingPage";

const COMPARISON_ROWS: Array<{
  feature: string;
  starter: string | boolean;
  growth: string | boolean;
  team: string | boolean;
}> = [
  { feature: "Connected AWS accounts", starter: "1 account", growth: "Up to 10", team: "Unlimited" },
  { feature: "Enabled AWS regions scanned", starter: "All enabled", growth: "All enabled", team: "All enabled" },
  { feature: "Waste scanners included", starter: "11 checks", growth: "11 checks", team: "11 checks" },
  { feature: "Read-only sts:AssumeRole + ExternalId", starter: true, growth: true, team: true },
  { feature: "Dry-Run execution plan preview", starter: true, growth: true, team: true },
  { feature: "Scheduled scans (EventBridge)", starter: "Manual only", growth: "Daily / Weekly", team: "Daily / Weekly" },
  { feature: "Slack notifications & alerts", starter: false, growth: true, team: true },
  { feature: "Approval queue & AUTO mode", starter: false, growth: true, team: true },
  { feature: "Pre-delete EBS snapshots & rollback", starter: false, growth: true, team: true },
  { feature: "Owner-scoped policy blast caps", starter: false, growth: false, team: true },
  { feature: "Cost Explorer MTD variance sync", starter: false, growth: false, team: true },
  { feature: "Weekly owner digests & Admin/Viewer roles", starter: false, growth: false, team: true },
];

function CellValue({ val }: { val: string | boolean }) {
  if (typeof val === "boolean") {
    return val ? (
      <Check className="h-4 w-4 text-primary mx-auto" aria-label="Included" />
    ) : (
      <Minus className="h-4 w-4 text-muted-foreground mx-auto" aria-label="Not included" />
    );
  }
  return <span className="font-mono text-xs text-foreground">{val}</span>;
}

export function PricingPage() {
  const navigate = useNavigate();
  const [currency, setCurrency] = useState<BillingCurrency>("INR");

  const handleSelectPlan = (plan: PricingPlan, cycle: BillingCycle, curr: BillingCurrency) => {
    if (!plan.planId || plan.planId === "starter") {
      navigate(hasActiveSessionCookie() ? "/dashboard" : "/signup");
      return;
    }
    const billingTarget = `/billing?plan=${plan.planId}&cycle=${cycle}&currency=${curr}&checkout=1`;
    if (hasActiveSessionCookie()) {
      navigate(billingTarget);
    } else {
      navigate(`/signup?next=${encodeURIComponent(billingTarget)}`);
    }
  };

  return (
    <MarketingShell>
      <section className="py-14 sm:py-18 border-b border-border">
        <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 mb-8">
          <p className="cg-eyebrow">Pricing</p>
          <h1 className="cg-font-display mt-2 text-3xl sm:text-4xl font-bold tracking-tight text-foreground">
            Predictable workspace pricing
          </h1>
          <p className="mt-2 text-sm sm:text-base text-muted-foreground max-w-2xl">
            Pricing scales by connected AWS accounts, never by a cut of your cloud savings. Pay in INR via UPI, Netbanking, or Cards, or switch to USD for international cards.
          </p>
        </div>

        <Pricing
          plans={COSTGUARD_PRICING_PLANS}
          eyebrow="Plans"
          title="Compare workspace tiers"
          currency={currency}
          onCurrencyChange={setCurrency}
          onSelectPlan={handleSelectPlan}
        />
      </section>

      <section className="py-16 bg-card">
        <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 space-y-6">
          <div>
            <h2 className="cg-font-display text-2xl font-bold text-foreground">
              Detailed plan limits
            </h2>
            <p className="text-xs sm:text-sm text-muted-foreground mt-1">
              Every plan includes read-only scanning, Price List cost estimates, and zero long-term AWS credential storage.
            </p>
          </div>

          <div className="rounded-[var(--radius)] border border-border bg-background overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs sm:text-sm">
              <thead>
                <tr className="border-b border-border text-muted-foreground">
                  <th className="py-3.5 px-4 font-semibold">Capability</th>
                  <th className="py-3.5 px-4 text-center font-semibold">
                    {currency === "INR" ? "Starter (₹0)" : "Starter ($0)"}
                  </th>
                  <th className="py-3.5 px-4 text-center font-semibold text-primary">
                    {currency === "INR" ? "Growth (₹4,100)" : "Growth ($49)"}
                  </th>
                  <th className="py-3.5 px-4 text-center font-semibold">
                    {currency === "INR" ? "Team (₹12,500)" : "Team ($149)"}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {COMPARISON_ROWS.map((row) => (
                  <tr key={row.feature} className="hover:bg-accent/20">
                    <th scope="row" className="py-3 px-4 font-medium text-foreground">
                      {row.feature}
                    </th>
                    <td className="py-3 px-4 text-center"><CellValue val={row.starter} /></td>
                    <td className="py-3 px-4 text-center"><CellValue val={row.growth} /></td>
                    <td className="py-3 px-4 text-center"><CellValue val={row.team} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </MarketingShell>
  );
}
