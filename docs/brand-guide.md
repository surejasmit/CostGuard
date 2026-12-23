# CostGuard Brand Identity & Design Guide (Mint Signal)

## 1. FinOps & Cloud Security Visual Research Brief

Enterprise FinOps and cloud governance tools earn buyer trust through sharp hierarchy, immediate signal scanning, and zero decorative noise:

- **Trust cue #1 — High-contrast obsidian surface (`#000000` / `#0A0A0A`)**: High-density tables and AWS resource inventories read crisply on dark obsidian canvases without harsh eye fatigue during incident triage or remediation reviews.
- **Trust cue #2 — Mint Signal (`#51F0A8`) paired with restrained emerald depth (`#216A49` / `#093723`)**: Bright mint clearly isolates realized savings, healthy attribution coverage, and active controls, while dark forest tones anchor hover surfaces, selected rows, and accent badges without competing neon gradients.
- **Trust cue #3 — Semantic risk hierarchy paired with icons and labels**: Low-risk/saved states use Mint Signal (`--primary`), caution/medium-risk uses Amber (`--warning: #FBBF24`), and destructive/high-risk errors use Soft Pink (`--destructive: #FF78A5`), never relying on color alone.
- **Trust cue #4 — Uniform Plus Jakarta Sans + tabular figures**: All headings, subtitles, body copy, and data tables share Plus Jakarta Sans with `.tabular-nums` alignment on currency USD amounts and resource counts.
- **No trademark imitation**: Avoid proprietary hyperscaler logos or literal AWS cloud silhouettes. Focus instead on security boundary + ledger optimization geometry.

---

## 2. Original Logo Concepts & Selection Rationale

