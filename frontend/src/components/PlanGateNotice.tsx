import { Lock } from "lucide-react";
import { Link } from "react-router-dom";

export function PlanGateNotice({
  requiredPlan,
  featureName,
  description,
  compact = false,
}: {
  requiredPlan: "Growth" | "Team";
  featureName: string;
  description?: string;
  compact?: boolean;
}) {
  const targetTier = requiredPlan.toLowerCase();
  return (
    <div
      className={
        compact
          ? "flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-md)] border border-border bg-muted/40 px-3 py-2 text-xs"
          : "cg-card flex flex-col gap-3 border-primary/30 bg-muted/25 p-4 sm:flex-row sm:items-center sm:justify-between"
      }
    >
      <div className="flex items-start gap-2.5 min-w-0">
        <Lock className="h-4 w-4 text-primary shrink-0 mt-0.5" aria-hidden="true" />
        <div className="min-w-0">
          <div className="font-medium text-foreground">
            {featureName} requires the {requiredPlan} plan
          </div>
          {description && (
            <p className="text-xs text-muted-foreground mt-0.5">{description}</p>
          )}
        </div>
      </div>

      <Link
        to={`/billing?plan=${targetTier}`}
        className="inline-flex shrink-0 items-center justify-center rounded-full border border-primary bg-primary px-3.5 py-1.5 text-xs font-semibold text-primary-foreground hover:opacity-90 transition-opacity"
      >
        Upgrade to {requiredPlan}
      </Link>
    </div>
  );
}
