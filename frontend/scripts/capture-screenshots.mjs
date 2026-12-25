import { existsSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "playwright-core";
import sharp from "sharp";

const FRONTEND_DIR = process.cwd();
const OUT_PUBLIC = join(FRONTEND_DIR, "public", "screenshots");
const OUT_DOCS = join(FRONTEND_DIR, "..", "docs", "screenshots");
const OUT_BRAND = join(FRONTEND_DIR, "public", "brand");

mkdirSync(OUT_PUBLIC, { recursive: true });
mkdirSync(OUT_DOCS, { recursive: true });
mkdirSync(OUT_BRAND, { recursive: true });

const BASE_URL = process.env.SCREENSHOT_BASE_URL || "http://localhost:5173";
const DEMO_EMAIL = process.env.DEMO_EMAIL || "demo@costguard.dev";
const DEMO_PASSWORD = process.env.DEMO_PASSWORD || "DemoUser#2026!";

function findBrowserExecutable() {
  const candidates = [
    process.env.CHROME_PATH,
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ].filter(Boolean);

  for (const c of candidates) {
    if (existsSync(c)) return c;
  }
  return undefined;
}

async function waitForDataReady(page) {
  await page.evaluate(() => document.fonts.ready);
  await page
    .waitForFunction(() => document.querySelectorAll(".cg-skeleton-shimmer").length === 0, {
      timeout: 45000,
    })
    .catch(() => undefined);
  await page.waitForTimeout(700);
}

async function optimizeCapture(pngPath, stem) {
  const meta = await sharp(pngPath).metadata();
  const w = meta.width || 1440;
  for (const targetW of [800, 1440]) {
    const resizeW = Math.min(w, targetW);
    await sharp(pngPath)
      .resize(resizeW)
      .webp({ quality: 86, effort: 4 })
      .toFile(join(OUT_PUBLIC, `${stem}-${targetW}.webp`));
    await sharp(pngPath)
      .resize(resizeW)
      .avif({ quality: 66, effort: 3 })
      .toFile(join(OUT_PUBLIC, `${stem}-${targetW}.avif`));
  }
  await sharp(pngPath).webp({ quality: 88, effort: 4 }).toFile(join(OUT_PUBLIC, `${stem}.webp`));
}

async function run() {
  const executablePath = findBrowserExecutable();
  const browser = await chromium.launch({
    executablePath,
    headless: true,
    args: ["--no-sandbox", "--disable-gpu"],
  });

  try {
    const context = await browser.newContext({
      viewport: { width: 1440, height: 900 },
      deviceScaleFactor: 2,
      colorScheme: "dark",
    });
    const page = await context.newPage();

    // 1. Sign in to seeded demo workspace
    console.log(`Signing in at ${BASE_URL}/signin ...`);
    await page.goto(`${BASE_URL}/signin`, { waitUntil: "networkidle", timeout: 30000 });
    await page.fill('input[type="email"]', DEMO_EMAIL);
    await page.fill('input[type="password"]', DEMO_PASSWORD);
    await page.click('button[type="submit"]');
    await page.waitForURL("**/dashboard", { timeout: 25000 });

    // Dismiss sign-in toast so screenshots stay crisp
    await page.waitForSelector('h2:has-text("Do this next")', { timeout: 25000 });
    await waitForDataReady(page);
    await page.waitForSelector(".recharts-surface", { timeout: 15000 }).catch(() => undefined);
    await page.locator('[data-sonner-toast] button[aria-label="Close toast"]').click().catch(() => undefined);
    await page.waitForTimeout(300);

    const captures = [];

    // Dashboard 2x
    const dashPng = join(OUT_PUBLIC, "dashboard-2x.png");
    await page.screenshot({ path: dashPng, fullPage: false });
    captures.push([dashPng, "dashboard-2x"]);

    // Findings: Queue + Approvals
    await page.goto(`${BASE_URL}/findings?tab=approvals`, { waitUntil: "networkidle", timeout: 25000 });
    await page.waitForSelector("table", { timeout: 25000 });
    await waitForDataReady(page);
    const approvalPng = join(OUT_PUBLIC, "approval-2x.png");
    await page.screenshot({ path: approvalPng, fullPage: false });
    captures.push([approvalPng, "approval-2x"]);

    // Findings: Filtered Findings Table view
    await page.goto(`${BASE_URL}/findings`, { waitUntil: "networkidle", timeout: 25000 });
    await page.waitForSelector('section[aria-label="Waste findings table"] table', { timeout: 25000 });
    await waitForDataReady(page);
    const tableEl = page.locator('section[aria-label="Waste findings table"]');
    await tableEl.scrollIntoViewIfNeeded();
    await page.waitForTimeout(300);
    const findingsPng = join(OUT_PUBLIC, "findings-2x.png");
    await page.screenshot({ path: findingsPng, fullPage: false });
    captures.push([findingsPng, "findings-2x"]);

    // Dry-run preview drawer
    const reviewBtn = page.locator('button:has-text("Review")').first();
    if ((await reviewBtn.count()) > 0) {
      await reviewBtn.click();
      await page.waitForSelector('dialog[open]', { timeout: 10000 });
      await page.waitForTimeout(600);
      const dryRunPng = join(OUT_PUBLIC, "dry-run-2x.png");
      await page.screenshot({ path: dryRunPng, fullPage: false });
      captures.push([dryRunPng, "dry-run-2x"]);
      await page.keyboard.press("Escape");
      await page.waitForTimeout(200);
    }

    // Owners / Cost attribution
    await page.goto(`${BASE_URL}/owners`, { waitUntil: "networkidle", timeout: 25000 });
    await page.waitForSelector("table", { timeout: 25000 });
    await waitForDataReady(page);
    await page.waitForSelector(".recharts-surface", { timeout: 15000 }).catch(() => undefined);
    await page.waitForTimeout(300);
    const ownersPng = join(OUT_PUBLIC, "owners-2x.png");
    await page.screenshot({ path: ownersPng, fullPage: false });
    captures.push([ownersPng, "owners-2x"]);

    // Audit Log
    await page.goto(`${BASE_URL}/audit-logs`, { waitUntil: "networkidle", timeout: 25000 });
    await page.waitForSelector('section[aria-label="CloudWatch-style activity log stream"], table', {
      timeout: 25000,
    });
    await waitForDataReady(page);
    const auditPng = join(OUT_PUBLIC, "audit-log-2x.png");
    await page.screenshot({ path: auditPng, fullPage: false });
    captures.push([auditPng, "audit-log-2x"]);

    // Accounts / Onboarding
    await page.goto(`${BASE_URL}/accounts`, { waitUntil: "networkidle", timeout: 25000 });
    await page.waitForSelector("table", { timeout: 25000 });
    await waitForDataReady(page);
    const onboardingPng = join(OUT_PUBLIC, "onboarding-2x.png");
    await page.screenshot({ path: onboardingPng, fullPage: false });
    captures.push([onboardingPng, "onboarding-2x"]);

    for (const [pngPath, stem] of captures) {
      await optimizeCapture(pngPath, stem);
      console.log(`Captured and optimized ${stem}`);
    }

    // Build real 1200x630 Open Graph card from the real Dashboard screenshot
    await sharp(dashPng)
      .resize(1200, 630, { fit: "cover", position: "top" })
      .png({ compressionLevel: 9 })
      .toFile(join(OUT_BRAND, "og-image.png"));
    console.log("Generated public/brand/og-image.png (1200x630) from real dashboard capture");

    if (process.argv.includes("--responsive")) {
      const publicCtx = await browser.newContext({ colorScheme: "dark", deviceScaleFactor: 1 });
      const pubPage = await publicCtx.newPage();
      for (const width of [360, 768, 1280, 1920]) {
        await pubPage.setViewportSize({ width, height: 900 });
        await pubPage.goto(`${BASE_URL}/`, { waitUntil: "networkidle", timeout: 25000 });
        await pubPage.evaluate(() => document.fonts.ready);
        await pubPage.waitForTimeout(500);
        await pubPage.screenshot({
          path: join(OUT_DOCS, `after_landing_${width}.png`),
          fullPage: false,
        });
      }
      await pubPage.setViewportSize({ width: 1280, height: 900 });
      for (const [route, name] of [
        ["/pricing", "after_pricing_1280.png"],
        ["/security", "after_security_1280.png"],
        ["/docs", "after_docs_1280.png"],
      ]) {
        await pubPage.goto(`${BASE_URL}${route}`, { waitUntil: "networkidle", timeout: 25000 });
        await pubPage.evaluate(() => document.fonts.ready);
        await pubPage.waitForTimeout(400);
        await pubPage.screenshot({ path: join(OUT_DOCS, name), fullPage: false });
      }
      await publicCtx.close();
      console.log("Captured responsive marketing screenshots in docs/screenshots/");
    }
  } finally {
    await browser.close();
  }
}

run().catch((err) => {
  console.error("Screenshot capture failed:", err);
  process.exit(1);
});
