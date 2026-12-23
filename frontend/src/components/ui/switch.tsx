import { forwardRef, type InputHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export interface SwitchProps
  extends Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "onChange"> {
  checked?: boolean;
  onCheckedChange?: (checked: boolean) => void;
}

/**
 * Accessible toggle switch built on native `<input type="checkbox" switch>` with
 * styled track/thumb fallback for browsers without native switch rendering.
 */
export const Switch = forwardRef<HTMLInputElement, SwitchProps>(function Switch(
  { checked = false, onCheckedChange, disabled, className, ...props },
  ref,
) {
  return (
    <span className={cn("relative inline-flex min-h-[44px] items-center", className)}>
      <input
        ref={ref}
        type="checkbox"
        role="switch"
        aria-checked={checked}
        checked={checked}
        disabled={disabled}
        onChange={(e) => onCheckedChange?.(e.target.checked)}
        {...({ switch: "" } as Record<string, string>)}
        className="peer sr-only"
        {...props}
      />
      <span
        aria-hidden="true"
        className={cn(
          "relative inline-flex h-7 w-12 shrink-0 cursor-pointer items-center rounded-full border border-input transition-colors duration-150",
          "peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ring",
          "peer-disabled:cursor-not-allowed peer-disabled:opacity-60",
          checked ? "bg-primary border-primary" : "bg-muted",
        )}
      >
        <span
          className={cn(
            "pointer-events-none block h-5 w-5 rounded-full bg-card border border-border shadow-xs transition-transform duration-150",
            checked ? "translate-x-[22px]" : "translate-x-[3px]",
          )}
        />
      </span>
    </span>
  );
});
