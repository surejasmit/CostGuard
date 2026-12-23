import { useEffect, useId, useRef, type KeyboardEvent, type ReactNode } from "react";

export interface TabItem {
  id: string;
  label: string;
  badge?: string | number;
  content: ReactNode;
}

export interface TabsProps {
  /** Accessible name for the tablist (required for screen readers). */
  label: string;
  tabs: TabItem[];
  activeTabId: string;
  onChange: (tabId: string) => void;
  /** Default "auto" switches panel when arrow keys move focus; "manual" requires Enter/Space. */
  activation?: "auto" | "manual";
  className?: string;
}

/**
 * Accessible horizontal scrollable single-row Tabs following WAI-ARIA + progressive `focusgroup`
 * and `hidden="until-found"` patterns (zero padding on panel elements, border underline on
 * `[aria-selected="true"]::after`).
 */
export function Tabs({
  label,
  tabs,
  activeTabId,
  onChange,
  activation = "auto",
  className = "",
}: TabsProps) {
  const baseId = useId();
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const panelRefs = useRef<Array<HTMLDivElement | null>>([]);

  // Sync `hidden="until-found"` in DOM (React 18 coerces string prop to boolean `hidden`)
  // and listen for native `beforematch` so Find-in-Page reveals matching inactive tabs.
  useEffect(() => {
    const cleanups: Array<() => void> = [];
    panelRefs.current.forEach((panelEl, idx) => {
      if (!panelEl) return;
      const tab = tabs[idx];
      if (!tab) return;
      if (tab.id !== activeTabId) {
        panelEl.setAttribute("hidden", "until-found");
      } else {
        panelEl.removeAttribute("hidden");
      }
      const handleBeforeMatch = () => {
        onChange(tab.id);
      };
      panelEl.addEventListener("beforematch", handleBeforeMatch);
      cleanups.push(() => panelEl.removeEventListener("beforematch", handleBeforeMatch));
    });
    return () => {
      for (const cleanup of cleanups) cleanup();
    };
  }, [tabs, activeTabId, onChange]);

  const handleKeyDown = (idx: number, e: KeyboardEvent<HTMLButtonElement>) => {
    let nextIdx = idx;
    if (e.key === "ArrowRight") {
      nextIdx = (idx + 1) % tabs.length;
    } else if (e.key === "ArrowLeft") {
      nextIdx = (idx - 1 + tabs.length) % tabs.length;
    } else if (e.key === "Home") {
      nextIdx = 0;
    } else if (e.key === "End") {
      nextIdx = tabs.length - 1;
    } else {
      return;
    }
    e.preventDefault();
    const targetBtn = tabRefs.current[nextIdx];
    const targetTab = tabs[nextIdx];
    if (targetBtn && targetTab) {
      targetBtn.focus();
      targetBtn.scrollIntoView({ block: "nearest", inline: "nearest" });
      if (activation === "auto") {
        onChange(targetTab.id);
      }
    }
  };

  const tablistAttrs = {
    focusgroup: "tablist nomemory",
  } as Record<string, string>;

  return (
    <div className={className}>
      <div
        role="tablist"
        aria-label={label}
        {...tablistAttrs}
        className="cg-tablist flex flex-nowrap items-center gap-1 overflow-x-auto border-b border-border"
      >
        {tabs.map((tab, idx) => {
          const isSelected = tab.id === activeTabId;
          const tabHtmlId = `${baseId}-tab-${tab.id}`;
          const activeAttrs = isSelected ? ({ focusgroupstart: "" } as Record<string, string>) : {};
          return (
            <button
              key={tab.id}
              ref={(el) => {
                tabRefs.current[idx] = el;
              }}
              type="button"
              role="tab"
              id={tabHtmlId}
              aria-selected={isSelected}
              tabIndex={isSelected ? 0 : -1}
              {...activeAttrs}
              onClick={() => {
                onChange(tab.id);
                tabRefs.current[idx]?.scrollIntoView({ block: "nearest", inline: "nearest" });
              }}
              onKeyDown={(e) => handleKeyDown(idx, e)}
              className="cg-tab relative flex-none inline-flex min-h-[44px] items-center gap-2 px-4 py-2.5 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring cursor-pointer"
            >
              <span>{tab.label}</span>
              {tab.badge !== undefined && (
                <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] font-semibold tabular-nums text-foreground">
                  {tab.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>

      <div className="cg-tabpanels">
        {tabs.map((tab, idx) => {
          const isActive = tab.id === activeTabId;
          const tabHtmlId = `${baseId}-tab-${tab.id}`;
          return (
            <div
              key={tab.id}
              ref={(el) => {
                panelRefs.current[idx] = el;
              }}
              role="tabpanel"
              aria-labelledby={tabHtmlId}
              tabIndex={isActive ? 0 : undefined}
              hidden={!isActive}
            >
              <div className="pt-4">{tab.content}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
