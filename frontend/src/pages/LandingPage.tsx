import { ArrowRight, ArrowUpRight, ChevronDown, Lock, ShieldCheck } from "lucide-react";
import { useId, useState } from "react";
import { Link } from "react-router-dom";
import { AwsServicesBackground } from "@/components/landing/AwsServicesBackground";
import { MarketingFooter, MarketingHeader } from "@/components/MarketingChrome";
import { Pricing, type PricingPlan } from "@/components/ui/pricing";
import { COPY } from "@/content/copyDeck";
import "@/styles/landing.css";

const SCANNER_MATRIX = [
  {
    service: "EBS Volumes",
    threshold: "State = available, unattached > 7d",
    pricing: "Price List GB-month (gp2/gp3/io1)",
    action: "Snapshot + Delete",
  },
  {
    service: "EC2 Instances",
    threshold: "14d CPU < 5% and network < 5 MB/d",
    pricing: "On-Demand regional hourly x 730",
    action: "Stop + Rightsizing hint",
  },
  {
    service: "Elastic IPs",
    threshold: "No AssociationId attached",
    pricing: "$0.005/hr ($3.65/mo per IPv4)",
    action: "Release IP",
  },
  {
    service: "EBS Snapshots & AMIs",
    threshold: "Age > 90d, source volume/instance missing",
    pricing: "Snapshot GB-month rate",
    action: "Delete / Deregister",
  },
  {
    service: "ALB / NLB",
    threshold: "0 healthy targets or < 10 req/d over 14d",
    pricing: "Hourly LCU/ALB base rate",
    action: "Delete load balancer",
  },
  {
    service: "RDS Databases",
    threshold: "14d connections < 1 or stopped > 7d",
    pricing: "Instance + storage GB-month",
    action: "Advisory / Snapshot",
  },
  {
    service: "S3 Buckets",
    threshold: "Missing lifecycle rules or stale multipart > 7d",
    pricing: "Standard vs IA storage delta",
    action: "Apply lifecycle / Abort multipart uploads",
  },
  {
    service: "NAT Gateways",
    threshold: "< 1 MB traffic over 14d",
    pricing: "$0.045/hr ($32.85+/mo)",
    action: "Approval-gated delete",
  },
  {
    service: "Tag Governance",
    threshold: "Missing Owner or Environment tag",
    pricing: "Attributed monthly run-rate",
    action: "Owner report + Digest",
  },
] as const;

export const COSTGUARD_PRICING_PLANS: readonly PricingPlan[] = [
  {
    planId: "starter",
    name: "Starter",
    badge: "Free",
    price: "0",
    yearlyPrice: "0",
    usdPrice: "0",
    usdYearlyPrice: "0",
    period: "1 AWS account",
    description: "Read-only scanning across all enabled regions with full audit logging.",
    features: [
      "Read-only CostGuardScanRole CloudFormation stack",
      "All 11 checks across active AWS regions",
      "IAM owner attribution via tags and CloudTrail",
      "Dry-run previews and audit log",
    ],
    buttonText: "Start free",
    href: "/signup",
    isPopular: false,
  },
  {
    planId: "growth",
    name: "Growth",
    badge: "Popular",
    price: "4100",
    yearlyPrice: "3299",
    usdPrice: "49",
    usdYearlyPrice: "39",
    period: "per month · up to 10 accounts",
    description: "Adds scheduled scans, Slack/SES alerts, approvals, and snapshot-first cleanup.",
    features: [
      "Up to 10 connected AWS accounts",
      "Daily/weekly EventBridge schedules and Slack alerts",
      "Approval queue and guarded AUTO mode",
      "Automatic EBS snapshots and one-click rollback",
    ],
    buttonText: "Choose Growth",
    href: "/signup?next=%2Fbilling%3Fplan%3Dgrowth%26cycle%3Dannual%26currency%3DINR%26checkout%3D1",
    isPopular: true,
  },
  {
    planId: "team",
    name: "Team",
    badge: "Governance",
    price: "12500",
    yearlyPrice: "9999",
    usdPrice: "149",
    usdYearlyPrice: "119",
    period: "per month · unlimited accounts",
    description: "Multi-account governance with owner-scoped policies and Cost Explorer variance.",
    features: [
      "Unlimited connected AWS accounts",
      "Owner-scoped policy limits and weekly digests",
      "Cost Explorer billed vs estimated reconciliation",
      "Owner, Admin, and Viewer workspace roles",
    ],
    buttonText: "Choose Team",
    href: "/signup?next=%2Fbilling%3Fplan%3Dteam%26cycle%3Dannual%26currency%3DINR%26checkout%3D1",
    isPopular: false,
  },
];

