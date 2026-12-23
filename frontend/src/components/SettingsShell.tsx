import { Bell, CheckSquare, CreditCard, SlidersHorizontal } from "lucide-react";
import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";

const SETTINGS_NAV = [
  { to: "/settings", label: "Profile & Preferences", icon: SlidersHorizontal },
  { to: "/notifications", label: "Notifications & Schedules", icon: Bell },
  { to: "/billing", label: "Billing & Plan", icon: CreditCard },
  { to: "/onboarding", label: "Onboarding", icon: CheckSquare },
];

export function SettingsShell({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">{title}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{description}</p>
      </div>

      <div className="grid grid-cols-1 gap-6 md:grid-cols-12">
        <aside className="md:col-span-3" aria-label="Settings sections">
          <nav className="flex md:flex-col gap-1 overflow-x-auto pb-1 md:pb-0">
            {SETTINGS_NAV.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) =>
                    `inline-flex items-center gap-2.5 rounded-[var(--radius-md)] px-3 py-2 text-sm font-medium whitespace-nowrap transition-colors ${
                      isActive
                        ? "bg-muted text-foreground border border-border"
                        : "text-muted-foreground hover:bg-muted/50 hover:text-foreground border border-transparent"
                    }`
                  }
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </nav>
        </aside>

        <div className="md:col-span-9 space-y-5 min-w-0">{children}</div>
      </div>
    </div>
  );
}
