import { useId } from "react";

export interface AnimatedLogoProps {
  size?: number;
  animate?: boolean;
  monochrome?: boolean;
  tone?: "light" | "dark";
  replayToken?: number;
  className?: string;
}

/**
 * Custom CostGuard cloud, speed-streak, and C-downward-arrow emblem.
 * Resolves all fills strictly through CSS theme variables (--logo-start/mid/end/arrow).
 */
export function AnimatedLogo({
  size = 36,
  animate = false,
  monochrome = false,
  replayToken = 0,
  className = "",
}: AnimatedLogoProps) {
  const uid = useId().replace(/:/g, "");
  const cloudGradId = `cg-cloud-grad-${uid}`;
  const tailFadeGradId = `cg-tail-fade-${uid}`;
  const arrowMaskId = `cg-arrow-mask-${uid}`;
  const width = Math.round(size * 1.4);

  return (
    <svg
      key={replayToken}
      width={width}
      height={size}
      viewBox="0 0 46 32"
      fill="none"
      aria-hidden="true"
      className={`shrink-0 ${animate ? "cg-logo-animated" : "cg-logo-static"} ${className}`}
    >
      <defs>
        <linearGradient id={cloudGradId} x1="4" y1="29" x2="40" y2="3" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="var(--logo-start)" />
          <stop offset="56%" stopColor="var(--logo-mid)" />
          <stop offset="100%" stopColor="var(--logo-end)" />
        </linearGradient>

        <linearGradient id={tailFadeGradId} x1="14.5" y1="27" x2="23.4" y2="27" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="white" stopOpacity="1" />
          <stop offset="45%" stopColor="white" stopOpacity="0.92" />
          <stop offset="100%" stopColor="white" stopOpacity="0" />
        </linearGradient>

        <mask id={arrowMaskId}>
          <rect x="0" y="0" width="46" height="32" fill="white" />
          <rect x="14.5" y="24.2" width="10" height="5.5" fill={`url(#${tailFadeGradId})`} />
        </mask>
      </defs>

      {/* Cloud body with three horizontal motion streaks */}
      <path
        className="cg-logo-cloud"
        d="M7.5 29 C3.3 29 0.8 26.1 0.8 22.2 C0.8 18.6 3.3 15.9 6.6 15.3 C7.3 8.7 12.8 4.0 19.5 4.0 C26.1 4.0 31.3 8.5 32.3 14.8 C33.1 14.6 33.9 14.5 34.7 14.5 C38.6 14.5 41.4 17.2 41.6 20.6 L34.4 20.6 C33.5 20.6 33.5 21.9 34.4 21.9 L42.8 21.9 C44.0 21.9 44.8 22.7 44.8 23.7 C44.8 24.7 44.0 25.5 42.8 25.5 L31.4 25.5 C30.6 25.5 30.6 26.6 31.4 26.6 L38.0 26.6 C38.9 26.6 39.5 27.2 39.5 27.9 C39.5 28.6 38.9 29.0 38.0 29.0 H7.5 Z"
        fill={monochrome ? "currentColor" : `url(#${cloudGradId})`}
      />

      {/* Unified C sweeping smoothly into a downward cost-drop arrow */}
      <g mask={`url(#${arrowMaskId})`}>
        <path
          className="cg-logo-arrow"
          d="M23.6 29 H16.4 C9.4 29 5.3 24.5 5.3 18.7 C5.3 12.7 9.6 8.8 16.2 8.8 H21.2 C25.2 8.8 27.9 11.4 27.9 15.4 V18.6 H31.8 L25.4 25.8 L19.0 18.6 H22.9 V15.7 C22.9 14.0 21.8 13.1 20.1 13.1 H16.2 C12.3 13.1 10.1 15.4 10.1 18.7 C10.1 22.0 12.4 24.8 16.4 24.8 H18.2 C20.4 25.2 22.1 26.7 23.6 29 Z"
          fill={monochrome ? "var(--background)" : "var(--logo-arrow)"}
        />
      </g>
    </svg>
  );
}