export function LandingPage() {
  const [monthlySpend, setMonthlySpend] = useState(14500);
  const [accountCount, setAccountCount] = useState(4);
  const spendSliderId = useId();
  const accountsSliderId = useId();

  const spendPct = `${((monthlySpend - 1000) / (100000 - 1000)) * 100}%`;
  const accountsPct = `${((accountCount - 1) / (50 - 1)) * 100}%`;
  const accountScale = 1 + Math.min(0.06, Math.max(0, accountCount - 1) * 0.0025);
  const lowEstimate = Math.round(monthlySpend * 0.12 * accountScale);
  const highEstimate = Math.round(monthlySpend * 0.24 * accountScale);

  return (
    <div className="cg-landing-page cg-landing-redesign">
      <AwsServicesBackground />

      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-lg focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-primary-foreground"
      >
        Skip to main content
      </a>

      <MarketingHeader />

      <main id="main-content">
        {/* Hero */}
        <section
          className="cg-hero-band py-16 md:py-24"
          aria-labelledby="hero-heading"
        >
          <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8">
            <div className="cg-hero-heading-veil">
              <p className="cg-font-mono text-xs font-semibold uppercase tracking-wider text-primary mb-4">
                Read-only IAM role · Zero AWS keys stored
              </p>

              <h1 id="hero-heading" className="cg-hero-title">
                Find the AWS resources you forgot you were{" "}
                <span className="text-primary">paying for.</span>
              </h1>

              <p className="cg-hero-subtitle">
                CostGuard connects with a read-only cross-account IAM role, prices idle resources from the AWS Price List API, and previews every cleanup with a dry run and backup snapshot.
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-4">
                <Link to="/signup" className="cg-btn-primary-landing">
                  <span>Start for free</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>

                <a href="#how-it-works" className="cg-btn-secondary-landing">
                  <span>See how it works</span>
                </a>
              </div>

              <dl className="mt-10 pt-6 border-t border-border grid grid-cols-1 sm:grid-cols-3 gap-6 max-w-2xl">
                <div>
                  <dt className="text-xs text-muted-foreground">Scanners</dt>
                  <dd className="cg-font-mono mt-1 text-sm font-bold text-foreground">
                    11 checks
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">Auth Model</dt>
                  <dd className="cg-font-mono mt-1 text-sm font-bold text-foreground">
                    STS ExternalId
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">Safety Gate</dt>
                  <dd className="cg-font-mono mt-1 text-sm font-bold text-primary">
                    Dry-Run + Undo
                  </dd>
                </div>
              </dl>

              <p className="mt-4 text-xs text-muted-foreground">
                * Illustrative example figures shown for demo AWS resources.
              </p>
            </div>
          </div>
        </section>

        {/* 1. Waste Scanner Coverage Matrix (Asymmetric 4/8 Grid) */}
        <section
          id="waste-overview"
          className="border-b border-border cg-landing-surface py-16 md:py-24 scroll-mt-16"
          aria-labelledby="waste-heading"
        >
          <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 grid grid-cols-1 lg:grid-cols-12 gap-10 items-start">
            <div className="lg:col-span-4 space-y-4 lg:sticky lg:top-24">
              <p className="cg-eyebrow">Scanner Coverage</p>
              <h2
                id="waste-heading"
                className="cg-font-display text-2xl sm:text-3xl font-bold tracking-tight text-foreground"
              >
                {COPY.problem.heading}
              </h2>
              <p className="cg-measure text-sm text-muted-foreground leading-relaxed">
                {COPY.problem.summary}
              </p>
              <div className="pt-2 flex flex-wrap items-center gap-4 text-xs">
                <Link
                  to="/docs/iam-permissions"
                  className="cg-inline-link font-semibold text-primary hover:underline underline-offset-4"
                >
                  Read IAM permissions list
                </Link>
                <span className="text-border" aria-hidden="true">|</span>
                <Link
                  to="/how-it-works"
                  className="cg-inline-link font-medium text-foreground hover:text-primary hover:underline underline-offset-4"
                >
                  Walkthrough
                </Link>
              </div>
            </div>

            <div className="lg:col-span-8 cg-landing-panel overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-border bg-background/70 text-muted-foreground font-semibold">
                      <th className="py-3.5 px-4">Resource</th>
                      <th className="py-3.5 px-4">Detection Rule</th>
                      <th className="py-3.5 px-4">USD Pricing Source</th>
                      <th className="py-3.5 px-4 text-right">Guardrail Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {SCANNER_MATRIX.map((row) => (
                      <tr key={row.service} className="hover:bg-accent/25 transition-colors">
                        <th scope="row" className="py-3.5 px-4 font-semibold text-foreground whitespace-nowrap">
                          {row.service}
                        </th>
                        <td className="py-3.5 px-4 text-muted-foreground">{row.threshold}</td>
                        <td className="py-3.5 px-4 font-mono text-[11px] text-foreground">{row.pricing}</td>
                        <td className="py-3.5 px-4 text-right font-mono text-[11px] text-primary whitespace-nowrap">
                          {row.action}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </section>

        {/* 2. How It Works: Structured Editorial Specification Bands */}
        <section
          id="how-it-works"
          className="border-b border-border cg-landing-surface-alt py-16 md:py-24 scroll-mt-16"
          aria-labelledby="how-heading"
        >
          <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 space-y-12">
            <div className="max-w-2xl">
              <p className="cg-eyebrow">How Cloudora Works</p>
              <h2
                id="how-heading"
                className="cg-font-display mt-2 text-2xl sm:text-4xl font-bold tracking-tight text-foreground"
              >
                Every action has a dry run, a backup, and an undo.
              </h2>
            </div>

            <div className="divide-y divide-border border-y border-border">
              {/* Step 1: Connect & Scan */}
              <div className="py-8 md:py-10 grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-10 items-start">
                <div className="lg:col-span-5 space-y-2">
                  <span className="cg-font-mono text-xs font-bold text-primary">01 · CONNECT &amp; SCAN</span>
                  <h3 className="cg-font-display text-xl sm:text-2xl font-bold text-foreground">
                    CloudFormation onboarding with ExternalId verification
                  </h3>
                </div>
                <div className="lg:col-span-7 space-y-4">
                  <p className="cg-measure text-sm text-muted-foreground leading-relaxed">
                    {COPY.howItWorks[0].description}
                  </p>
                  <p className="cg-measure text-sm text-muted-foreground leading-relaxed">
                    {COPY.howItWorks[1].description}
                  </p>
                  <div>
                    <Link
                      to="/docs/cloudformation-onboarding"
                      className="cg-inline-link text-xs font-semibold text-primary hover:underline underline-offset-4"
                    >
                      <span>View the CloudFormation template on GitHub</span>
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  </div>
                </div>
              </div>

              {/* Step 2: Dry-Run Preview */}
              <div className="py-8 md:py-10 grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-10 items-start">
                <div className="lg:col-span-5 space-y-2">
                  <span className="cg-font-mono text-xs font-bold text-primary">02 · DRY-RUN &amp; GUARDRAILS</span>
                  <h3 className="cg-font-display text-xl sm:text-2xl font-bold text-foreground">
                    Preview exact AWS API calls before requesting approval
                  </h3>
                </div>
                <div className="lg:col-span-7 space-y-4">
                  <p className="cg-measure text-sm text-muted-foreground leading-relaxed">
                    Every supported action exposes a deterministic Dry-Run execution plan showing policy evaluation (<code className="font-mono text-foreground">OFF / NOTIFY / APPROVAL / AUTO</code>), grace period checks, and pre-delete EBS snapshot steps.
                  </p>
                  <ul className="cg-measure space-y-2.5 text-xs text-foreground pt-1">
                    <li className="border-l-2 border-border pl-3">
                      Resources tagged <code className="font-mono bg-background/80 px-1.5 py-0.5 rounded-[var(--radius-sm)] border border-border">costguard:ignore=true</code> are always skipped.
                    </li>
                    <li className="border-l-2 border-border pl-3">
                      Blast-radius caps enforce maximum actions and dollar amounts per run.
                    </li>
                    <li className="border-l-2 border-border pl-3">
                      Failed IAM checks surface the missing permission verbatim.
                    </li>
                  </ul>
                </div>
              </div>

              {/* Step 3: Findings, Approvals & Owner Attribution */}
              <div
                id="features"
                className="py-8 md:py-10 grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-10 items-start scroll-mt-20"
              >
                <div className="lg:col-span-5 space-y-2">
                  <span className="cg-font-mono text-xs font-bold text-primary">03 · ATTRIBUTION &amp; AUDIT</span>
                  <h3 className="cg-font-display text-xl sm:text-2xl font-bold text-foreground">
                    Route cleanups to the IAM owner who launched the resource
                  </h3>
                </div>
                <div className="lg:col-span-7 space-y-4">
                  <p className="cg-measure text-sm text-muted-foreground leading-relaxed">
                    Cloudora maps each resource to its owner using tag keys first (<code className="font-mono text-foreground">Owner</code>, <code className="font-mono text-foreground">Team</code>, <code className="font-mono text-foreground">CreatedBy</code>) and falls back to CloudTrail <code className="font-mono text-foreground">LookupEvents</code>, clearly labeling unattributed spend instead of guessing.
                  </p>
                  <div className="flex flex-wrap items-center gap-6 text-xs">
                    <Link
                      to="/how-it-works"
                      className="cg-inline-link font-semibold text-primary hover:underline underline-offset-4"
                    >
                      See full approval &amp; rollback flow
                    </Link>
                    <Link
                      to="/changelog"
                      className="cg-inline-link font-medium text-foreground/85 hover:text-primary underline underline-offset-4"
                    >
                      <span>Read attribution changelog</span>
                      <ArrowUpRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    </Link>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* 3. Security Architecture Section */}
        <section
          id="security"
          className="border-b border-border cg-landing-surface py-16 md:py-24 scroll-mt-16"
          aria-labelledby="security-heading"
        >
          <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 space-y-10">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-end">
              <div className="lg:col-span-7">
                <p className="cg-eyebrow">Security Architecture</p>
                <h2
                  id="security-heading"
                  className="cg-font-display mt-2 text-2xl sm:text-3xl font-bold tracking-tight text-foreground"
                >
                  Read-only by default. Scoped write role optional.
                </h2>
              </div>
              <div className="lg:col-span-5 lg:flex lg:justify-end">
                <Link to="/security" className="cg-btn-secondary-landing text-xs">
                  <Lock className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                  <span>Read full security &amp; IAM spec</span>
                </Link>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-12 gap-6 text-xs">
              <div className="md:col-span-5 cg-landing-panel p-6 space-y-2.5">
                <div className="text-sm font-semibold text-foreground flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-primary shrink-0" aria-hidden="true" />
                  <span>Explicitly Denied Reads</span>
                </div>
                <p className="cg-measure text-muted-foreground leading-relaxed">
                  The CloudFormation policy includes an explicit Deny on <code className="font-mono text-foreground">s3:GetObject</code>, <code className="font-mono text-foreground">secretsmanager:GetSecretValue</code>, <code className="font-mono text-foreground">ssm:GetParameter</code>, and <code className="font-mono text-foreground">kms:Decrypt</code>.
                </p>
              </div>

              <div className="md:col-span-7 grid grid-cols-1 sm:grid-cols-2 gap-6">
                <div className="cg-landing-panel p-6 space-y-2.5">
                  <div className="text-sm font-semibold text-foreground">KMS Envelope Encryption</div>
                  <p className="text-muted-foreground leading-relaxed">
                    Role ARNs, External IDs, and Slack webhook targets are encrypted at rest with AWS KMS using per-organization and per-account encryption contexts.
                  </p>
                </div>
                <div className="cg-landing-panel p-6 space-y-2.5">
                  <div className="text-sm font-semibold text-foreground">Append-Only Audit Trail</div>
                  <p className="text-muted-foreground leading-relaxed">
                    Every role verification, scan run, policy change, approval, execution error, and rollback writes an immutable record with actor and timestamp.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* 4. Interactive Savings Estimator */}
        <section
          className="border-b border-border cg-landing-surface-alt py-16 md:py-24 scroll-mt-16"
          aria-labelledby="estimator-heading"
        >
          <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8">
            <div className="cg-landing-panel-muted p-6 sm:p-8 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
              <div className="lg:col-span-7 space-y-6">
                <div>
                  <p className="cg-eyebrow">{COPY.estimator.badge}</p>
                  <h2
                    id="estimator-heading"
                    className="cg-font-display mt-2 text-2xl sm:text-3xl font-bold text-foreground"
                  >
                    {COPY.estimator.heading}
                  </h2>
                </div>

                <div>
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <label htmlFor={spendSliderId} className="text-xs font-semibold text-foreground">
                      Monthly AWS bill
                    </label>
                    <output
                      htmlFor={spendSliderId}
                      className="cg-font-mono text-sm font-bold text-primary"
                    >
                      ${monthlySpend.toLocaleString("en-US")}/mo
                    </output>
                  </div>
                  <input
                    id={spendSliderId}
                    type="range"
                    min={1000}
                    max={100000}
                    step={500}
                    value={monthlySpend}
                    aria-valuetext={`${monthlySpend.toLocaleString("en-US")} dollars per month`}
                    onChange={(e) => setMonthlySpend(Number(e.target.value))}
                    className="cg-slider"
                    style={
                      {
                        "--attr-min": 1000,
                        "--attr-max": 100000,
                        "--control-value": monthlySpend,
                        "--slider-pct": spendPct,
                      } as React.CSSProperties
                    }
                  />
                </div>

                <div>
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <label htmlFor={accountsSliderId} className="text-xs font-semibold text-foreground">
                      AWS accounts
                    </label>
                    <output
                      htmlFor={accountsSliderId}
                      className="cg-font-mono text-sm font-bold text-primary"
                    >
                      {accountCount} {accountCount === 1 ? "account" : "accounts"}
                    </output>
                  </div>
                  <input
                    id={accountsSliderId}
                    type="range"
                    min={1}
                    max={50}
                    step={1}
                    value={accountCount}
                    aria-valuetext={`${accountCount} AWS accounts`}
                    onChange={(e) => setAccountCount(Number(e.target.value))}
                    className="cg-slider"
                    style={
                      {
                        "--attr-min": 1,
                        "--attr-max": 50,
                        "--control-value": accountCount,
                        "--slider-pct": accountsPct,
                      } as React.CSSProperties
                    }
                  />
                </div>

                <p className="cg-measure text-xs text-muted-foreground leading-relaxed">
                  {COPY.estimator.assumption}
                </p>
              </div>

              <div className="lg:col-span-5 rounded-[12px] border border-primary/40 bg-accent/45 p-6 space-y-4">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-accent-foreground">
                    Illustrative Monthly Range
                  </p>
                  <p className="cg-font-mono mt-2 text-3xl font-bold text-primary">
                    ${lowEstimate.toLocaleString("en-US")} to ${highEstimate.toLocaleString("en-US")}
                  </p>
                  <p className="text-xs text-accent-foreground mt-1">estimated USD per month</p>
                </div>
                <Link to="/signup" className="cg-btn-primary-landing w-full text-xs sm:text-sm">
                  <span>Measure actual waste for free</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              </div>
            </div>
          </div>
        </section>

        {/* 5. Pricing Tiers */}
        <section
          id="pricing"
          className="border-b border-border cg-landing-surface py-16 md:py-24 scroll-mt-16"
          aria-labelledby="pricing-heading"
        >
          <Pricing plans={COSTGUARD_PRICING_PLANS} />
          <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 mt-6 flex flex-wrap items-center justify-between gap-4 text-xs text-muted-foreground">
            <span>{COPY.pricingNote}</span>
            <Link
              to="/pricing"
              className="cg-inline-link font-semibold text-primary hover:underline underline-offset-4"
            >
              View full feature comparison matrix
            </Link>
          </div>
        </section>

        {/* 6. FAQ Accordion */}
        <section
          id="faq"
          className="border-b border-border cg-landing-surface-alt py-16 md:py-24 scroll-mt-16"
          aria-labelledby="faq-heading"
        >
          <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
            <div className="lg:col-span-4 space-y-4">
              <p className="cg-eyebrow">FAQ</p>
              <h2
                id="faq-heading"
                className="cg-font-display text-2xl sm:text-3xl font-bold tracking-tight text-foreground"
              >
                Security and operations questions
              </h2>
              <p className="cg-measure text-sm text-muted-foreground leading-relaxed">
                Direct answers for platform engineers and security reviewers evaluating read-only IAM access.
              </p>
              <div className="pt-1 flex flex-wrap items-center gap-6 text-xs">
                <Link
                  to="/docs"
                  className="cg-inline-link font-semibold text-primary underline underline-offset-4 hover:opacity-90"
                >
                  Read documentation
                </Link>
                <Link
                  to="/contact"
                  className="cg-inline-link font-medium text-foreground underline underline-offset-4 hover:text-primary"
                >
                  Contact engineering
                </Link>
              </div>
            </div>

            <div className="lg:col-span-8 cg-landing-panel-muted px-6 py-2">
              {COPY.faq.map((item) => (
                <details key={item.q} className="cg-faq-item">
                  <summary className="cg-faq-summary">
                    <span>{item.q}</span>
                    <ChevronDown className="h-4 w-4 text-muted-foreground cg-faq-chevron shrink-0" aria-hidden="true" />
                  </summary>
                  <p className="cg-measure pb-4 text-sm text-muted-foreground leading-relaxed">{item.a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        {/* 7. Restrained Final CTA Band */}
        <section className="cg-landing-surface py-16 md:py-24">
          <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8">
            <div className="cg-landing-panel p-8 sm:p-10 flex flex-col md:flex-row md:items-center justify-between gap-6">
              <div className="max-w-xl">
                <h2 className="cg-font-display text-2xl font-bold tracking-tight text-foreground">
                  Audit your enabled AWS regions in read-only mode.
                </h2>
                <p className="cg-measure mt-2 text-sm text-muted-foreground">
                  Launch the CloudFormation template, inspect Price List savings math, and keep complete approval control over every change.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-3 shrink-0">
                <Link to="/signup" className="cg-btn-primary-landing">
                  <span>Start saving for free</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
                <Link to="/signin" className="cg-btn-secondary-landing">
                  Sign in
                </Link>
              </div>
            </div>
          </div>
        </section>
      </main>

      <MarketingFooter />
    </div>
  );
}
