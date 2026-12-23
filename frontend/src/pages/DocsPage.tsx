import { useEffect } from "react";
import { Link, useParams } from "react-router-dom";
import { CopyButton } from "@/components/DeveloperTools";
import { MarketingShell } from "@/components/MarketingChrome";
import { ProductScreenshot } from "@/components/ProductScreenshot";

interface DocSection {
  id: string;
  heading: string;
  body: string[];
  code?: { lang: string; content: string };
}

interface DocArticle {
  slug: string;
  group: string;
  title: string;
  summary: string;
  sections: DocSection[];
  screenshot?: {
    stem: "onboarding-2x" | "dry-run-2x" | "owners-2x" | "audit-log-2x";
    alt: string;
    caption: string;
  };
}

const DOC_ARTICLES: DocArticle[] = [
  {
    slug: "cloudformation-onboarding",
    group: "Getting Started",
    title: "CloudFormation Onboarding",
    summary:
      "Connect an AWS account using a least-privilege IAM role and a workspace-unique ExternalId.",
    screenshot: {
      stem: "onboarding-2x",
      alt: "CostGuard AWS Account Connections screen with CloudFormation onboarding steps",
      caption: "Step-by-step CloudFormation onboarding in CostGuard (Demo data).",
    },
    sections: [
      {
        id: "overview",
        heading: "1. Generate an ExternalId",
        body: [
          "Open AWS Accounts in CostGuard, enter a label such as payments-staging, and generate a unique ExternalId. CostGuard encrypts the ExternalId with AWS KMS before persisting it.",
          "By default, only CostGuardScanRole (read-only) is created. Leave Include optional Remediation Role unchecked until your team is ready to approve writes.",
        ],
      },
      {
        id: "stack-parameters",
        heading: "2. CloudFormation parameters",
        body: [
          "Launch the pre-filled CloudFormation console URL or deploy infra/cloudformation/costguard-onboarding.yaml using the AWS CLI:",
        ],
        code: {
          lang: "bash",
          content: `aws cloudformation deploy \\
  --stack-name CostGuard-Onboarding \\
  --template-file infra/cloudformation/costguard-onboarding.yaml \\
  --capabilities CAPABILITY_NAMED_IAM \\
  --parameter-overrides \\
    CostGuardPrincipalArn=arn:aws:iam::631865398827:root \\
    ExternalId=<your-generated-external-id> \\
    EnableRemediationRole=false`,
        },
      },
      {
        id: "verify-role",
        heading: "3. Verify sts:AssumeRole",
        body: [
          "Copy the CostGuardScanRole output ARN from CloudFormation and paste it into Step 3 in CostGuard. The API executes sts:AssumeRole with your ExternalId, stores no access keys, and marks the account connected.",
        ],
      },
    ],
  },
  {
    slug: "iam-permissions",
    group: "Security & IAM",
    title: "IAM Permission Reference",
    summary:
      "Complete list of read-only API calls, explicit Deny statements, and optional remediation permissions.",
    sections: [
      {
        id: "scan-role",
        heading: "CostGuardScanRole (Read-Only)",
        body: [
          "Attached to every account by default. Grants Describe and List inventory calls across EC2, EBS, Elastic IPs, Snapshots, AMIs, ELBv2, RDS, S3 bucket configuration, CloudWatch metrics, Resource Groups Tagging, and CloudTrail LookupEvents.",
        ],
        code: {
          lang: "json",
          content: `{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "CostGuardReadOnlyInventory",
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeRegions",
        "ec2:DescribeInstances",
        "ec2:DescribeVolumes",
        "ec2:DescribeAddresses",
        "ec2:DescribeSnapshots",
        "ec2:DescribeImages",
        "ec2:DescribeNatGateways",
        "elasticloadbalancing:DescribeLoadBalancers",
        "elasticloadbalancing:DescribeTargetHealth",
        "rds:DescribeDBInstances",
        "s3:ListAllMyBuckets",
        "s3:GetBucketLifecycleConfiguration",
        "s3:ListBucketMultipartUploads",
        "cloudwatch:GetMetricStatistics",
        "tag:GetResources",
        "cloudtrail:LookupEvents"
      ],
      "Resource": "*"
    }
  ]
}`,
        },
      },
      {
        id: "explicit-deny",
        heading: "Explicit Deny Guardrails",
        body: [
          "To guarantee CostGuard never reads customer payloads or secrets even if broad managed policies exist, the stack enforces an explicit Deny:",
        ],
        code: {
          lang: "json",
          content: `{
  "Sid": "DenySensitivePayloadReads",
  "Effect": "Deny",
  "Action": [
    "s3:GetObject",
    "secretsmanager:GetSecretValue",
    "ssm:GetParameter",
    "ssm:GetParameters",
    "kms:Decrypt"
  ],
  "Resource": "*"
}`,
        },
      },
      {
        id: "remediation-role",
        heading: "CostGuardRemediationRole (Optional)",
        body: [
          "Created only when EnableRemediationRole=true. Required for delete_volume (paired with ec2:CreateSnapshot), stop_instance, release_eip, delete_snapshot, delete_load_balancer, and add_s3_lifecycle.",
        ],
      },
    ],
  },
  {
    slug: "guardrails-and-dry-run",
    group: "Operations",
    title: "Guardrails, Dry-Run & Rollback",
    summary:
      "How policies, grace periods, exclusion tags, EBS snapshots, and rollbacks prevent accidental outages.",
    screenshot: {
      stem: "dry-run-2x",
      alt: "Dry-Run Execution Preview modal in CostGuard",
      caption: "Dry-Run modal displaying policy outcome and planned AWS operations (Demo data).",
    },
    sections: [
      {
        id: "policy-modes",
        heading: "Policy Modes",
        body: [
          "Each action type supports four independent modes: OFF (skip), NOTIFY (alert only), APPROVAL (queue for Owner/Admin sign-off), and AUTO (execute low-risk actions automatically after grace checks).",
          "AUTO mode rejects medium and high-risk findings unless allow_medium_high_auto is explicitly enabled, and enforces max_actions_per_run and max_savings_per_run_usd blast caps.",
        ],
      },
      {
        id: "exclusion-tags",
        heading: "Exclusion Tags & Grace Periods",
        body: [
          "Tag any AWS resource with costguard:ignore=true to exclude it from remediation across all policies. By default, resources must remain idle for 7 days and 2 consecutive scans before AUTO remediation triggers.",
        ],
      },
      {
        id: "backup-rollback",
        heading: "Pre-Delete Snapshots & Rollback",
        body: [
          "Before deleting an unattached EBS volume, the remediation worker creates a tagged EBS snapshot and persists its snapshot_id in backup_ref. Triggering Rollback recreates the volume from that snapshot or restarts a stopped EC2 instance.",
        ],
      },
    ],
  },
  {
    slug: "owner-attribution",
    group: "Operations",
    title: "IAM Owner Cost Attribution",
    summary:
      "Resolve spend and waste to engineers and teams via resource tags, CloudTrail events, and Cost Explorer.",
    screenshot: {
      stem: "owners-2x",
      alt: "Cost by Owner attribution screen with charts and table",
      caption: "Cost by Owner charts and attribution quality summary (Demo data).",
    },
    sections: [
      {
        id: "resolution-order",
        heading: "Attribution Resolution Order",
        body: [
          "1. Tag match (High confidence): checks configured tag keys in priority order (Owner, Team, CreatedBy, aws:createdBy).",
          "2. CloudTrail LookupEvents (Medium confidence): matches RunInstances, CreateVolume, AllocateAddress, and CreateNatGateway creation events inside the 90-day lookup window.",
          "3. Unattributed: resources without tags or recent creation events are marked Unattributed with the exact reason rather than guessed.",
        ],
      },
      {
        id: "cost-explorer",
        heading: "Cost Explorer Reconciliation",
        body: [
          "When Cost Explorer reconciliation is enabled and your Owner cost-allocation tag is activated in AWS Billing, CostGuard compares monthly Price List estimates against billed MTD figures.",
        ],
      },
    ],
  },
  {
    slug: "api-and-webhooks",
    group: "Developers",
    title: "REST API & Idempotency",
    summary:
      "Key API endpoints, cookie + CSRF authentication, and X-Idempotency-Key behavior.",
    sections: [
      {
        id: "auth-headers",
        heading: "Authentication & CSRF",
        body: [
          "Browser sessions issue short-lived httpOnly SameSite access and refresh cookies. Unsafe methods (POST, PUT, PATCH, DELETE) verify the X-CSRF-Token header against the cg_csrf_token cookie.",
        ],
      },
      {
        id: "idempotent-requests",
        heading: "Idempotent Scans & Remediations",
        body: [
          "Pass X-Idempotency-Key on POST /api/v1/scans, PATCH /api/v1/findings/bulk-status, and POST /api/v1/remediations/findings/{id}/request to safely retry requests without duplicating jobs.",
        ],
        code: {
          lang: "bash",
          content: `curl -X POST https://your-host/api/v1/remediations/dry-run \\
  -H "Content-Type: application/json" \\
  -H "X-CSRF-Token: <csrf-token>" \\
  -d '{"finding_id": "<finding-uuid>"}'`,
        },
      },
    ],
  },
];

