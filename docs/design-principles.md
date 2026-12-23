# CostGuard Design Principles & Pattern Analysis

**Scope:** Architecture, layout, typography, imagery, and copywriting principles guiding the Mint Signal redesign of CostGuard's marketing site and application workspace.

---

## 1. Benchmark Study: 7 Dev-Tool & FinOps SaaS Products

Before redesigning CostGuard, we reviewed structural patterns across seven engineering-led SaaS products (**Linear, Vercel, Stripe, Datadog, Cloudflare, Supabase, and Vantage**):

| Product | Information Hierarchy | Navigation & Chrome | Product Proof & Visuals | Pricing & Docs |
| --- | --- | --- | --- | --- |
| **Linear** | Left-aligned headline paired with an immediate, high-density product frame; strict monochrome surfaces where color indicates status only. | Single-row fixed header, 1px hairline border, `Log in` + primary CTA, `Cmd+K` command menu inside the app. | Real workspace views bleeding toward viewport edge; zero decorative illustrations. | Clean comparison matrix with explicit workspace caps; sparse, high-signal changelog. |
| **Vercel** | Crisp 12-column grid with alternating asymmetric feature rows and hairline 1px structural rules. | Flat top bar with dropdown/direct links to Docs, Security, Pricing, Changelog. | Live terminal/deployment UI frames; code snippets with copy buttons. | Usage/limit comparison table; 3-column docs (sidebar tree, prose/code, right TOC). |
| **Stripe** | Technical mechanism explained first (APIs, webhooks, idempotency), followed by interactive proof. | Sticky top nav + structured multi-column footer organized by Product, Developers, Security, Legal. | Diagrammatic data-flow visuals paired with exact request/response payloads. | Transparent flat + usage rules; dedicated security, privacy, and terms routes. |
| **Datadog** | Dense telemetry-first visual hierarchy; tabular numbers and monospaced identifiers everywhere. | Persistent left app rail with collapsible state; top context/environment bar. | Real host/metric tables and sparklines with dense vs. comfortable row options. | Clear per-host/feature comparison matrix; deep documentation tree. |
| **Cloudflare** | Plain-spoken security & networking claims backed by explicit protocol and permission specs. | Clean top nav linking directly to Status, Security, Docs, Pricing. | Clean architecture diagrams showing edge/origin boundaries and trust steps. | Honest tier limits; transparent operational status page. |
| **Supabase** | Dark-first `#000`/`#0A0A0A` obsidian canvas with restrained emerald-mint semantic accents for primary actions and active states. | Minimal 1px-bordered nav; direct path into dashboard/sandbox without sales gates. | Real SQL/table editor UI screenshots and copyable CLI/SQL blocks. | Clear free vs. pro quota rows; 3-column docs with copyable code tabs. |
| **Vantage** | FinOps clarity: exact AWS IAM CloudFormation onboarding, Price List vs. Cost Explorer reconciliation, and per-owner attribution. | Direct links to Security (explicit IAM read-only scope), Docs, and Pricing. | Real AWS resource tables, region breakdowns, and cost-by-owner views. | Flat spend/account tiers with explicit limits rather than opaque quotes. |

### Key Principles Adopted for CostGuard
1. **Asymmetric 12-column grid & varied rhythm**: Left-aligned hero copy (`lg:col-span-5`) paired with a real 2x Dashboard screenshot (`lg:col-span-7`) bleeding cleanly toward the right edge, alternating left/right product proof rows, a wide SVG architecture diagram band, a narrow reading column (`max-w-[68ch]`) for technical explanations, and dense comparison tables.
2. **Flat dark Mint Signal surfaces + 1px rules**: `#000000` canvas, `#0A0A0A` surface cards, `#2E2E30` 1px borders, `#51F0A8` mint reserved strictly for primary actions, savings realized, and active state; `#216A49`/`#093723` dark greens for subtle hover/accent washes; `#FBBF24` amber for warnings; `#FF78A5` pink for destructive actions/failures.
3. **Component-scaled radii**: Large panels use `14px` (`0.875rem`), inputs and nested cards use `8px` (`0.5rem`), code chips/tags use `6px` (`0.375rem`), and pills (`9999px`) are reserved for buttons and status badges.
4. **Honest proof instead of fabricated social proof**: No fake customer logos, star ratings, testimonials, or compliance badges. Proof comes from the open IAM permission list, CloudFormation template docs, public changelog, security architecture diagram, and real 2x UI captures labeled `Demo data`.
5. **Developer-grade app density**: `Plus Jakarta Sans` UI typography paired with `JetBrains Mono` for resource IDs, ARNs, and code; `tabular-nums` on every dollar figure and timestamp; `Cmd/Ctrl+K` command palette; `?` keyboard shortcuts modal; URL-persisted filters; dense/comfortable table toggle; copy-to-clipboard buttons; CSV export; and relative timestamps with exact local hover titles.

---

## 2. Banned AI-Tells Checklist (Enforced Before Ship)

### Banned Visuals
- Purple/blue neon gradient blobs, mesh/aurora backgrounds, glowing orbs, floating 3D shapes, glassmorphism stacks.
- Gradient text on headings (`background-clip: text` removed).
- AI-generated illustrations, isometric tech art, faceless vector people, decorative fake dashboards that do not match the real app.
- Uniform 3-column rounded card grids with icon + title + 2-line blurb repeated across sections.
- Top `"✨ New: ..."` hero pills, logo marquees, `"Trusted by 10,000+ teams"`, fake testimonials, fake star ratings.
- Sparkle/rocket icons or emoji used as UI icons.

### Banned Copy & Data Patterns
- Buzzwords: *revolutionize, unlock the power of, supercharge, seamless, cutting-edge, game-changer, empower, elevate, leverage, harness, next-generation, in today's fast-paced world, say goodbye to, whether you're X or Y*.
- Triplets of adjectives, rhetorical-question headings, heavy em-dash (`—`) prose, lorem ipsum, or `John Doe / Acme Corp / Jane Smith`.
- Perfectly round demo figures (`$10,000`, `100%`, `50%`) or clean-slate demo tables without edge cases (ignored resources, failed IAM error, rolled-back restore, pending approvals).
