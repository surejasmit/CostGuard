# CostGuard Product Copy Deck

Single source of truth matching runtime copy in [copyDeck.ts](file:///d:/Projects/Cost-Optimizer/frontend/src/content/copyDeck.ts) and UI templates.

---

## 1. Brand & Navigation

- **Brand Name**: CostGuard
- **Tagline**: AWS Cost Governance
- **Top Navigation Links**: Features · How it works · Security · Pricing · FAQ · Sign in · Get started

---

## 2. Public Landing Page (`/`)

### Hero
- **Eyebrow Badge**: `Read-only STS role by default · No AWS keys stored`
- **H1**: `Stop paying for AWS you don't use.`
- **Subheadline**: `CostGuard finds wasted cloud spend in minutes and cleans it up safely, with approvals, backups, and a full audit trail.`
- **Primary CTA**: `Start saving free`
- **Secondary CTA**: `See how it works`
- **Trust & Footnote Line**: `Audit all regions in minutes · Cancel or revoke IAM role anytime · * Illustrative example figures shown for idle AWS resources.`

### Problem Section
- **Eyebrow**: `WASTE DETECTION ACROSS EVERY AWS REGION`
- **Heading**: `Cloud waste hides in plain sight`
- **Body**: `Forgotten volumes after instance terminations, oversized compute left running over weekends, and detached IP addresses accumulate silently on monthly AWS bills across regions.`
- **Illustrative Example Mini-Cards**: Idle compute (`~$62/mo *`), Forgotten storage (`~$120/mo *`), Orphaned networking (`~$45/mo *`).

### How It Works (3 Steps)
1. **Step 01 · Connect** (`Secure STS role, zero keys`): `Deploy CostGuard's CloudFormation template to create CostGuardScanRole with a unique per-account ExternalId trust policy.`
2. **Step 02 · Scan** (`Every active AWS region`): `SQS scan workers inspect EC2, EBS, EIPs, Snapshots, AMIs, ALBs/NLBs, RDS, NAT gateways, S3, and IAM owners in parallel.`
3. **Step 03 · Save** (`Approve or auto-fix safely`): `Preview exact dry-run actions, require human approval above risk thresholds, snapshot before deleting, and roll back in one click.`

### Interactive Estimator
- **Eyebrow**: `Interactive Savings Estimator`
- **Heading**: `Estimate your monthly recoverable spend`
- **Assumption Disclosure**: `Illustrative estimate only: modeled on an assumed 12%–24% waste range across idle EC2, orphaned EBS, unassociated Elastic IPs, and idle NAT/LBs. Connect a read-only IAM role to calculate actual savings from AWS Price List rates.`

### Trademark Disclaimer
- `AWS and Amazon Web Services are trademarks of Amazon.com, Inc. or its affiliates. CostGuard is an independent product and is not affiliated with or endorsed by Amazon.`

### Pricing Notice
- `Sample pricing tiers shown for evaluation layout only — self-hosted and cloud billing options are configurable.`

### FAQ Summary
- *Can CostGuard delete running production resources by mistake?* — No. Read-only by default, grace periods (`min_consecutive_scans`), `costguard:ignore=true` exclusions, Dry-Run previews, and EBS snapshots before deletion.
- *What AWS permissions does CostGuard require?* — `Describe*` inventory, CloudWatch reads, Resource Groups Tagging reads, CloudTrail `LookupEvents`, optional Cost Explorer `GetCostAndUsage`; explicitly denies `s3:GetObject`, `secretsmanager:GetSecretValue`, `ssm:GetParameter`, and `kms:Decrypt`.
- *How do you protect AWS account credentials?* — Short-lived `sts:AssumeRole` sessions verified with a customer-unique `ExternalId`; Role ARNs & External IDs KMS-encrypted at rest.

---

## 3. Authentication & Onboarding

- **Sign Up Title**: `Create your CostGuard workspace`
  - **Subtitle**: `Start scanning AWS waste safely in minutes. No credit card or AWS keys required.`
  - **Submit Button**: `Create account` / `Creating workspace...`
- **Sign In Title**: `Sign in to your workspace`
  - **Subtitle**: `Review AWS waste findings, approve remediations, and track savings across accounts.`
  - **Submit Button**: `Sign in` / `Signing in...`
- **Forgot Password Title**: `Reset your password`
  - **Subtitle**: `Enter your work email and we'll send a single-use reset link valid for 60 minutes.`
- **Verify Email Title**: `Verify your email address`
  - **Subtitle**: `Confirm your inbox to receive scan summaries, approval links, and alert notifications.`
- **First-Run Onboarding Checklist**:
  - **Eyebrow**: `First-run setup`
  - **Heading**: `Finish connecting your AWS workspace`
  - **Subtitle**: `Connect an IAM read-only role or explore immediately using an isolated sample AWS sandbox.`
  - **Secondary CTA**: `Explore with sample data`

---

## 4. Errors, Confirmation Dialogs, Empty States & Toasts

- **Generic Sign-In Failure** (non-enumerating): `Incorrect email or password.`
- **Account Lockout (HTTP 429)**: `Too many failed sign-in attempts. Please wait 15 minutes before trying again or reset your password.`
- **Session Expired**: `Your session expired. Sign in again to continue where you left off.`
- **Empty Findings State**: `No open wasted resources detected yet. Run a scan from AWS Accounts or Scan History.`
- **Action Button Copy Pattern**:
  - `Remove idle NAT gateway — save $32.85/mo`
  - `Release unused IP — save $3.65/mo`
  - `Delete unattached EBS volume — save $8.00/mo`
- **Confirmation Modal (Remediate / Rollback)**: `This action invokes AWS via your scoped CostGuardRemediationRole, snapshots EBS volumes prior to deletion where applicable, and records an immutable audit event. Review the Dry-Run execution plan above before proceeding.`
- **Toast Patterns**:
  - `Scan <id> queued — scanning AWS regions in background`
  - `Finding marked ignored` (with instant Undo rollback on failure)
  - `Sample workspace "Sample Sandbox AWS (Demo)" loaded with demo findings.`
