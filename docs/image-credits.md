# Image & Icon Credits

Every photograph, diagram icon, and product screenshot used in CostGuard is self-hosted in `frontend/public/` with verified licensing and attribution. No AI-generated images or hotlinked third-party assets are used.

---

## 1. Licensed Photographs

| File(s) | Subject | Author | Source URL | License | Date Retrieved | Where Used |
| --- | --- | --- | --- | --- | --- | --- |
| `datacenter-aisle-800.webp`, `datacenter-aisle-800.avif`, `datacenter-aisle-1600.webp`, `datacenter-aisle-1600.avif` | CERN Computer Center storage tape library aisle (`5579x3719` resized & tone-matched to `#080808` dominant) | [SimonWaldherr](https://commons.wikimedia.org/wiki/User:SimonWaldherr) | [Wikimedia Commons: File:CERN Computer Center 03.jpg](https://commons.wikimedia.org/wiki/File:CERN_Computer_Center_03.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | 2026-12-22 | Hero subtle backdrop layer (`src/components/ui/parallax-scrolling.tsx`) and Security page header (`src/pages/SecurityPage.tsx`), with on-page CC BY-SA 4.0 credit in footer / image caption |

---

## 2. Official AWS Architecture Icons

| Directory | Package | Source URL | Usage Terms & Attribution | Where Used |
| --- | --- | --- | --- | --- |
| `frontend/public/aws-icons/*.svg`, `frontend/public/scanners/*.svg` | AWS Architecture Service & Resource Icons (`Icon-package_07312026`) | [AWS Architecture Icons](https://aws.amazon.com/architecture/icons/) | Used exclusively to depict AWS services inside technical architecture diagrams and scanner coverage tables, never as CostGuard branding. Required trademark disclaimer appears in diagram captions and site footer: *"AWS and Amazon Web Services are trademarks of Amazon.com, Inc. or its affiliates. CostGuard is an independent product and is not affiliated with or endorsed by Amazon."* | Architecture diagrams (`src/components/ArchitectureDiagrams.tsx`, `/security`, `/how-it-works`, `/docs`) and scanner matrix on `/` |

---

## 3. Product Screenshots (Self-Captured)

All product UI screenshots in `frontend/public/screenshots/` (`dashboard-2x`, `findings-2x`, `dry-run-2x`, `approval-2x`, `audit-log-2x`, `owners-2x`, `onboarding-2x`) are captured directly from the running CostGuard application seeded with the labeled `Demo data` workspace via `npm run screenshots` (`frontend/scripts/capture-screenshots.mjs`). Each view displays realistic AWS resource identifiers and is explicitly labeled **Demo data**.
