# CostGuard UI & Component Architecture Guide (Mint Signal)

## 1. Design Tokens & Dark-Only Policy

CostGuard uses the dark-only **Mint Signal (`shadcn/ui`)** design system defined as CSS custom properties and Tailwind v4 `@theme inline` tokens in [index.css](file:///d:/Projects/Cost-Optimizer/frontend/src/index.css) with `<meta name="color-scheme" content="dark" />` and `<meta name="theme-color" content="#000000" />` in [index.html](file:///d:/Projects/Cost-Optimizer/frontend/index.html).

- **Dark-Only Enforcement**: Legacy light/navy palette variables, `light-dark()` runtime branching, and `ThemeToggle.tsx` were removed so the entire product renders uniformly on the Mint Signal obsidian theme (`#000000` canvas, `#0A0A0A` cards/sidebar, `#51F0A8` primary mint). Native browser controls, scrollbars (`scrollbar-color: var(--input) var(--background)`), and text selections (`::selection` mint-accented) match the palette.
- **CI Guardrails**:
  - `node scripts/check-design-tokens.mjs`: Fails the build if raw hex/rgb/hsl color literals or non-token Tailwind palette utilities (`slate-*`, `indigo-*`, `blue-*`, `bg-white`, etc.) appear anywhere outside [index.css](file:///d:/Projects/Cost-Optimizer/frontend/src/index.css) and `public/brand/` SVGs.
  - `node scripts/check-token-contrast.mjs`: Verifies all 28 foreground/background, UI boundary (`>= 3:1`), and chart pairs meet WCAG AA contrast thresholds (`4.5:1` text, `3:1` UI/graphics).
- **Spacing & radii**: `4/8 px` baseline grid, collapsible left navigation sidebar (6 primary items: `Overview`, `Findings`, `Accounts`, `Policies`, `Activity`, `Settings`) + 3-control top bar (AWS account switcher, `Ctrl+K` Command Palette, User menu), component-scaled radii (`--radius-lg` `12px` for panels/cards, `--radius-md` `8px` for inputs/drawers, `--radius-sm` `6px` for chips/toggles, and `rounded-full` pills for buttons and status badges).

---

## 2. Reusable Component Library

All primitives share a uniform focus ring (`focus-visible:ring-2 focus-visible:ring-ring`), `>= 40 px` interactive touch targets on primary controls, and WCAG AA contrast:

| Component | Source | Purpose & Guardrails |
| --- | --- | --- |
| `Button` | [Button.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/ui/Button.tsx) | Pill-shaped (`rounded-full`) states (`primary`, `secondary`, `ghost`, `danger`), instant `< 100 ms` visual feedback (`:active` scale `0.98`), spinner + `loadingText`, double-submit protection, minimum width stability |
| `BrandLogo` / `BrandMark` | [BrandLogo.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/BrandLogo.tsx) | Minimal Mint Signal Shield SVG + `Plus Jakarta Sans` wordmark shared across marketing, auth, and logged-in sidebar |
| `AuthShell` | [AuthShell.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/AuthShell.tsx) | Split dark obsidian security-assurance auth frame (`border-border`, `bg-card`, `rounded-[var(--radius-lg)]`) for Sign Up, Sign In, Password Reset, and Email Verification |
| `SlideOverDrawer` & `FindingDrawer` | [SlideOverDrawer.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/SlideOverDrawer.tsx), [FindingDrawer.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/FindingDrawer.tsx) | Native `<dialog className="cg-sheet-dialog">` right-hand drawer (`100vw` sheet below `640px`) for progressive disclosure of plain-language summaries, automatic dry runs, evidence, owner resources, and activity payloads |
| `SettingsShell` | [SettingsShell.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/SettingsShell.tsx) | Unified left sub-navigation across `/settings`, `/notifications`, `/billing`, and `/onboarding` |
| `DeveloperTools` | [DeveloperTools.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/DeveloperTools.tsx) | `CopyButton` for resource IDs/ARNs, `RelativeTime` with exact timestamp tooltips, and `DemoDataLabel` |
| `CommandPalette` | [CommandPalette.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/CommandPalette.tsx) | Global `Ctrl+K` / `Cmd+K` jump palette and keyboard shortcuts modal (`g d/f/a/p/l/s`, `j/k/x/Enter/a`) |
| `ConfirmDialog` & `ModalDialog` | [UiPrimitives.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/UiPrimitives.tsx) | Native `<dialog>` top-layer modals (`bg-card`, `border-border`) with `overscroll-behavior: contain`, `Escape` dismissal, and backdrop blur |
| `Toggletip` | [Toggletip.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/Toggletip.tsx) | Native `popover="hint"` (with `beforetoggle` -> `auto` fallback), `interestfor` + `popovertargetaction="show"`, capturing `toggle` `aria-expanded` sync, and `@supports (position-area: block-end)` CSS Anchor Positioning |
| `Tabs` | [Tabs.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/Tabs.tsx) | Horizontal scrollable tablist (`focusgroup="tablist nomemory"` + ArrowLeft/ArrowRight/Home/End fallback), `[aria-selected="true"]::after` mint bottom bar, and `hidden="until-found"` panels |
| `OnboardingChecklist` | [OnboardingChecklist.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/OnboardingChecklist.tsx) | Guided 3-step setup checklist (hidden once completed) + demo data initializer |
| `OverviewTrendChart` & `OwnerCharts` | [OverviewTrendChart.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/OverviewTrendChart.tsx), [OwnerCharts.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/OwnerCharts.tsx) | Lazy-loaded Recharts visualizations styled via Mint Signal CSS variables and tabular tooltips |
| `StatusPill`, `EmptyState`, `NoticeBanner`, `TableSkeleton` | [UiPrimitives.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/UiPrimitives.tsx) | Semantic status pills (`lime` / `amber` / `rose` / `sky` / `neutral`), GPU-only `.cg-skeleton-shimmer` loaders, and layout-matched empty/error states |

---

## 3. Interaction & UX Standards

1. **Instant feedback (< 100 ms)**: Every quick mutation (`Approve`, `Reject`, `Ignore`, `Toggle policy`) uses optimistic TanStack Query cache updates (`onMutate` / `onError` / `onSettled`) plus client-side `X-Idempotency-Key` headers.
2. **Progressive disclosure**: Top KPI strip leads with monthly waste USD, realized savings, open findings, approvals, and accounts; detailed Dry-Run steps and chart breakdowns expand cleanly on demand.
3. **Destructive safety**: Deleting EBS volumes, terminating NAT gateways, or rolling back requires an explicit confirmation modal describing exact backup/snapshot impact and dollar savings.
4. **Trust cues**: Top bar surfaces active scan status, completed timestamps, CloudFormation read-only verification cues, and explicit confidence/source attribution badges.

---

## 4. Motion & Performance Rules

- **LazyMotion architecture**: [App.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/App.tsx) wraps routes in `<MotionConfig reducedMotion="user">` and `<LazyMotion features={loadMotionFeatures}>` so `motion/react` (`domAnimation`) loads asynchronously outside the critical first-paint bundle.
- **Compositor-only properties**: Animations target `transform` and `opacity` (plus SVG `pathLength` on brand draw-in) at `150–600 ms` easing—never layout geometry properties (`width`, `height`, `top`) and never animating `scrollbar-color`.
- **HTML Email Templates**: Backend auth and SES alert emails ([auth_emails.py](file:///d:/Projects/Cost-Optimizer/backend/app/services/auth_emails.py), [notifications.py](file:///d:/Projects/Cost-Optimizer/backend/app/services/notifications.py)) mirror the Mint Signal card styling (`#000000` outer background, `#0A0A0A` panel with `#2E2E30` border and `22px` radius, `#51F0A8` pill CTA with `#041B11` ink).
- **Bundle budgets**: Enforced automatically in CI via [check-bundle-budget.mjs](file:///d:/Projects/Cost-Optimizer/frontend/scripts/check-bundle-budget.mjs): Landing initial JS `<= 150 KB` gzipped and App core JS `<= 200 KB` gzipped.
