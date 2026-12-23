export const COPY = {
  brand: {
    name: "CostGuard",
    tagline: "AWS Cost Governance",
  },
  hero: {
    eyebrow: "Read-only STS role by default · Zero AWS keys stored",
    headline: "Find the AWS resources you forgot you were paying for.",
    subheadline:
      "CostGuard connects with a read-only cross-account IAM role, prices idle resources from the AWS Price List API, and previews every cleanup with a dry run and backup snapshot before anything changes.",
    primaryCta: "Start saving free",
    secondaryCta: "See how it works",
    trustPoints: [
      "Read-only by default",
      "Dry-run and backup before delete",
      "Append-only audit log",
    ],
  },
  problem: {
    heading: "Idle infrastructure stays on your bill until someone audits every region.",
    summary:
      "Detached EBS volumes linger after node drains, NAT gateways bill hourly with zero traffic, and aged snapshots outlive the instances that created them. CostGuard scans every enabled region in parallel and attributes each resource to its IAM creator or tag owner.",
  },
  howItWorks: [
    {
      step: "01",
      title: "Connect a read-only role",
      description:
        "Launch our CloudFormation template to create CostGuardScanRole with a per-account ExternalId trust condition. No IAM access keys or secret keys are requested or persisted.",
    },
    {
      step: "02",
      title: "Scan and price in USD",
      description:
        "SQS scan workers inspect all enabled AWS regions across 11 checks, calculate monthly USD impact from the AWS Price List API, and map owners from tags and 90-day CloudTrail events.",
    },
    {
      step: "03",
      title: "Dry run, snapshot, and approve",
      description:
        "Inspect the exact AWS API operations via Dry-Run, route changes through Slack or email approvals, capture an EBS snapshot before deletion, and roll back if needed.",
    },
  ],
  estimator: {
    badge: "Illustrative Estimate",
    heading: "Estimate recoverable monthly AWS spend",
    assumption:
      "Illustrative planning range only: assumes typical unattached EBS storage, idle compute, and unassociated IP waste between 12% and 24% of monthly AWS spend. Connect a read-only role for measured figures.",
  },
  pricingNote:
    "Sample evaluation tiers shown below. Self-hosted deployments and AWS Marketplace billing are configurable.",
  faq: [
    {
      q: "Can CostGuard delete running production resources by mistake?",
      a: "No. Newly connected accounts start in read-only scan mode. Remediation requires attaching a separate CostGuardRemediationRole, policies default to Notify-only, AUTO mode only permits low-risk actions after consecutive scans and a 7-day grace period, resources tagged costguard:ignore=true are skipped, and disk deletions take a snapshot first.",
    },
    {
      q: "Which AWS permissions does CostGuard request?",
      a: "Scanning uses Describe and List inventory permissions, CloudWatch metric reads, Resource Groups Tagging reads, CloudTrail LookupEvents, and optional Cost Explorer GetCostAndUsage. The CloudFormation template explicitly denies s3:GetObject, secretsmanager:GetSecretValue, ssm:GetParameter, and kms:Decrypt.",
    },
    {
      q: "How are AWS account credentials stored and isolated?",
      a: "CostGuard does not accept or store AWS IAM access keys. Workers assume your cross-account role using sts:AssumeRole with a unique KMS-encrypted ExternalId to prevent confused-deputy access across tenants.",
    },
    {
      q: "How fast can we revoke access?",
      a: "Immediately. Deleting the CostGuard CloudFormation stack or removing the trust policy principal terminates sts:AssumeRole access in seconds.",
    },
  ],
  onboarding: {
    eyebrow: "First-run setup",
    title: "Connect an AWS account or load the demo workspace",
    subtitle:
      "Deploy the read-only CloudFormation role in under three minutes, or inspect pre-seeded demo data first.",
    sampleCta: "Explore with demo data",
    steps: [
      {
        title: "Connect AWS account",
        detail:
          "Generate a unique ExternalId, launch the CloudFormation stack, and verify sts:AssumeRole.",
      },
      {
        title: "Run your first scan",
        detail:
          "Inspect enabled AWS regions via SQS workers and compute Price List USD estimates.",
      },
      {
        title: "Review and dry-run",
        detail:
          "Check owner attribution, run a Dry-Run execution plan, and approve or ignore findings.",
      },
    ],
  },
  errors: {
    authGeneric: "Incorrect email or password.",
    accountLocked:
      "Too many failed sign-in attempts. Wait 15 minutes before trying again or reset your password.",
    sessionExpired: "Your session expired. Sign in again to continue.",
  },
} as const;
