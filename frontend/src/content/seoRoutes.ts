export const SITE_ORIGIN = "https://saveyourcred.com";
export const BRAND_NAME = "Cloudora";
export const ALTERNATE_BRAND_NAME = "SaveYourCred";
export const OG_IMAGE_URL = `${SITE_ORIGIN}/brand/og-image.png`;

export interface RouteSeoMeta {
  title: string;
  description: string;
  canonicalPath: string;
  robots: "index, follow" | "noindex, nofollow";
}

const DOC_ROUTE_META: Record<string, { title: string; description: string }> = {
  "cloudformation-onboarding": {
    title: "CloudFormation Onboarding Docs — Cloudora by SaveYourCred",
    description:
      "Connect AWS accounts to Cloudora by SaveYourCred using a read-only CloudFormation IAM role and KMS-encrypted ExternalId.",
  },
  "iam-permissions": {
    title: "IAM Permission Reference — Cloudora by SaveYourCred",
    description:
      "Full list of read-only Describe/List actions, explicit Deny safeguards, and optional remediation permissions in Cloudora by SaveYourCred.",
  },
  "guardrails-and-dry-run": {
    title: "Guardrails, Dry-Run & Rollback Docs — Cloudora by SaveYourCred",
    description:
      "Learn how Cloudora by SaveYourCred uses Dry-Run plans, 7-day grace windows, exclusion tags, EBS snapshots, and rollback.",
  },
  "owner-attribution": {
    title: "IAM Owner Cost Attribution Docs — Cloudora by SaveYourCred",
    description:
      "Map AWS cloud spend and waste to engineers and teams using tags, CloudTrail events, and Cost Explorer in Cloudora by SaveYourCred.",
  },
};

const STATIC_PUBLIC_ROUTES: Record<string, Omit<RouteSeoMeta, "canonicalPath" | "robots">> = {
  "/": {
    title: "Cloudora by SaveYourCred: AWS Waste Detection",
    description:
      "Cloudora by SaveYourCred finds idle AWS resources across every region with read-only IAM roles, AWS Price List math, dry-run previews, snapshots, and rollback.",
  },
  "/how-it-works": {
    title: "How Cloudora Works | SaveYourCred AWS Waste Detection",
    description:
      "See how Cloudora by SaveYourCred connects via STS AssumeRole, scans all enabled AWS regions, attributes waste to owners, and runs snapshot-first cleanups.",
  },
  "/security": {
    title: "Security Architecture — Cloudora by SaveYourCred",
    description:
      "Zero AWS access keys stored. Inspect Cloudora by SaveYourCred cross-account IAM trust boundaries, ExternalId isolation, KMS encryption, and explicit Deny guards.",
  },
  "/pricing": {
    title: "Pricing — Cloudora by SaveYourCred",
    description:
      "Transparent workspace pricing for Cloudora by SaveYourCred in INR and USD. Scale from 1 free AWS account to unlimited multi-account governance.",
  },
  "/docs": {
    title: "Documentation — Cloudora by SaveYourCred",
    description:
      "Guides and technical reference for Cloudora by SaveYourCred: CloudFormation onboarding, IAM permissions, dry-run guardrails, and owner attribution.",
  },
  "/changelog": {
    title: "Changelog — Cloudora by SaveYourCred",
    description:
      "Product updates, AWS waste scanner releases, security enhancements, and billing improvements shipped to Cloudora by SaveYourCred.",
  },
  "/status": {
    title: "System Status — Cloudora by SaveYourCred",
    description:
      "Live service health and readiness status for Cloudora by SaveYourCred API, SQS scan workers, and remediation pipeline.",
  },
  "/contact": {
    title: "Contact & About — Cloudora by SaveYourCred",
    description:
      "About Cloudora by SaveYourCred and direct contact details for engineering support, billing queries, and security disclosures.",
  },
  "/privacy": {
    title: "Privacy Policy — Cloudora by SaveYourCred",
    description:
      "How Cloudora by SaveYourCred protects workspace accounts, KMS-encrypted IAM ARNs, ExternalIds, and AWS scan metadata.",
  },
  "/terms": {
    title: "Terms of Service — Cloudora by SaveYourCred",
    description:
      "Terms of service governing AWS account connections, guardrails, optional remediation roles, and access revocation in Cloudora by SaveYourCred.",
  },
  "/refund-policy": {
    title: "Refund Policy — Cloudora by SaveYourCred",
    description:
      "Subscription cancellation and refund terms for Cloudora by SaveYourCred Starter, Growth, and Team plans.",
  },
  "/signin": {
    title: "Sign In — Cloudora by SaveYourCred",
    description:
      "Sign in to your Cloudora by SaveYourCred workspace to review AWS waste findings, approve remediations, and track savings.",
  },
  "/signup": {
    title: "Create Free Workspace — Cloudora by SaveYourCred",
    description:
      "Create a free Cloudora by SaveYourCred account and start auditing idle AWS infrastructure across enabled regions in minutes.",
  },
};

const PRIVATE_ROUTE_TITLES: Array<[string, string]> = [
  ["/dashboard", "Overview — Cloudora by SaveYourCred"],
  ["/findings", "Findings — Cloudora by SaveYourCred"],
  ["/owners", "Cost by Owner — Cloudora by SaveYourCred"],
  ["/accounts", "AWS Accounts — Cloudora by SaveYourCred"],
  ["/policies", "Remediation Policies — Cloudora by SaveYourCred"],
  ["/activity", "Activity — Cloudora by SaveYourCred"],
  ["/scans", "Scans — Cloudora by SaveYourCred"],
  ["/audit-logs", "Audit Logs — Cloudora by SaveYourCred"],
  ["/notifications", "Notifications — Cloudora by SaveYourCred"],
  ["/settings", "Settings — Cloudora by SaveYourCred"],
  ["/billing", "Billing & Plans — Cloudora by SaveYourCred"],
  ["/onboarding", "Onboarding — Cloudora by SaveYourCred"],
  ["/forgot-password", "Reset Password — Cloudora by SaveYourCred"],
  ["/reset-password", "Choose New Password — Cloudora by SaveYourCred"],
  ["/verify-email", "Verify Email — Cloudora by SaveYourCred"],
  ["/404", "Page Not Found — Cloudora by SaveYourCred"],
  ["/500", "Error — Cloudora by SaveYourCred"],
];

function normalizePath(pathname: string): string {
  if (!pathname || pathname === "/") return "/";
  return pathname.endsWith("/") ? pathname.slice(0, -1) : pathname;
}

export function resolveRouteSeo(pathname: string): RouteSeoMeta {
  const path = normalizePath(pathname);

  if (path.startsWith("/docs/")) {
    const slug = path.slice("/docs/".length);
    const doc = DOC_ROUTE_META[slug];
    if (doc) {
      return {
        title: doc.title,
        description: doc.description,
        canonicalPath: path,
        robots: "index, follow",
      };
    }
  }

  const publicEntry = STATIC_PUBLIC_ROUTES[path];
  if (publicEntry) {
    return {
      ...publicEntry,
      canonicalPath: path,
      robots: "index, follow",
    };
  }

  const privateMatch = PRIVATE_ROUTE_TITLES.find(
    ([prefix]) => path === prefix || path.startsWith(`${prefix}/`),
  );

  return {
    title: privateMatch ? privateMatch[1] : "Cloudora by SaveYourCred",
    description:
      "Cloudora by SaveYourCred workspace for AWS waste detection, IAM owner cost attribution, and guarded remediation.",
    canonicalPath: path,
    robots: "noindex, nofollow",
  };
}
