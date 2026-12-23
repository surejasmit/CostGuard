import { useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { OwnerCostItem } from "../types/api";

function downsamplePoints<T>(items: T[], maxPoints = 40): T[] {
  if (items.length <= maxPoints) return items;
  const step = Math.ceil(items.length / maxPoints);
  return items.filter((_, idx) => idx % step === 0 || idx === items.length - 1);
}

export function OwnerCharts({ owners }: { owners: OwnerCostItem[] }) {
  const [selectedTrendOwner, setSelectedTrendOwner] = useState<string>("__all__");

  const barData = useMemo(
    () =>
      owners.slice(0, 12).map((o) => ({
        owner: o.owner.length > 18 ? `${o.owner.slice(0, 16)}…` : o.owner,
        fullOwner: o.owner,
        estimatedUsd: Number(o.estimated_monthly_cost_usd),
        wasteUsd: Number(o.waste_monthly_cost_usd),
      })),
    [owners],
  );

  const trendData = useMemo(() => {
    const byDate = new Map<
      string,
      { date: string; estimatedUsd: number; wasteUsd: number; billedUsd: number | null; hasBilled: boolean }
    >();

    const sourceOwners =
      selectedTrendOwner === "__all__"
        ? owners
        : owners.filter((o) => o.owner === selectedTrendOwner);

    for (const owner of sourceOwners) {
      for (const pt of owner.trend) {
        const cur = byDate.get(pt.date) ?? {
          date: pt.date,
          estimatedUsd: 0,
          wasteUsd: 0,
          billedUsd: null,
          hasBilled: false,
        };
        cur.estimatedUsd += Number(pt.estimated_cost_usd);
        cur.wasteUsd += Number(pt.waste_cost_usd);
        if (pt.billed_cost_usd !== null && pt.billed_cost_usd !== undefined) {
          cur.billedUsd = (cur.billedUsd ?? 0) + Number(pt.billed_cost_usd);
          cur.hasBilled = true;
        }
        byDate.set(pt.date, cur);
      }
    }

    const sorted = Array.from(byDate.values()).sort((a, b) => a.date.localeCompare(b.date));
    return downsamplePoints(
      sorted.map((p) => ({
        date: p.date,
        estimatedUsd: Number(p.estimatedUsd.toFixed(2)),
        wasteUsd: Number(p.wasteUsd.toFixed(2)),
        billedUsd: p.hasBilled && p.billedUsd !== null ? Number(p.billedUsd.toFixed(2)) : undefined,
      })),
    );
  }, [owners, selectedTrendOwner]);

  const hasBilledSeries = trendData.some((pt) => pt.billedUsd !== undefined);

  const tooltipStyle = {
    backgroundColor: "var(--card)",
    borderColor: "var(--input)",
    borderRadius: "var(--radius)",
    color: "var(--foreground)",
    fontSize: "12px",
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
      <section aria-label="Estimated cost and waste per owner chart" className="cg-card p-5">
        <div className="flex items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="text-sm font-semibold text-foreground">
              Cost &amp; Waste by Owner ($/mo)
            </h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              Estimated monthly cost vs flagged waste (top 12 owners)
            </p>
          </div>
          <span className="inline-flex items-center rounded-full border border-input bg-muted px-2.5 py-0.5 text-[11px] font-medium text-foreground">
            Estimated
          </span>
        </div>

        {barData.length === 0 ? (
          <div className="h-60 flex items-center justify-center text-xs text-muted-foreground border border-dashed border-input rounded-[var(--radius)]">
            Refresh attribution to compute per-owner cost and waste.
          </div>
        ) : (
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={barData}>
                <defs>
                  <pattern
                    id="cg-waste-hatch"
                    patternUnits="userSpaceOnUse"
                    width="6"
                    height="6"
                    patternTransform="rotate(45)"
                  >
                    <rect width="6" height="6" fill="var(--chart-3)" fillOpacity={0.85} />
                    <line x1="0" y1="0" x2="0" y2="6" stroke="var(--card)" strokeWidth="2" />
                  </pattern>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="owner" stroke="var(--muted-foreground)" fontSize={11} />
                <YAxis stroke="var(--muted-foreground)" fontSize={11} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: "12px", color: "var(--foreground)" }} />
                <Bar
                  isAnimationActive={false}
                  dataKey="estimatedUsd"
                  name="Est. Cost ($/mo)"
                  fill="var(--chart-1)"
                  radius={[5, 5, 0, 0]}
                />
                <Bar
                  isAnimationActive={false}
                  dataKey="wasteUsd"
                  name="Est. Waste ($/mo · striped)"
                  fill="url(#cg-waste-hatch)"
                  radius={[5, 5, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      <section aria-label="Daily owner cost trend chart" className="cg-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="text-sm font-semibold text-foreground">Daily Cost &amp; Waste Trend</h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              Daily snapshots from Price List estimates{hasBilledSeries ? " vs Cost Explorer billed" : ""}
            </p>
          </div>
          <div>
            <label htmlFor="owner-trend-select" className="sr-only">
              Filter trend by owner
            </label>
            <select
              id="owner-trend-select"
              value={selectedTrendOwner}
              onChange={(e) => setSelectedTrendOwner(e.target.value)}
              className="cg-input min-h-[34px] px-3 py-1 text-xs"
            >
              <option value="__all__">All Owners Combined</option>
              {owners.map((o) => (
                <option key={o.owner} value={o.owner}>
                  {o.owner}
                </option>
              ))}
            </select>
          </div>
        </div>

        {trendData.length === 0 ? (
          <div className="h-60 flex items-center justify-center text-xs text-muted-foreground border border-dashed border-input rounded-[var(--radius)]">
            No daily snapshots recorded yet. Run an attribution refresh.
          </div>
        ) : (
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trendData}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="date" stroke="var(--muted-foreground)" fontSize={11} />
                <YAxis stroke="var(--muted-foreground)" fontSize={11} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: "12px", color: "var(--foreground)" }} />
                <Line
                  isAnimationActive={false}
                  type="monotone"
                  dataKey="estimatedUsd"
                  name="Est. Cost ($/mo)"
                  stroke="var(--chart-1)"
                  strokeWidth={2.25}
                  dot={{ r: 3 }}
                />
                <Line
                  isAnimationActive={false}
                  type="monotone"
                  dataKey="wasteUsd"
                  name="Est. Waste ($/mo · dashed)"
                  stroke="var(--chart-3)"
                  strokeWidth={2}
                  strokeDasharray="6 3"
                  dot={{ r: 3 }}
                />
                {hasBilledSeries && (
                  <Line
                    isAnimationActive={false}
                    type="monotone"
                    dataKey="billedUsd"
                    name="Billed Cost (CE · dotted)"
                    stroke="var(--chart-4)"
                    strokeWidth={2}
                    strokeDasharray="2 3"
                    dot={{ r: 3 }}
                  />
                )}
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>
    </div>
  );
}
