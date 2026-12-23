import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  X,
} from "lucide-react";
import { useEffect, useId, useRef, type ReactNode, type RefObject } from "react";
import { Link } from "react-router-dom";
import type { Finding } from "../types/api";
import { CopyButton, RelativeTime } from "./DeveloperTools";
import { Button } from "./ui/Button";

/**
 * Attaches close-state cleanup and pointer-bounds light-dismiss fallback
 * for browsers lacking native `<dialog closedby="any">`.
 */
export function useDialogBehavior(
  dialogRef: RefObject<HTMLDialogElement | null>,
  onClose: () => void,
) {
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    const handleClose = () => {
      dialog.returnValue = "";
      onClose();
    };
    dialog.addEventListener("close", handleClose);

    let removeFallback: (() => void) | undefined;
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      let pressedOutside = false;
      const isOutside = (e: PointerEvent) => {
        const r = dialog.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      const onDown = (e: PointerEvent) => {
        pressedOutside = isOutside(e);
      };
      const onUp = (e: PointerEvent) => {
        if (pressedOutside && isOutside(e)) {
          dialog.close();
        }
      };
      dialog.addEventListener("pointerdown", onDown);
      dialog.addEventListener("pointerup", onUp);
      removeFallback = () => {
        dialog.removeEventListener("pointerdown", onDown);
        dialog.removeEventListener("pointerup", onUp);
      };
    }

    return () => {
      dialog.removeEventListener("close", handleClose);
      removeFallback?.();
    };
  }, [dialogRef, onClose]);
}

export function ModalDialog({
  open,
  onClose,
  title,
  subtitle,
  children,
  className = "cg-dialog w-full",
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  children: ReactNode;
  className?: string;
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
      className={className}
    >
      <div className="cg-card p-6 shadow-xl">
        <div className="flex items-start justify-between gap-4 border-b border-border pb-4">
          <div>
            <h1 id={titleId} className="text-lg font-semibold text-foreground">
              {title}
            </h1>
            {subtitle && <p className="text-xs text-muted-foreground mt-0.5">{subtitle}</p>}
          </div>
          <button
            type="button"
            autoFocus
            onClick={() => ref.current?.close()}
            aria-label="Close dialog"
            className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-input bg-card text-muted-foreground hover:bg-muted hover:text-foreground transition cursor-pointer"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
        <div className="pt-4">{children}</div>
      </div>
    </dialog>
  );
}

export function ConfirmDialog({
  open,
  onClose,
  onConfirm,
  title,
  description,
  confirmLabel = "Confirm",
  confirmVariant = "danger",
  loading = false,
}: {
  open: boolean;
  onClose: () => void;
  onConfirm: () => void;
  title: string;
  description: string;
  confirmLabel?: string;
  confirmVariant?: "primary" | "danger";
  loading?: boolean;
}) {
  return (
    <ModalDialog open={open} onClose={onClose} title={title}>
      <div className="space-y-4">
        <div className="flex items-start gap-3 rounded-[var(--radius-md)] border border-warning/45 bg-muted p-3 text-sm text-foreground">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-warning" aria-hidden="true" />
          <p>{description}</p>
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose} disabled={loading}>
            Cancel
          </Button>
          <Button
            variant={confirmVariant}
            loading={loading}
            loadingText="Working..."
            onClick={onConfirm}
          >
            {confirmLabel}
          </Button>
        </div>
      </div>
    </ModalDialog>
  );
}

export function NoticeBanner({
  tone,
  message,
  action,
}: {
  tone: "success" | "error";
  message: string;
  action?: ReactNode;
}) {
  const isSuccess = tone === "success";
  return (
    <div
      role={isSuccess ? "status" : "alert"}
      className={`flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-md)] border px-4 py-3 text-sm ${
        isSuccess
          ? "border-primary/45 bg-accent text-accent-foreground"
          : "border-destructive/45 bg-muted text-destructive"
      }`}
    >
      <div className="flex items-start gap-2.5">
        {isSuccess ? (
          <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5 text-primary" aria-hidden="true" />
        ) : (
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-destructive" aria-hidden="true" />
        )}
        <span>{message}</span>
      </div>
      {action}
    </div>
  );
}

const TONE_CLASSES: Record<string, string> = {
  lime: "border-primary/45 bg-accent text-accent-foreground",
  amber: "border-warning/45 bg-muted text-warning",
  rose: "border-destructive/45 bg-muted text-destructive",
  sky: "border-secondary bg-accent text-foreground",
  neutral: "border-border bg-muted text-muted-foreground",
};

const DOT_CLASSES: Record<string, string> = {
  lime: "bg-primary",
  amber: "bg-warning",
  rose: "bg-destructive",
  sky: "bg-chart-2",
  neutral: "bg-muted-foreground",
};

