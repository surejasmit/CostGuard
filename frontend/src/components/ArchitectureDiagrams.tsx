export function CrossAccountFlowDiagram() {
  return (
    <figure className="rounded-[var(--radius)] border border-border bg-card overflow-hidden">
      <img
        src="/diagrams/cross-account-sts-flow.svg"
        alt="Cross-account AWS STS AssumeRole flow using ExternalId and read-only CostGuardScanRole"
        width={960}
        height={360}
        loading="lazy"
        decoding="async"
        className="block w-full h-auto"
      />
      <figcaption className="px-4 py-2.5 border-t border-border text-[11px] text-muted-foreground flex flex-wrap items-center justify-between gap-2">
        <span>
          Figure 1: Cross-account <code className="font-mono text-foreground">sts:AssumeRole</code> trust flow with per-account <code className="font-mono text-foreground">ExternalId</code>.
        </span>
        <span>AWS and Amazon Web Services are trademarks of Amazon.com, Inc.</span>
      </figcaption>
    </figure>
  );
}

export function SystemArchitectureDiagram() {
  return (
    <figure className="rounded-[var(--radius)] border border-border bg-card overflow-hidden">
      <img
        src="/diagrams/system-architecture.svg"
        alt="CostGuard platform architecture showing FastAPI, PostgreSQL, KMS, EventBridge, SQS workers, and customer AWS accounts"
        width={960}
        height={400}
        loading="lazy"
        decoding="async"
        className="block w-full h-auto"
      />
      <figcaption className="px-4 py-2.5 border-t border-border text-[11px] text-muted-foreground flex flex-wrap items-center justify-between gap-2">
        <span>
          Figure 2: Control plane, KMS envelope encryption, SQS job queues, and isolated worker processes.
        </span>
        <span>AWS and Amazon Web Services are trademarks of Amazon.com, Inc.</span>
      </figcaption>
    </figure>
  );
}
