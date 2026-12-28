export type TroubleshootingOwner =
  | "User"
  | "AWS admin"
  | "CostGuard support"
  | "User / AWS admin";

export type TroubleshootingCategoryId =
  | "before-launch"
  | "creation-errors"
  | "stack-statuses"
  | "delete-problems"
  | "connection-errors";

export interface TroubleshootingItem {
  id: string;
  category: TroubleshootingCategoryId;
  title: string;
  exactError: string;
  meaning: string;
  likelyCause: string;
  steps: string[];
  owner: TroubleshootingOwner;
  keywords?: string[];
}

export interface TroubleshootingCategory {
  id: TroubleshootingCategoryId;
  title: string;
  description: string;
}

export const AWS_CFN_TROUBLESHOOTING_DOCS_URL =
  "https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/troubleshooting.html";

export const SUPPORT_EMAIL = "support@saveyourcred.com";

export const CFN_DEFAULTS = {
  stackName: "CostGuard-Onboarding",
  region: "us-east-1",
  scanRoleName: "CostGuardScanRole",
  remediationRoleName: "CostGuardRemediationRole",
};

export const FIND_REAL_ERROR_STEPS = [
  `Open the AWS CloudFormation console (region ${CFN_DEFAULTS.region}) and select stack ${CFN_DEFAULTS.stackName}.`,
  "Open the Events tab.",
  'Find the EARLIEST failed event in the timeline (scroll down past later rollback events) and read its "Status reason".',
];

export const TROUBLESHOOTING_CATEGORIES: TroubleshootingCategory[] = [
  {
    id: "before-launch",
    title: "Before launch",
    description: "Issues that appear on the AWS Create stack review screen before CloudFormation starts.",
  },
  {
    id: "creation-errors",
    title: "Creation errors",
    description: "Failures reported in Events while CloudFormation tries to create IAM roles.",
  },
  {
    id: "stack-statuses",
    title: "Stack statuses",
    description: "What each CloudFormation stack status means and how to recover safely.",
  },
  {
    id: "delete-problems",
    title: "Delete problems",
    description: "Errors when removing an old or failed onboarding stack.",
  },
  {
    id: "connection-errors",
    title: "Connection errors",
    description: "Stack status is CREATE_COMPLETE, but Cloudora cannot assume the IAM role.",
  },
];

