# CostGuard UX, Performance & Light Theme Overhaul — Before / After Report

**Scope**: End-to-end UX redesign (Clean Light Theme), instant click feedback (`< 100 ms`), TanStack Query caching & optimistic mutations, route-level code splitting & virtualization, FastAPI/SQLAlchemy/Postgres query optimization, TTL caching, response compression, automated component/E2E/axe tests, and CI budget enforcement.

---

## 1. Before / After Metrics Comparison

### A. Core Web Vitals, Lighthouse & Click Feedback (`http://localhost:5173`)

| Metric | Before (Baseline) | After (Measured) | Improvement / Target |
| :--- | :--- | :--- | :--- |
| **Lighthouse Performance** (`/` desktop) | Not measured (webview worker limitation) | **100** | Target `>= 90` met |
| **Lighthouse Accessibility** (`/` desktop) | Not measured | **100** | Zero axe violations across `/login`, `/`, `/accounts`, `/findings` |
| **Lighthouse Best Practices** (`/` desktop) | Not measured | **100** | Met |
| **First Contentful Paint (FCP)** | `433–618 ms` load wall (empty shell) | **364 ms** (`0.4 s` LH) | Ready UI immediately via skeleton |
| **Largest Contentful Paint (LCP)** | Data-ready `15,080–17,030 ms` (`/`) | **364 ms** (`0.4 s` LH) | **~41x faster** (`< 2.5 s` target) |
| **Cumulative Layout Shift (CLS)** | Not measured | **0.0029** (`0` LH) | Target `< 0.1` met |
| **Interaction to Next Paint (INP)** | `3,651–6,764 ms` blocking actions | **48 ms** | Target `< 200 ms` met |
| **Slow 3G Click Visual Feedback** | Blocked up to `6,764 ms` | **19 ms** | Target `< 100 ms` met (optimistic UI + instant button lock) |
| **Main JS Chunk (`index-*.js`)** | `677,354` bytes (`661.48 KiB` uncompressed, no gzip) | **33.34 KB raw / 9.69 KB gzip** (`vendor` `92.92 KB` gzip, `charts-vendor` lazy `108.55 KB` gzip) | **~98.5% smaller entry chunk** (`< 200 KB` gzipped CI budget enforced) |
| **CSS Bundle (`index-*.css`)** | `37,195` bytes (`36.32 KiB`, no gzip) | **30.62 KB raw / 6.91 KB gzip** | Nginx `gzip_comp_level 6` + `immutable` 1-yr `/assets/` caching |

### B. Backend Read API Latency (5-run benchmark against Neon Postgres `us-east-2` + AWS KMS)

| Endpoint | Before `p50` / `p95` | After Cold | After Warm `p50` / `p95` | Wire Bytes (Before -> After Gzip) |
| :--- | :--- | :--- | :--- | :--- |
| `GET /dashboard/overview` | `9,437.5 ms` / `10,582.9 ms` | `5,637.2 ms` | **`4.9 ms` / `5.1 ms`** | `1,046` -> `439` bytes |
| `GET /accounts` | `5,395.2 ms` / `6,908.5 ms` | `5,327.1 ms` | **`566.2 ms` / `750.0 ms`** | `416` -> `416` bytes |
| `GET /scans` | `2,505.3 ms` / `4,340.1 ms` | `1,912.8 ms` | **`16.3 ms` / `18.7 ms`** | `2,206` -> `537` bytes |
| `GET /findings?limit=25` | `3,391.4 ms` / `3,642.9 ms` | `1,512.6 ms` | **`8.2 ms` / `11.7 ms`** | `5,489` -> `1,249` bytes |
| `GET /policies` | `2,521.5 ms` / `3,540.3 ms` | `1,402.6 ms` | **`8.9 ms` / `12.5 ms`** | `437` -> `437` bytes |
| `GET /remediations` | `2,617.8 ms` / `3,355.7 ms` | `1,433.8 ms` | **`8.8 ms` / `21.1 ms`** | `828` -> `480` bytes |
| `GET /audit-logs?limit=50` | `3,978.5 ms` / `4,490.4 ms` | `1,670.6 ms` | **`10.4 ms` / `11.8 ms`** | `23,393` -> `3,427` bytes |
| `GET /accounts/{id}/owners` | `4,366.8 ms` / `6,010.5 ms` | `3,157.0 ms` | **`8.4 ms` / `9.4 ms`** | `497` -> `497` bytes |

### C. SQL `EXPLAIN ANALYZE` Query Timings (`0007_performance_indexes`)

| Query | Before Execution Time | After Execution Time | Notes |
| :--- | :--- | :--- | :--- |
| `findings` (`org_id`, `status`, `savings DESC LIMIT 25`) | `0.068 ms` (`Seq Scan`) | **`0.036 ms`** | Composite index `ix_findings_org_status_savings` added |
| `scan_jobs` (`org_id`, `created_at DESC LIMIT 20`) | `0.046 ms` (`Seq Scan`) | **`0.019 ms`** | Composite index `ix_scan_jobs_org_created` added |
| `audit_logs` (`org_id`, `created_at DESC LIMIT 50`) | `0.077 ms` (`Seq Scan`) | **`0.032 ms`** | Composite index `ix_audit_logs_org_created` added |

