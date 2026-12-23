/**
 * Minimal architectural grid & gradient parallax layers (Mint Signal soft-light theme).
 * Subtle precision geometry replacing decorative vector clouds/hills while keeping
 * GSAP ScrollTrigger data-parallax-layer hooks active and aria-hidden.
 */

export function ParallaxFarSky() {
  return (
    <svg
      width="1680"
      height="900"
      viewBox="0 0 1680 900"
      preserveAspectRatio="xMidYMid slice"
      fill="none"
      aria-hidden="true"
      className="parallax__layer-img"
    >
      <defs>
        <radialGradient id="cg-far-glow" cx="72%" cy="42%" r="55%">
          <stop offset="0%" stopColor="var(--mint)" stopOpacity="0.24" />
          <stop offset="55%" stopColor="var(--surface-glow)" stopOpacity="0.35" />
          <stop offset="100%" stopColor="var(--background)" stopOpacity="0" />
        </radialGradient>
        <pattern id="cg-arch-grid" width="84" height="84" patternUnits="userSpaceOnUse">
          <path d="M 84 0 L 0 0 0 84" fill="none" stroke="var(--border)" strokeWidth="0.7" strokeOpacity="0.55" />
        </pattern>
      </defs>

      <rect width="1680" height="900" fill="url(#cg-arch-grid)" />
      <rect width="1680" height="900" fill="url(#cg-far-glow)" />
    </svg>
  );
}

export function ParallaxMidClouds() {
  return (
    <svg
      width="1680"
      height="900"
      viewBox="0 0 1680 900"
      preserveAspectRatio="xMidYMid slice"
      fill="none"
      aria-hidden="true"
      className="parallax__layer-img"
    >
      <g stroke="var(--primary)" strokeOpacity="0.14" strokeWidth="1">
        <path d="M0 190L380 120L820 230L1280 110L1680 205" />
        <path d="M220 710L640 590L1090 730L1540 600" />
      </g>
      <g fill="var(--primary)" fillOpacity="0.28">
        <circle cx="380" cy="120" r="3.5" />
        <circle cx="820" cy="230" r="3.5" />
        <circle cx="1280" cy="110" r="4" />
        <circle cx="640" cy="590" r="3.5" />
        <circle cx="1090" cy="730" r="3.5" />
      </g>
    </svg>
  );
}

export function ParallaxNearForeground() {
  return (
    <svg
      width="1680"
      height="120"
      viewBox="0 0 1680 120"
      preserveAspectRatio="none"
      fill="none"
      aria-hidden="true"
      className="w-full h-auto block pointer-events-none select-none"
    >
      <defs>
        <linearGradient id="cg-ground-seam" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="var(--background)" stopOpacity="0" />
          <stop offset="100%" stopColor="var(--background)" stopOpacity="1" />
        </linearGradient>
      </defs>
      <rect width="1680" height="120" fill="url(#cg-ground-seam)" />
    </svg>
  );
}
