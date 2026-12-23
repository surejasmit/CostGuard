import { animate, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";

interface AnimatedNumberProps {
  value: number;
  prefix?: string;
  decimals?: number;
  duration?: number;
}

/**
 * Calm numeric count-up tailored for FinOps KPI cards. Respects
 * `prefers-reduced-motion` and keeps stable tabular-nums layout width.
 */
export function AnimatedNumber({
  value,
  prefix = "",
  decimals = 2,
  duration = 0.45,
}: AnimatedNumberProps) {
  const prefersReduced = useReducedMotion();
  const prevRef = useRef<number>(value);
  const [display, setDisplay] = useState<number>(value);

  useEffect(() => {
    const start = prevRef.current;
    prevRef.current = value;
    if (prefersReduced || Math.abs(value - start) < 0.001) {
      setDisplay(value);
      return;
    }
    const ctrl = animate(start, value, {
      duration,
      ease: "easeOut",
      onUpdate: (latest) => setDisplay(latest),
    });
    return () => ctrl.stop();
  }, [value, duration, prefersReduced]);

  return (
    <span className="tabular-nums">
      {prefix}
      {decimals > 0
        ? display.toFixed(decimals)
        : Math.round(display).toLocaleString()}
    </span>
  );
}
