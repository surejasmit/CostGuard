export function ProductScreenshot({
  stem,
  alt,
  caption,
  priority = false,
  width = 1440,
  height = 900,
  className = "",
}: {
  stem:
    | "dashboard-2x"
    | "findings-2x"
    | "dry-run-2x"
    | "approval-2x"
    | "audit-log-2x"
    | "owners-2x"
    | "onboarding-2x";
  alt: string;
  caption?: string;
  priority?: boolean;
  width?: number;
  height?: number;
  className?: string;
}) {
  return (
    <figure className={`rounded-[var(--radius)] border border-border bg-card overflow-hidden ${className}`}>
      <div className="flex items-center justify-between gap-3 border-b border-border bg-background px-3.5 py-2 text-[11px] text-muted-foreground">
        <div className="flex items-center gap-1.5" aria-hidden="true">
          <span className="h-2 w-2 rounded-full bg-border" />
          <span className="h-2 w-2 rounded-full bg-border" />
          <span className="h-2 w-2 rounded-full bg-border" />
        </div>
        <span className="font-mono text-[10px] rounded-full border border-warning/45 bg-muted px-2 py-0.5 font-semibold text-warning">
          Demo data
        </span>
      </div>
      <div className="bg-card">
        <picture>
          <source
            type="image/avif"
            srcSet={`/screenshots/${stem}-800.avif 800w, /screenshots/${stem}-1440.avif 1440w`}
            sizes="(max-width: 768px) 100vw, 900px"
          />
          <source
            type="image/webp"
            srcSet={`/screenshots/${stem}-800.webp 800w, /screenshots/${stem}-1440.webp 1440w`}
            sizes="(max-width: 768px) 100vw, 900px"
          />
          <img
            src={`/screenshots/${stem}.webp`}
            alt={alt}
            width={width}
            height={height}
            loading={priority ? "eager" : "lazy"}
            {...(priority ? ({ fetchpriority: "high" } as Record<string, string>) : {})}
            decoding="async"
            className="block w-full h-auto"
          />
        </picture>
      </div>
      {caption && (
        <figcaption className="border-t border-border bg-background px-3.5 py-2 text-xs text-muted-foreground">
          {caption}
        </figcaption>
      )}
    </figure>
  );
}
