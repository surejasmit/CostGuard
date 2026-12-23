import { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DashboardOverview } from "../types/api";
import { Tabs, type TabItem } from "./Tabs";

function downsamplePoints<T>(items: T[], maxPoints = 40): T[] {
  if (items.length <= maxPoints) return items;
  const step = Math.ceil(items.length / maxPoints);
  return items.filter((_, idx) => idx % step === 0 || idx === items.length - 1);
}

export function OverviewCharts({ data }: { data: DashboardOverview }) {
  const [activeTab, setActiveTab] = useState<string>("trend");

  const trendChartData = useMemo(
    () =>
      downsamplePoints(
        data.trends.map((t) => ({
          date: t.date,
          wasteUsd: Number(t.monthly_savings_usd),
          findings: t.findings_count,
        })),
      ),
    [data.trends],
  );

  const typeChartData = useMemo(
    () =>
      data.by_resource_type.slice(0, 12).map((b) => ({
        name: b.key,
        usd: Number(b.monthly_savings_usd),
      })),
    [data.by_resource_type],
  );

  const regionChartData = useMemo(
    () =>
      data.by_region.slice(0, 10).map((b) => ({
        name: b.key,
        usd: Number(b.monthly_savings_usd),
      })),
    [data.by_region],
  );

  const tooltipStyle = {
    backgroundColor: "var(--card)",
    borderColor: "var(--input)",
    borderRadius: "var(--radius)",
    color: "var(--foreground)",
    fontSize: "12px",
  };

  const tabs: TabItem[] = [
    {
      id: "trend",
      label: "Waste Trend Across Scans",
      badge: trendChartData.length,
      content:
        activeTab !== "trend" ? null : trendChartData.length === 0 ? (
          <div className="h-[208px] flex items-center justify-center text-xs text-muted-foreground border border-dashed border-input rounded-[var(--radius)]">
            Run your first scan to see trends.
          </div>
        ) : (
          <div className="h-[208px]">
            <ResponsiveContainer width="100%" height={208}>
              <AreaChart data={trendChartData}>
                <defs>
                  <linearGradient id="cg-overview-trend-fill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="var(--chart-1)" stopOpacity={0.34} />
                    <stop offset="95%" stopColor="var(--chart-1)" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="date" stroke="var(--muted-foreground)" fontSize={11} />
                <YAxis stroke="var(--muted-foreground)" fontSize={11} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: "12px", color: "var(--foreground)" }} />
                <Area
                  isAnimationActive={false}
                  type="monotone"
                  dataKey="wasteUsd"
                  name="Monthly Waste ($)"
                  stroke="var(--chart-1)"
                  strokeWidth={2.25}
                  dot={{ r: 3, fill: "var(--chart-1)" }}
                  fill="url(#cg-overview-trend-fill)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        ),
    },
    {
      id: "type",
      label: "By Resource Type",
      badge: typeChartData.length,
      content:
        activeTab !== "type" ? null : typeChartData.length === 0 ? (
          <div className="h-[208px] flex items-center justify-center text-xs text-muted-foreground border border-dashed border-input rounded-[var(--radius)]">
            No open findings yet.
          </div>
        ) : (
          <div className="h-[208px]">
            <ResponsiveContainer width="100%" height={208}>
              <BarChart data={typeChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="name" stroke="var(--muted-foreground)" fontSize={11} />
                <YAxis stroke="var(--muted-foreground)" fontSize={11} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: "12px", color: "var(--foreground)" }} />
                <Bar
                  isAnimationActive={false}
                  dataKey="usd"
                  name="Monthly Savings ($)"
                  fill="var(--chart-2)"
                  radius={[6, 6, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ),
    },
    {
      id: "region",
      label: "By AWS Region",
      badge: regionChartData.length,
      content:
        activeTab !== "region" ? null : regionChartData.length === 0 ? (
          <div className="h-[208px] flex items-center justify-center text-xs text-muted-foreground border border-dashed border-input rounded-[var(--radius)]">
            No regional waste detected.
          </div>
        ) : (
          <div className="h-[208px]">
            <ResponsiveContainer width="100%" height={208}>
              <BarChart data={regionChartData} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis type="number" stroke="var(--muted-foreground)" fontSize={11} />
                <YAxis
                  dataKey="name"
                  type="category"
                  stroke="var(--muted-foreground)"
                  fontSize={11}
                  width={96}
                />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: "12px", color: "var(--foreground)" }} />
                <Bar
                  isAnimationActive={false}
                  dataKey="usd"
                  name="Monthly Waste ($)"
                  fill="var(--chart-3)"
                  radius={[0, 6, 6, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ),
    },
  ];

  return (
    <section aria-label="Dashboard cost visualizations" className="cg-card p-5 min-h-[296px]">
      <Tabs
        label="Cost breakdown views"
        tabs={tabs}
        activeTabId={activeTab}
        onChange={setActiveTab}
      />
    </section>
  );
}
