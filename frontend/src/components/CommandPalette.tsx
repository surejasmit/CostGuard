import {
  Activity,
  Bell,
  BookOpen,
  Cloud,
  CreditCard,
  FileSearch,
  Keyboard,
  LayoutDashboard,
  Search,
  Settings,
  Sliders,
  Users,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ModalDialog } from "./UiPrimitives";

interface CommandItem {
  id: string;
  label: string;
  hint: string;
  group: "Navigate" | "Views" | "Actions";
  icon: typeof LayoutDashboard;
  run: () => void;
}

const SHORTCUTS = [
  { keys: ["Cmd/Ctrl", "K"], description: "Open command palette" },
  { keys: ["?"], description: "Open keyboard shortcuts reference" },
  { keys: ["g", "d"], description: "Go to Overview" },
  { keys: ["g", "f"], description: "Go to Findings" },
  { keys: ["g", "a"], description: "Go to Accounts" },
  { keys: ["g", "p"], description: "Go to Policies" },
  { keys: ["g", "l"], description: "Go to Activity" },
  { keys: ["g", "s"], description: "Go to Settings" },
  { keys: ["j / k"], description: "Move active row selection in Findings" },
  { keys: ["x"], description: "Toggle checkbox on active Finding row" },
  { keys: ["Enter"], description: "Open Finding review drawer" },
  { keys: ["a"], description: "Approve active Finding (opens confirmation)" },
];

