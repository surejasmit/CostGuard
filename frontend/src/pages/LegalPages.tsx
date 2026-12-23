import { MarketingShell } from "@/components/MarketingChrome";

function LegalLayout({
  eyebrow,
  title,
  updated,
  sections,
}: {
  eyebrow: string;
  title: string;
  updated: string;
  sections: Array<{ heading: string; body: string }>;
}) {
  return (
    <MarketingShell>
      <article className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8 py-14 sm:py-18 space-y-8">
        <header className="border-b border-border pb-6 space-y-2">
          <p className="cg-eyebrow">{eyebrow}</p>
          <h1 className="cg-font-display text-3xl font-bold tracking-tight text-foreground">{title}</h1>
          <p className="font-mono text-xs text-muted-foreground">Last updated: {updated}</p>
        </header>

        <div className="space-y-6">
          {sections.map((s) => (
            <section key={s.heading} className="space-y-2">
              <h2 className="text-lg font-bold text-foreground">{s.heading}</h2>
              <p className="text-sm text-muted-foreground leading-relaxed">{s.body}</p>
            </section>
          ))}
        </div>
      </article>
    </MarketingShell>
  );
}

export function PrivacyPage() {
  return (
    <LegalLayout
      eyebrow="Legal"
      title="Privacy Policy"
      updated="2026-12-22"
      sections={[
        {
          heading: "1. Data We Collect",
          body: "CostGuard stores your workspace email, name, hashed password (Argon2id), connected AWS account IDs, KMS-encrypted IAM role ARNs, KMS-encrypted ExternalIds, and scan metadata (resource IDs, tags, utilization aggregates, and monthly USD estimates).",
        },
        {
          heading: "2. What CostGuard Never Reads",
          body: "CostGuard does not request IAM user access keys or secret keys. The CloudFormation template explicitly denies s3:GetObject, secretsmanager:GetSecretValue, ssm:GetParameter, and kms:Decrypt so customer data payloads remain unreadable.",
        },
        {
          heading: "3. Session Cookies & Retention",
          body: "Authentication uses httpOnly SameSite cookies paired with CSRF tokens. Deleting an AWS account connection removes its stored findings, attribution records, and scan jobs; audit log rows remain immutable for workspace governance.",
        },
      ]}
    />
  );
}

export function TermsPage() {
  return (
    <LegalLayout
      eyebrow="Legal"
      title="Terms of Service"
      updated="2026-12-22"
      sections={[
        {
          heading: "1. Customer Control Over AWS Accounts",
          body: "You retain full control of every connected AWS account. Read-only scanning never modifies AWS resources. Remediation actions execute only after you explicitly attach CostGuardRemediationRole and configure a policy mode or approve a queued job.",
        },
        {
          heading: "2. Guardrails & Backups",
          body: "CostGuard provides Dry-Run execution plans, 7-day grace periods, exclusion tags (costguard:ignore=true), and pre-delete EBS snapshots for supported actions. You remain responsible for verifying tag exclusions and backup policies before enabling AUTO mode.",
        },
        {
          heading: "3. Revocation",
          body: "You may revoke CostGuard access at any time by deleting the CloudFormation stack or removing the CostGuard principal from your cross-account IAM role trust policy.",
        },
      ]}
    />
  );
}

export function RefundPolicyPage() {
  return (
    <LegalLayout
      eyebrow="Legal"
      title="Refund Policy"
      updated="2026-12-22"
      sections={[
        {
          heading: "1. Free Read-Only Tier & Self-Hosted Deployments",
          body: "The Starter tier and self-hosted open deployments carry no subscription charge. You can evaluate multi-region scanning and Dry-Run previews without entering payment details.",
        },
        {
          heading: "2. Paid Workspace Subscriptions",
          body: "For paid cloud workspace plans (when enabled), annual or monthly plans may be canceled anytime from Billing before the next renewal date. Unused full months on annual plans or accidental duplicate charges within 14 days of billing are eligible for a prorated or full refund via support@costguard.dev.",
        },
      ]}
    />
  );
}
