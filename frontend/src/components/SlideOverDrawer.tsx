import { X } from "lucide-react";
import { useEffect, useId, useRef, type ReactNode } from "react";
import { useDialogBehavior } from "./UiPrimitives";

export function SlideOverDrawer({
  open,
  onClose,
  title,
  subtitle,
  children,
  footer,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  useDialogBehavior(ref, onClose);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      {...({ closedby: "any" } as Record<string, string>)}
      className="cg-sheet-dialog"
    >
      <div className="flex h-full flex-col bg-card text-card-foreground border-l border-border">
        <header className="flex items-start justify-between gap-4 border-b border-border px-5 py-4 shrink-0">
          <div className="min-w-0">
            <h2 id={titleId} className="text-base font-semibold text-foreground truncate">
              {title}
            </h2>
            {subtitle && (
              <p className="text-xs text-muted-foreground mt-0.5 truncate">{subtitle}</p>
            )}
          </div>
          <button
            type="button"
            autoFocus
            onClick={() => ref.current?.close()}
            aria-label="Close details drawer"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-input bg-background text-muted-foreground hover:bg-muted hover:text-foreground transition-colors cursor-pointer"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </header>

        <div className="flex-1 overflow-y-auto px-5 py-5 space-y-5">{children}</div>

        {footer && (
          <footer className="border-t border-border bg-background px-5 py-4 shrink-0">
            {footer}
          </footer>
        )}
      </div>
    </dialog>
  );
}
