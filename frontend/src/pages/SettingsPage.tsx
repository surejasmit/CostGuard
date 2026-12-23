import { SettingsShell } from "../components/SettingsShell";
import { StatusPill } from "../components/UiPrimitives";
import { useAuth } from "../context/AuthContext";
import { usePreferences } from "../context/PreferencesContext";

export function SettingsPage() {
  const { user } = useAuth();
  const { density, setDensity, sidebarCollapsed, setSidebarCollapsed } = usePreferences();

  return (
    <SettingsShell
      title="Settings"
      description="Profile, role access, and workspace display preferences."
    >
      <section aria-label="Profile details" className="cg-card p-5 space-y-4">
        <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
          <h2 className="text-sm font-semibold text-foreground">Account profile</h2>
          {user && <StatusPill label={user.role} tone="neutral" />}
        </div>

        <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 text-sm">
          <div>
            <dt className="text-xs text-muted-foreground">Email</dt>
            <dd className="mt-1 font-medium text-foreground">{user?.email ?? "Signed in"}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">Permissions</dt>
            <dd className="mt-1 text-foreground">
              {user?.role === "viewer"
                ? "Read-only observer (approvals and scans hidden)"
                : "Full remediation approvals, policies, and account access"}
            </dd>
          </div>
        </dl>
      </section>

      <section aria-label="Interface preferences" className="cg-card p-5 space-y-4">
        <h2 className="text-sm font-semibold text-foreground border-b border-border pb-3">
          Interface preferences
        </h2>

        <div className="space-y-4 text-sm">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <div className="font-medium text-foreground">Table row density</div>
              <div className="text-xs text-muted-foreground">
                Applied across Findings, Activity, and Cost by Owner tables.
              </div>
            </div>
            <div className="inline-flex rounded-[var(--radius-md)] border border-border bg-background p-0.5 self-start">
              {(["comfortable", "dense"] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setDensity(mode)}
                  aria-pressed={density === mode}
                  className={`px-3 py-1 text-xs font-medium rounded-[var(--radius-sm)] cursor-pointer transition-colors ${
                    density === mode
                      ? "bg-muted text-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {mode === "comfortable" ? "Comfortable" : "Compact"}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between pt-3 border-t border-border">
            <div>
              <div className="font-medium text-foreground">Navigation sidebar</div>
              <div className="text-xs text-muted-foreground">
                Keep the desktop sidebar collapsed to icons by default.
              </div>
            </div>
            <label className="inline-flex items-center gap-2 cursor-pointer text-xs text-foreground">
              <input
                type="checkbox"
                checked={sidebarCollapsed}
                onChange={(e) => setSidebarCollapsed(e.target.checked)}
              />
              <span>Collapsed by default</span>
            </label>
          </div>
        </div>
      </section>
    </SettingsShell>
  );
}