All three SVG concepts in [frontend/public/brand/](file:///d:/Projects/Cost-Optimizer/frontend/public/brand) were re-themed to the Mint Signal palette:

| Concept | Asset File | Visual Metaphor | Clarity at 16px | Single-Color & Dark Surfaces | Decision |
| --- | --- | --- | --- | --- | --- |
| **A — Shield & Ledger Trim** | [concept-a-shield.svg](file:///d:/Projects/Cost-Optimizer/frontend/public/brand/concept-a-shield.svg) | Rounded `#093723` tile with `#2E2E30` border enclosing a crisp `#F5F5F5` security shield (`sts:AssumeRole` boundary), ledger baseline, and downward savings-trim stroke (`#51F0A8`) | **High** — bold outer container and two internal horizontal/trend strokes stay crisp even at `16x16` | **Passes** — translates cleanly to monochrome mint or white ink | **Selected** |
| **B — Cloud Trim Silhouette** | [concept-b-cloud-trim.svg](file:///d:/Projects/Cost-Optimizer/frontend/public/brand/concept-b-cloud-trim.svg) | `#0A0A0A` tile containing a generic cloud outline intersected by a `#51F0A8` diagonal trim line | Medium — thin outline curves merge below `20px` and risk feeling generic | Passes | Not selected |
| **C — Geometric CG Monogram** | [concept-c-monogram.svg](file:///d:/Projects/Cost-Optimizer/frontend/public/brand/concept-c-monogram.svg) | Paired tubular `C` (`#F5F5F5`) + `G` (`#51F0A8`) vault monogram on `#093723` tile | Medium-Low — `G` crossbar compresses near `16px` favicon sizing | Passes | Not selected |

**Selection rationale**: **Concept A** unites CostGuard's two core promises in one balanced symbol—*safety guardrails* (the shield frame representing zero-credential STS roles, snapshots, and policies) and *measurable cost reduction* (the ledger baseline and downward Mint Signal savings stroke)—while staying distinct, readable at `16px`, and free of trademarked cloud-provider marks.

---

## 3. Exported Brand Assets Inventory

All exported production brand assets live in `frontend/public/`:

- [logo-icon.svg](file:///d:/Projects/Cost-Optimizer/frontend/public/brand/logo-icon.svg) — `32x32` handcrafted geometric Shield + Trimmed Cloud + Downward Savings Notch (`viewBox="0 0 32 32"`, readable at `16px` and monochrome)
- [logo-full.svg](file:///d:/Projects/Cost-Optimizer/frontend/public/brand/logo-full.svg) — `196x40` lockup combining mark + `Plus Jakarta Sans` `CostGuard` wordmark (`Guard` in `#51F0A8`)
- [animated-logo.tsx](file:///d:/Projects/Cost-Optimizer/frontend/src/components/ui/animated-logo.tsx) — ~1.6 s sequence (shield stroke draw -> cloud fill -> mint scan sweep -> amber waste edge trim away -> Mint Signal savings settle with subtle idle pulse, static on reduced motion)
- [favicon-16x16.png](file:///d:/Projects/Cost-Optimizer/frontend/public/brand/favicon-16x16.png), [favicon-32x32.png](file:///d:/Projects/Cost-Optimizer/frontend/public/brand/favicon-32x32.png), [apple-touch-icon.png](file:///d:/Projects/Cost-Optimizer/frontend/public/brand/apple-touch-icon.png) (`180x180`), [icon-512x512.png](file:///d:/Projects/Cost-Optimizer/frontend/public/brand/icon-512x512.png)
- [favicon.ico](file:///d:/Projects/Cost-Optimizer/frontend/public/favicon.ico) — Multi-resolution browser icon
- [og-image.svg](file:///d:/Projects/Cost-Optimizer/frontend/public/brand/og-image.svg) & [og-image.png](file:///d:/Projects/Cost-Optimizer/frontend/public/brand/og-image.png) — `1200x630` Open Graph & Twitter preview card (`#000000` / `#0A0A0A` / `#51F0A8`)

**Minimum clear space & sizing**:
- Minimum digital size: `16x16 px` for icon mark alone; `110 px` width for full lockup.
- Maintain at least `0.5x` mark height of clear space around the logo; avoid drop shadows or unapproved gradients.

---

## 4. Mint Signal Color Tokens & Typography

Defined as a single source of truth in [index.css](file:///d:/Projects/Cost-Optimizer/frontend/src/index.css) with dark-only `color-scheme: dark`:

| Token | Value | Origin / WCAG AA Adjustment | Usage |
| --- | --- | --- | --- |
| `--background` | `#000000` | Sampled from Mint Signal spec | Page & public landing canvas |
| `--card` / `--popover` / `--sidebar` | `#0A0A0A` | Sampled dominant card surface | Cards, panels, tables, navigation sidebar, auth form card |
| `--foreground` / `--card-foreground` | `#F5F5F5` | Added for WCAG AAA (`19.26:1` on `#000000`, `18.16:1` on `#0A0A0A`) | Primary headings, labels, metric figures |
| `--muted` | `#252527` | Sampled swatch surface | Skeletons, neutral pills, zebra hover rows |
| `--muted-foreground` | `#A3A3A3` | Added (`7.85:1` on `#0A0A0A`, `6.07:1` on `#252527`) | Secondary labels, timestamps, muted table text |
| `--primary` / `--ring` / `--chart-1` | `#51F0A8` | Sampled primary mint pixel | Brand accent, pill CTAs, links, active nav, savings metrics, focus ring (`2px` + offset) |
| `--primary-foreground` | `#041B11` | Near-black ink (`12.29:1` on `#51F0A8`) | Primary button & badge text |
| `--secondary` | `#216A49` | Sampled mid dark green (`5.98:1` with `#F5F5F5`) | Secondary actions, trust flow accent border |
| `--accent` / `--accent-foreground` | `#093723` / `#D7FCEC` | Sampled deep forest green + readable mint ink (`12.02:1`) | Subtle active highlights, hero radial base, positive callouts |
| `--destructive` / `--chart-4` | `#FF78A5` | Sampled soft pink (`8.00:1` on `#0A0A0A`) | Critical errors, delete confirmations, high-risk indicators |
| `--destructive-foreground` | `#200410` | Deep rose ink (`7.81:1` on `#FF78A5`) | Danger button label ink |
| `--warning` / `--chart-3` | `#FBBF24` | Added (`11.86:1` on `#0A0A0A`) | Caution banners, CloudTrail medium confidence, medium-risk flags |
| `--border` | `#2E2E30` | Adjusted slightly lighter than raw `#19191A` (`1.46:1` card seam) | Subtle container borders & table dividers |
| `--input` | `#5E5E63` | Adjusted to `3.07:1` on `#0A0A0A` & `3.26:1` on `#000000` (WCAG 1.4.11) | Interactive inputs, selects, checkboxes, secondary button outlines |
| `--radius` | `1.4rem` | Screenshot spec (`--radius-md: 1rem`, `--radius-sm: 0.7rem`, pill `9999px`) | Cards, panels, modals, pill buttons/badges |

**Typography**: Self-hosted single variable font `"Plus Jakarta Sans"` (`/fonts/plus-jakarta-sans-latin.woff2`, weights `400–800`, `font-display: swap`) across display, headings, body copy, and captions, with `.tabular-nums` (`font-variant-numeric: tabular-nums`) on currency, counts, and timestamps.

---

## 5. Voice, Tone & Product Writing Rules

- **Clear & Specific**: Name the AWS resource type, region, dollar savings, and safety guardrail upfront (*"Release unused IP — save $3.65/mo"* rather than generic *"Execute action"*).
- **Verb-Driven Controls**: Buttons begin with clear verbs (*"Connect AWS account"*, *"Approve and clean up"*, *"Preview Dry-Run"*).
- **Honest Numbers Only**: Label illustrative planning ranges (`Illustrative Estimate`) and preview packages (`Sample pricing tiers`) explicitly. Never fabricate testimonials, customer logos, or unverified market statistics.
- **Helpful Remediation Errors**: Always state *what failed*, *why AWS or IAM rejected it*, and *the exact next step* (for example, explaining how to inspect trust policy `ExternalId` or attach `CostGuardRemediationRole`).
