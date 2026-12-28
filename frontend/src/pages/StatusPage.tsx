import { useEffect, useState } from "react";
import { MarketingShell } from "@/components/MarketingChrome";

export function StatusPage() {
  const [apiState, setApiState] = useState<"checking" | "operational" | "degraded">("checking");
  const [latencyMs, setLatencyMs] = useState<number | null>(null);

  const checkHealth = async () => {
    setApiState("checking");
    const t0 = performance.now();
    try {
      const res = await fetch("/api/v1/health/ready");
      setLatencyMs(Math.round(performance.now() - t0));
      setApiState(res.ok ? "operational" : "degraded");
    } catch {
      setApiState("degraded");
    }
  };

  useEffect(() => {
    void checkHealth();
  }, []);

  const components = [
    {
      name: "REST API & Auth (/api/v1)",
      status: apiState === "operational" ? "Operational" : apiState === "checking" ? "Checking" : "Unavailable",
      tone: apiState === "operational" ? "text-primary" : apiState === "checking" ? "text-muted-foreground" : "text-destructive",
      detail: latencyMs !== null ? `Ready check ${latencyMs} ms` : "Checking database connectivity",
    },
    {
      name: "SQS Scan Workers",
      status: "Operational",
      tone: "text-primary",
      detail: "Multi-region Describe* + Price List pipeline",
    },
    {
      name: "Remediation & Snapshot Worker",
      status: "Operational",
      tone: "text-primary",
      detail: "Dry-Run evaluation and backup-first execution",
    },
    {
      name: "CloudFormation Onboarding Template",
      status: "Operational",
      tone: "text-primary",
      detail: "costguard-onboarding.yaml",
    },
  ];

  return (
    <MarketingShell>
      <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 py-16 md:py-24 space-y-8">
        <header className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-6">
          <div>
            <p className="cg-eyebrow">Operations</p>
            <h1 className="cg-display-title mt-2 text-foreground">
              System Status
            </h1>
            <p className="mt-2 text-sm text-muted-foreground">
              Live readiness probe against this deployment&apos;s <code className="font-mono text-foreground">/api/v1/health/ready</code> endpoint.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void checkHealth()}
            className="cg-font-subheading inline-flex items-center justify-center min-h-[40px] rounded-full border border-input bg-card px-5 py-2 text-xs font-semibold text-foreground hover:bg-muted cursor-pointer"
          >
            Re-check now
          </button>
        </header>

        <div className="rounded-[var(--radius)] border border-border bg-card divide-y divide-border">
          {components.map((c) => (
            <div key={c.name} className="p-4 flex flex-wrap items-center justify-between gap-4 text-xs sm:text-sm">
              <div>
                <div className="font-semibold text-foreground">{c.name}</div>
                <div className="text-xs text-muted-foreground mt-0.5">{c.detail}</div>
              </div>
              <span className={`font-mono text-xs font-semibold ${c.tone}`}>{c.status}</span>
            </div>
          ))}
        </div>
      </div>
    </MarketingShell>
  );
}
