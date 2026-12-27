import { Check, Loader2 } from "lucide-react";
import { m } from "motion/react";
import { forwardRef, type ReactNode } from "react";
import type { HTMLMotionProps } from "motion/react";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends Omit<HTMLMotionProps<"button">, "children"> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  loadingText?: string;
  success?: boolean;
  successText?: string;
  icon?: ReactNode;
  children?: ReactNode;
}

const VARIANT_STYLES: Record<ButtonVariant, string> = {
  primary:
    "bg-primary text-primary-foreground border border-primary hover:opacity-90 active:opacity-80 shadow-xs",
  secondary:
    "bg-secondary text-secondary-foreground border border-input hover:bg-accent hover:text-accent-foreground active:opacity-85",
  ghost:
    "bg-transparent text-foreground border border-transparent hover:bg-accent hover:text-accent-foreground active:bg-muted",
  danger:
    "bg-destructive text-destructive-foreground border border-destructive hover:opacity-90 active:opacity-80 shadow-xs",
};

export function buttonVariants({
  variant = "primary",
}: {
  variant?: ButtonVariant | "outline";
} = {}): string {
  if (variant === "outline") {
    return "inline-flex items-center justify-center rounded-full border border-input bg-card text-foreground hover:bg-muted transition-colors";
  }
  return `inline-flex items-center justify-center rounded-full transition-colors ${VARIANT_STYLES[variant]}`;
}

const SIZE_STYLES: Record<ButtonSize, string> = {
  sm: "min-h-[36px] px-3.5 py-1.5 text-xs rounded-full gap-1.5",
  md: "min-h-[40px] px-4 py-2 text-sm rounded-full gap-2",
  lg: "min-h-[44px] px-5 py-2.5 text-sm rounded-full gap-2",
};

/**
 * Shared accessible button with instant press feedback, stable width during loading/success,
 * and automatic disabled lock while async work is in flight.
 */
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  {
    variant = "primary",
    size = "md",
    loading = false,
    loadingText,
    success = false,
    successText,
    icon,
    disabled,
    children,
    className = "",
    type = "button",
    onClick,
    ...rest
  },
  ref,
) {
  const isDisabled = Boolean(disabled || loading);

  const handleClick = (e: React.MouseEvent<HTMLButtonElement>) => {
    if (isDisabled) {
      e.preventDefault();
      return;
    }
    onClick?.(e);
  };

  return (
    <m.button
      ref={ref}
      type={type}
      disabled={isDisabled}
      aria-busy={loading || undefined}
      onClick={handleClick}
      whileTap={isDisabled ? undefined : { scale: 0.98 }}
      transition={{ duration: 0.1, ease: "easeOut" }}
      className={`cg-font-subheading relative inline-flex items-center justify-center font-semibold select-none transition-colors duration-150 disabled:opacity-60 whitespace-nowrap ${VARIANT_STYLES[variant]} ${SIZE_STYLES[size]} ${className}`}
      {...rest}
    >
      {/* Keep widest label footprint in layout so width does not jump between idle and loading */}
      <span className={loading || success ? "invisible inline-flex items-center justify-center gap-1.5" : "inline-flex items-center justify-center gap-1.5"}>
        {icon}
        <span className="inline-flex items-center justify-center gap-1.5">{children}</span>
      </span>

      {(loading || success) && (
        <m.span
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.12 }}
          className="absolute inset-0 inline-flex items-center justify-center gap-1.5 px-2"
        >
          {loading ? (
            <>
              <Loader2 className="h-3.5 w-3.5 motion-safe:animate-spin shrink-0" aria-hidden="true" />
              <span>{loadingText ?? children}</span>
            </>
          ) : (
            <>
              <Check className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{successText ?? children}</span>
            </>
          )}
        </m.span>
      )}
    </m.button>
  );
});
