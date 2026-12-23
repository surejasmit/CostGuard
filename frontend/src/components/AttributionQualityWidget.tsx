import { AlertTriangle, CheckCircle2, Tag } from "lucide-react";
import type { AttributionSummaryResponse } from "../types/api";
import { StatusPill } from "./UiPrimitives";
import { Button } from "./ui/Button";

const METHOD_META: Record<
  string,
  { label: string; confidence: string; barColor: string; tone: "lime" | "amber" | "rose" }
> = {
  tag: {
    label: "Owner Tags",
    confidence: "High confidence",
    barColor: "bg-primary",
    tone: "lime",
  },
  cloudtrail: {
    label: "CloudTrail Creator",
    confidence: "Medium confidence",
    barColor: "bg-warning",
    tone: "amber",
  },
  none: {
    label: "Unattributed",
    confidence: "Needs tags",
    barColor: "bg-destructive",
    tone: "rose",
  },
};

export function AttributionQualityWidget({
  summary,
  onInspectUnattributed,
  onOpenSettings,
}: {
  summary: AttributionSummaryResponse;
  onInspectUnattributed: () => void;
  onOpenSettings: () => void;
}) {
  const bucketsByMethod = Object.fromEntries(summary.by_method.map((b) => [b.key, b]));
  const tagPct = Number(bucketsByMethod.tag?.pct ?? 0);
  const ctPct = Number(bucketsByMethod.cloudtrail?.pct ?? 0);
  const nonePct = Number(bucketsByMethod.none?.pct ?? 0);
  const attributedPct = Number(summary.attributed_pct);

  return (
    <section aria-label="Attribution quality breakdown" className="cg-card p-5 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-foreground">Attribution Quality</h2>
          <p className="text-xs text-muted-foreground mt-0.5">
            {summary.attributed_resources} of {summary.total_resources} active resource(s) attributed (
            <span className="font-semibold text-foreground tabular-nums">
              {attributedPct.toFixed(1)}%
            </span>
            ) · Tags provide high confidence; CloudTrail events within 90 days provide medium
            confidence.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {summary.unattributed_resources > 0 && (
            <Button size="sm" variant="secondary" onClick={onInspectUnattributed}>
              View {summary.unattributed_resources} Unattributed
            </Button>
          )}
          <Button
            size="sm"
            variant="ghost"
            icon={<Tag className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={onOpenSettings}
          >
            Tag Keys &amp; Rules
          </Button>
        </div>
      </div>

      {/* Stacked method proportion bar */}
      <div>
        <div
          className="h-3 w-full rounded-full bg-muted overflow-hidden flex border border-border"
          role="img"
          aria-label={`Attribution breakdown: ${tagPct.toFixed(1)}% tag-based, ${ctPct.toFixed(1)}% CloudTrail, ${nonePct.toFixed(1)}% unattributed`}
        >
          {tagPct > 0 && (
            <div
              className="bg-primary h-full transition-all duration-150"
              style={{ width: `${tagPct}%` }}
            />
          )}
          {ctPct > 0 && (
            <div
              className="bg-warning h-full transition-all duration-150"
              style={{ width: `${ctPct}%` }}
            />
          )}
          {nonePct > 0 && (
            <div
              className="bg-destructive h-full transition-all duration-150"
              style={{ width: `${nonePct}%` }}
            />
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {(["tag", "cloudtrail", "none"] as const).map((key) => {
          const meta = METHOD_META[key];
          const bucket = bucketsByMethod[key];
          const count = bucket?.count ?? 0;
          const pct = Number(bucket?.pct ?? 0);
          const cost = Number(bucket?.estimated_cost_usd ?? 0);
          return (
            <div
              key={key}
              className="rounded-[var(--radius-md)] border border-border bg-muted/45 p-3.5 flex items-start justify-between gap-2"
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className={`h-2.5 w-2.5 rounded-full ${meta.barColor}`} aria-hidden="true" />
                  <span className="text-xs font-semibold text-foreground">{meta.label}</span>
                </div>
                <div className="text-xs text-muted-foreground">
                  {count} resource(s) ·{" "}
                  <span className="font-medium text-foreground tabular-nums">
                    ${cost.toFixed(2)}/mo
                  </span>
                </div>
              </div>
              <div className="text-right space-y-1">
                <div className="text-sm font-bold text-foreground tabular-nums">
                  {pct.toFixed(1)}%
                </div>
                <StatusPill label={meta.confidence} tone={meta.tone} />
              </div>
            </div>
          );
        })}
      </div>

      {summary.unattributed_resources > 0 ? (
        <div className="rounded-[var(--radius-md)] border border-warning/45 bg-muted px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs text-foreground">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="h-4 w-4 text-warning shrink-0 mt-0.5" aria-hidden="true" />
            <div>
              <strong>Tagging Action Recommended:</strong>{" "}
              <span className="tabular-nums">{summary.unattributed_pct}%</span> of resources ($
              <span className="tabular-nums">{Number(summary.unattributed_cost_usd).toFixed(2)}</span>
              /mo) lack owner tags and had no CloudTrail creation event within 90 days. Add{" "}
              <code className="font-mono bg-card px-1.5 py-0.5 rounded border border-border">
                Owner
              </code>{" "}
              or{" "}
              <code className="font-mono bg-card px-1.5 py-0.5 rounded border border-border">
                CreatedBy
              </code>{" "}
              tags to achieve high-confidence accountability.
            </div>
          </div>
          <Button size="sm" variant="secondary" onClick={onInspectUnattributed}>
            Inspect Reasons
          </Button>
        </div>
      ) : (
        summary.total_resources > 0 && (
          <div className="rounded-[var(--radius-md)] border border-primary/45 bg-accent px-4 py-2.5 flex items-center gap-2 text-xs text-accent-foreground">
            <CheckCircle2 className="h-4 w-4 text-primary shrink-0" aria-hidden="true" />
            <span>
              <strong>100% resource coverage:</strong> every active AWS resource is attributed to an
              owner.
            </span>
          </div>
        )
      )}
    </section>
  );
}