export function CommandPalette({
  open,
  onClose,
  shortcutsOpen,
  onCloseShortcuts,
  onToggleDensity,
  density,
}: {
  open: boolean;
  onClose: () => void;
  shortcutsOpen: boolean;
  onCloseShortcuts: () => void;
  onToggleDensity: () => void;
  density: "comfortable" | "dense";
}) {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const items: CommandItem[] = useMemo(
    () => [
      { id: "nav-overview", label: "Overview", hint: "g d", group: "Navigate", icon: LayoutDashboard, run: () => navigate("/dashboard") },
      { id: "nav-findings", label: "Findings", hint: "g f", group: "Navigate", icon: FileSearch, run: () => navigate("/findings") },
      { id: "nav-approvals", label: "Approvals queue", hint: "Findings", group: "Views", icon: FileSearch, run: () => navigate("/findings?tab=approvals") },
      { id: "nav-owners", label: "Cost by Owner", hint: "Attribution", group: "Navigate", icon: Users, run: () => navigate("/owners") },
      { id: "nav-accounts", label: "Accounts", hint: "g a", group: "Navigate", icon: Cloud, run: () => navigate("/accounts") },
      { id: "nav-policies", label: "Policies", hint: "g p", group: "Navigate", icon: Sliders, run: () => navigate("/policies") },
      { id: "nav-activity", label: "Activity (Audit & Scans)", hint: "g l", group: "Navigate", icon: Activity, run: () => navigate("/activity") },
      { id: "nav-settings", label: "Settings", hint: "g s", group: "Navigate", icon: Settings, run: () => navigate("/settings") },
      { id: "nav-notifications", label: "Settings: Notifications & Schedules", hint: "Alerts", group: "Navigate", icon: Bell, run: () => navigate("/notifications") },
      { id: "nav-billing", label: "Settings: Billing & Plan", hint: "Plan", group: "Navigate", icon: CreditCard, run: () => navigate("/billing") },
      { id: "nav-onboarding", label: "Settings: AWS Onboarding", hint: "Setup", group: "Navigate", icon: BookOpen, run: () => navigate("/onboarding") },
      { id: "nav-docs", label: "Public Documentation", hint: "Docs", group: "Navigate", icon: BookOpen, run: () => navigate("/docs") },
      { id: "view-open-low", label: "Findings: Low-risk quick wins", hint: "Filter", group: "Views", icon: FileSearch, run: () => navigate("/findings?status=open&risk=low") },
      { id: "view-ignored", label: "Findings: Ignored resources", hint: "Filter", group: "Views", icon: FileSearch, run: () => navigate("/findings?status=ignored") },
      { id: "action-density", label: `Switch table density to ${density === "dense" ? "Comfortable" : "Compact"}`, hint: "View", group: "Actions", icon: Keyboard, run: () => onToggleDensity() },
    ],
    [navigate, density, onToggleDensity],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.group.toLowerCase().includes(q) ||
        item.hint.toLowerCase().includes(q),
    );
  }, [items, query]);

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIndex(0);
      window.setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [open]);

  useEffect(() => {
    if (activeIndex >= filtered.length) {
      setActiveIndex(Math.max(0, filtered.length - 1));
    }
  }, [filtered.length, activeIndex]);

  const execute = (item: CommandItem) => {
    onClose();
    item.run();
  };

  return (
    <>
      {open && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Command palette"
          className="fixed inset-0 z-50 flex items-start justify-center pt-[12vh] px-4"
          style={{ backgroundColor: "var(--backdrop)" }}
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) onClose();
          }}
        >
          <div className="w-full max-w-lg rounded-[var(--radius)] border border-input bg-popover text-popover-foreground shadow-2xl overflow-hidden">
            <div className="flex items-center gap-2.5 border-b border-border px-3.5 py-2.5">
              <Search className="h-4 w-4 text-muted-foreground shrink-0" aria-hidden="true" />
              <input
                ref={inputRef}
                type="text"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setActiveIndex(0);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Escape") {
                    e.preventDefault();
                    onClose();
                  } else if (e.key === "ArrowDown") {
                    e.preventDefault();
                    setActiveIndex((i) => Math.min(filtered.length - 1, i + 1));
                  } else if (e.key === "ArrowUp") {
                    e.preventDefault();
                    setActiveIndex((i) => Math.max(0, i - 1));
                  } else if (e.key === "Enter" && filtered[activeIndex]) {
                    e.preventDefault();
                    execute(filtered[activeIndex]);
                  }
                }}
                placeholder="Jump to page, filter findings, or toggle density..."
                aria-label="Command search"
                className="flex-1 bg-transparent text-sm text-foreground placeholder:text-muted-foreground focus:outline-none"
              />
              <button
                type="button"
                onClick={onClose}
                aria-label="Close command palette"
                className="inline-flex h-7 w-7 items-center justify-center rounded-[var(--radius-sm)] text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>

            <div className="max-h-80 overflow-y-auto p-1.5" role="listbox" aria-label="Commands">
              {filtered.length === 0 ? (
                <div className="px-3 py-6 text-center text-xs text-muted-foreground">
                  No matching commands for &ldquo;{query}&rdquo;.
                </div>
              ) : (
                filtered.map((item, idx) => {
                  const Icon = item.icon;
                  const active = idx === activeIndex;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      role="option"
                      aria-selected={active}
                      onMouseEnter={() => setActiveIndex(idx)}
                      onClick={() => execute(item)}
                      className={`w-full flex items-center justify-between gap-3 rounded-[var(--radius-md)] px-3 py-2 text-left text-xs transition-colors cursor-pointer ${
                        active
                          ? "bg-accent text-accent-foreground"
                          : "text-foreground hover:bg-muted/60"
                      }`}
                    >
                      <span className="flex items-center gap-2.5 min-w-0">
                        <Icon
                          className={`h-3.5 w-3.5 shrink-0 ${
                            active ? "text-primary" : "text-muted-foreground"
                          }`}
                          aria-hidden="true"
                        />
                        <span className="truncate font-medium">{item.label}</span>
                      </span>
                      <span className="font-mono text-[11px] text-muted-foreground shrink-0">
                        {item.hint}
                      </span>
                    </button>
                  );
                })
              )}
            </div>

            <div className="border-t border-border px-3.5 py-2 flex items-center justify-between text-[11px] text-muted-foreground">
              <span>Arrow keys and Enter to run</span>
              <span className="font-mono">? for shortcuts</span>
            </div>
          </div>
        </div>
      )}

      <ModalDialog
        open={shortcutsOpen}
        onClose={onCloseShortcuts}
        title="Keyboard Shortcuts"
        subtitle="Global navigation and Findings table controls."
      >
        <div className="divide-y divide-border text-xs">
          {SHORTCUTS.map((s) => (
            <div key={s.description} className="py-2.5 flex items-center justify-between gap-4">
              <span className="text-foreground">{s.description}</span>
              <span className="inline-flex items-center gap-1 shrink-0">
                {s.keys.map((k) => (
                  <kbd
                    key={k}
                    className="font-mono rounded-[var(--radius-sm)] border border-input bg-muted px-1.5 py-0.5 text-[11px] text-foreground"
                  >
                    {k}
                  </kbd>
                ))}
              </span>
            </div>
          ))}
        </div>
      </ModalDialog>
    </>
  );
}
