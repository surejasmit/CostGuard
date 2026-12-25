import { ArrowRight, ArrowUpRight, ChevronDown, Lock, ShieldCheck } from "lucide-react";
import { useId, useState } from "react";
import { Link } from "react-router-dom";
import { CrossAccountFlowDiagram, SystemArchitectureDiagram } from "@/components/ArchitectureDiagrams";
import { MarketingFooter, MarketingHeader } from "@/components/MarketingChrome";
import { ProductScreenshot } from "@/components/ProductScreenshot";
import { ParallaxScrolling } from "@/components/ui/parallax-scrolling";
import { Pricing, type PricingPlan } from "@/components/ui/pricing";
import { COPY } from "@/content/copyDeck";
import "@/styles/landing.css";

const SCANNER_MATRIX = [
  {
    service: "EBS Volumes",
    icon: "/scanners/ebs-volumes.svg",
    threshold: "State = available, unattached > 7d",
    pricing: "Price List GB-month (gp2/gp3/io1)",
    action: "Snapshot + Delete",
  },
  {
    service: "EC2 Instances",
    icon: "/scanners/ec2-instances.svg",
    threshold: "14d CPU < 5% and network < 5 MB/d",
    pricing: "On-Demand regional hourly x 730",
    action: "Stop + Rightsizing hint",
  },
  {
    service: "Elastic IPs",
    icon: "/scanners/elastic-ips.svg",
    threshold: "No AssociationId attached",
    pricing: "$0.005/hr ($3.65/mo per IPv4)",
    action: "Release IP",
  },
  {
    service: "EBS Snapshots & AMIs",
    icon: "/scanners/ebs-snapshots.svg",
    threshold: "Age > 90d, source volume/instance missing",
    pricing: "Snapshot GB-month rate",
    action: "Delete / Deregister",
  },
  {
    service: "ALB / NLB",
    icon: "/scanners/alb-nlb.svg",
    threshold: "0 healthy targets or < 10 req/d over 14d",
    pricing: "Hourly LCU/ALB base rate",
    action: "Delete load balancer",
  },
  {
    service: "RDS Databases",
    icon: "/scanners/rds-databases.svg",
    threshold: "14d connections < 1 or stopped > 7d",
    pricing: "Instance + storage GB-month",
    action: "Advisory / Snapshot",
  },
  {
    service: "S3 Buckets",
    icon: "/scanners/s3-buckets.svg",
    threshold: "Missing lifecycle rules or stale multipart > 7d",
    pricing: "Standard vs IA storage delta",
    action: "Apply lifecycle / Abort multipart uploads",
  },
  {
    service: "NAT Gateways",
    icon: "/scanners/nat-gateways.svg",
    threshold: "< 1 MB traffic over 14d",
    pricing: "$0.045/hr ($32.85+/mo)",
    action: "Approval-gated delete",
  },
  {
    service: "Tag Governance",
    icon: "/scanners/resource-tagging.svg",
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
    <div className="cg-landing-page">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-full focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-primary-foreground"
      >
        Skip to main content
      </a>

      <MarketingHeader />

      <main id="main-content">
        <ParallaxScrolling>
          {/* 1. Waste Scanner Coverage Matrix (Asymmetric 4/8 Grid) */}
          <section
            id="waste-overview"
            className="border-b border-border bg-background py-16 sm:py-20 scroll-mt-16"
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
                <p className="text-sm text-muted-foreground leading-relaxed">
                  {COPY.problem.summary}
                </p>
                <div className="pt-2 flex flex-wrap gap-3 text-xs">
                  <Link to="/docs/iam-permissions" className="font-semibold text-primary hover:underline">
                    Read IAM permissions list
                  </Link>
                  <span className="text-border">|</span>
                  <Link to="/how-it-works" className="font-medium text-foreground hover:underline">
                    Walkthrough
                  </Link>
                </div>
              </div>

              <div className="lg:col-span-8 rounded-[var(--radius)] border border-border bg-card overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse text-xs">
                    <thead>
                      <tr className="border-b border-border bg-background text-muted-foreground font-semibold">
                        <th className="py-3 px-4">Resource</th>
                        <th className="py-3 px-3">Detection Rule</th>
                        <th className="py-3 px-3">USD Pricing Source</th>
                        <th className="py-3 px-4 text-right">Guardrail Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {SCANNER_MATRIX.map((row) => (
                        <tr key={row.service} className="hover:bg-accent/25">
                          <th scope="row" className="py-3 px-4 font-semibold text-foreground whitespace-nowrap">
                            <span className="inline-flex items-center gap-2.5">
                              <img
                                src={row.icon}
                                alt=""
                                width={20}
                                height={20}
                                loading="lazy"
                                className="h-5 w-5 shrink-0"
                              />
                              <span>{row.service}</span>
                            </span>
                          </th>
                          <td className="py-3 px-3 text-muted-foreground">{row.threshold}</td>
                          <td className="py-3 px-3 font-mono text-[11px] text-foreground">{row.pricing}</td>
                          <td className="py-3 px-4 text-right font-mono text-[11px] text-primary whitespace-nowrap">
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

          {/* 2. How It Works: Alternating Text + Real 2x Screenshots */}
          <section
            id="how-it-works"
            className="border-b border-border bg-card py-16 sm:py-24 scroll-mt-16"
            aria-labelledby="how-heading"
          >
            <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 space-y-16">
              <div className="max-w-2xl">
                <p className="cg-eyebrow">How CostGuard Works</p>
                <h2
                  id="how-heading"
                  className="cg-font-display mt-2 text-2xl sm:text-4xl font-bold tracking-tight text-foreground"
                >
                  Every action has a dry run, a backup, and an undo.
                </h2>
              </div>

              {/* Row 1: Connect & Scan */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-10 items-center">
                <div className="lg:col-span-4 space-y-4">
                  <span className="font-mono text-xs font-bold text-primary">01 · CONNECT &amp; SCAN</span>
                  <h3 className="cg-font-display text-xl sm:text-2xl font-bold text-foreground">
                    CloudFormation onboarding with ExternalId verification
                  </h3>
                  <p className="text-sm text-muted-foreground leading-relaxed">
                    {COPY.howItWorks[0].description}
                  </p>
                  <p className="text-sm text-muted-foreground leading-relaxed">
                    {COPY.howItWorks[1].description}
                  </p>
                  <div className="pt-1">
                    <Link
                      to="/docs/cloudformation-onboarding"
                      className="inline-flex items-center gap-1.5 text-xs font-semibold text-primary hover:underline"
                    >
                      View the CloudFormation template on GitHub <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  </div>
                </div>
                <div className="lg:col-span-8">
                  <ProductScreenshot
                    stem="onboarding-2x"
                    focusCrop="accounts"
                    alt="CostGuard AWS Account Connections screen showing CloudFormation ExternalId verification and connected demo accounts"
                    caption="AWS Account Connections: read-only mode vs. optional remediation role status."
                  />
                </div>
              </div>

              {/* Row 2: Dry-Run Preview (Alternating Left Image / Right Text) */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-10 items-center pt-8 border-t border-border">
                <div className="lg:col-span-8 order-2 lg:order-1">
                  <ProductScreenshot
                    stem="dry-run-2x"
                    focusCrop="drawer"
                    alt="CostGuard Dry-Run Execution Preview modal showing policy outcome and planned AWS operations on demo data"
                    caption="Dry-Run Execution Preview: evaluates grace days, exclusion tags, and rollback support before touching AWS."
                  />
                </div>
                <div className="lg:col-span-4 space-y-4 order-1 lg:order-2">
                  <span className="font-mono text-xs font-bold text-primary">02 · DRY-RUN &amp; GUARDRAILS</span>
                  <h3 className="cg-font-display text-xl sm:text-2xl font-bold text-foreground">
                    Preview exact AWS API calls before requesting approval
                  </h3>
                  <p className="text-sm text-muted-foreground leading-relaxed">
                    Every supported action exposes a deterministic Dry-Run execution plan showing policy evaluation (<code className="font-mono text-foreground">OFF / NOTIFY / APPROVAL / AUTO</code>), grace period checks, and pre-delete EBS snapshot steps.
                  </p>
                  <ul className="space-y-2 text-xs text-foreground pt-1">
                    <li>Resources tagged <code className="font-mono bg-background px-1.5 py-0.5 rounded-[var(--radius-sm)] border border-border">costguard:ignore=true</code> are always skipped.</li>
                    <li>Blast-radius caps enforce maximum actions and dollar amounts per run.</li>
                    <li>Failed IAM checks surface the missing permission verbatim.</li>
                  </ul>
                </div>
              </div>

              {/* Row 3: Findings, Approvals & Owner Attribution */}
              <div
                id="features"
                className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-10 items-center pt-8 border-t border-border scroll-mt-20"
              >
                <div className="lg:col-span-4 space-y-4">
                  <span className="font-mono text-xs font-bold text-primary">03 · ATTRIBUTION &amp; AUDIT</span>
                  <h3 className="cg-font-display text-xl sm:text-2xl font-bold text-foreground">
                    Route cleanups to the IAM owner who launched the resource
                  </h3>
                  <p className="text-sm text-muted-foreground leading-relaxed">
                    CostGuard maps each resource to its owner using tag keys first (<code className="font-mono text-foreground">Owner</code>, <code className="font-mono text-foreground">Team</code>, <code className="font-mono text-foreground">CreatedBy</code>) and falls back to CloudTrail <code className="font-mono text-foreground">LookupEvents</code>, clearly labeling unattributed spend instead of guessing.
                  </p>
                  <div className="pt-1 flex flex-wrap items-center gap-4 text-xs">
                    <Link to="/how-it-works" className="font-semibold text-primary hover:underline">
                      See full approval &amp; rollback flow
                    </Link>
                    <Link
                      to="/changelog"
                      className="inline-flex items-center gap-1 font-medium text-foreground/85 hover:text-primary underline underline-offset-4 transition-colors"
                    >
                      Read attribution changelog
                      <ArrowUpRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    </Link>
                  </div>
                </div>
                <div className="lg:col-span-8">
                  <ProductScreenshot
                    stem="owners-2x"
                    focusCrop="owners"
                    alt="CostGuard Cost by Owner view showing per-owner spend, waste breakdown charts, and attribution quality using demo data"
                    caption="Cost by Owner: estimated spend vs. flagged waste, attribution confidence, and alias mapping."
                  />
                </div>
              </div>
            </div>
          </section>

          {/* 3. Wide Architecture Diagram & Security Section */}
          <section
            id="security"
            className="border-b border-border bg-background py-16 sm:py-20 scroll-mt-16"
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
                <div className="lg:col-span-5 lg:text-right">
                  <Link
                    to="/security"
                    className="inline-flex items-center gap-1.5 rounded-full border border-input bg-card px-4 py-2 text-xs font-semibold text-foreground hover:bg-accent hover:text-accent-foreground"
                  >
                    <Lock className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    Read full security &amp; IAM spec
                  </Link>
                </div>
              </div>

              <CrossAccountFlowDiagram />
              <SystemArchitectureDiagram />

              <div className="grid grid-cols-1 md:grid-cols-3 gap-5 pt-2 text-xs">
                <div className="border-t border-border pt-4 space-y-1.5">
                  <div className="font-semibold text-foreground flex items-center gap-2">
                    <ShieldCheck className="h-4 w-4 text-primary" aria-hidden="true" />
                    Explicitly Denied Reads
                  </div>
                  <p className="text-muted-foreground leading-relaxed">
                    The CloudFormation policy includes an explicit Deny on <code className="font-mono text-foreground">s3:GetObject</code>, <code className="font-mono text-foreground">secretsmanager:GetSecretValue</code>, <code className="font-mono text-foreground">ssm:GetParameter</code>, and <code className="font-mono text-foreground">kms:Decrypt</code>.
                  </p>
                </div>
                <div className="border-t border-border pt-4 space-y-1.5">
                  <div className="font-semibold text-foreground">KMS Envelope Encryption</div>
                  <p className="text-muted-foreground leading-relaxed">
                    Role ARNs, External IDs, and Slack webhook targets are encrypted at rest with AWS KMS using per-organization and per-account encryption contexts.
                  </p>
                </div>
                <div className="border-t border-border pt-4 space-y-1.5">
                  <div className="font-semibold text-foreground">Append-Only Audit Trail</div>
                  <p className="text-muted-foreground leading-relaxed">
                    Every role verification, scan run, policy change, approval, execution error, and rollback writes an immutable record with actor and timestamp.
                  </p>
                </div>
              </div>
            </div>
          </section>

          {/* 4. Interactive Savings Estimator */}
          <section
            className="border-b border-border bg-card py-16 scroll-mt-16"
            aria-labelledby="estimator-heading"
          >
            <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8">
              <div className="rounded-[var(--radius)] border border-border bg-background p-6 sm:p-8 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
                <div className="lg:col-span-7 space-y-5">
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
                    <div className="flex items-center justify-between gap-2 mb-1">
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
                    <div className="flex items-center justify-between gap-2 mb-1">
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

                  <p className="text-xs text-muted-foreground leading-relaxed">
                    {COPY.estimator.assumption}
                  </p>
                </div>

                <div className="lg:col-span-5 rounded-[var(--radius)] border border-primary/40 bg-accent/45 p-6">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-accent-foreground">
                    Illustrative Monthly Range
                  </p>
                  <p className="cg-font-mono mt-2 text-3xl font-bold text-primary">
                    ${lowEstimate.toLocaleString("en-US")} to ${highEstimate.toLocaleString("en-US")}
                  </p>
                  <p className="text-xs text-accent-foreground mt-1">estimated USD per month</p>
                  <Link
                    to="/signup"
                    className="mt-5 w-full inline-flex items-center justify-center gap-2 min-h-[40px] rounded-full bg-primary px-4 py-2 text-xs sm:text-sm font-semibold text-primary-foreground hover:opacity-90"
                  >
                    Measure actual waste for free
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                </div>
              </div>
            </div>
          </section>

          {/* 5. Pricing Tiers */}
          <section
            id="pricing"
            className="border-b border-border bg-background py-16 sm:py-20 scroll-mt-16"
            aria-labelledby="pricing-heading"
          >
            <Pricing plans={COSTGUARD_PRICING_PLANS} />
            <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 mt-6 flex flex-wrap items-center justify-between gap-4 text-xs text-muted-foreground">
              <span>{COPY.pricingNote}</span>
              <Link to="/pricing" className="font-semibold text-primary hover:underline">
                View full feature comparison matrix
              </Link>
            </div>
          </section>

          {/* 6. FAQ Accordion */}
          <section
            id="faq"
            className="border-b border-border bg-card py-16 sm:py-20 scroll-mt-16"
            aria-labelledby="faq-heading"
          >
            <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
              <div className="lg:col-span-4 space-y-3">
                <p className="cg-eyebrow">FAQ</p>
                <h2
                  id="faq-heading"
                  className="cg-font-display text-2xl sm:text-3xl font-bold tracking-tight text-foreground"
                >
                  Security and operations questions
                </h2>
                <p className="text-sm text-muted-foreground leading-relaxed">
                  Direct answers for platform engineers and security reviewers evaluating read-only IAM access.
                </p>
                <div className="pt-2 flex flex-wrap gap-6 text-xs">
                  <Link to="/docs" className="font-semibold text-primary underline underline-offset-4 hover:opacity-90">
                    Read documentation
                  </Link>
                  <Link to="/contact" className="font-medium text-foreground underline underline-offset-4 hover:text-primary">
                    Contact engineering
                  </Link>
                </div>
              </div>

              <div className="lg:col-span-8 rounded-[var(--radius)] border border-border bg-background px-6 py-2">
                {COPY.faq.map((item) => (
                  <details key={item.q} className="cg-faq-item">
                    <summary className="cg-faq-summary">
                      <span>{item.q}</span>
                      <ChevronDown className="h-4 w-4 text-muted-foreground cg-faq-chevron shrink-0" aria-hidden="true" />
                    </summary>
                    <p className="pb-4 text-sm text-muted-foreground leading-relaxed">{item.a}</p>
                  </details>
                ))}
              </div>
            </div>
          </section>

          {/* 7. Restrained Final CTA Band */}
          <section className="bg-background py-16">
            <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8">
              <div className="rounded-[var(--radius)] border border-border bg-card p-8 sm:p-10 flex flex-col md:flex-row md:items-center justify-between gap-6">
                <div className="max-w-xl">
                  <h2 className="cg-font-display text-2xl font-bold tracking-tight text-foreground">
                    Audit your enabled AWS regions in read-only mode.
                  </h2>
                  <p className="mt-2 text-sm text-muted-foreground">
                    Launch the CloudFormation template, inspect Price List savings math, and keep complete approval control over every change.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-3 shrink-0">
                  <Link
                    to="/signup"
                    className="inline-flex items-center gap-2 min-h-[42px] rounded-full bg-primary px-5 py-2 text-sm font-semibold text-primary-foreground hover:opacity-90"
                  >
                    Start saving for free
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                  <Link
                    to="/signin"
                    className="inline-flex items-center min-h-[42px] rounded-full border border-foreground/40 bg-background px-5 py-2 text-sm font-semibold text-foreground hover:bg-muted"
                  >
                    Sign in
                  </Link>
                </div>
              </div>
            </div>
          </section>
        </ParallaxScrolling>
      </main>

      <MarketingFooter />
    </div>
  );
}
