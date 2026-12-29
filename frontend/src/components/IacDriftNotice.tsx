import { GitBranch, Lock } from "lucide-react";
import type { Finding } from "../types/api";
import { CopyButton } from "./DeveloperTools";

const DEFAULT_TAGS_SNIPPET = `provider "aws" {
  default_tags {
    tags = {
      ManagedBy = "terraform"
    }
  }
}`;

export function formatIacProviderLabel(provider?: string | null): string {
  switch ((provider || "").toLowerCase()) {
    case "terraform":
      return "Terraform";
    case "cloudformation":
      return "CloudFormation";
    case "pulumi":
      return "Pulumi";
    default:
      return "IaC";
  }
}

export function IacDriftNotice({ finding }: { finding: Finding }) {
  if (!finding.iac_managed) return null;

  const provider = (finding.iac_provider || "terraform").toLowerCase();
  const label = formatIacProviderLabel(provider);
  const details = finding.iac_details || {};
  const viaCloudTrail = finding.iac_source === "cloudtrail_user_agent";
  const owner = typeof details.owner === "string" && details.owner ? details.owner : null;
  const isTerraform = provider === "terraform";

  return (
    <section
      aria-label={`Managed by ${label}`}
      className="rounded-[var(--radius-md)] border border-primary/35 bg-card p-4 space-y-2.5 text-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-semibold text-foreground">
          <Lock className="h-3.5 w-3.5 text-primary shrink-0" aria-hidden="true" />
          <span>Managed by {label} — direct delete locked</span>
        </div>
        <span className="inline-flex items-center gap-1 rounded-full border border-border bg-background px-2 py-0.5 font-mono text-[11px] text-muted-foreground">
          <GitBranch className="h-3 w-3" aria-hidden="true" />
          {viaCloudTrail ? "Detected via CloudTrail" : "Detected via tag"}
        </span>
      </div>

      <p className="text-muted-foreground leading-relaxed">
        {isTerraform
          ? "Deleting this resource directly in AWS leaves it inside your .tf files, so Terraform will recreate it on the next 'terraform apply'. Update your Terraform code instead."
          : "Deleting this resource directly in AWS causes infrastructure state drift. Update or delete it from your IaC stack instead."}
        {owner && (
          <>
            {" "}
            Created by <span className="font-mono text-foreground">{owner}</span>.
          </>
        )}
      </p>

      <ol className="space-y-1 text-muted-foreground list-decimal list-inside">
        {isTerraform ? (
          <>
            <li>
              Remove <span className="font-mono text-foreground">{finding.resource_id}</span> from
              your <span className="font-mono text-foreground">.tf</span> file and run{" "}
              <code className="font-mono text-foreground">terraform apply</code> (if already
              deleted in AWS, removing the block + applying cleans{" "}
              <code className="font-mono text-foreground">terraform.tfstate</code>).
            </li>
            <li>
              Wait for Cloudora’s next scan—this finding marks itself{" "}
              <strong className="text-foreground">Resolved</strong> once gone from AWS.
            </li>
          </>
        ) : (
          <>
            <li>Remove or downsize this resource in your {label} template and redeploy.</li>
            <li>Cloudora’s next scan will mark this finding Resolved automatically.</li>
          </>
        )}
      </ol>

      {isTerraform && viaCloudTrail && (
        <div className="pt-2 border-t border-border space-y-1.5">
          <div className="flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
            <span>
              Tip: this resource had no IaC tags—add <code className="font-mono text-foreground">default_tags</code> once in Terraform:
            </span>
            <CopyButton value={DEFAULT_TAGS_SNIPPET} label="default_tags snippet" />
          </div>
          <pre className="rounded-[var(--radius-sm)] border border-border bg-background p-2 font-mono text-[11px] text-foreground overflow-x-auto">
            {DEFAULT_TAGS_SNIPPET}
          </pre>
        </div>
      )}
    </section>
  );
}
