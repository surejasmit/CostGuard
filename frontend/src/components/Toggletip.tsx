import { HelpCircle } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

let listenersInstalled = false;

function ensurePopoverHintCompatibility(): void {
  if (listenersInstalled || typeof document === "undefined") return;
  listenersInstalled = true;

  // Fallback for browsers that support popover="auto" / "manual" but not yet popover="hint"
  const probe = document.createElement("div");
  probe.setAttribute("popover", "hint");
  const supportsHint = (probe as HTMLElement & { popover?: string }).popover === "hint";

  if (!supportsHint) {
    document.addEventListener(
      "beforetoggle",
      (event: Event) => {
        const target = event.target as (HTMLElement & { popover?: string }) | null;
        const toggleEvent = event as Event & { newState?: string };
        if (
          target &&
          target.id &&
          target.getAttribute("popover") === "hint" &&
          document.querySelector(`[popovertarget="${CSS.escape(target.id)}"]`) &&
          toggleEvent.newState === "open"
        ) {
          target.popover = "auto";
        }
      },
      true,
    );
  }
}

export interface ToggletipProps {
  /** Accessible name describing what the toggletip explains (e.g. "How monthly savings are estimated"). */
  label: string;
  /** Content displayed inside the popover tip. */
  children: ReactNode;
  /** Optional subtle inline badge or custom icon; defaults to compact `?` help icon. */
  icon?: ReactNode;
  className?: string;
}

/**
 * Accessible toggletip built with native Popover API (`popover="hint"` with `beforetoggle`
 * `auto` fallback), CSS Anchor Positioning (`@supports (position-area: block-end)`),
 * and capturing `toggle` synchronization for `aria-expanded`.
 */
export function Toggletip({ label, children, icon, className = "" }: ToggletipProps) {
  const tipId = useId();
  const panelRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    ensurePopoverHintCompatibility();
    const el = panelRef.current;
    if (!el) return;
    const onToggle = (ev: Event) => {
      const te = ev as Event & { newState?: string };
      setOpen(te.newState === "open" || el.matches(":popover-open"));
    };
    el.addEventListener("toggle", onToggle);
    return () => el.removeEventListener("toggle", onToggle);
  }, []);

  const triggerAttrs = {
    interestfor: tipId,
    popovertarget: tipId,
    popovertargetaction: "show",
  } as Record<string, string>;

  const panelAttrs = {
    popover: "hint",
  } as Record<string, string>;

  return (
    <span className={`inline-flex items-center ${className}`}>
      <button
        type="button"
        {...triggerAttrs}
        aria-label={label}
        aria-expanded={open}
        className="inline-flex min-h-[40px] min-w-[40px] -m-2 items-center justify-center rounded-full text-muted-foreground transition-colors hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background cursor-pointer"
      >
        <span className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-input bg-card text-muted-foreground shadow-xs">
          {icon ?? <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />}
        </span>
      </button>
      <div
        ref={panelRef}
        id={tipId}
        role="tooltip"
        {...panelAttrs}
        className="cg-toggletip-panel max-w-xs rounded-[var(--radius-md)] border border-input bg-popover px-3.5 py-2.5 text-xs leading-relaxed text-popover-foreground shadow-lg"
      >
        {children}
      </div>
    </span>
  );
}
