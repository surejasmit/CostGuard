# CostGuard Post-Login App UX Guidelines

This guide defines the interface architecture, density rules, component patterns, and review checklist for all authenticated screens inside CostGuard (`/dashboard`, `/findings`, `/accounts`, `/policies`, `/activity`, `/owners`, and `/settings`).

## 1. Core Principle: Every Element Must Earn Its Place

Before adding any card, column, badge, banner, filter, chart, or button to an authenticated screen, verify:

1. **Decision or action check:** What specific user decision or next action does this element directly unlock?
2. **Primary vs. secondary:** Does it support the screen's 80% workflow, or is it an advanced/rare edge case that belongs in progressive disclosure (a slide-over drawer, `<details>` disclosure, `Columns` picker, or `Filters` toggle)?
3. **Single source of truth:** Is this metric or status already shown in the top bar, KPI strip, or parent screen? Never duplicate numbers or tables on the same view.
4. **Honest restraint:** Zero decorative illustrations, zero vanity counters, zero internal marketing upsells inside workflows, and zero filler badges.

## 2. Information Architecture

- **Primary Navigation (`max 6 items`):** Grouped around user goals rather than internal backend services:
  1. `Overview` (`/dashboard`)
  2. `Findings` (`/findings`) — sub-tabs for `All Findings`, `Approvals`, and `By Owner` (`/owners`)
  3. `Accounts` (`/accounts`)
  4. `Policies` (`/policies`)
  5. `Activity` (`/activity`, with `/scans` and `/audit-logs` route aliases)
  6. `Settings` (`/settings`, with unified left sub-nav for `/notifications`, `/billing`, and `/onboarding`)
- **Top Bar (`max 3 groups`):**
  1. Workspace AWS account switcher
  2. Global Command Palette trigger (`Ctrl+K` / `Cmd+K`)
  3. User role & sign-out menu
- **Page Header Contract:** Page title (`<h1>`), at most one short plain-language sentence of context (plus `Demo data` label when demo accounts are loaded), and at most **one primary button**.

## 3. Standard Patterns & Token Discipline

Use existing Mint Signal semantic CSS variables (`src/index.css`) and shared primitives only:

- **Primary surfaces:** Flat `--background` (`#000000`) and `--card` (`#0A0A0A`) separated by `1px solid var(--border)` (`#27272A`). Avoid nesting cards inside cards unless framing a distinct interactive zone.
- **Component radii:**
  - Panels and tables: `--radius-lg` (`12px`)
  - Inputs, selects, drawers: `--radius-md` (`8px`)
  - Chips and density controls: `--radius-sm` (`6px`)
  - Buttons and status pills: `rounded-full`
- **Slide-over Inspection Drawer (`SlideOverDrawer`, `FindingDrawer`):**
  - Rendered via native `<dialog className="cg-sheet-dialog">` with `40px`+ close button, Escape dismissal, and full-screen sheet fallback below `640px`.
  - Default surface for inspecting findings, dry-run checks, owner resources, and raw activity payloads without losing table scroll or filter context.
- **Destructive / State-Changing Confirmation (`ConfirmDialog`):**
  - Required before approving remediation, enabling `AUTO` policy rules, bulk-ignoring findings, or disconnecting AWS accounts.
  - Copy must state the exact AWS action, dollar savings/impact, and backup/rollback guarantee.
- **Data Display:**
  - Financial amounts use right-aligned `tabular-nums` with `/mo` units explicitly shown.
  - Resource IDs, IAM role ARNs, and External IDs use `font-mono` paired with `<CopyButton />`.
  - Timestamps use `<RelativeTime />` displaying exact local/UTC timestamps on hover.
  - Status badges pair concise text with Mint Signal semantic tones (`lime`, `amber`, `rose`, `neutral`) and `whitespace-nowrap shrink-0`.

## 4. Density & Table Rules

- **Default Table Width (`<= 6` core columns):** Never squeeze tags, ARNs, scan counts, and timestamps into default table headers. Move secondary metadata into `Columns` pickers or row slide-over drawers.
- **Persisted Density Preference:** Support both `comfortable` (`padding: 0.85rem 1rem`) and `dense` (`padding: 0.45rem 0.75rem`) via `data-density` inside `PreferencesContext`.
- **Contextual Bulk Actions:** Selection checkboxes and the bulk action bar appear only when one or more rows are checked (and are omitted entirely for `viewer` roles).
- **Row-Level Actions:** At most **one primary row button** (`Review` / `Scan now` / `Resources`); secondary operations sit behind a `MoreHorizontal` overflow trigger.

## 5. Role-Based Visibility, Accessibility & Motion

- **Viewer Role Discipline:** Viewers never see write controls (`Run scan`, `Approve & fix`, `Ignore`, checkboxes, `Connect account`, policy editors). Omit or swap to `View` cleanly.
- **Keyboard & Focus:**
  - `Ctrl+K` / `Cmd+K` opens the Command Palette from any authenticated screen.
  - `Findings` table supports `j` / `k` row highlight, `x` selection, and `Enter` / `a` to open `FindingDrawer`.
  - All interactive controls keep a visible focus ring (`--ring` `#51F0A8`) and `>= 40px` interactive target height on primary actions.
- **States:** Every screen must explicitly implement loading (`TableSkeleton` matching final geometry), empty (next clear action), error (`NoticeBanner` stating cause and recovery), and all-clear states.
- **Motion:** Functional `150ms–200ms` transitions only; respect `prefers-reduced-motion: reduce`. Zero looping decorative animations inside the app.

## 6. Pre-Merge "Earn Its Place" PR Checklist

- [ ] Can the new UI element be replaced by better defaults or placed inside an existing slide-over drawer?
- [ ] Does the screen still respect the 6-column table cap and single primary CTA rule?
- [ ] Zero raw hex/rgb colors or Tailwind palette classes added outside `src/index.css` (`npm run lint:tokens` passes)?
- [ ] Verified in both `Owner` and `Viewer` roles (write actions hidden for viewers)?
- [ ] Tested at `360px`, `768px`, `1280px`, and `1920px` with zero horizontal page overflow?
- [ ] Keyboard operable (`Tab`, `Enter`, `Escape`, and `Ctrl+K`) with every button and input explicitly labeled?
