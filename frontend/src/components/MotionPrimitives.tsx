import { AnimatePresence, m } from "motion/react";
import { useEffect, useRef, type ReactNode } from "react";

export const CALM_EASE = [0.22, 1, 0.36, 1] as const;

export const CALM_TRANSITION = {
  duration: 0.16,
  ease: CALM_EASE,
} as const;

/**
 * Calm route-level transition that keeps initial hydration static (`initial={false}`)
 * so LCP is never delayed, while smoothly fading/settling between route changes.
 */
export function RouteTransition({
  routeKey,
  children,
}: {
  routeKey: string;
  children: ReactNode;
}) {
  const isFirstMount = useRef(true);
  useEffect(() => {
    isFirstMount.current = false;
  }, []);

  return (
    <m.div
      key={routeKey}
      initial={isFirstMount.current ? false : { opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.15, ease: CALM_EASE }}
    >
      {children}
    </m.div>
  );
}

/**
 * Compositor-only mount/unmount transition (`opacity` + `translateY`) for status banners,
 * bulk selection toolbars, and toggleable panels. Honors `MotionConfig reducedMotion="user"`.
 */
export function PresenceReveal({
  show,
  children,
  className = "",
  yOffset = -4,
}: {
  show: boolean;
  children: ReactNode;
  className?: string;
  yOffset?: number;
}) {
  return (
    <AnimatePresence initial={false}>
      {show && (
        <m.div
          initial={{ opacity: 0, y: yOffset }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: yOffset }}
          transition={{ duration: 0.15, ease: CALM_EASE }}
          className={className}
        >
          {children}
        </m.div>
      )}
    </AnimatePresence>
  );
}
