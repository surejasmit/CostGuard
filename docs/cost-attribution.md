# Cost Attribution by Owner — Permissions, Limitations & Privacy Guide

CostGuard attributes AWS monthly spend and flagged waste across IAM users, assumed-role sessions, root, AWS services, and teams without storing user passwords or long-term access keys.

---

## 1. Attribution Priority & Confidence Levels

1. **Tag-Based (`method="tag"`, `confidence="high"`)**
   - Checks customer-configured tag keys in priority order (default: `Owner`, `CreatedBy`, `Team`, `aws:createdBy`) across `resourcegroupstaggingapi:GetResources` and service-native tag calls.
   - Normalized via `parse_created_by_identity` and resolved through `OwnerMapping` aliases (`raw_identity -> display_name, team`).
2. **CloudTrail Creation Event (`method="cloudtrail"`, `confidence="medium"`)**
   - Falls back to read-only `cloudtrail:LookupEvents` over the trailing **90 days** for creation events (`RunInstances`, `CreateVolume`, `AllocateAddress`, `CreateSnapshot`, `CreateImage`, `CreateLoadBalancer`, `CreateNatGateway`, `CreateDBInstance`, `CreateBucket`).
   - Resolves `userIdentity` (`IAMUser`, `AssumedRole`, `Root`, `AWSService`, `FederatedUser`).
   - Persists creation lookups in `resource_attribution` so subsequent scans do not re-query CloudTrail for previously resolved creators.
   - Throttles per-region queries (`CLOUDTRAIL_LOOKUP_MIN_INTERVAL_SECONDS`, default `0.55s`) with exponential backoff on `ThrottlingException`.
3. **Optional Athena History (`athena_enabled=true`)**
   - Feature-flagged path querying customer CloudTrail S3 logs via Amazon Athena for resources created more than 90 days ago when `ATHENA_CLOUDTRAIL_DATABASE`, `ATHENA_CLOUDTRAIL_TABLE`, and `ATHENA_OUTPUT_LOCATION` are configured.
4. **Fallback (`owner="Unattributed"`, `method="none"`, `confidence="none"`)**
   - Records an explicit reason (`no tag`, `event older than 90 days`, `event not found`, or `cloudtrail access denied`) and highlights unattributed cost % so teams can add owner tags.

---

## 2. IAM Permissions Added to `CostGuardScanRole`

Every attribution permission in [costguard-onboarding.yaml](file:///d:/Projects/Cost-Optimizer/infra/cloudformation/costguard-onboarding.yaml) is strictly **read-only** and paired with `ExplicitDenyObjectAndSecretReads` (`s3:GetObject`, `secretsmanager:GetSecretValue`, `ssm:GetParameter*`, `kms:Decrypt` denied):

| Permission | Policy Sid | Why It Is Needed |
| :--- | :--- | :--- |
| `tag:GetResources` | `ReadResourceTags` | Bulk-read resource tags across regions (`Tag`/`CreatedBy`/`Owner`) in a single paginated API pass instead of per-resource lookups. |
| `cloudtrail:LookupEvents` | `ReadCloudTrailCreationEvents` | Look up resource creation events (`RunInstances`, `CreateVolume`, etc.) within the 90-day AWS management event history when owner tags are missing. |
| `ce:GetCostAndUsage` | `ReadCostExplorerAttribution` | Retrieve month-to-date unblended AWS billed spend grouped by the active owner cost-allocation tag when `cost_explorer_enabled=true`. |

---

## 3. Known Limitations & Cost Reconciliation Margin

- **90-Day CloudTrail API Retention**: `cloudtrail:LookupEvents` returns management events for only the past **90 days**. Older untagged resources show `"event older than 90 days"` unless `athena_enabled` is configured against a customer CloudTrail S3 bucket.
- **S3 Global Bucket Creation Events**: AWS frequently records `CreateBucket` in `us-east-1` regardless of target bucket region; CostGuard checks the bucket's region first and falls back to `us-east-1`.
- **Cost Explorer Tag Activation Delay & Forward-Only Rule**:
  - Enabling a user-defined cost-allocation tag (e.g., `Owner` or `CreatedBy`) or `aws:createdBy` in **AWS Billing -> Cost Allocation Tags** requires up to **24 hours** to activate and **applies going forward only** — AWS does not backfill historical Cost Explorer rows for periods prior to activation.
  - Because `CostGuard` estimates monthly run-rate from AWS Price List on-demand hourly/GB rates while AWS Cost Explorer reports **month-to-date unblended billed spend** (affected by mid-month launches, Free Tier quotas, Savings Plans / Reserved Instances, and data-transfer charges), estimated vs. billed columns display both numbers and their exact `$` / `%` variance rather than overwriting estimates. Under steady-state on-demand test workloads active for a full billing window, estimated monthly cost tracks billed cost closely within expected prorated/data-transfer margins.

---

## 4. Privacy, PII & Retention Governance

- **Personal Data Handling**: IAM usernames, federated usernames, and assumed-role session identifiers (`userIdentity`) are treated as personal data:
  - Protected behind JWT auth, tenant isolation (`org_id`), and RBAC (`VIEWER` read-only, `ADMIN`/`OWNER` write).
  - Never logged in raw CloudTrail JSON form: CostGuard extracts and stores **only** `event_id`, `event_name`, `event_time`, `identity_type`, and normalized `raw_identity` in `evidence_json`.
  - Every settings change, owner-mapping CRUD operation, refresh, weekly digest, and pre-action owner notification (`attribution.refreshed`, `attribution.settings_updated`, `owner_mapping.*`, `attribution.digest_sent`, `remediation.owner_notified`) is recorded in `audit_logs`.
- **Retention**: Configurable per connected AWS account via `attribution_settings.retention_days` (default **90 days**, range `7–3650`). Decommissioned resources are pruned from `resource_attribution` automatically when absent from scanned regions.

---

## 5. Policy Integration & Weekly Digests

- **Owner-Scoped Remediation Policies**: `remediation_policies.scoped_owners` restricts `AUTO` remediation to findings whose attributed owner matches the allowlist (empty list `[]` = applies to all owners). Resources outside `scoped_owners` fall back safely to `notify`.
- **Pre-Action Owner Alert**: When `notify_owner_before_auto=true`, CostGuard sends a pre-action notice to configured Slack/email channels naming the attributed owner and resource before executing automatic remediation.
- **Weekly Per-Owner Digest**: Summarizes wasted monthly/weekly USD and top findings per owner (`POST /api/v1/accounts/{id}/attribution/send-digest`, and dispatched automatically when weekly scan schedules run).
