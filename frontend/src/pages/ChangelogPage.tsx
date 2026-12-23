import { MarketingShell } from "@/components/MarketingChrome";

const RELEASES = [
  {
    date: "2026-12-22",
    version: "v0.9.4",
    title: "Mint Signal UI overhaul, command palette, and Finding Detail dry-runs",
    notes: [
      "Restored obsidian Mint Signal palette across app and marketing routes with JetBrains Mono identifiers.",
      "Added Cmd/Ctrl+K command palette, ? keyboard shortcuts reference, CSV exports, URL-persisted filters, and dense/comfortable table density.",
      "Added dedicated /findings/:id detail route with live Dry-Run evaluation and tag/evidence inspection.",
      "Published public /docs, /security, /pricing, /how-it-works, /status, /changelog, and legal pages.",
    ],
  },
  {
    date: "2026-12-18",
    version: "v0.9.0",
    title: "IAM owner attribution and Cost Explorer variance sync",
    notes: [
      "Added Tag-first plus 90-day CloudTrail LookupEvents owner attribution pipeline.",
      "Added owner alias mapping editor and weekly per-owner digest emails/Slack summaries.",
      "Added optional AWS Cost Explorer GetCostAndUsage variance column on Cost by Owner.",
    ],
  },
  {
    date: "2026-12-15",
    version: "v0.8.2",
    title: "Performance indexes, KMS decryption TTL cache, and optimistic findings actions",
    notes: [
      "Added composite PostgreSQL indexes across findings, scan_jobs, and audit_logs.",
      "Added client X-Idempotency-Key support on bulk status updates, scans, and remediation requests.",
      "Added pre-delete EBS snapshot backup tracking and one-click rollback flow.",
    ],
  },
];

export function ChangelogPage() {
  return (
    <MarketingShell>
      <div className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8 py-14 sm:py-18 space-y-10">
        <header className="border-b border-border pb-6">
          <p className="cg-eyebrow">Changelog</p>
          <h1 className="cg-font-display mt-2 text-3xl font-bold tracking-tight text-foreground">
            Release notes
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Dated product, scanner, security, and performance updates shipped to CostGuard.
          </p>
        </header>

        <div className="space-y-10">
          {RELEASES.map((rel) => (
            <article key={rel.version} className="grid grid-cols-1 sm:grid-cols-12 gap-4 border-b border-border pb-8">
              <div className="sm:col-span-3 space-y-1">
                <time dateTime={rel.date} className="font-mono text-xs text-muted-foreground block">
                  {rel.date}
                </time>
                <span className="inline-flex rounded-full border border-primary/40 bg-accent px-2.5 py-0.5 font-mono text-[11px] font-semibold text-accent-foreground">
                  {rel.version}
                </span>
              </div>
              <div className="sm:col-span-9 space-y-3">
                <h2 className="text-lg font-bold text-foreground">{rel.title}</h2>
                <ul className="list-disc pl-4 space-y-1.5 text-sm text-muted-foreground">
                  {rel.notes.map((n) => (
                    <li key={n}>{n}</li>
                  ))}
                </ul>
              </div>
            </article>
          ))}
        </div>
      </div>
    </MarketingShell>
  );
}
