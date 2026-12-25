import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CalendarClock, Plus, Send, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { RelativeTime } from "../components/DeveloperTools";
import { PlanGateNotice } from "../components/PlanGateNotice";
import { SettingsShell } from "../components/SettingsShell";
import { ConfirmDialog, EmptyState, NoticeBanner, StatusPill } from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { useAuth } from "../context/AuthContext";
import { hasEntitlement, useBilling } from "../hooks/useBilling";
import { apiRequest } from "../lib/api";
import { queryKeys } from "../lib/queryClient";
import type { AwsAccount, NotificationChannel, ScanSchedule } from "../types/api";

export function NotificationsPage() {
  const { user } = useAuth();
  const canEdit = user?.role === "owner" || user?.role === "admin";
  const qc = useQueryClient();

  const [showAddChannel, setShowAddChannel] = useState(false);
  const [chName, setChName] = useState("");
  const [chType, setChType] = useState<"slack" | "email">("slack");
  const [chTarget, setChTarget] = useState("");
  const [channelErr, setChannelErr] = useState<string | null>(null);

  const [showAddSchedule, setShowAddSchedule] = useState(false);
  const [schedAcct, setSchedAcct] = useState("");
  const [cadence, setCadence] = useState<"daily" | "weekly">("daily");
  const [hourUtc, setHourUtc] = useState(8);

  const [deleteTarget, setDeleteTarget] = useState<{
    kind: "channel" | "schedule";
    id: string;
    label: string;
  } | null>(null);

  const channelsQuery = useQuery({
    queryKey: queryKeys.notifications,
    queryFn: ({ signal }) => apiRequest<NotificationChannel[]>("/notifications", { signal }),
  });

  const schedulesQuery = useQuery({
    queryKey: queryKeys.schedules,
    queryFn: ({ signal }) => apiRequest<ScanSchedule[]>("/schedules", { signal }),
  });

  const accountsQuery = useQuery({
    queryKey: queryKeys.accounts,
    queryFn: ({ signal }) => apiRequest<AwsAccount[]>("/accounts", { signal }),
  });

  const channels = channelsQuery.data ?? [];
  const schedules = schedulesQuery.data ?? [];
  const accounts = accountsQuery.data ?? [];
  const { data: billing } = useBilling();
  const slackAllowed = hasEntitlement(billing, "slack_alerts");
  const schedulesAllowed = hasEntitlement(billing, "scheduled_scans");

  useEffect(() => {
    if (!schedAcct && accounts.length > 0) setSchedAcct(accounts[0].id);
  }, [accounts, schedAcct]);

  const addChannelMutation = useMutation({
    mutationFn: () =>
      apiRequest("/notifications", {
        method: "POST",
        body: JSON.stringify({ name: chName.trim(), channel_type: chType, target: chTarget.trim() }),
      }),
    onSuccess: () => {
      setChName("");
      setChTarget("");
      setShowAddChannel(false);
      toast.success("Notification channel added");
      void qc.invalidateQueries({ queryKey: queryKeys.notifications });
    },
    onError: (e) => toast.error(e instanceof Error ? e.message : "Failed to add channel"),
  });

  const testChannelMutation = useMutation({
    mutationFn: (ch: NotificationChannel) =>
      apiRequest(`/notifications/${ch.id}/test`, { method: "POST" }),
    onSuccess: (_d, ch) => toast.success(`Test alert sent to ${ch.name}`),
    onError: (e) => toast.error(e instanceof Error ? e.message : "Test failed"),
  });

  const addScheduleMutation = useMutation({
    mutationFn: () =>
      apiRequest("/schedules", {
        method: "POST",
        body: JSON.stringify({
          aws_account_id: schedAcct,
          cadence,
          hour_utc: hourUtc,
          day_of_week: cadence === "weekly" ? "MON" : null,
        }),
      }),
    onSuccess: () => {
      setShowAddSchedule(false);
      toast.success("Scan schedule saved");
      void qc.invalidateQueries({ queryKey: queryKeys.schedules });
    },
    onError: (e) => toast.error(e instanceof Error ? e.message : "Failed to save schedule"),
  });

  const deleteMutation = useMutation({
    mutationFn: (target: { kind: "channel" | "schedule"; id: string }) =>
      apiRequest(
        target.kind === "channel" ? `/notifications/${target.id}` : `/schedules/${target.id}`,
        { method: "DELETE" },
      ),
    onSuccess: (_d, vars) => {
      setDeleteTarget(null);
      toast.success(vars.kind === "channel" ? "Channel removed" : "Schedule removed");
      void qc.invalidateQueries({
        queryKey: vars.kind === "channel" ? queryKeys.notifications : queryKeys.schedules,
      });
    },
    onError: (e) => {
      setDeleteTarget(null);
      toast.error(e instanceof Error ? e.message : "Delete failed");
    },
  });

  return (
    <SettingsShell
      title="Settings"
      description="Configure alert channels and automated daily or weekly AWS scan schedules."
    >
      {(channelsQuery.isError || schedulesQuery.isError) && (
        <NoticeBanner
          tone="error"
          message="Could not load notification settings. Refresh to retry."
        />
      )}

      {/* Notification Channels */}
      <section className="cg-card p-5 space-y-4">
        <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
          <div className="flex items-center gap-2">
            <Bell className="h-4 w-4 text-primary" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-foreground">Notification channels</h2>
          </div>
          {canEdit && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => setShowAddChannel((v) => !v)}
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              Add channel
            </Button>
          )}
        </div>

        {canEdit && showAddChannel && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const cleanName = chName.trim();
              const cleanTarget = chTarget.trim();
              if (!cleanName) {
                setChannelErr("Enter a channel name.");
                return;
              }
              if (chType === "slack" && !/^https:\/\/.+/.test(cleanTarget)) {
                setChannelErr("Enter a valid https:// Slack webhook URL.");
                return;
              }
              if (chType === "email" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanTarget)) {
                setChannelErr("Enter a valid email address.");
                return;
              }
              setChannelErr(null);
              addChannelMutation.mutate();
            }}
            className="space-y-3 rounded-[var(--radius-md)] border border-border bg-background p-3"
          >
            {channelErr && <NoticeBanner tone="error" message={channelErr} />}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
              <input
                type="text"
                required
                placeholder="Channel name"
                value={chName}
                onChange={(e) => {
                  setChName(e.target.value);
                  if (channelErr) setChannelErr(null);
                }}
                className="cg-input px-2.5 py-1.5 text-sm"
              />
              <select
                value={chType}
                onChange={(e) => {
                  setChType(e.target.value as "slack" | "email");
                  setChannelErr(null);
                }}
                aria-label="Channel type"
                className="cg-input px-2.5 py-1.5 text-sm"
              >
                <option value="slack">Slack webhook</option>
                <option value="email">Email (SES)</option>
              </select>
              <input
                type={chType === "email" ? "email" : "url"}
                required
                placeholder={chType === "slack" ? "https://hooks.slack.com/..." : "ops@company.com"}
                value={chTarget}
                onChange={(e) => {
                  setChTarget(e.target.value);
                  if (channelErr) setChannelErr(null);
                }}
                className="cg-input px-2.5 py-1.5 text-sm"
              />
              <Button
                type="submit"
                variant="primary"
                size="sm"
                disabled={chType === "slack" && !slackAllowed}
                loading={addChannelMutation.isPending}
              >
                Save channel
              </Button>
            </div>
          </form>
        )}

        {!slackAllowed && (
          <PlanGateNotice
            compact
            requiredPlan="Growth"
            featureName="Slack webhook alerts"
            description="Email (SES) alerts remain available on Starter."
          />
        )}

        {channels.length === 0 ? (
          <EmptyState
            title="No notification channels configured"
            description="Add a Slack webhook or email address to get scan summaries and approval alerts."
          />
        ) : (
          <ul className="divide-y divide-border">
            {channels.map((ch) => (
              <li key={ch.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-foreground">{ch.name}</span>
                    <StatusPill label={ch.channel_type} tone="neutral" />
                  </div>
                  <div className="text-xs text-muted-foreground font-mono mt-0.5">
                    {ch.target_preview}
                  </div>
                </div>
                {canEdit && (
                  <div className="flex items-center gap-1.5">
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      loading={testChannelMutation.isPending && testChannelMutation.variables?.id === ch.id}
                      onClick={() => testChannelMutation.mutate(ch)}
                    >
                      <Send className="h-3.5 w-3.5" aria-hidden="true" />
                      Send test
                    </Button>
                    <button
                      type="button"
                      aria-label={`Delete ${ch.name}`}
                      onClick={() =>
                        setDeleteTarget({ kind: "channel", id: ch.id, label: ch.name })
                      }
                      className="inline-flex h-8 w-8 items-center justify-center rounded-[var(--radius-sm)] text-muted-foreground hover:text-destructive hover:bg-destructive/10 cursor-pointer"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Scheduled Scans */}
      <section className="cg-card p-5 space-y-4">
        <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
          <div className="flex items-center gap-2">
            <CalendarClock className="h-4 w-4 text-primary" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-foreground">Scheduled scans</h2>
          </div>
          {canEdit && accounts.length > 0 && schedulesAllowed && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => setShowAddSchedule((v) => !v)}
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              Add schedule
            </Button>
          )}
        </div>

        {!schedulesAllowed && (
          <PlanGateNotice
            compact
            requiredPlan="Growth"
            featureName="Scheduled EventBridge scans"
            description="Manual scans remain available on Starter."
          />
        )}

        {canEdit && showAddSchedule && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              addScheduleMutation.mutate();
            }}
            className="grid grid-cols-1 gap-3 sm:grid-cols-4 rounded-[var(--radius-md)] border border-border bg-background p-3"
          >
            <select
              value={schedAcct}
              onChange={(e) => setSchedAcct(e.target.value)}
              aria-label="Target AWS account"
              className="cg-input px-2.5 py-1.5 text-sm"
            >
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
            <select
              value={cadence}
              onChange={(e) => setCadence(e.target.value as "daily" | "weekly")}
              aria-label="Scan cadence"
              className="cg-input px-2.5 py-1.5 text-sm"
            >
              <option value="daily">Daily</option>
              <option value="weekly">Weekly (Monday)</option>
            </select>
            <input
              type="number"
              min={0}
              max={23}
              value={hourUtc}
              onChange={(e) => setHourUtc(Number(e.target.value))}
              aria-label="Hour UTC"
              className="cg-input px-2.5 py-1.5 text-sm"
            />
            <Button type="submit" variant="primary" size="sm" loading={addScheduleMutation.isPending}>
              Save schedule
            </Button>
          </form>
        )}

        {schedules.length === 0 ? (
          <EmptyState
            title="No scheduled scans yet"
            description="Schedule recurring AWS scans so waste findings stay current automatically."
          />
        ) : (
          <ul className="divide-y divide-border">
            {schedules.map((s) => (
              <li key={s.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-medium text-foreground capitalize">
                    {s.cadence} at {String(s.hour_utc).padStart(2, "0")}:00 UTC
                  </div>
                  <div className="text-xs text-muted-foreground mt-0.5">
                    {s.next_run_at ? (
                      <>
                        Next run <RelativeTime value={s.next_run_at} />
                      </>
                    ) : (
                      `Cron: ${s.cron_expression}`
                    )}
                  </div>
                </div>
                {canEdit && (
                  <button
                    type="button"
                    aria-label="Remove schedule"
                    onClick={() =>
                      setDeleteTarget({
                        kind: "schedule",
                        id: s.id,
                        label: `${s.cadence} scan schedule`,
                      })
                    }
                    className="inline-flex h-8 w-8 items-center justify-center rounded-[var(--radius-sm)] text-muted-foreground hover:text-destructive hover:bg-destructive/10 cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={`Remove ${deleteTarget?.label ?? "item"}?`}
        description="This immediately stops alerts or scheduled scans for this configuration."
        confirmLabel="Remove"
        confirmVariant="danger"
        loading={deleteMutation.isPending}
        onClose={() => setDeleteTarget(null)}
        onConfirm={() => {
          if (deleteTarget) deleteMutation.mutate({ kind: deleteTarget.kind, id: deleteTarget.id });
        }}
      />
    </SettingsShell>
  );
}
