import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DashboardOverview } from "../types/api";

export function OverviewTrendChart({ trends }: { trends: DashboardOverview["trends"] }) {
  const data = trends.map((t) => ({
    label: t.date.slice(5, 10),
    waste: Number(t.monthly_savings_usd),
    findings: t.findings_count,
  }));

  if (data.length === 0) {
    return (
      <div className="h-[220px] flex items-center justify-center rounded-[var(--radius-md)] border border-dashed border-border text-xs text-muted-foreground">
        Run a second scan to track monthly waste over time.
      </div>
    );
  }

  return (
    <div className="h-[220px] w-full" aria-label="Monthly AWS waste trend">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
          <defs>
            <linearGradient id="cgWasteGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--primary)" stopOpacity={0.28} />
              <stop offset="100%" stopColor="var(--primary)" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
          <XAxis
            dataKey="label"
            stroke="var(--muted-foreground)"
            fontSize={11}
            tickLine={false}
            axisLine={false}
          />
          <YAxis
            stroke="var(--muted-foreground)"
            fontSize={11}
            tickLine={false}
            axisLine={false}
            tickFormatter={(v: number) => `$${v}`}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--popover)",
              borderColor: "var(--border)",
              borderRadius: "var(--radius-md)",
              color: "var(--foreground)",
              fontSize: "12px",
            }}
            formatter={(value) => [`$${Number(value ?? 0).toFixed(2)}/mo`, "Monthly waste"]}
          />
          <Area
            type="monotone"
            dataKey="waste"
            stroke="var(--primary)"
            strokeWidth={2}
            fill="url(#cgWasteGrad)"
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