export function StatusPill({
  label,
  tone = "neutral",
}: {
  label: string;
  tone?: "lime" | "amber" | "rose" | "sky" | "neutral";
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-wide uppercase whitespace-nowrap shrink-0 ${TONE_CLASSES[tone]}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${DOT_CLASSES[tone]}`} aria-hidden="true" />
      {label}
    </span>
  );
}

export function riskLevelTone(risk: string): "lime" | "amber" | "rose" {
  return risk === "low" ? "lime" : risk === "medium" ? "amber" : "rose";
}

export function formatPlainActionSummary(f: Finding): string {
  const savings = `$${Number(f.estimated_monthly_savings_usd).toFixed(2)}/mo`;
  switch (f.recommended_action) {
    case "delete_volume":
      return `Delete unused disk — save ${savings}`;
    case "stop_instance":
      return `Stop idle instance — save ${savings}`;
    case "release_eip":
      return `Release unused IP — save ${savings}`;
    case "delete_snapshot":
      return `Delete old snapshot — save ${savings}`;
    case "delete_load_balancer":
      return `Remove idle load balancer — save ${savings}`;
    case "delete_nat_gateway":
      return `Remove idle NAT gateway — save ${savings}`;
    case "add_s3_lifecycle":
      return "Add S3 lifecycle policy";
    case "apply_required_tags":
      return "Add missing owner & environment tags";
    default:
      return `${f.recommended_action} (${savings})`;
  }
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="rounded-[var(--radius)] border border-dashed border-input bg-card p-8 text-center space-y-3">
      <div className="text-sm font-semibold text-foreground">{title}</div>
      <p className="text-xs text-muted-foreground max-w-md mx-auto">{description}</p>
      {action && <div className="pt-1">{action}</div>}
    </div>
  );
}

export function TableSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div
      role="status"
      className="cg-card p-4 space-y-3"
      aria-busy="true"
      aria-label="Loading data"
    >
      <div className="h-4 w-48 rounded bg-muted cg-skeleton-shimmer" />
      <div className="space-y-2.5 pt-2">
        {Array.from({ length: rows }).map((_, i) => (
          <div key={i} className="h-10 rounded-[var(--radius-sm)] bg-muted cg-skeleton-shimmer" />
        ))}
      </div>
    </div>
  );
}

export function WastedResourcesPanel({
  title,
  subtitle,
  findings,
  loading = false,
  emptyMessage = "No open wasted resources detected for this account.",
}: {
  title: string;
  subtitle?: string;
  findings: Finding[];
  loading?: boolean;
  emptyMessage?: string;
}) {
  const headingId = useId();
  const totalSavings = findings.reduce(
    (sum, item) => sum + Number(item.estimated_monthly_savings_usd),
    0,
  );

  return (
    <section aria-labelledby={headingId} className="cg-card p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id={headingId} className="text-base font-semibold text-foreground">
            {title}
          </h2>
          <p className="text-xs text-muted-foreground mt-0.5">
            {subtitle ||
              `${findings.length} open resource(s) · $${totalSavings.toFixed(2)}/mo total estimated waste`}
          </p>
        </div>
        <Link
          to="/findings"
          className="inline-flex items-center gap-1.5 min-h-[36px] px-4 py-1.5 rounded-full bg-primary hover:bg-chart-2 text-xs font-semibold text-primary-foreground transition"
        >
          Review &amp; Dry-Run <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

      {loading ? (
        <TableSkeleton rows={4} />
      ) : findings.length === 0 ? (
        <EmptyState title="No wasted resources found" description={emptyMessage} />
      ) : (
        <div tabIndex={0} className="cg-table-wrap">
          <table className="cg-table cg-table-responsive text-sm">
            <caption>Wasted AWS resources detected during scans</caption>
            <thead>
              <tr className="text-left text-xs font-medium text-muted-foreground border-b border-border">
                <th className="py-2.5 pr-3">Resource</th>
                <th className="py-2.5 px-2.5">Type / Region</th>
                <th className="py-2.5 px-2.5">Recommended Action</th>
                <th className="py-2.5 px-2.5">Risk</th>
                <th className="py-2.5 pl-2.5 text-right">Est. Savings</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {findings.map((f) => (
                <tr key={f.id}>
                  <th scope="row" data-label="Resource" className="py-3 pr-3 text-left font-normal">
                    <div className="flex items-center gap-1.5">
                      <Link
                        to={`/findings/${f.id}`}
                        className="font-mono text-xs font-medium text-foreground hover:text-primary hover:underline break-all max-w-[200px]"
                      >
                        {f.resource_id}
                      </Link>
                      <CopyButton value={f.resource_id} label="Resource ID" />
                    </div>
                    <div className="text-[11px] text-muted-foreground mt-0.5">
                      {f.consecutive_scans} scan(s) · seen <RelativeTime value={f.last_seen_at} />
                    </div>
                  </th>
                  <td data-label="Type / Region" className="py-3 px-2.5 text-xs">
                    <div className="font-medium text-foreground">{f.resource_type}</div>
                    <div className="font-mono text-muted-foreground">{f.region}</div>
                  </td>
                  <td data-label="Recommended Action" className="py-3 px-2.5 text-xs text-muted-foreground max-w-sm">
                    <div className="font-medium text-foreground">{formatPlainActionSummary(f)}</div>
                    <div className="text-muted-foreground mt-0.5">{f.reason}</div>
                  </td>
                  <td data-label="Risk" className="py-3 px-2.5">
                    <StatusPill label={f.risk_level} tone={riskLevelTone(f.risk_level)} />
                  </td>
                  <td
                    data-label="Est. Savings"
                    className="py-3 pl-2.5 text-right font-mono font-semibold text-primary tabular-nums whitespace-nowrap"
                  >
                    ${Number(f.estimated_monthly_savings_usd).toFixed(2)}/mo
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
