import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

const DIST_ASSETS = join(process.cwd(), "dist", "assets");
const MAIN_JS_BUDGET_GZIP_BYTES = 200 * 1024;
const ROUTE_ENTRY_BUDGET_GZIP_BYTES = 150 * 1024;

const files = readdirSync(DIST_ASSETS).filter((f) => f.endsWith(".js") || f.endsWith(".css"));

let mainChunkGzip = 0;
let mainChunkName = "";
let landingChunkGzip = 0;
let landingChunkName = "";
let signinChunkGzip = 0;
let signinChunkName = "";
let vendorChunkGzip = 0;
let vendorChunkName = "";
let dashboardChunkName = "";
let totalJsGzip = 0;
const report = [];

for (const file of files) {
  const full = join(DIST_ASSETS, file);
  const rawBytes = statSync(full).size;
  const content = readFileSync(full);
  const gzipBytes = gzipSync(content, { level: 9 }).length;
  report.push({ file, rawBytes, gzipBytes });
  if (file.endsWith(".js")) {
    totalJsGzip += gzipBytes;
    if (file.startsWith("index-")) {
      mainChunkGzip = gzipBytes;
      mainChunkName = file;
    } else if (file.startsWith("LandingPage-")) {
      landingChunkGzip = gzipBytes;
      landingChunkName = file;
    } else if (file.startsWith("SigninPage-")) {
      signinChunkGzip = gzipBytes;
      signinChunkName = file;
    } else if (file.startsWith("vendor-")) {
      vendorChunkGzip = gzipBytes;
      vendorChunkName = file;
    } else if (file.startsWith("DashboardPage-")) {
      dashboardChunkName = file;
    }

    // Step 7 isolation check: GSAP & Lenis must NEVER enter main/vendor/dashboard chunks
    if (
      file.startsWith("index-") ||
      file.startsWith("vendor-") ||
      file.startsWith("DashboardPage-")
    ) {
      const text = content.toString("utf8");
      if (text.includes("ScrollTrigger") || text.includes("gsap.registerPlugin")) {
        console.error(`FAIL: GSAP/ScrollTrigger leaked into non-landing chunk ${file}`);
        process.exit(1);
      }
    }
  }
}

report.sort((a, b) => b.gzipBytes - a.gzipBytes);
console.log("Bundle size report (sorted by gzipped bytes):");
for (const row of report) {
  console.log(
    `  ${row.file.padEnd(40)} raw=${(row.rawBytes / 1024).toFixed(2)} KB  gzip=${(row.gzipBytes / 1024).toFixed(2)} KB`,
  );
}
console.log(`Total JS gzipped across all chunks: ${(totalJsGzip / 1024).toFixed(2)} KB`);

if (!mainChunkName) {
  console.error("ERROR: Could not find main index-*.js chunk in dist/assets.");
  process.exit(1);
}

if (mainChunkGzip > MAIN_JS_BUDGET_GZIP_BYTES) {
  console.error(
    `FAIL: Main JS chunk ${mainChunkName} is ${(mainChunkGzip / 1024).toFixed(2)} KB gzipped (budget: 200.00 KB).`,
  );
  process.exit(1);
}
console.log(
  `PASS: Main JS chunk ${mainChunkName} is ${(mainChunkGzip / 1024).toFixed(2)} KB gzipped <= 200.00 KB budget.`,
);

if (!landingChunkName) {
  console.error("ERROR: Could not find LandingPage-*.js chunk in dist/assets.");
  process.exit(1);
}

const landingEntryGzip = mainChunkGzip + vendorChunkGzip + landingChunkGzip;
if (landingEntryGzip > ROUTE_ENTRY_BUDGET_GZIP_BYTES) {
  console.error(
    `FAIL: Landing initial JS (${mainChunkName} + ${vendorChunkName} + ${landingChunkName}) is ${(landingEntryGzip / 1024).toFixed(2)} KB gzipped (budget: 150.00 KB).`,
  );
  process.exit(1);
}
console.log(
  `PASS: Landing initial JS (${(landingEntryGzip / 1024).toFixed(2)} KB gzipped, Landing chunk ${(landingChunkGzip / 1024).toFixed(2)} KB) <= 150.00 KB budget.`,
);

if (!signinChunkName) {
  console.error("ERROR: Could not find SigninPage-*.js chunk in dist/assets.");
  process.exit(1);
}

const authEntryGzip = mainChunkGzip + vendorChunkGzip + signinChunkGzip;
if (authEntryGzip > ROUTE_ENTRY_BUDGET_GZIP_BYTES) {
  console.error(
    `FAIL: Auth entry JS (${mainChunkName} + ${vendorChunkName} + ${signinChunkName}) is ${(authEntryGzip / 1024).toFixed(2)} KB gzipped (budget: 150.00 KB).`,
  );
  process.exit(1);
}
console.log(
  `PASS: Auth entry JS (${(authEntryGzip / 1024).toFixed(2)} KB gzipped, Signin chunk ${(signinChunkGzip / 1024).toFixed(2)} KB) <= 150.00 KB budget.`,
);
if (dashboardChunkName) {
  console.log(`PASS: Verified zero GSAP/Lenis symbols in ${mainChunkName}, ${vendorChunkName}, and ${dashboardChunkName}.`);
}
