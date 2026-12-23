import { Link } from "react-router-dom";
import { CrossAccountFlowDiagram, SystemArchitectureDiagram } from "@/components/ArchitectureDiagrams";
import { MarketingShell } from "@/components/MarketingChrome";

const IAM_PERMISSIONS = [
  {
    scope: "EC2, EBS, EIP, Snapshots, AMIs, NAT",
    actions: "ec2:DescribeRegions, ec2:DescribeInstances, ec2:DescribeVolumes, ec2:DescribeAddresses, ec2:DescribeSnapshots, ec2:DescribeImages, ec2:DescribeNatGateways",
    access: "Read-only",
  },
  {
    scope: "Load Balancers, RDS, S3 Config",
    actions: "elasticloadbalancing:DescribeLoadBalancers, elasticloadbalancing:DescribeTargetHealth, rds:DescribeDBInstances, s3:ListAllMyBuckets, s3:GetBucketLifecycleConfiguration, s3:ListBucketMultipartUploads",
    access: "Read-only",
  },
  {
    scope: "Telemetry & Owner Attribution",
    actions: "cloudwatch:GetMetricStatistics, tag:GetResources, cloudtrail:LookupEvents, ce:GetCostAndUsage (optional)",
    access: "Read-only",
  },
  {
    scope: "Sensitive Payloads (Explicitly Denied)",
    actions: "s3:GetObject, secretsmanager:GetSecretValue, ssm:GetParameter, ssm:GetParameters, kms:Decrypt",
    access: "Explicit Deny",
  },
  {
    scope: "Optional Remediation Role (Separate)",
    actions: "ec2:CreateSnapshot, ec2:DeleteVolume, ec2:StopInstances, ec2:StartInstances, ec2:ReleaseAddress, ec2:DeleteSnapshot, s3:PutLifecycleConfiguration",
    access: "Opt-in only",
  },
];

export function SecurityPage() {
  return (
    <MarketingShell>
      <section className="relative border-b border-border overflow-hidden">
        <div className="absolute inset-0 pointer-events-none" aria-hidden="true">
          <picture>
            <source type="image/avif" srcSet="/photos/datacenter-aisle-800.avif 800w, /photos/datacenter-aisle-1600.avif 1600w" />
            <source type="image/webp" srcSet="/photos/datacenter-aisle-800.webp 800w, /photos/datacenter-aisle-1600.webp 1600w" />
            <img
              src="/photos/datacenter-aisle-1600.webp"
              alt=""
              width={1600}
              height={1067}
              className="w-full h-full object-cover opacity-20"
            />
          </picture>
        </div>
        <div className="relative max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 py-14 sm:py-18 max-w-3xl">
          <p className="cg-eyebrow">Security Architecture</p>
          <h1 className="cg-font-display mt-2 text-3xl sm:text-4xl font-bold tracking-tight text-foreground">
            Least-privilege IAM roles, ExternalId isolation, and backup-first writes
          </h1>
          <p className="mt-3 text-sm sm:text-base text-muted-foreground leading-relaxed">
            CostGuard never requests IAM user access keys. Every AWS call runs over temporary 15-minute <code className="font-mono text-foreground">sts:AssumeRole</code> credentials bound to a customer-unique ExternalId.
          </p>
        </div>
      </section>

      <section className="py-14 border-b border-border bg-background">
        <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 space-y-8">
          <CrossAccountFlowDiagram />
          <SystemArchitectureDiagram />
        </div>
      </section>

      <section className="py-14 border-b border-border bg-card">
        <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 space-y-6">
          <div className="max-w-2xl">
            <h2 className="cg-font-display text-2xl font-bold text-foreground">
              Exact IAM permission boundary
            </h2>
            <p className="text-sm text-muted-foreground mt-1">
              Inspect every AWS API action CostGuard reads, what is explicitly denied, and what the optional remediation role covers.
            </p>
          </div>

          <div className="rounded-[var(--radius)] border border-border bg-background overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-border text-muted-foreground">
                  <th className="py-3 px-4 font-semibold">Category</th>
                  <th className="py-3 px-4 font-semibold">IAM Actions</th>
                  <th className="py-3 px-4 text-right font-semibold">Scope</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {IAM_PERMISSIONS.map((row) => (
                  <tr key={row.scope}>
                    <th scope="row" className="py-3 px-4 font-semibold text-foreground whitespace-nowrap align-top">
                      {row.scope}
                    </th>
                    <td className="py-3 px-4 font-mono text-[11px] text-muted-foreground leading-relaxed">
                      {row.actions}
                    </td>
                    <td className="py-3 px-4 text-right whitespace-nowrap align-top">
                      <span
                        className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          row.access === "Explicit Deny"
                            ? "bg-muted text-destructive border border-destructive/40"
                            : row.access === "Opt-in only"
                              ? "bg-muted text-warning border border-warning/40"
                              : "bg-accent text-accent-foreground border border-primary/40"
                        }`}
                      >
                        {row.access}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section className="py-14 bg-background">
        <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 grid grid-cols-1 md:grid-cols-2 gap-8">
          <div className="space-y-3 max-w-[65ch]">
            <h2 className="text-xl font-bold text-foreground">Threat Model &amp; Data Retention</h2>
            <p className="text-sm text-muted-foreground leading-relaxed">
              <strong>Confused deputy mitigation:</strong> Every account connection generates a random 32-byte ExternalId encrypted with AWS KMS using an organization + account encryption context. Cross-account trust policies require <code className="font-mono text-foreground">sts:ExternalId</code> to match before AWS issues temporary credentials.
            </p>
            <p className="text-sm text-muted-foreground leading-relaxed">
              <strong>Data retention:</strong> CostGuard stores resource IDs, ARNs, tags, utilization aggregates, and monthly USD math in PostgreSQL. S3 object contents, database rows, Secrets Manager values, and SSM parameters are never accessed.
            </p>
          </div>
          <div className="rounded-[var(--radius)] border border-border bg-card p-6 space-y-3">
            <h3 className="text-base font-bold text-foreground">Application &amp; Session Controls</h3>
            <ul className="space-y-2 text-xs text-muted-foreground leading-relaxed list-disc pl-4">
              <li>Argon2id password hashing with account lockout after 5 consecutive failures.</li>
              <li>Short-lived JWT access cookies (15m) + rotating refresh tokens in httpOnly SameSite cookies.</li>
              <li>Double-submit <code className="font-mono text-foreground">X-CSRF-Token</code> enforcement on all mutating routes.</li>
              <li>Idempotency keys (<code className="font-mono text-foreground">X-Idempotency-Key</code>) on scans, bulk updates, and remediations.</li>
            </ul>
            <div className="pt-2">
              <Link to="/docs/cloudformation-onboarding" className="text-xs font-semibold text-primary hover:underline">
                View CloudFormation stack parameters in Docs
              </Link>
            </div>
          </div>
        </div>
      </section>
    </MarketingShell>
  );
}