export const TROUBLESHOOTING_ITEMS: TroubleshootingItem[] = [
  // ── Before launch ────────────────────────────────────────────────────────
  {
    id: "wrong-account-or-expired-session",
    category: "before-launch",
    title: "Wrong AWS account, wrong Region, or expired session",
    exactError:
      "You must sign in to view this page / Stack launched in the wrong AWS account or Region",
    meaning:
      "Your AWS Console session expired or is authenticated to a different AWS account or Region than the one you intend to onboard.",
    likelyCause:
      "A single browser profile often stays signed into a personal, management, or staging AWS account, or the AWS Console session timed out before clicking Create stack.",
    steps: [
      "Check the account name/ID and Region selector in the top-right corner of the AWS Console.",
      `Sign out and sign back in to the target AWS account, then switch to ${CFN_DEFAULTS.region} (or use an Incognito/Private window with the copied stack link).`,
      'Re-open the "Launch CloudFormation Stack" link from CostGuard/Cloudora so all parameters populate cleanly.',
    ],
    owner: "User",
    keywords: ["login", "session", "expired", "incognito", "region", "account"],
  },
  {
    id: "capability-named-iam",
    category: "before-launch",
    title: "Missing IAM capability acknowledgement",
    exactError:
      "InsufficientCapabilitiesException: Requires capabilities: [CAPABILITY_NAMED_IAM]",
    meaning:
      "CloudFormation blocked stack creation because you did not acknowledge that the template creates custom-named IAM resources.",
    likelyCause:
      `costguard-onboarding.yaml defines explicit role names (${CFN_DEFAULTS.scanRoleName} and optionally ${CFN_DEFAULTS.remediationRoleName}), so AWS requires explicit acknowledgement before creation.`,
    steps: [
      'Scroll to the bottom of the CloudFormation "Quick create stack" page.',
      'Tick the checkbox: "I acknowledge that AWS CloudFormation might create IAM resources with custom names."',
      'Click "Create stack" again.',
    ],
    owner: "User",
    keywords: ["CAPABILITY_NAMED_IAM", "capabilities", "checkbox", "IAM resources"],
  },
  {
    id: "parameter-validation-failed",
    category: "before-launch",
    title: "Parameter fails template validation",
    exactError:
      "Parameter validation failed: ExternalId must satisfy constraint / Must be a valid IAM root, role, or user ARN.",
    meaning:
      "One of the template parameters (ExternalId, CostGuardPrincipalArn, ScanRoleName, or RemediationRoleName) does not match the template pattern or length limits.",
    likelyCause:
      "The prefilled ExternalId (must be 16–128 chars matching ^[a-zA-Z0-9+=,.@:/_-]+$) or CostGuardPrincipalArn was edited by hand or truncated while copying the URL.",
    steps: [
      "Do not edit CostGuardPrincipalArn or ExternalId manually in the AWS Console.",
      'Return to the CostGuard/Cloudora wizard and click "Launch CloudFormation Stack" (or "Copy stack link") again so the full prefilled URL opens unmodified.',
      "If you customized ScanRoleName or RemediationRoleName, keep the name within 1–64 valid IAM characters (letters, digits, +=,.@_-).",
    ],
    owner: "User",
    keywords: ["ExternalId", "CostGuardPrincipalArn", "ConstraintDescription", "validation"],
  },
  {
    id: "template-s3-access-denied",
    category: "before-launch",
    title: "Template URL invalid or S3 Access Denied",
    exactError:
      "S3 error: Access Denied / TemplateURL must reference a valid S3 object",
    meaning:
      "AWS CloudFormation could not download costguard-onboarding.yaml from the template S3 URL.",
    likelyCause:
      "The platform template bucket permissions, object key, or CFN_TEMPLATE_S3_URL configuration is misconfigured or unreachable from that AWS partition.",
    steps: [
      "Confirm you are in a standard commercial AWS Region rather than AWS GovCloud or China partitions.",
      "Do not modify the templateURL parameter in your browser address bar.",
      `Contact ${SUPPORT_EMAIL} with the exact error shown on the Specify template step so we can fix or provide the template URL.`,
    ],
    owner: "CostGuard support",
    keywords: ["S3", "Access Denied", "templateURL", "costguard-onboarding.yaml"],
  },

  // ── Creation errors ──────────────────────────────────────────────────────
  {
    id: "stack-already-exists",
    category: "creation-errors",
    title: "Stack name already used",
    exactError: `AlreadyExistsException: Stack [${CFN_DEFAULTS.stackName}] already exists`,
    meaning:
      `A CloudFormation stack named ${CFN_DEFAULTS.stackName} already exists in this AWS account and Region.`,
    likelyCause:
      "A previous onboarding attempt succeeded, was rolled back (ROLLBACK_COMPLETE), or another workspace already deployed the stack with the default name.",
    steps: [
      `Open CloudFormation in ${CFN_DEFAULTS.region} and inspect the existing ${CFN_DEFAULTS.stackName} stack status.`,
      "If its status is CREATE_COMPLETE and healthy for this connection, update it (or reuse ScanRoleArn from its Outputs tab and ensure ExternalId matches).",
      "If its status is ROLLBACK_COMPLETE, delete the old stack first, wait until deletion finishes, and then relaunch from CostGuard/Cloudora.",
    ],
    owner: "User",
    keywords: ["AlreadyExistsException", CFN_DEFAULTS.stackName, "duplicate stack"],
  },
  {
    id: "role-already-exists",
    category: "creation-errors",
    title: "Scan or remediation IAM role already exists",
    exactError:
      `Resource handler returned message: "Role with name ${CFN_DEFAULTS.scanRoleName} already exists." (or ${CFN_DEFAULTS.remediationRoleName})`,
    meaning:
      "IAM role names are global across every AWS Region in an account, and a role with that exact name already exists.",
    likelyCause:
      "A prior stack in another Region (or an earlier manual/leftover IAM role) already created CostGuardScanRole or CostGuardRemediationRole.",
    steps: [
      "Warning: Before deleting an existing IAM role, check in the IAM console (Access Advisor / trusted entities) that nothing else in your AWS account relies on it.",
      "Option A — If it belongs to an unused older onboarding stack in another AWS Region, delete that old stack first and relaunch.",
      `Option B — Change the ScanRoleName (and/or RemediationRoleName if enabling remediation) parameter to a unique name like ${CFN_DEFAULTS.scanRoleName}-2 during stack creation, then paste the new ARN from the Outputs tab into CostGuard/Cloudora.`,
    ],
    owner: "User / AWS admin",
    keywords: [
      CFN_DEFAULTS.scanRoleName,
      CFN_DEFAULTS.remediationRoleName,
      "EntityAlreadyExists",
      "already exists",
      "global",
    ],
  },
  {
    id: "not-authorized-cfn-iam",
    category: "creation-errors",
    title: "Missing CloudFormation or IAM permissions",
    exactError:
      "User: arn:aws:iam::... is not authorized to perform: cloudformation:CreateStack / iam:CreateRole / iam:PutRolePolicy",
    meaning:
      "Your signed-in AWS IAM user or SSO role lacks permission to create CloudFormation stacks or IAM roles/policies.",
    likelyCause:
      "Least-privilege developer/viewer permissions block cloudformation:* or iam:* actions.",
    steps: [
      "Copy the earliest failed Status reason from the CloudFormation Events tab.",
      "Send the CostGuard/Cloudora launch stack link to your AWS administrator.",
      "Ask your AWS admin either to grant you temporary stack/IAM permissions or to run the CloudFormation stack on your behalf and return ScanRoleArn (and RemediationRoleArn if enabled) from Outputs.",
    ],
    owner: "AWS admin",
    keywords: ["is not authorized to perform", "iam:CreateRole", "cloudformation:CreateStack", "AccessDenied"],
  },
  {
    id: "explicit-deny-scp-boundary",
    category: "creation-errors",
    title: "Blocked by Service Control Policy (SCP) or permissions boundary",
    exactError:
      "User: ... is not authorized to perform: ... with an explicit deny in a service control policy (or permissions boundary)",
    meaning:
      "An AWS Organizations SCP or an IAM permissions boundary explicitly forbids creating the IAM role or attaching the permissions defined in the template.",
    likelyCause:
      "Organization-wide guardrails block custom IAM role creation, cross-account trust policies, or modifying permissions in this OU/account.",
    steps: [
      "Read the exact action and policy type mentioned in the Events Status reason (SCP vs permissions boundary).",
      "Contact your AWS administrator with the Status reason and template link so they can deploy the stack using an authorized admin role or adjust the organization guardrail.",
    ],
    owner: "AWS admin",
    keywords: ["explicit deny", "service control policy", "SCP", "permissions boundary"],
  },
  {
    id: "invalid-principal-in-policy",
    category: "creation-errors",
    title: "Invalid CostGuard principal ARN in trust policy",
    exactError:
      "MalformedPolicyDocumentException: Invalid principal in policy",
    meaning:
      "IAM rejected the AssumeRolePolicyDocument because the trusted AWS principal ARN could not be resolved by IAM.",
    likelyCause:
      "The CostGuardPrincipalArn passed by CostGuard/Cloudora does not exist in AWS IAM or was mistyped.",
    steps: [
      "Confirm you did not alter CostGuardPrincipalArn on the Create stack screen.",
      `If you launched directly from CostGuard/Cloudora without edits, contact ${SUPPORT_EMAIL} with the exact Status reason so our team can fix the platform principal ARN.`,
    ],
    owner: "CostGuard support",
    keywords: ["Invalid principal in policy", "MalformedPolicyDocument", "CostGuardPrincipalArn"],
  },
  {
    id: "limit-exceeded-quota",
    category: "creation-errors",
    title: "IAM role or CloudFormation stack quota reached",
    exactError:
      "LimitExceededException: Maximum number of stacks (or IAM roles / managed policies) exceeded",
    meaning:
      "Your AWS account has hit its service quota for CloudFormation stacks, IAM roles, or attached policies per role.",
    likelyCause:
      "Accumulated unused stacks (default CloudFormation stack limit is 2,000 per Region) or IAM roles (default 1,000 roles per account).",
    steps: [
      "Ask your AWS admin to review AWS Service Quotas for CloudFormation stacks and IAM roles.",
      "Either delete unused legacy stacks/IAM roles or request a quota increase in the AWS Service Quotas console before relaunching.",
    ],
    owner: "AWS admin",
    keywords: ["LimitExceeded", "quota", "maximum number"],
  },
  {
    id: "throttling-rate-exceeded",
    category: "creation-errors",
    title: "AWS API throttling / rate limit",
    exactError: "Throttling / ThrottlingException: Rate exceeded",
    meaning:
      "CloudFormation or IAM temporarily rate-limited API requests in your AWS account.",
    likelyCause:
      "Multiple automated deployments or CI/CD pipelines hit CloudFormation/IAM APIs simultaneously.",
    steps: [
      "Wait 1–2 minutes without repeatedly clicking Create or Update.",
      "If the stack ended in ROLLBACK_COMPLETE, delete it first, then click Launch CloudFormation Stack again.",
    ],
    owner: "User",
    keywords: ["Throttling", "Rate exceeded", "TooManyRequests"],
  },

  // ── Stack statuses ───────────────────────────────────────────────────────
  {
    id: "status-review-in-progress",
    category: "stack-statuses",
    title: "REVIEW_IN_PROGRESS",
    exactError: "Stack status: REVIEW_IN_PROGRESS",
    meaning:
      "CloudFormation created a change set for review, so the stack and its IAM roles have not actually been created yet.",
    likelyCause:
      "Creation was staged via a change set or interrupted on the review screen before execution.",
    steps: [
      `Select ${CFN_DEFAULTS.stackName} in the CloudFormation console and open the Change sets tab.`,
      'Open the pending change set, tick the CAPABILITY_NAMED_IAM acknowledgement if shown, and click "Execute change set" — or delete the unfinished stack and relaunch from CostGuard/Cloudora.',
    ],
    owner: "User",
    keywords: ["REVIEW_IN_PROGRESS", "change set", "not created"],
  },
  {
    id: "status-in-progress",
    category: "stack-statuses",
    title: "CREATE_IN_PROGRESS or ROLLBACK_IN_PROGRESS",
    exactError: "Stack status: CREATE_IN_PROGRESS / ROLLBACK_IN_PROGRESS",
    meaning:
      "CloudFormation is still provisioning the IAM roles (CREATE_IN_PROGRESS) or undoing a failed attempt (ROLLBACK_IN_PROGRESS).",
    likelyCause:
      "Stack transitions take 15–60 seconds; CloudFormation locks further updates or deletions until the current transition finishes.",
    steps: [
      "Wait and refresh the Events tab every 10–15 seconds until the status reaches CREATE_COMPLETE or ROLLBACK_COMPLETE.",
      "If it moves to ROLLBACK_IN_PROGRESS, find the earliest CREATE_FAILED event in the Events tab to see what went wrong.",
    ],
    owner: "User",
    keywords: ["CREATE_IN_PROGRESS", "ROLLBACK_IN_PROGRESS", "wait"],
  },
  {
    id: "status-rollback-complete",
    category: "stack-statuses",
    title: "CREATE_FAILED / ROLLBACK_COMPLETE",
    exactError: "Stack status: CREATE_FAILED or ROLLBACK_COMPLETE",
    meaning:
      "Initial stack creation failed and CloudFormation rolled back and deleted all resources it started creating. A ROLLBACK_COMPLETE stack cannot be updated.",
    likelyCause:
      "An IAM permission error, duplicate role name, or SCP block stopped creation on the first run.",
    steps: [
      "Open the Events tab and inspect the EARLIEST failed event's Status reason to fix the root cause first.",
      `Select ${CFN_DEFAULTS.stackName} and click Delete (you cannot update a ROLLBACK_COMPLETE stack).`,
      'Once deletion completes, return to CostGuard/Cloudora and click "Launch CloudFormation Stack" to create it fresh.',
    ],
    owner: "User",
    keywords: ["CREATE_FAILED", "ROLLBACK_COMPLETE", "cannot be updated", "delete"],
  },
  {
    id: "status-rollback-failed",
    category: "stack-statuses",
    title: "ROLLBACK_FAILED",
    exactError: "Stack status: ROLLBACK_FAILED",
    meaning:
      "Creation failed, and CloudFormation also failed while trying to delete a partially created resource during rollback.",
    likelyCause:
      "Your IAM identity lacks iam:DeleteRole / iam:DeleteRolePolicy permission, or something external (like a manually attached policy or instance profile) blocked role cleanup.",
    steps: [
      "Open the Events tab and read the DELETE_FAILED Status reason.",
      "Resolve the blocker (ask your AWS admin for cleanup permissions or detach any external dependencies on the role).",
      `Select ${CFN_DEFAULTS.stackName} and click Delete again.`,
    ],
    owner: "User / AWS admin",
    keywords: ["ROLLBACK_FAILED", "DELETE_FAILED", "rollback"],
  },
  {
    id: "status-update-rollback-complete",
    category: "stack-statuses",
    title: "UPDATE_ROLLBACK_COMPLETE",
    exactError: "Stack status: UPDATE_ROLLBACK_COMPLETE",
    meaning:
      "A stack update (such as changing ExternalId or enabling remediation) failed, and CloudFormation restored the stack back to its previous working configuration.",
    likelyCause:
      "The updated parameter failed validation, a role name conflicted, or the user running the update lacked IAM permissions for the new resource.",
    steps: [
      "Open the Events tab and read the earliest UPDATE_FAILED event's Status reason.",
      "Fix that underlying cause (for example, adjust conflicting role names or permissions).",
      'Select the stack and click "Update" again.',
    ],
    owner: "User",
    keywords: ["UPDATE_ROLLBACK_COMPLETE", "update failed"],
  },
  {
    id: "status-update-rollback-failed",
    category: "stack-statuses",
    title: "UPDATE_ROLLBACK_FAILED",
    exactError: "Stack status: UPDATE_ROLLBACK_FAILED",
    meaning:
      "An update failed and CloudFormation could not automatically restore the previous stack state. Regular updates and deletes are blocked until rollback completes.",
    likelyCause:
      "Someone modified or deleted the IAM role outside CloudFormation, or IAM permissions changed mid-update.",
    steps: [
      "Open the Events tab and fix the cause listed on the failed rollback event.",
      'In the CloudFormation console, choose Stack actions -> "Continue update rollback".',
      "Only if a deleted/missing resource still blocks recovery, choose Advanced troubleshooting inside Continue update rollback to skip that broken resource.",
    ],
    owner: "User / AWS admin",
    keywords: ["UPDATE_ROLLBACK_FAILED", "Continue update rollback"],
  },
  {
    id: "status-no-updates",
    category: "stack-statuses",
    title: "No updates are to be performed",
    exactError: "ValidationError: No updates are to be performed.",
    meaning:
      "The template and all parameter values you submitted are identical to what is already deployed on the stack.",
    likelyCause:
      "You ran Update stack without modifying ExternalId, EnableRemediationRole, or any other parameter.",
    steps: [
      "No stack change was needed.",
      "If you intended to rotate ExternalId or turn on remediation, re-check that you actually changed ExternalId or switched EnableRemediationRole to true before submitting Update.",
    ],
    owner: "User",
    keywords: ["No updates are to be performed", "ValidationError", "unchanged"],
  },
  {
    id: "enable-remediation-later",
    category: "stack-statuses",
    title: "Enabling remediation after initial onboarding",
    exactError:
      "Need CostGuardRemediationRole after connecting read-only / Remediation setup",
    meaning:
      "If you onboarded read-only first, you should update the existing stack rather than launching a second duplicate stack.",
    likelyCause:
      `Creating a new stack with the same name (${CFN_DEFAULTS.stackName}) or same CostGuardScanRole name triggers AlreadyExistsException.`,
    steps: [
      `Open CloudFormation in ${CFN_DEFAULTS.region}, select your existing ${CFN_DEFAULTS.stackName} stack, and click "Update" -> "Use existing template" (or replace with costguard-onboarding.yaml).`,
      'Change EnableRemediationRole from "false" to "true" while keeping your current ExternalId.',
      'Tick CAPABILITY_NAMED_IAM, click Submit, wait for UPDATE_COMPLETE, then copy RemediationRoleArn from Outputs into CostGuard/Cloudora.',
    ],
    owner: "User",
    keywords: ["EnableRemediationRole", CFN_DEFAULTS.remediationRoleName, "update stack", "remediation"],
  },

  // ── Delete problems ──────────────────────────────────────────────────────
  {
    id: "delete-failed-role-dependencies",
    category: "delete-problems",
    title: "DELETE_FAILED when deleting the stack",
    exactError:
      "Stack status: DELETE_FAILED — Cannot delete entity, must detach all policies first (or remove instance profiles)",
    meaning:
      "CloudFormation could not delete an IAM role because changes were made to the role outside CloudFormation.",
    likelyCause:
      `Extra managed IAM policies or EC2 instance profiles were attached manually to ${CFN_DEFAULTS.scanRoleName} or ${CFN_DEFAULTS.remediationRoleName} after stack creation.`,
    steps: [
      "Open the Events tab to identify which IAM role failed to delete and why.",
      "Open that role in the AWS IAM console and detach any managed policies or instance profiles added by hand.",
      "Return to CloudFormation and retry Delete.",
      'Only as a last resort (for example, if the resource was already deleted out-of-band or permanently blocked), check "Retain" for that resource during retry delete.',
    ],
    owner: "User / AWS admin",
    keywords: ["DELETE_FAILED", "detach", "instance profiles", "retain"],
  },
  {
    id: "delete-termination-protection",
    category: "delete-problems",
    title: "Termination protection enabled",
    exactError:
      "ValidationError: Stack [...] cannot be deleted while TerminationProtection is enabled",
    meaning:
      "CloudFormation prevented deleting the stack because Termination Protection is turned on.",
    likelyCause:
      "Termination protection was enabled on the stack as an accidental-delete safeguard.",
    steps: [
      "First confirm you genuinely intend to disconnect/delete this stack (do not disable protection on a stack still actively scanning an account).",
      `In CloudFormation, select ${CFN_DEFAULTS.stackName} -> Stack actions -> "Edit termination protection" -> Disabled.`,
      "Click Delete again.",
    ],
    owner: "User / AWS admin",
    keywords: ["TerminationProtection", "termination protection", "cannot be deleted"],
  },

  // ── Connection errors ────────────────────────────────────────────────────
  {
    id: "wrong-role-arn",
    category: "connection-errors",
    title: "Wrong Role ARN or invalid ARN format",
    exactError:
      "Invalid IAM Role ARN format. Expected arn:aws:iam::<12-digit-account-id>:role/<role-name> / AccessDenied assuming role",
    meaning:
      "CostGuard/Cloudora either rejected the ARN syntax or AWS STS could not find/assume the role at that ARN.",
    likelyCause:
      "Extra whitespace, an instance-profile ARN instead of role ARN, a user ARN, or typing the role name wrong instead of copying the stack output.",
    steps: [
      `Open CloudFormation -> select ${CFN_DEFAULTS.stackName} (status CREATE_COMPLETE or UPDATE_COMPLETE) -> open the Outputs tab.`,
      "Copy ScanRoleArn exactly (and RemediationRoleArn if enabled).",
      "Paste it into CostGuard/Cloudora and click Verify & connect.",
    ],
    owner: "User",
    keywords: ["ScanRoleArn", "RemediationRoleArn", "Outputs", "Invalid IAM Role ARN"],
  },
  {
    id: "external-id-mismatch",
    category: "connection-errors",
    title: "ExternalId mismatch in trust policy",
    exactError:
      "AccessDenied: ExternalId mismatch in the IAM role trust policy. Verify sts:ExternalId matches the onboarding External ID.",
    meaning:
      "AWS found the IAM role, but rejected STS AssumeRole because the role's trusted sts:ExternalId condition does not match the External ID stored in CostGuard/Cloudora.",
    likelyCause:
      "You created a new workspace onboarding record (which generates a fresh ExternalId) while keeping an older CloudFormation stack deployed with a previous ExternalId.",
    steps: [
      "Copy the exact External ID shown in the CostGuard/Cloudora onboarding wizard.",
      `In AWS CloudFormation, select ${CFN_DEFAULTS.stackName} -> Update -> Use existing template.`,
      "Paste the current ExternalId into the ExternalId parameter, tick CAPABILITY_NAMED_IAM, submit the update, and retry Verify once status reaches UPDATE_COMPLETE.",
    ],
    owner: "User",
    keywords: ["ExternalId", "sts:ExternalId", "AccessDenied", "mismatch"],
  },
  {
    id: "scan-remediation-account-mismatch",
    category: "connection-errors",
    title: "Scan and remediation roles belong to different AWS accounts",
    exactError:
      "Scan role and remediation role must belong to the same AWS account ID / Remediation role belongs to AWS account ..., expected ...",
    meaning:
      "The 12-digit AWS account ID in your Remediation Role ARN differs from the Scan Role ARN's AWS account ID.",
    likelyCause:
      "You pasted RemediationRoleArn from a different AWS account tab or a different onboarding stack.",
    steps: [
      "Compare the 12-digit account ID in both ARNs (arn:aws:iam::<account-id>:role/...).",
      "Confirm you are signed into the matching AWS account in CloudFormation, update its stack with EnableRemediationRole=true, and paste RemediationRoleArn from that same account's Outputs tab.",
    ],
    owner: "User",
    keywords: ["same AWS account ID", "Remediation role belongs to AWS account", "12-digit"],
  },
  {
    id: "remediation-role-missing",
    category: "connection-errors",
    title: "Remediation role missing from stack",
    exactError:
      "Scan role verified, but remediation role failed / RemediationRoleArn not listed in Outputs",
    meaning:
      "CostGuard/Cloudora verified the read-only scan role, but could not find or assume the optional remediation role.",
    likelyCause:
      'The stack was deployed with the default EnableRemediationRole="false", so CostGuardRemediationRole was skipped.',
    steps: [
      `Open CloudFormation -> select ${CFN_DEFAULTS.stackName} -> click Update (keep existing template).`,
      'Set EnableRemediationRole to "true" without changing ExternalId, acknowledge CAPABILITY_NAMED_IAM, and submit.',
      "After UPDATE_COMPLETE, copy RemediationRoleArn from the Outputs tab and save it in CostGuard/Cloudora.",
    ],
    owner: "User",
    keywords: ["EnableRemediationRole", "RemediationRoleArn", "Scan role verified, but remediation role failed"],
  },
  {
    id: "new-role-propagation-or-sts-region",
    category: "connection-errors",
    title: "New IAM role not ready yet (or STS disabled in Region)",
    exactError:
      "AccessDenied assuming role ... / STS is disabled in the configured AWS region.",
    meaning:
      "Newly created IAM roles and trust policies can take several seconds to propagate globally across AWS STS, or STS is deactivated in the target Region.",
    likelyCause:
      "Clicking Verify immediately as CloudFormation finishes can hit brief IAM eventual consistency; RegionDisabledException means the account disabled AWS STS for that Region.",
    steps: [
      "Wait 60 seconds after the stack reaches CREATE_COMPLETE or UPDATE_COMPLETE, then click Verify again.",
      `If the error states "STS is disabled in the configured AWS region.", ask your AWS admin to activate AWS STS in ${CFN_DEFAULTS.region} (IAM -> Account settings -> Security Token Service).`,
    ],
    owner: "User",
    keywords: ["eventual consistency", "wait", "RegionDisabledException", "STS is disabled"],
  },
];

export function formatTroubleshootingHelpText(item: TroubleshootingItem): string {
  const steps = item.steps.map((s, idx) => `${idx + 1}. ${s}`).join("\n");
  return [
    `[${item.title}]`,
    `Owner: ${item.owner}`,
    `Exact error: ${item.exactError}`,
    `What it means: ${item.meaning}`,
    `Likely cause: ${item.likelyCause}`,
    "Fix steps:",
    steps,
    "",
    `Docs: ${AWS_CFN_TROUBLESHOOTING_DOCS_URL}`,
  ].join("\n");
}
