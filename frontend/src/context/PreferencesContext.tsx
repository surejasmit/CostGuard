import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

export type TableDensity = "comfortable" | "dense";

const DENSITY_KEY = "cg_table_density_v1";
const SIDEBAR_KEY = "cg_sidebar_collapsed_v1";

interface PreferencesContextValue {
  density: TableDensity;
  setDensity: (next: TableDensity) => void;
  toggleDensity: () => void;
  sidebarCollapsed: boolean;
  setSidebarCollapsed: (next: boolean) => void;
  toggleSidebar: () => void;
}

const PreferencesContext = createContext<PreferencesContextValue | null>(null);

function readDensity(): TableDensity {
  try {
    return localStorage.getItem(DENSITY_KEY) === "dense" ? "dense" : "comfortable";
  } catch {
    return "comfortable";
  }
}

function readSidebarCollapsed(): boolean {
  try {
    return localStorage.getItem(SIDEBAR_KEY) === "1";
  } catch {
    return false;
  }
}

export function PreferencesProvider({ children }: { children: ReactNode }) {
  const [density, setDensityState] = useState<TableDensity>(readDensity);
  const [sidebarCollapsed, setSidebarState] = useState<boolean>(readSidebarCollapsed);

  const setDensity = useCallback((next: TableDensity) => {
    setDensityState(next);
    try {
      localStorage.setItem(DENSITY_KEY, next);
    } catch {
      // Ignore storage errors
    }
  }, []);

  const toggleDensity = useCallback(() => {
    setDensity(density === "dense" ? "comfortable" : "dense");
  }, [density, setDensity]);

  const setSidebarCollapsed = useCallback((next: boolean) => {
    setSidebarState(next);
    try {
      localStorage.setItem(SIDEBAR_KEY, next ? "1" : "0");
    } catch {
      // Ignore storage errors
    }
  }, []);

  const toggleSidebar = useCallback(() => {
    setSidebarCollapsed(!sidebarCollapsed);
  }, [sidebarCollapsed, setSidebarCollapsed]);

  const value = useMemo(
    () => ({
      density,
      setDensity,
      toggleDensity,
      sidebarCollapsed,
      setSidebarCollapsed,
      toggleSidebar,
    }),
    [density, setDensity, toggleDensity, sidebarCollapsed, setSidebarCollapsed, toggleSidebar],
  );

  return <PreferencesContext.Provider value={value}>{children}</PreferencesContext.Provider>;
}

export function usePreferences(): PreferencesContextValue {
  const ctx = useContext(PreferencesContext);
  if (!ctx) throw new Error("usePreferences must be used within PreferencesProvider");
  return ctx;
}
