import { Moon, Sun } from "lucide-react";
import { useTheme } from "@/context/ThemeContext";
import { cn } from "@/lib/utils";

interface ThemeToggleProps {
  className?: string;
}

export function ThemeToggle({ className }: ThemeToggleProps) {
  const { theme, toggleTheme } = useTheme();
  const isDark = theme === "dark";

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
      aria-pressed={!isDark}
      title={isDark ? "Switch to light theme" : "Switch to dark theme"}
      className={cn(
        "inline-flex items-center justify-start w-16 h-8 min-w-16 min-h-8 max-h-8 shrink-0 box-border p-1 rounded-full cursor-pointer transition-colors duration-200 border bg-card border-border focus-visible:outline-2 focus-visible:outline-ring focus-visible:outline-offset-2",
        className,
      )}
    >
      <span className="flex justify-between items-center w-full" aria-hidden="true">
        <span
          className={cn(
            "flex justify-center items-center w-6 h-6 rounded-full transition-transform duration-200 bg-muted border border-border/70 text-foreground",
            isDark ? "translate-x-0" : "translate-x-8",
          )}
        >
          {isDark ? (
            <Moon className="w-4 h-4 text-foreground" strokeWidth={1.5} />
          ) : (
            <Sun className="w-4 h-4 text-foreground" strokeWidth={1.5} />
          )}
        </span>
        <span
          className={cn(
            "flex justify-center items-center w-6 h-6 rounded-full transition-transform duration-200 bg-transparent text-muted-foreground",
            isDark ? "translate-x-0" : "-translate-x-8",
          )}
        >
          {isDark ? (
            <Sun className="w-4 h-4 text-muted-foreground" strokeWidth={1.5} />
          ) : (
            <Moon className="w-4 h-4 text-muted-foreground" strokeWidth={1.5} />
          )}
        </span>
      </span>
    </button>
  );
}
