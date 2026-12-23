# CostGuard Public Landing Page Architecture & Operations Guide

## 1. Overview & Route Isolation

- **Public Route (`/`)**: Lazy-loaded in [App.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/App.tsx) via `React.lazy(() => import("./pages/LandingPage"))`.
- **Motion Isolation**:
  - Public landing pages (`/` and demo) use the scoped [parallax-scrolling.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/ui/parallax-scrolling.tsx) component with dynamic `import("gsap")`, `import("gsap/ScrollTrigger")`, and `import("lenis")` loaded only after first user interaction (`scroll`, `pointerdown`, `keydown`, `wheel`) or a `2400ms` idle fallback.
  - Logged-in application routes (`/dashboard`, `/owners`, `/findings`, `/policies`, `/accounts`, `/scans`, `/notifications`, `/audit-logs`) and authentication routes (`/signin`, `/signup`, `/forgot-password`, `/reset-password`, `/verify-email`) never bundle `gsap` or `lenis`, enforced during builds by [check-bundle-budget.mjs](file:///d:/Projects/Cost-Optimizer/frontend/scripts/check-bundle-budget.mjs).
  - Scoped landing CSS lives in [landing.css](file:///d:/Projects/Cost-Optimizer/frontend/src/styles/landing.css) and is imported only by the landing page and demo.

---

## 2. Step 0 Project & shadcn Structure

- [components.json](file:///d:/Projects/Cost-Optimizer/frontend/components.json): Configures shadcn paths (`@/components`, `@/components/ui`, `@/lib/utils`).
- [tsconfig.json](file:///d:/Projects/Cost-Optimizer/frontend/tsconfig.json) & [vite.config.ts](file:///d:/Projects/Cost-Optimizer/frontend/vite.config.ts): Map `@/*` cleanly to `src/*`.
- [src/lib/utils.ts](file:///d:/Projects/Cost-Optimizer/frontend/src/lib/utils.ts): Dependency-free `cn(...)` class utility helper.
- [src/components/ui/](file:///d:/Projects/Cost-Optimizer/frontend/src/components/ui): Standard home for reusable UI primitives (`Button.tsx`, `animated-logo.tsx`, `parallax-scrolling.tsx`).
- [src/demos/default.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/demos/default.tsx): Standalone showcase of `<ParallaxScrolling />` wrapped in `MemoryRouter`.

**Why `src/components/ui` matters**: shadcn CLI and TypeScript module resolution expect primitives under `src/components/ui` addressed through `@/components/ui/...`, keeping future primitive additions consistent across landing and application routes without fragile relative paths.

---

## 3. Parallax Component Fixes & Animation Rules

The original parallax pattern in [parallax-scrolling.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/ui/parallax-scrolling.tsx) was hardened with the following fixes:

1. **Full Scoped Stylesheet**: Added `.parallax`, `.parallax__header`, `.parallax__visuals`, `.parallax__layers`, `.parallax__layer`, `.parallax__layer-title`, `.parallax__fade`, and `.parallax__content` rules in [landing.css](file:///d:/Projects/Cost-Optimizer/frontend/src/styles/landing.css), with compositor-only `will-change: transform` restricted to parallax layers.
2. **Scoped Cleanup & React StrictMode Safety**: Extracted `setupParallaxController(...)` using `gsap.context(..., rootEl)` (`ctx.revert()`), `gsap.matchMedia()` (`mm.revert()`), named `tickCallback` removed explicitly via `gsap.ticker.remove(tickCallback)`, `lenisInstance.destroy()`, and a cancellation guard on async dynamic imports. Removed any global `ScrollTrigger.killAll()` usage.
3. **Reduced-Motion & Device Awareness**:
   - Under `prefers-reduced-motion: reduce`, GSAP timelines and Lenis are skipped completely so the hero renders statically.
   - Touch devices (`pointer: coarse` / `maxTouchPoints > 0`) and low-power clients (`hardwareConcurrency <= 2` or `navigator.connection.saveData`) never download or initialize `lenis`.
   - `gsap.matchMedia()` scales `yPercent` parallax speeds down on tablet (`0.55x`) and mobile (`0.25x`), and mobile hides secondary resource chips for uncluttered framing.
4. **Decorative vs. Interactive Layers**:
   - SVG layers `1` (far sky/stars/constellation mesh), `2` (glowing mid clouds + resource chips), and `4` (foreground cloud bank + server racks + illustrative green badges) carry `aria-hidden="true"` and `pointer-events: none`.
   - Layer `3` (`parallax__layer-title` + CTAs) sits at `z-index: 6` (`parallax__cta-row` at `z-index: 8`), ensuring `"Start saving free"` and `"See how it works"` stay keyboard focusable and clickable above artwork at all scroll positions.
5. **Original Brand & Zero Third-Party Credits**: All artwork is custom inline SVG in [ParallaxLayers.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/landing/ParallaxLayers.tsx) (`< 12 KB` combined); no stock images or Osmo branding appear.

---

## 4. Mint Signal Color Tokens & Typography

Defined as a single source of truth in [index.css](file:///d:/Projects/Cost-Optimizer/frontend/src/index.css) and consumed across [landing.css](file:///d:/Projects/Cost-Optimizer/frontend/src/styles/landing.css) and [ParallaxLayers.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/landing/ParallaxLayers.tsx) solely via CSS custom properties (`color-scheme: dark`):

| Token | Hex | Usage |
| --- | --- | --- |
| Background (`--background`) | `#000000` | Public landing & hero floor ground |
| Card / Surface (`--card`) | `#0A0A0A` | Sticky scrolled header, cards, estimator panel, FAQ accordion |
| Primary Mint (`--primary` / `--ring` / `--chart-1`) | `#51F0A8` | Pill primary CTAs, focus outline, sliders, realized savings trend, active accents |
| Primary Ink (`--primary-foreground`) | `#041B11` | Primary CTA text (`12.29:1` contrast on `#51F0A8`) |
| Secondary (`--secondary`) | `#216A49` | Cross-account trust border, subtle dark forest badges |
| Accent (`--accent` / `--accent-foreground`) | `#093723` / `#D7FCEC` | Hero atmospheric base, savings callouts, positive pills |
| Warning Amber (`--warning` / `--chart-3`) | `#FBBF24` | Aged snapshot dot, dashed waste trend series |
| Destructive Pink (`--destructive` / `--chart-4`) | `#FF78A5` | Unattached/idle resource waste dots & critical flags |
| Panel Border (`--border`) | `#2E2E30` | Card edges & table hairline dividers |
| Input / UI Boundary (`--input`) | `#5E5E63` | Interactive controls & secondary outlines (`>= 3.07:1` WCAG 1.4.11) |
| Foreground (`--foreground`) | `#F5F5F5` | Primary headings & body text (`19.26:1` on `#000000`) |
| Muted Text (`--muted-foreground`) | `#A3A3A3` | Secondary copy and labels (`>= 7.85:1` on `#0A0A0A`) |

**Font (Self-hosted `.woff2`, `font-display: swap`)**:
- `"Plus Jakarta Sans"` (`/fonts/plus-jakarta-sans-latin.woff2`, weights `400–800`, preloaded in [index.html](file:///d:/Projects/Cost-Optimizer/frontend/index.html)) used uniformly across headings, subtitles, body copy, and `.tabular-nums` figures.

---

## 5. How to Modify Copy & Layer Speeds

- **Hero text & layer speeds**: Pass props directly to `<ParallaxScrolling />` in [LandingPage.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/pages/LandingPage.tsx) (`titlePrefix`, `titleHighlight`, `subtitle`, `primaryCtaLabel`, `primaryCtaTo`, `secondaryCtaLabel`, `secondaryCtaHref`, `layerSpeeds={{ far, mid, title, near }}`, `enableSmoothScroll`).
- **Landing sections copy**: Edit top-level data constants in `LandingPage.tsx` (`WASTE_MINI_CARDS`, `FEATURES`, `WORKS_WITH_ITEMS`, `PRICING_TIERS`, `FAQ_ITEMS`, `LEGAL_COPY`) and keep [copy-deck.md](file:///d:/Projects/Cost-Optimizer/docs/copy-deck.md) aligned.
- **Estimator formula**: Adjust the illustrative conservation/opportunity bounds inside `LandingPage.tsx` (`lowEstimate`, `highEstimate`) and keep the disclosure sentence underneath updated to match.

---

## 6. Verified Budgets, Accessibility & Lighthouse Metrics

Measured against the Mint Signal production Nginx build (`docker build` + live `http://localhost:5173/`):

- **Main Entry Chunk (`index-B1rQHPWm.js`)**: `25.95 KB` gzipped (budget `<= 200.00 KB`)
- **Landing Initial JS (`index + vendor + LandingPage`)**: `134.34 KB` gzipped (`LandingPage` chunk `15.47 KB`, budget `<= 150.00 KB`)
- **Auth Entry JS (`index + vendor + SigninPage`)**: `120.83 KB` gzipped (budget `<= 150.00 KB`)
- **Scoped Landing CSS**: `2.24 KB` gzipped
- **Playwright Multi-Viewport (`360px`, `768px`, `1280px`, `1920px`)**: `0` horizontal overflow, `0` console/page errors, all interactive & reduced-motion checks passing
- **axe-core (`360px` & `1280px` Landing; `1280px` Sign-In, Dashboard, & Findings)**: `0` violations (`45` landing passes, `36` sign-in passes, `46` dashboard passes, `43` findings passes)
- **Lighthouse Desktop**: Performance `100`, Accessibility `100`, Best Practices `100`, SEO `100`, LCP `203 ms`, CLS `0`, TBT `0 ms`
- **Lighthouse Mobile**: Performance `100`, Accessibility `100`, Best Practices `100`, SEO `100`, LCP `753 ms`, CLS `0`, TBT `74 ms`
