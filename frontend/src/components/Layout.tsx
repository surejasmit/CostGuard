import {
  Activity,
  ArrowUpCircle,
  Building2,
  Cloud,
  FileSearch,
  Keyboard,
  LayoutDashboard,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  ShieldAlert,
  Sliders,
  X,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { usePreferences } from "../context/PreferencesContext";
import { useWorkspaceAccount } from "../context/WorkspaceAccountContext";
import { prefetchRouteData } from "../lib/queryClient";
import { BrandLogo, BrandMark } from "./BrandLogo";
import { CommandPalette } from "./CommandPalette";
import { ThemeToggle } from "./ui/theme-toggle";
import { RouteTransition } from "./MotionPrimitives";
import { useDialogBehavior } from "./UiPrimitives";

// Primary navigation items grouped by user goal
const PRIMARY_NAV = [
  { to: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { to: "/findings", label: "Findings", icon: FileSearch },
  { to: "/accounts", label: "Accounts", icon: Cloud },
  { to: "/policies", label: "Policies", icon: Sliders },
  { to: "/activity", label: "Activity", icon: Activity },
  { to: "/billing", label: "Upgrade plan", icon: ArrowUpCircle },
  { to: "/settings", label: "Settings", icon: Settings },
];

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || target.isContentEditable;
}

export function Layout() {
  const { user, logout } = useAuth();
  const { accounts, selectedAccountId, setSelectedAccountId } = useWorkspaceAccount();
  const { density, toggleDensity, sidebarCollapsed, toggleSidebar } = usePreferences();

  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const userMenuRef = useRef<HTMLDivElement>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [logoReplay, setLogoReplay] = useState(0);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const drawerRef = useRef<HTMLDialogElement>(null);
  const gChordRef = useRef<number>(0);

  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    if (!userMenuOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (userMenuRef.current && !userMenuRef.current.contains(e.target as Node)) {
        setUserMenuOpen(false);
      }
    };
    const onKeyDown = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") setUserMenuOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [userMenuOpen]);

  useEffect(() => {
    const onKeyDown = (e: globalThis.KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
        return;
      }
      if (isTypingTarget(e.target) || paletteOpen) return;
      if (e.key === "?") {
        e.preventDefault();
        setShortcutsOpen((prev) => !prev);
        return;
      }
      const now = Date.now();
      if (e.key === "g" && !e.metaKey && !e.ctrlKey && !e.altKey) {
        gChordRef.current = now;
        return;
      }
      if (now - gChordRef.current < 900) {
        gChordRef.current = 0;
        const map: Record<string, string> = {
          d: "/dashboard",
          f: "/findings",
          o: "/owners",
          a: "/accounts",
          p: "/policies",
          l: "/activity",
          s: "/settings",
        };
        const target = map[e.key.toLowerCase()];
        if (target) {
          e.preventDefault();
          navigate(target);
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [navigate, paletteOpen]);

  useEffect(() => {
    setDrawerOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const dialog = drawerRef.current;
    if (!dialog) return;
    if (drawerOpen && !dialog.open) dialog.showModal();
    else if (!drawerOpen && dialog.open) dialog.close();
  }, [drawerOpen]);

  const closeDrawer = useCallback(() => setDrawerOpen(false), []);
  useDialogBehavior(drawerRef, closeDrawer);

  const isNavItemActive = (to: string) => {
    const p = location.pathname;
    if (to === "/findings") return p.startsWith("/findings") || p.startsWith("/owners");
    if (to === "/activity") return p.startsWith("/activity") || p.startsWith("/scans") || p.startsWith("/audit-logs");
    if (to === "/billing") return p.startsWith("/billing");
    if (to === "/settings") {
      return (
        p.startsWith("/settings") ||
        p.startsWith("/notifications") ||
        p.startsWith("/onboarding")
      );
    }
    return p === to;
  };

  const renderSidebarBody = (navLabel: string, collapsed: boolean, onNavigate?: () => void) => (
    <div className="bg-sidebar text-sidebar-foreground flex h-full flex-col">
      <div
        className={`h-[56px] border-b border-sidebar-border flex items-center ${
          collapsed ? "justify-center px-2" : "justify-between px-4"
        } gap-2`}
      >
        <Link
          to="/dashboard"
          onClick={onNavigate}
          onMouseEnter={() => setLogoReplay((n) => n + 1)}
          className="rounded-[var(--radius-sm)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring"
          aria-label="Cloudora Overview"
        >
          {collapsed ? (
            <BrandMark size={28} animate replayToken={logoReplay} />
          ) : (
            <BrandLogo size={28} animate replayToken={logoReplay} />
          )}
        </Link>
        {onNavigate ? (
          <button
            type="button"
            onClick={onNavigate}
            aria-label="Close navigation menu"
            className="lg:hidden inline-flex h-10 w-10 items-center justify-center rounded-full border border-input text-muted-foreground hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        ) : (
          <button
            type="button"
            onClick={toggleSidebar}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden lg:inline-flex h-8 w-8 items-center justify-center rounded-[var(--radius-sm)] text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
            ) : (
              <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        )}
      </div>

      <nav aria-label={navLabel} className="flex-1 p-3 space-y-1 overflow-y-auto">
        {PRIMARY_NAV.map(({ to, label, icon: Icon }) => {
          const active = isNavItemActive(to);
          return (
            <NavLink
              key={to}
              to={to}
              onClick={onNavigate}
              onMouseEnter={() => prefetchRouteData(to)}
              onFocus={() => prefetchRouteData(to)}
              title={collapsed ? label : undefined}
              className={`cg-font-subheading relative flex items-center ${
                collapsed ? "justify-center px-2" : "gap-3 px-3"
              } py-2 rounded-[var(--radius-md)] text-[13px] font-medium transition-colors duration-150 min-h-[40px] ${
                active
                  ? "bg-sidebar-accent text-sidebar-accent-foreground border border-primary/35 font-semibold"
                  : "text-muted-foreground hover:bg-muted/70 hover:text-sidebar-foreground border border-transparent"
              }`}
            >
              <Icon
                className={`h-4 w-4 shrink-0 ${
                  active ? "text-sidebar-primary" : "text-muted-foreground"
                }`}
                aria-hidden="true"
              />
              {!collapsed && <span className="truncate">{label}</span>}
            </NavLink>
          );
        })}
      </nav>
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-background text-foreground">
      {/* Mobile / Tablet Sticky Bar */}
      <div className="bg-sidebar lg:hidden sticky top-0 z-30 flex items-center justify-between border-b border-sidebar-border px-4 py-2.5">
        <Link
          to="/dashboard"
          className="rounded-[var(--radius-sm)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring"
        >
          <BrandLogo size={28} animate />
        </Link>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            aria-label="Search or jump to page"
            className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-input bg-card text-foreground hover:bg-accent"
          >
            <Search className="h-4 w-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            aria-label="Open navigation menu"
            aria-expanded={drawerOpen}
            className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-input bg-card text-foreground hover:bg-accent"
          >
            <Menu className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </div>

      {/* Desktop Collapsible Sidebar (6 primary items) */}
      <aside
        aria-label="Workspace sidebar"
        className={`hidden lg:block shrink-0 border-r border-sidebar-border sticky top-0 h-screen transition-[width] duration-150 ${
          sidebarCollapsed ? "w-[68px]" : "w-56"
        }`}
      >
        {renderSidebarBody("Primary navigation", sidebarCollapsed)}
      </aside>

      {/* Mobile Modal Navigation Drawer */}
      <dialog
        ref={drawerRef}
        aria-label="Navigation menu"
        {...({ closedby: "any" } as Record<string, string>)}
        className="cg-drawer"
      >
        {renderSidebarBody("Mobile navigation", false, () => setDrawerOpen(false))}
      </dialog>

      <div className="flex-1 min-w-0 flex flex-col">
        {/* Minimal Top Bar: Account switcher, Global Command Search (Cmd/Ctrl+K), User Menu */}
        <header
          aria-label="Workspace header"
          className="h-[56px] border-b border-border bg-card px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-3 text-xs"
        >
          <div className="flex items-center gap-2 min-w-0 flex-1">
            {accounts.length > 0 && (
              <label className="inline-flex items-center gap-1.5 text-xs text-muted-foreground min-w-0 max-w-full">
                <Building2 className="h-3.5 w-3.5 text-muted-foreground shrink-0" aria-hidden="true" />
                <span className="sr-only">Workspace AWS account</span>
                <select
                  aria-label="Workspace AWS account"
                  value={selectedAccountId}
                  onChange={(e) => setSelectedAccountId(e.target.value)}
                  className="cg-input min-h-[36px] w-full min-w-0 max-w-[175px] sm:max-w-[240px] truncate px-2.5 py-1 text-xs font-medium text-foreground"
                >
                  <option value="">All AWS accounts ({accounts.length})</option>
                  {accounts.map((acct) => (
                    <option key={acct.id} value={acct.id}>
                      {acct.name} ({acct.aws_account_id ?? "Pending"})
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>

          <div className="flex items-center gap-2.5 ml-auto">
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              className="hidden sm:inline-flex items-center gap-2 min-h-[36px] rounded-[var(--radius-md)] border border-input bg-background px-3 py-1 text-xs text-muted-foreground hover:border-muted-foreground hover:text-foreground cursor-pointer"
              aria-label="Open command palette (Cmd or Ctrl + K)"
            >
              <Search className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Search or jump</span>
              <kbd className="font-mono text-[10px] rounded-[var(--radius-sm)] border border-border bg-card px-1.5 py-0.5 text-foreground">
                Ctrl K
              </kbd>
            </button>

            <ThemeToggle className="shrink-0" />

            <div className="relative" ref={userMenuRef}>
              <button
                type="button"
                aria-haspopup="menu"
                aria-expanded={userMenuOpen}
                onClick={() => setUserMenuOpen((prev) => !prev)}
                className="inline-flex min-h-[36px] items-center gap-2 rounded-full border border-input bg-background px-2.5 py-1 text-xs font-medium text-foreground hover:bg-accent hover:text-accent-foreground cursor-pointer"
              >
                <span
                  aria-hidden="true"
                  className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-accent border border-primary/40 text-[10px] font-bold text-primary uppercase"
                >
                  {user?.full_name?.slice(0, 1) || user?.email?.slice(0, 1) || "U"}
                </span>
                <span className="hidden sm:inline max-w-[130px] truncate">{user?.full_name || user?.email}</span>
                {user && user.email_verified === false && (
                  <span className="h-2 w-2 rounded-full bg-warning" title="Email verification pending" />
                )}
                <span className="sr-only">Account options menu</span>
              </button>

              {userMenuOpen && (
                <div
                  role="menu"
                  aria-label="User workspace options"
                  className="absolute right-0 z-30 mt-2 w-60 rounded-[var(--radius)] border border-input bg-popover p-2 text-popover-foreground shadow-lg space-y-1.5"
                >
                  <div className="border-b border-border pb-2 px-2">
                    <div className="text-xs font-semibold text-foreground truncate">{user?.full_name}</div>
                    <div className="text-[11px] text-muted-foreground truncate">{user?.email}</div>
                    <div className="mt-1 inline-flex items-center rounded-full bg-accent px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-accent-foreground">
                      {user?.role}
                    </div>
                  </div>
                  {user && user.email_verified === false && (
                    <Link
                      to={`/verify-email?email=${encodeURIComponent(user.email)}`}
                      role="menuitem"
                      onClick={() => setUserMenuOpen(false)}
                      className="flex min-h-[36px] w-full items-center gap-2 rounded-[var(--radius-md)] px-2.5 py-1.5 text-xs font-medium text-warning hover:bg-muted"
                    >
                      <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                      Verify email address
                    </Link>
                  )}
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setUserMenuOpen(false);
                      setShortcutsOpen(true);
                    }}
                    className="flex min-h-[36px] w-full items-center gap-2 rounded-[var(--radius-md)] px-2.5 py-1.5 text-xs font-medium text-foreground hover:bg-accent hover:text-accent-foreground cursor-pointer"
                  >
                    <Keyboard className="h-3.5 w-3.5" aria-hidden="true" />
                    Keyboard shortcuts (?)
                  </button>
                  <Link
                    to="/settings"
                    role="menuitem"
                    onClick={() => setUserMenuOpen(false)}
                    className="flex min-h-[36px] w-full items-center gap-2 rounded-[var(--radius-md)] px-2.5 py-1.5 text-xs font-medium text-foreground hover:bg-accent hover:text-accent-foreground"
                  >
                    <Settings className="h-3.5 w-3.5" aria-hidden="true" />
                    Settings &amp; Billing
                  </Link>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setUserMenuOpen(false);
                      void logout();
                    }}
                    className="flex min-h-[36px] w-full items-center gap-2 rounded-[var(--radius-md)] px-2.5 py-1.5 text-xs font-medium text-destructive hover:bg-muted cursor-pointer"
                  >
                    <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                    Sign Out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8 lg:py-7">
          <div className="w-full max-w-[1360px] mx-auto">
            <RouteTransition routeKey={location.pathname}>
              <Outlet />
            </RouteTransition>
          </div>
        </main>
      </div>

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        shortcutsOpen={shortcutsOpen}
        onCloseShortcuts={() => setShortcutsOpen(false)}
        onToggleDensity={toggleDensity}
        density={density}
      />
    </div>
  );
}
