const CROP_CONTAINER_CLASS: Record<"full" | "accounts" | "drawer" | "owners", string> = {
  full: "bg-card",
  accounts: "bg-card aspect-[16/8.2] overflow-hidden",
  drawer: "bg-card aspect-[16/10.5] overflow-hidden",
  owners: "bg-card aspect-[16/9.6] overflow-hidden",
};

const CROP_IMAGE_CLASS: Record<"full" | "accounts" | "drawer" | "owners", string> = {
  full: "block w-full h-auto",
  accounts: "block w-full h-full object-cover object-top scale-[1.20] origin-[100%_6%] brightness-[1.06] contrast-[1.05]",
  drawer: "block w-full h-full object-cover scale-[1.18] origin-[98%_48%] brightness-[1.05] contrast-[1.04]",
  owners: "block w-full h-full object-cover object-top scale-[1.20] origin-[92%_9%] brightness-[1.06] contrast-[1.05]",
};

export function ProductScreenshot({
  stem,
  alt,
  caption,
  priority = false,
  width = 1440,
  height = 900,
  focusCrop = "full",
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
  focusCrop?: "full" | "accounts" | "drawer" | "owners";
  className?: string;
}) {
  return (
    <figure className={`cg-screenshot-frame rounded-[var(--radius)] border border-border bg-card overflow-hidden ${className}`}>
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
      <div className={CROP_CONTAINER_CLASS[focusCrop]}>
        <picture>
          <source
            type="image/avif"
            srcSet={`/screenshots/${stem}-800.avif 800w, /screenshots/${stem}-1440.avif 1440w`}
            sizes={focusCrop === "full" ? "(max-width: 768px) 100vw, 900px" : "(max-width: 768px) 100vw, 1200px"}
          />
          <source
            type="image/webp"
            srcSet={`/screenshots/${stem}-800.webp 800w, /screenshots/${stem}-1440.webp 1440w`}
            sizes={focusCrop === "full" ? "(max-width: 768px) 100vw, 900px" : "(max-width: 768px) 100vw, 1200px"}
          />
          <img
            src={`/screenshots/${stem}.webp`}
            alt={alt}
            width={width}
            height={height}
            loading={priority ? "eager" : "lazy"}
            {...(priority ? ({ fetchpriority: "high" } as Record<string, string>) : {})}
            decoding="async"
            className={CROP_IMAGE_CLASS[focusCrop]}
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
