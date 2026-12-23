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
 * Handcrafted CostGuard shield + diagonally trimmed cloud logo.
 * Resolves all fills & strokes strictly through Mint Signal CSS tokens.
 */
export function AnimatedLogo({
  size = 36,
  animate = false,
  monochrome = false,
  replayToken = 0,
  className = "",
}: AnimatedLogoProps) {
  const uid = useId().replace(/:/g, "");
  const shieldBg = monochrome ? "transparent" : "var(--background)";
  const shieldStroke = monochrome ? "currentColor" : "var(--primary)";
  const cloudFill = monochrome ? "currentColor" : "var(--foreground)";
  const trimStroke = monochrome ? "currentColor" : "var(--primary)";
  const saveStroke = monochrome ? "currentColor" : "var(--primary)";
  const wasteFill = monochrome ? "currentColor" : "var(--warning)";

  return (
    <svg
      key={replayToken}
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className={`shrink-0 ${animate ? "cg-logo-animated" : "cg-logo-static"} ${className}`}
    >
      <defs>
        <clipPath id={`cg-shield-clip-${uid}`}>
          <path d="M16 3.5L26 7.1V15C26 21 21.8 25.9 16 28.2C10.2 25.9 6 21 6 15V7.1L16 3.5Z" />
        </clipPath>
      </defs>

      {!monochrome && <rect width="32" height="32" rx="8" fill={shieldBg} />}

      <path
        className="cg-logo-shield"
        d="M16 3.5L26 7.1V15C26 21 21.8 25.9 16 28.2C10.2 25.9 6 21 6 15V7.1L16 3.5Z"
        fill={monochrome ? "none" : "var(--accent)"}
        stroke={shieldStroke}
        strokeWidth="2"
        strokeLinejoin="round"
        pathLength={100}
      />

      <g clipPath={`url(#cg-shield-clip-${uid})`}>
        <path
          className="cg-logo-cloud"
          d="M10.6 19.2C8.7 19.2 7.4 17.8 7.4 16.1C7.4 14.5 8.5 13.3 9.9 13C10.5 10.8 12.5 9.4 14.8 9.4C17.3 9.4 19.3 11 19.8 13.2L15.4 19.2H10.6Z"
          fill={cloudFill}
        />

        {animate && !monochrome && (
          <path
            className="cg-logo-waste"
            d="M20.6 13.6C22.4 13.9 23.6 15.2 23.6 16.8C23.6 18.2 22.5 19.2 20.9 19.2H16.5L20.6 13.6Z"
            fill={wasteFill}
          />
        )}

        {animate && (
          <line
            className="cg-logo-scan"
            x1="6"
            y1="14"
            x2="26"
            y2="14"
            stroke={trimStroke}
            strokeWidth="1.5"
            strokeLinecap="round"
          />
        )}
      </g>

      <path
        className="cg-logo-cut"
        d="M20.4 12.6L15.7 19.4"
        stroke={trimStroke}
        strokeWidth="1.8"
        strokeLinecap="round"
      />

      <path
        className="cg-logo-check"
        d="M21.4 14.6V20.6M19.2 18.6L21.4 20.8L23.6 18.6"
        stroke={saveStroke}
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
        pathLength={40}
      />
    </svg>
  );
}
