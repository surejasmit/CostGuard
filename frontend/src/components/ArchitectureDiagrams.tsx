import { useTheme } from "../context/ThemeContext";

export function CrossAccountFlowDiagram() {
  const { theme } = useTheme();
  const src =
    theme === "light"
      ? "/diagrams/cross-account-sts-flow-light.svg"
      : "/diagrams/cross-account-sts-flow.svg";

  return (
    <figure className="rounded-[var(--radius)] border border-border bg-card overflow-hidden">
      <img
        src={src}
        alt="Cross-account AWS STS AssumeRole flow using ExternalId and read-only CostGuardScanRole"
        width={960}
        height={360}
        loading="lazy"
        decoding="async"
        className="block w-full h-auto"
      />
      <figcaption className="px-4 py-2.5 border-t border-border text-[11px] text-muted-foreground space-y-1">
        <p>
          Figure 1: Cross-account <code className="font-mono text-foreground">sts:AssumeRole</code> trust flow with per-account <code className="font-mono text-foreground">ExternalId</code>.
        </p>
        <p>AWS and Amazon Web Services are trademarks of Amazon.com, Inc.</p>
      </figcaption>
    </figure>
  );
}

export function SystemArchitectureDiagram() {
  const { theme } = useTheme();
  const src =
    theme === "light"
      ? "/diagrams/system-architecture-light.svg"
      : "/diagrams/system-architecture.svg";

  return (
    <figure className="rounded-[var(--radius)] border border-border bg-card overflow-hidden">
      <img
        src={src}
        alt="CostGuard platform architecture showing FastAPI, PostgreSQL, KMS, EventBridge, SQS workers, and customer AWS accounts"
        width={960}
        height={400}
        loading="lazy"
        decoding="async"
        className="block w-full h-auto"
      />
      <figcaption className="px-4 py-2.5 border-t border-border text-[11px] text-muted-foreground">
        <span>
          Figure 2: Control plane, KMS envelope encryption, SQS job queues, and isolated worker processes.
        </span>
      </figcaption>
    </figure>
  );
}
