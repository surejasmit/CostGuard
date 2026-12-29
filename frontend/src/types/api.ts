export type UserRole = "owner" | "admin" | "viewer";

export interface User {
  id: string;
  org_id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  email_verified?: boolean;
  theme_preference?: "light" | "dark" | "system";
  totp_enabled?: boolean;
  created_at: string;
}

export interface AuthConfig {
  oauth_enabled: boolean;
  totp_enabled: boolean;
  environment: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface AwsAccount {
  id: string;
  org_id: string;
  name: string;
  aws_account_id: string | null;
  role_arn: string | null;
  has_remediation_role: boolean;
  status: "pending" | "connected" | "error";
  last_error: string | null;
  last_verified_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface OnboardingInitResponse {
  account_id: string;
  name: string;
  external_id: string;
  launch_stack_url: string;
  template_url: string;
  platform_principal_arn: string;
  status: string;
}

export interface RemediationSetupResponse {
  account_id: string;
  name: string;
  aws_account_id: string | null;
  role_arn: string | null;
  has_remediation_role: boolean;
  external_id: string;
  launch_stack_url: string;
  template_url: string;
  platform_principal_arn: string;
}

export interface VerifyAccountResponse {
  account_id: string;
  status: "pending" | "connected" | "error";
  aws_account_id: string | null;
  assumed_arn: string | null;
  remediation_verified: boolean | null;
  error_message: string | null;
  verified_at: string | null;
}

export interface ScanJob {
  id: string;
  aws_account_id: string;
  trigger: "manual" | "scheduled";
  status: "pending" | "running" | "completed" | "partial" | "failed";
  regions_scanned: string[];
  findings_count: number;
  total_monthly_savings_usd: string;
  region_errors: Record<string, string>;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface Finding {
  id: string;
  aws_account_id: string;
  resource_id: string;
  resource_arn: string | null;
  region: string;
  resource_type: string;
  reason: string;
  evidence: Record<string, unknown>;
  tags: Record<string, string>;
  estimated_monthly_savings_usd: string;
  risk_level: "low" | "medium" | "high";
  recommended_action: string;
  status: "open" | "ignored" | "approved" | "remediated" | "resolved";
  consecutive_scans: number;
  first_seen_at: string;
  last_seen_at: string;
  iac_managed?: boolean;
  iac_provider?: string | null;
  iac_source?: string | null;
  iac_details?: {
    managed?: boolean;
    provider?: string;
    source?: string;
    matched_tag?: string;
    stack_name?: string;
    owner?: string;
    user_agent?: string;
  } | null;
}

export interface FindingListResponse {
  total: number;
  limit: number;
  offset: number;
  total_monthly_savings_usd: string;
  items: Finding[];
}

export interface SummaryBucket {
  key: string;
  count: number;
  monthly_savings_usd: string;
}

export interface DashboardOverview {
  total_monthly_waste_usd: string;
  savings_realized_usd: string;
  open_findings_count: number;
  pending_approvals_count: number;
  connected_accounts_count: number;
  trends: Array<{
    scan_id: string;
    date: string;
    monthly_savings_usd: string;
    findings_count: number;
  }>;
  by_resource_type: SummaryBucket[];
  by_region: SummaryBucket[];
  by_account: Array<{
    account_id: string;
    account_name: string;
    aws_account_id: string | null;
    count: number;
    monthly_savings_usd: string;
  }>;
}

export type PolicyMode = "off" | "notify" | "approval" | "auto";

export interface RemediationPolicy {
  id: string;
  action_type: string;
  mode: PolicyMode;
  grace_period_days: number;
  min_consecutive_scans: number;
  allow_medium_high_auto: boolean;
  max_actions_per_run: number;
  max_savings_per_run_usd: string;
  excluded_tags: Record<string, string>;
  excluded_resource_ids: string[];
  scoped_owners: string[];
  notify_owner_before_auto: boolean;
  updated_at: string;
}

export interface RemediationJob {
  id: string;
  aws_account_id: string;
  finding_id: string;
  action_type: string;
  status:
    | "pending_approval"
    | "approved"
    | "queued"
    | "running"
    | "succeeded"
    | "failed"
    | "rejected"
    | "rolled_back";
  decision_reason: string | null;
  backup_ref: Record<string, unknown>;
  result_details: Record<string, unknown>;
  error_message: string | null;
  executed_at: string | null;
  rolled_back_at: string | null;
  created_at: string;
}

export interface DryRunResponse {
  finding_id: string;
  dry_run: boolean;
  policy_decision: {
    outcome: string;
    policy_mode: string;
    reason: string;
    guardrails: Record<string, unknown>;
  };
  execution_plan: {
    action: string;
    region: string;
    resource_id: string;
    steps: string[];
    supports_rollback: boolean;
    estimated_monthly_savings_usd: number;
  };
}

export interface ScanSchedule {
  id: string;
  aws_account_id: string;
  cadence: "daily" | "weekly";
  hour_utc: number;
  day_of_week: string | null;
  cron_expression: string;
  enabled: boolean;
  last_run_at: string | null;
  next_run_at: string | null;
}

export interface NotificationChannel {
  id: string;
  name: string;
  channel_type: "slack" | "email";
  target_preview: string;
  enabled: boolean;
  notify_on_scan_summary: boolean;
  notify_on_approval_request: boolean;
  notify_on_action_result: boolean;
  notify_on_failure: boolean;
}

export interface AuditLogEntry {
  id: string;
  actor_user_id: string | null;
  action: string;
  target_type: string;
  target_id: string;
  status: string;
  details: Record<string, unknown>;
  created_at: string;
}

export type OwnerType = "iam_user" | "assumed_role" | "root" | "service" | "unknown";
export type AttributionMethod = "tag" | "cloudtrail" | "none";
export type AttributionConfidence = "high" | "medium" | "none";

export interface AttributionSettings {
  id: string;
  account_id: string;
  tag_keys: string[];
  cloudtrail_enabled: boolean;
  athena_enabled: boolean;
  cost_explorer_enabled: boolean;
  retention_days: number;
  updated_at: string;
}

export interface OwnerMapping {
  id: string;
  account_id: string;
  raw_identity: string;
  display_name: string;
  team: string | null;
  created_at: string;
  updated_at: string;
}

export interface OwnerDailyPoint {
  date: string;
  estimated_cost_usd: string;
  waste_cost_usd: string;
  billed_cost_usd: string | null;
}

export interface OwnerCostItem {
  owner: string;
  owner_types: OwnerType[];
  resource_count: number;
  estimated_monthly_cost_usd: string;
  waste_monthly_cost_usd: string;
  billed_monthly_cost_usd: string | null;
  variance_usd: string | null;
  variance_pct: string | null;
  share_pct: string;
  trend: OwnerDailyPoint[];
}

export interface OwnersListResponse {
  account_id: string;
  total: number;
  limit: number;
  offset: number;
  total_estimated_cost_usd: string;
  total_waste_cost_usd: string;
  total_billed_cost_usd: string | null;
  unattributed_cost_usd: string;
  unattributed_share_pct: string;
  items: OwnerCostItem[];
}

export interface LinkedFindingSummary {
  id: string;
  resource_type: string;
  reason: string;
  risk_level: string;
  estimated_monthly_savings_usd: string;
  recommended_action: string;
  status: string;
}

export interface AttributedResourceItem {
  id: string;
  resource_id: string;
  resource_arn: string | null;
  resource_type: string;
  region: string;
  owner: string;
  owner_type: OwnerType;
  method: AttributionMethod;
  confidence: AttributionConfidence;
  evidence_json: Record<string, unknown>;
  estimated_monthly_cost_usd: string;
  waste_monthly_cost_usd: string;
  first_seen: string;
  last_verified: string;
  findings: LinkedFindingSummary[];
}

export interface OwnerResourcesResponse {
  account_id: string;
  owner: string;
  total: number;
  limit: number;
  offset: number;
  items: AttributedResourceItem[];
}

export interface AttributionBreakdownBucket {
  key: string;
  count: number;
  pct: string;
  estimated_cost_usd: string;
}

export interface AttributionSummaryResponse {
  account_id: string;
  total_resources: number;
  attributed_resources: number;
  unattributed_resources: number;
  attributed_pct: string;
  unattributed_pct: string;
  total_estimated_cost_usd: string;
  unattributed_cost_usd: string;
  by_method: AttributionBreakdownBucket[];
  by_confidence: AttributionBreakdownBucket[];
}

export interface AttributionRefreshResponse {
  account_id: string;
  resources_inventoried: number;
  owners_count: number;
  regions_scanned: string[];
  refreshed_at: string;
  status: string;
  message_id: string | null;
}

export type BillingPlanTier = "starter" | "growth" | "team";
export type BillingCycle = "monthly" | "annual";
export type BillingCurrency = "INR" | "USD";

export interface BillingPlanCatalogItem {
  plan: BillingPlanTier;
  label: string;
  max_aws_accounts: number | null;
  bullets?: string[];
  monthly_inr: number;
  annual_inr_per_month: number;
  annual_inr_total: number;
  monthly_usd: number;
  annual_usd_per_month: number;
  annual_usd_total: number;
  inr_configured: boolean;
  usd_configured: boolean;
}

export interface BillingStatusResponse {
  org_id: string;
  effective_plan: BillingPlanTier;
  stored_plan: BillingPlanTier;
  plan_label: string;
  subscription_status: string;
  billing_cycle: string | null;
  razorpay_subscription_id: string | null;
  current_period_end: string | null;
  grace_period_ends_at: string | null;
  accounts_used: number;
  account_limit: number | null;
  features: Record<string, boolean>;
  razorpay_configured: boolean;
  test_mode_only: boolean;
  is_owner: boolean;
  support_email: string;
  plans: BillingPlanCatalogItem[];
}

export interface SyncSubscriptionResponse {
  status: string;
  effective_plan: BillingPlanTier;
  plan_label: string;
  unlocked: boolean;
  message: string;
}

export type BillingSupportCategory =
  | "payment_failed"
  | "plan_not_unlocked"
  | "double_charge"
  | "invoice_refund"
  | "other";

export interface BillingSupportQueryItem {
  id: string;
  category: BillingSupportCategory | string;
  subject: string;
  message: string;
  user_email: string;
  razorpay_payment_id: string | null;
  razorpay_subscription_id: string | null;
  plan_at_submission: string;
  subscription_status_at_submission: string;
  status: "open" | "in_review" | "resolved" | string;
  email_delivery_status: "sent" | "queued" | "failed" | "skipped" | string;
  support_email: string;
  created_at: string;
  updated_at: string;
}

export interface CreateSubscriptionResponse {
  subscription_id: string;
  key_id: string;
  plan: BillingPlanTier;
  billing_cycle: BillingCycle;
  currency: BillingCurrency;
  amount_minor: number;
  org_name: string;
  customer_email: string;
  customer_name: string;
  description: string;
}

export interface VerifyPaymentResponse {
  status: string;
  message: string;
}

export interface CancelSubscriptionResponse {
  status: string;
  current_period_end: string | null;
  message: string;
}
