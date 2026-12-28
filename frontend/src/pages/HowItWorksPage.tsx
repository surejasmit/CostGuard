import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { CrossAccountFlowDiagram } from "@/components/ArchitectureDiagrams";
import { MarketingShell } from "@/components/MarketingChrome";
import { ProductScreenshot } from "@/components/ProductScreenshot";

export function HowItWorksPage() {
  return (
    <MarketingShell>
      <section className="border-b border-border py-16 md:py-24">
        <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8">
          <div className="max-w-3xl">
            <p className="cg-eyebrow">Workflow</p>
            <h1 className="cg-display-title mt-2 text-foreground">
              From CloudFormation stack to audited cleanup
            </h1>
            <p className="mt-3 text-sm sm:text-base text-muted-foreground leading-relaxed">
              Every step separates read-only discovery from optional guarded execution. Nothing changes in AWS without a policy match, dry-run preview, or explicit human approval.
            </p>
          </div>
        </div>
      </section>

      <section className="py-14 border-b border-border">
        <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 space-y-16">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
            <div className="lg:col-span-5 space-y-3">
              <span className="font-mono text-xs font-bold text-primary">STEP 01 · ONBOARDING</span>
              <h2 className="text-2xl font-bold text-foreground">Deploy a read-only IAM role</h2>
              <p className="text-sm text-muted-foreground leading-relaxed">
                Cloudora generates a unique KMS-encrypted ExternalId for your workspace. You launch the CloudFormation template in AWS, which creates <code className="font-mono text-foreground">CostGuardScanRole</code> with read-only Describe and List permissions and explicit Deny guards on object payloads and secrets.
              </p>
            </div>
            <div className="lg:col-span-7">
              <ProductScreenshot
                stem="onboarding-2x"
                alt="AWS Account Connections onboarding UI showing ExternalId and connected accounts with demo data"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center pt-10 border-t border-border">
            <div className="lg:col-span-7 order-2 lg:order-1">
              <ProductScreenshot
                stem="findings-2x"
                alt="Cloudora Findings table showing filtered AWS resources, risk levels, and USD savings with demo data"
              />
            </div>
            <div className="lg:col-span-5 space-y-3 order-1 lg:order-2">
              <span className="font-mono text-xs font-bold text-primary">STEP 02 · PARALLEL SCANS</span>
              <h2 className="text-2xl font-bold text-foreground">Audit all enabled regions</h2>
              <p className="text-sm text-muted-foreground leading-relaxed">
                Scan workers query enabled AWS regions concurrently, apply adaptive backoff on AWS throttling, price each idle resource from the AWS Price List API, and track consecutive scan counts so transient resources are never flagged prematurely.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center pt-10 border-t border-border">
            <div className="lg:col-span-5 space-y-3">
              <span className="font-mono text-xs font-bold text-primary">STEP 03 · APPROVALS &amp; ROLLBACK</span>
              <h2 className="text-2xl font-bold text-foreground">Dry-run, snapshot, approve, undo</h2>
              <p className="text-sm text-muted-foreground leading-relaxed">
                Inspect the exact operations via Dry-Run, review queued items in the Remediation Queue, capture a pre-delete EBS snapshot automatically, and trigger one-click rollback if a team needs a volume or instance restored.
              </p>
            </div>
            <div className="lg:col-span-7">
              <ProductScreenshot
                stem="approval-2x"
                alt="Cloudora Remediation Queue showing pending approvals, failed IAM permission diagnostics, and rollback controls with demo data"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center pt-10 border-t border-border">
            <div className="lg:col-span-7 order-2 lg:order-1">
              <ProductScreenshot
                stem="audit-log-2x"
                alt="Cloudora Immutable Audit Log showing account connections, scans, policy edits, and remediations with demo data"
              />
            </div>
            <div className="lg:col-span-5 space-y-3 order-1 lg:order-2">
              <span className="font-mono text-xs font-bold text-primary">STEP 04 · AUDITABILITY</span>
              <h2 className="text-2xl font-bold text-foreground">Every action written to the audit log</h2>
              <p className="text-sm text-muted-foreground leading-relaxed">
                Every onboarding event, scan completion, policy edit, approval, failure, and rollback is recorded in an append-only audit log exportable to CSV.
              </p>
              <Link
                to="/signup"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-primary hover:underline pt-1"
              >
                Create workspace and try demo data <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
          </div>
        </div>
      </section>

      <section className="py-14 bg-card">
        <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 space-y-6">
          <h2 className="text-2xl font-bold text-foreground">Cross-account trust diagram</h2>
          <CrossAccountFlowDiagram />
        </div>
      </section>
    </MarketingShell>
  );
}