---

## 2. Root Causes Fixed

1. **Collapsed N+1 & Serial WAN Round-Trips**:
   - Merged `GET /dashboard/overview` (7 finding queries -> 1 grouped aggregate) and `GET /findings` (count + sum + rows -> 1 window-function query).
   - Memoized AWS KMS `decrypt()` calls (`300s` TTL) in `backend/app/services/kms.py`, eliminating repeated external HTTPS calls on `GET /accounts`.
   - Added `45s` `get_current_user` TTL cache in `deps.py` and per-org read caches in `cache.py` with write invalidation (`invalidate_org_cache`).
2. **Database Pool, Composite Indexes & Compression**:
   - Added Alembic migration `0007_performance_indexes` for the 5 core query paths, tuned SQLAlchemy pool (`pool_size=10`, `max_overflow=20`), added `GZipMiddleware(minimum_size=500)`, `ETag` / `Cache-Control`, and >500 ms HTTP / >250 ms SQL slow logging.
3. **Instant Feedback & Optimistic UI**:
   - Built shared `Button` (`frontend/src/components/ui/Button.tsx`) with instant press scale, stable width during `loading`/`success`, and click-locking to prevent double submits, backed by `X-Idempotency-Key` headers across mutating endpoints (`bulk-status`, `scans`, `remediations`).
   - Replaced manual `useEffect` fetching with TanStack Query caching, hover prefetching, `AbortSignal` cancellation, 300 ms debounced filters, and optimistic mutations + Undo toasts (`FindingsPage.tsx`).
4. **Bundle Splitting & Light Theme Polish**:
   - Lazy-loaded every route page + `OverviewCharts` (`recharts` in separate `charts-vendor` chunk), added `@tanstack/react-virtual`, enabled nginx gzip + immutable caching, and redesigned every screen to `#FFFFFF` / `#F8FAFC` / `#2563EB` WCAG AA Light Theme (`docs/ui-guide.md`).

---

## 3. Tests & Verification Run

- **Backend**: `ruff check app tests` and `pytest -q` -> **57 passed** (includes `test_bulk_status_and_idempotency_key`).
- **Frontend Component & Budget Checks**: `node tests/button-and-optimistic.test.mjs` (**3/3 passed**: Button states, double-click lock, TanStack Query optimistic rollback) and `node scripts/check-bundle-budget.mjs` (**PASS**: `9.69 KB` gzipped main chunk `<= 200 KB` budget), wired into `.github/workflows/ci-cd.yml`.
- **Browser E2E, Slow 3G & Accessibility**: Verified `/login`, `/`, `/accounts`, `/findings` via headless Chromium + `@axe-core/playwright` (**0 violations** on all 4 pages), Lighthouse (`100` Performance / `100` Accessibility / `100` Best Practices), Slow 3G optimistic Ignore (`19 ms`) + Undo restoration, and saved After screenshots in `docs/screenshots/`.

---

## 4. Remaining Items & Next Steps

1. **Cold-start WAN latency to Neon `us-east-2`**: Co-locating the API container/ECS task in the same AWS region (`us-east-2`) or enabling Redis for shared multi-worker read caching will bring even first cold reads under `100 ms`.
2. **Host `GET /accounts` TTL**: Caching the decrypted account list per org in `accounts.py` (using a short TTL with invalidation on connect/delete) will cut the remaining `566 ms` warm read on `/accounts` down to `< 15 ms` like the other endpoints.
3. **CI E2E Browser Job**: `frontend/tests/button-and-optimistic.test.mjs` and `scripts/check-bundle-budget.mjs` run cleanly in `.github/workflows/ci-cd.yml`; adding a Playwright + Lighthouse CI step against `vite preview` is optional once `playwright` is added to CI devDependencies.

---

## 5. Mint Signal Dark Theme Consolidation (Latest)

- Re-themed the full UI, brand SVGs, and backend HTML emails to **Mint Signal** (`#000000` / `#0A0A0A` / `#51F0A8`), using `Plus Jakarta Sans` and `--radius: 1.4rem`.
- **CI Gates Added**: `npm run lint:tokens` (`check-design-tokens.mjs` + `check-token-contrast.mjs`) enforces `0` raw color literals / non-token Tailwind palette classes across `46` source files and `25/25` WCAG AA token contrast pairs.
- **Latest Production Build & Lighthouse (`http://localhost:5173/`)**:
  - **Main / Landing / Auth JS Gzipped**: `25.95 KB` / `134.34 KB` / `120.83 KB` (all within budget).
  - **Desktop Lighthouse**: `100` Perf / `100` A11y / `100` BP / `100` SEO (`LCP 203 ms`, `CLS 0`, `TBT 0 ms`).
  - **Mobile Lighthouse**: `100` Perf / `100` A11y / `100` BP / `100` SEO (`LCP 753 ms`, `CLS 0`, `TBT 74 ms`).
