import NumberFlow from "@number-flow/react";
import { Check } from "lucide-react";
import { useId, useState } from "react";
import { Link } from "react-router-dom";
import { buttonVariants } from "@/components/ui/Button";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";

export interface PricingPlan {
  name: string;
  badge?: string;
  price: string;
  yearlyPrice: string;
  period: string;
  features: readonly string[];
  description: string;
  buttonText: string;
  href: string;
  isPopular: boolean;
}

export interface PricingProps {
  plans: readonly PricingPlan[];
  title?: string;
  description?: string;
  eyebrow?: string;
  headingId?: string;
}

export function Pricing({
  plans,
  eyebrow = "Sample Pricing Tiers",
  headingId = "pricing-heading",
  title = "Flat monthly tiers, never a percentage of your AWS bill",
  description = "Sample evaluation tiers shown below. Start free in read-only mode on your first AWS account.",
}: PricingProps) {
  const [isMonthly, setIsMonthly] = useState(false);
  const switchId = useId();

  return (
    <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8">
      <div className="flex flex-wrap items-end justify-between gap-6 border-b border-border pb-6">
        <div className="max-w-2xl">
          <p className="cg-eyebrow">{eyebrow}</p>
          <h2
            id={headingId}
            className="cg-font-display mt-2 text-2xl sm:text-3xl font-bold tracking-tight text-foreground"
          >
            {title}
          </h2>
          <p className="mt-2 text-sm text-muted-foreground">{description}</p>
        </div>

        <div className="inline-flex items-center gap-3 rounded-full border border-border bg-card px-4 py-1.5">
          <span
            className={cn(
              "text-xs font-semibold transition-colors",
              isMonthly ? "text-foreground" : "text-muted-foreground",
            )}
          >
            Monthly
          </span>
          <Label htmlFor={switchId} className="inline-flex items-center cursor-pointer">
            <Switch
              id={switchId}
              checked={!isMonthly}
              onCheckedChange={(checked) => setIsMonthly(!checked)}
              aria-label="Annual billing"
            />
          </Label>
          <span
            className={cn(
              "text-xs font-semibold transition-colors",
              !isMonthly ? "text-foreground" : "text-muted-foreground",
            )}
          >
            Annual <span className="text-primary font-bold">(-20%)</span>
          </span>
        </div>
      </div>

      <div className="mt-8 grid grid-cols-1 md:grid-cols-3 gap-5 items-stretch">
        {plans.map((plan) => (
          <article
            key={plan.name}
            className={cn(
              "rounded-[var(--radius)] p-6 flex flex-col justify-between bg-card",
              plan.isPopular ? "border border-primary" : "border border-border",
            )}
          >
            <div>
              <div className="flex items-center justify-between gap-2">
                <h3 className="cg-font-display text-lg font-bold text-foreground">
                  {plan.name}
                </h3>
                {plan.badge && (
                  <span
                    className={cn(
                      "rounded-full px-2.5 py-0.5 text-[11px] font-semibold",
                      plan.isPopular
                        ? "bg-primary text-primary-foreground"
                        : "bg-muted border border-border text-foreground",
                    )}
                  >
                    {plan.badge}
                  </span>
                )}
              </div>

              <div className="mt-4 flex items-baseline gap-2">
                <span className="cg-font-mono text-3xl sm:text-4xl font-bold tracking-tight text-foreground">
                  <NumberFlow
                    value={isMonthly ? Number(plan.price) : Number(plan.yearlyPrice)}
                    format={{
                      style: "currency",
                      currency: "USD",
                      minimumFractionDigits: 0,
                      maximumFractionDigits: 0,
                    }}
                    transformTiming={{ duration: 300, easing: "ease-out" }}
                  />
                </span>
                <span className="text-xs text-muted-foreground">{plan.period}</span>
              </div>

              <p className="mt-1 text-xs text-muted-foreground">
                {Number(plan.price) === 0
                  ? "Free read-only tier"
                  : isMonthly
                    ? "Billed monthly (sample)"
                    : "Billed annually (sample)"}
              </p>

              <ul className="mt-5 space-y-2.5 text-xs sm:text-sm text-foreground">
                {plan.features.map((feature) => (
                  <li key={feature} className="flex items-start gap-2.5">
                    <Check className="h-4 w-4 text-primary shrink-0 mt-0.5" aria-hidden="true" />
                    <span>{feature}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="mt-6 pt-5 border-t border-border">
              <Link
                to={plan.href}
                className={cn(
                  buttonVariants({ variant: plan.isPopular ? "primary" : "outline" }),
                  "w-full min-h-[40px] px-4 py-2 text-xs sm:text-sm font-semibold",
                )}
              >
                {plan.buttonText}
              </Link>
              <p className="mt-3 text-xs leading-relaxed text-muted-foreground">
                {plan.description}
              </p>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