export function DocsPage() {
  const { slug } = useParams<{ slug?: string }>();
  const article = DOC_ARTICLES.find((d) => d.slug === slug) ?? DOC_ARTICLES[0];

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [article.slug]);

  const groups = Array.from(new Set(DOC_ARTICLES.map((d) => d.group)));

  return (
    <MarketingShell>
      <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 py-10 lg:py-14">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
          {/* Left Navigation Tree */}
          <aside aria-label="Documentation navigation" className="lg:col-span-3 lg:sticky lg:top-24 space-y-5">
            {groups.map((grp) => (
              <div key={grp} className="space-y-1.5">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground px-2.5">
                  {grp}
                </div>
                <ul className="space-y-0.5">
                  {DOC_ARTICLES.filter((d) => d.group === grp).map((item) => {
                    const active = item.slug === article.slug;
                    return (
                      <li key={item.slug}>
                        <Link
                          to={`/docs/${item.slug}`}
                          className={`block rounded-[var(--radius-md)] px-2.5 py-1.5 text-xs sm:text-sm transition-colors ${
                            active
                              ? "bg-accent text-accent-foreground font-semibold border border-primary/35"
                              : "text-muted-foreground hover:text-foreground hover:bg-muted/60"
                          }`}
                        >
                          {item.title}
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </aside>

          {/* Center Article Content */}
          <article className="lg:col-span-6 space-y-8 min-w-0">
            <header className="border-b border-border pb-5 space-y-2">
              <div className="cg-eyebrow">{article.group}</div>
              <h1 className="cg-font-display text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
                {article.title}
              </h1>
              <p className="text-sm text-muted-foreground leading-relaxed">{article.summary}</p>
            </header>

            {article.screenshot && (
              <ProductScreenshot
                stem={article.screenshot.stem}
                alt={article.screenshot.alt}
                caption={article.screenshot.caption}
              />
            )}

            <div className="space-y-8">
              {article.sections.map((sec) => (
                <section key={sec.id} id={sec.id} className="scroll-mt-24 space-y-3">
                  <h2 className="text-lg font-bold text-foreground">{sec.heading}</h2>
                  {sec.body.map((para) => (
                    <p key={para} className="text-sm text-muted-foreground leading-relaxed">
                      {para}
                    </p>
                  ))}
                  {sec.code && (
                    <div className="rounded-[var(--radius-md)] border border-border bg-card overflow-hidden">
                      <div className="flex items-center justify-between border-b border-border px-3.5 py-2 text-[11px] font-mono text-muted-foreground">
                        <span>{sec.code.lang}</span>
                        <CopyButton value={sec.code.content} label={`${sec.heading} code`} />
                      </div>
                      <pre className="p-4 font-mono text-xs text-foreground overflow-x-auto leading-relaxed">
                        <code>{sec.code.content}</code>
                      </pre>
                    </div>
                  )}
                </section>
              ))}
            </div>
          </article>

          {/* Right "On this page" TOC */}
          <aside aria-label="On this page" className="hidden lg:block lg:col-span-3 lg:sticky lg:top-24 border-l border-border pl-5 space-y-3">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
              On this page
            </div>
            <ul className="space-y-2 text-xs">
              {article.sections.map((sec) => (
                <li key={sec.id}>
                  <a href={`#${sec.id}`} className="text-muted-foreground hover:text-primary transition-colors">
                    {sec.heading}
                  </a>
                </li>
              ))}
            </ul>
          </aside>
        </div>
      </div>
    </MarketingShell>
  );
}
