import { Check, Copy } from "lucide-react";
import { useState } from "react";
import { formatExactTime, formatRelativeTime } from "../lib/format";

export function CopyButton({
  value,
  label = "Copy",
  className = "",
}: {
  value: string;
  label?: string;
  className?: string;
}) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1400);
    } catch {
      // Fallback ignored if clipboard blocked
    }
  };

  return (
    <button
      type="button"
      onClick={(e) => void handleCopy(e)}
      aria-label={copied ? `Copied ${label}` : `${label}: ${value}`}
      title={copied ? "Copied" : `Copy ${value}`}
      className={`inline-flex items-center gap-1 rounded-[var(--radius-sm)] border border-border bg-card px-1.5 py-0.5 text-[11px] font-medium text-muted-foreground hover:border-input hover:text-foreground transition-colors cursor-pointer ${className}`}
    >
      {copied ? (
        <>
          <Check className="h-3 w-3 text-primary" aria-hidden="true" />
          <span className="text-primary">Copied</span>
        </>
      ) : (
        <Copy className="h-3 w-3" aria-hidden="true" />
      )}
    </button>
  );
}

export function RelativeTime({
  value,
  className = "",
}: {
  value: string | Date;
  className?: string;
}) {
  const exact = formatExactTime(value);
  const rel = formatRelativeTime(value);
  const iso = typeof value === "string" ? value : value.toISOString();
  return (
    <time
      dateTime={iso}
      title={exact}
      className={`tabular-nums cursor-help ${className}`}
    >
      {rel}
    </time>
  );
}

export function DemoDataLabel({ className = "" }: { className?: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border border-warning/45 bg-muted px-2.5 py-0.5 text-[11px] font-semibold text-warning ${className}`}
      title="Displayed values come from an isolated seeded AWS demo account"
    >
      <span className="h-1.5 w-1.5 rounded-full bg-warning" aria-hidden="true" />
      Demo data
    </span>
  );
}
