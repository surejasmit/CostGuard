import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { SettingsShell } from "../components/SettingsShell";
import { StatusPill } from "../components/UiPrimitives";
import { apiRequest } from "../lib/api";
import { queryKeys } from "../lib/queryClient";
import type { AwsAccount } from "../types/api";

export function BillingPage() {
  const accountsQuery = useQuery({
    queryKey: queryKeys.accounts,
    queryFn: ({ signal }) => apiRequest<AwsAccount[]>("/accounts", { signal }),
  });

  const connectedCount = (accountsQuery.data ?? []).filter((a) => a.status === "connected").length;

  return (
    <SettingsShell
      title="Settings"
      description="Flat monthly workspace pricing with no percentage cut on AWS savings."
    >
      {/* Current Plan */}
      <section className="cg-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
          <div>
            <h2 className="text-sm font-semibold text-foreground">Current plan</h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              Workspace subscription &amp; connected account quota
            </p>
          </div>
          <StatusPill label="Evaluation Plan" tone="lime" />
        </div>

        <dl className="grid grid-cols-1 gap-4 sm:grid-cols-3 text-sm">
          <div>
            <dt className="text-xs text-muted-foreground">Monthly rate</dt>
            <dd className="mt-1 text-lg font-semibold text-foreground tabular-nums">$0.00 / mo</dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">Next charge (sample)</dt>
            <dd className="mt-1 font-medium text-foreground tabular-nums">$0.00 on next cycle</dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">Connected AWS accounts</dt>
            <dd className="mt-1 font-medium text-foreground tabular-nums">
              {connectedCount} active
            </dd>
          </div>
        </dl>

        <div className="flex flex-wrap items-center gap-4 pt-2 border-t border-border text-xs">
          <Link to="/pricing" className="text-primary hover:underline font-medium">
            Compare paid plans
          </Link>
          <Link to="/contact" className="text-muted-foreground hover:text-foreground">
            Request plan upgrade or workspace cancellation
          </Link>
        </div>
      </section>

      {/* Invoice List Placeholder */}
      <section className="cg-card p-5 space-y-3">
        <h2 className="text-sm font-semibold text-foreground border-b border-border pb-3">
          Invoices
        </h2>
        <p className="text-sm text-muted-foreground">
          No invoices have been issued during the free evaluation period. Monthly PDF receipts appear
          here after upgrading to Team or Scale.
        </p>
      </section>
    </SettingsShell>
  );
}
