import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { CfnTroubleButton } from "../components/CfnTroubleshootingDrawer";
import { OnboardingChecklist } from "../components/OnboardingChecklist";
import { SettingsShell } from "../components/SettingsShell";
import { useAuth } from "../context/AuthContext";
import { useWorkspaceAccount } from "../context/WorkspaceAccountContext";
import { apiRequest } from "../lib/api";
import { queryKeys } from "../lib/queryClient";
import type { DashboardOverview } from "../types/api";

export function OnboardingPage() {
  const { user } = useAuth();
  const { accounts, selectedAccountId } = useWorkspaceAccount();
  const canAct = user?.role === "owner" || user?.role === "admin";

  const overviewQuery = useQuery({
    queryKey: queryKeys.overviewScoped(selectedAccountId || "all"),
    queryFn: ({ signal }) => apiRequest<DashboardOverview>("/dashboard/overview", { signal }),
  });

  return (
    <SettingsShell
      title="Settings"
      description="Complete the three-step setup checklist to connect and scan your AWS account."
    >
      {overviewQuery.data ? (
        <OnboardingChecklist accounts={accounts} overview={overviewQuery.data} canAct={canAct} />
      ) : (
        <div className="cg-card h-36 cg-skeleton-shimmer" />
      )}

      <section className="cg-card p-5 space-y-3 text-sm">
        <h2 className="text-sm font-semibold text-foreground">How verification works</h2>
        <p className="text-muted-foreground leading-relaxed">
          Cloudora connects with an AWS CloudFormation read-only IAM role scoped by a unique
          External ID. Nothing is modified in your account until you approve a finding or enable an
          automatic policy rule.
        </p>
        <div className="flex flex-wrap items-center gap-4 pt-1 text-xs">
          <Link to="/accounts" className="inline-flex min-h-[44px] items-center text-primary hover:underline font-medium">
            Go to Accounts wizard
          </Link>
          <CfnTroubleButton />
          <Link to="/docs" className="inline-flex min-h-[44px] items-center text-muted-foreground hover:text-foreground">
            Read IAM permission reference
          </Link>
        </div>
      </section>
    </SettingsShell>
  );
}
