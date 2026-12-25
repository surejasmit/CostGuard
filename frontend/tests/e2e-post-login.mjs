import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, rmSync, statSync } from "node:fs";
import http from "node:http";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const FRONTEND_DIR = resolve(fileURLToPath(new URL("..", import.meta.url)));
const REPO_ROOT = resolve(FRONTEND_DIR, "..");
const BACKEND_DIR = join(REPO_ROOT, "backend");
const DIST_DIR = join(FRONTEND_DIR, "dist");
const PYTHON_EXE =
  process.env.COSTGUARD_TEST_PYTHON ||
  (process.platform === "win32"
    ? join(BACKEND_DIR, ".venv", "Scripts", "python.exe")
    : join(BACKEND_DIR, ".venv", "bin", "python"));

const API_PORT = Number(process.env.COSTGUARD_E2E_API_PORT || 8012);
const WEB_PORT = Number(process.env.COSTGUARD_E2E_WEB_PORT || 4174);
const SHOTS_DIR = process.env.AUDIT_SHOTS_DIR || "";
if (SHOTS_DIR) mkdirSync(SHOTS_DIR, { recursive: true });

const require = createRequire(join(FRONTEND_DIR, "package.json"));
const { chromium } = require("playwright-core");

function findBrowserExecutable() {
  const candidates = [
    process.env.CHROME_PATH,
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome",
  ].filter(Boolean);
  for (const c of candidates) {
    if (existsSync(c)) return c;
  }
  return undefined;
}

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".webp": "image/webp",
  ".avif": "image/avif",
  ".woff2": "font/woff2",
  ".json": "application/json",
};

function startProxyFrontendServer(port, apiHost, apiPort) {
  const indexHtml = readFileSync(join(DIST_DIR, "index.html"));
  const server = http.createServer((req, res) => {
    const rawUrl = req.url || "/";
    if (rawUrl.startsWith("/api/") || rawUrl === "/metrics") {
      const proxyReq = http.request(
        {
          hostname: apiHost,
          port: apiPort,
          path: rawUrl,
          method: req.method,
          headers: { ...req.headers, host: `${apiHost}:${apiPort}` },
        },
        (proxyRes) => {
          res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
          proxyRes.pipe(res);
        },
      );
      proxyReq.on("error", (err) => {
        res.writeHead(502, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ detail: err.message }));
      });
      req.pipe(proxyReq);
      return;
    }

    const cleanPath = rawUrl.split("?")[0];
    const filePath = join(DIST_DIR, cleanPath === "/" ? "index.html" : cleanPath);
    if (existsSync(filePath) && statSync(filePath).isFile()) {
      res.writeHead(200, { "Content-Type": MIME[extname(filePath)] || "application/octet-stream" });
      res.end(readFileSync(filePath));
      return;
    }
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    res.end(indexHtml);
  });
  return new Promise((resolvePromise) => server.listen(port, "127.0.0.1", () => resolvePromise(server)));
}

function startTestBackend(dbPath) {
  const pyBootstrap = `
import os, sys, uuid
from pathlib import Path

db_path = Path(r"""${dbPath}""")
if db_path.exists():
    db_path.unlink()

os.environ["ENVIRONMENT"] = "development"
os.environ["DEBUG"] = "true"
os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{db_path.as_posix()}"
os.environ["JWT_SECRET_KEY"] = "e2e-post-login-secret-key-at-least-32-bytes"
os.environ["AWS_ACCESS_KEY_ID"] = "testing"
os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
os.environ["AWS_REGION"] = "us-east-1"
os.environ["SCAN_ASYNC_ENABLED"] = "false"
os.environ["REMEDIATION_ASYNC_ENABLED"] = "false"
os.environ["ATTRIBUTION_ASYNC_ENABLED"] = "false"
os.environ["CORS_ORIGINS"] = '["http://127.0.0.1:${WEB_PORT}","http://localhost:${WEB_PORT}"]'
os.environ["FRONTEND_BASE_URL"] = "http://127.0.0.1:${WEB_PORT}"

sys.path.insert(0, r"""${BACKEND_DIR}""")

import boto3
import uvicorn
from moto import mock_aws
from sqlalchemy import select

from app.core.security import generate_external_id, hash_password
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models.aws_account import AWSAccount, AccountStatus
from app.models.user import User, UserRole
from app.services.kms import KmsEncryptionService
from scripts.seed_demo import DEMO_EMAIL, seed_demo_org

with mock_aws():
    kms = boto3.client("kms", region_name="us-east-1")
    key = kms.create_key(Description="E2E KMS key")
    kms.create_alias(AliasName="alias/costguard-data-key", TargetKeyId=key["KeyMetadata"]["KeyId"])

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_demo_org(db)
        owner = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        viewer = User(
            org_id=owner.org_id,
            email="viewer@costguard.dev",
            full_name="Samira Viewer",
            hashed_password=hash_password("ViewerPass#2026!"),
            role=UserRole.VIEWER,
            is_active=True,
            email_verified=True,
        )
        db.add(viewer)
        db.commit()

    from app.main import app
    uvicorn.run(app, host="127.0.0.1", port=${API_PORT}, log_level="warning")
`;
  return spawn(PYTHON_EXE, ["-c", pyBootstrap], { stdio: ["ignore", "pipe", "pipe"] });
}

async function waitForBackend() {
  for (let i = 0; i < 60; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${API_PORT}/api/v1/health/live`);
      if (res.ok) return true;
    } catch {}
    await new Promise((r) => setTimeout(r, 500));
  }
  return false;
}

async function shot(page, name) {
  if (!SHOTS_DIR) return;
  await page.screenshot({ path: join(SHOTS_DIR, name) });
}

async function run() {
  assert(existsSync(join(DIST_DIR, "index.html")), "Build dist/ missing; run `npm run build` first.");
  assert(existsSync(PYTHON_EXE), `Python venv missing at ${PYTHON_EXE}`);

  const dbPath = join(tmpdir(), `costguard-e2e-${Date.now()}.db`);
  const backendProc = startTestBackend(dbPath);
  backendProc.stderr.on("data", (d) => process.stderr.write(`[api] ${d}`));

  const ready = await waitForBackend();
  if (!ready) {
    backendProc.kill();
    throw new Error("Local test backend did not start in time.");
  }

  const server = await startProxyFrontendServer(WEB_PORT, "127.0.0.1", API_PORT);
  const browser = await chromium.launch({
    executablePath: findBrowserExecutable(),
    headless: true,
    args: ["--no-sandbox", "--disable-gpu"],
  });

  const baseUrl = `http://127.0.0.1:${WEB_PORT}`;
  const consoleErrors = [];
  const failedApiCalls = [];
  let allowSessionExpiry401 = false;

  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await context.newPage();

    page.on("console", (msg) => {
      if (msg.type() === "error") {
        if (allowSessionExpiry401 && msg.text().includes("401")) return;
        consoleErrors.push(`${page.url()}: ${msg.text()}`);
      }
    });
    page.on("pageerror", (err) => consoleErrors.push(`pageerror ${page.url()}: ${err.message}`));
    page.on("response", (res) => {
      if (res.url().includes("/api/v1/") && res.status() >= 400) {
        if (allowSessionExpiry401 && res.status() === 401) return;
        failedApiCalls.push(`${res.status()} ${res.request().method()} ${res.url()}`);
      }
    });

    // 1. Unauthenticated access redirects to /signin?next=
    await page.goto(`${baseUrl}/accounts`, { waitUntil: "networkidle" });
    assert(page.url().includes("/signin?next=%2Faccounts"), `Expected redirect with ?next, got ${page.url()}`);

    // 2. Owner Sign-In + Return to ?next=/accounts
    await page.fill('input[type="email"]', "demo@costguard.dev");
    await page.fill('input[type="password"]', "DemoUser#2026!");
    await page.click('button[type="submit"]');
    await page.waitForURL("**/accounts", { timeout: 15000 });
    await page.waitForSelector("table.cg-table", { timeout: 10000 });
    await page.waitForTimeout(300);

    // Verify table cell padding, header text non-clipping, and inline button icon+label
    const accountsMetrics = await page.evaluate(() => {
      const wrap = document.querySelector(".cg-table-wrap");
      const table = document.querySelector("table.cg-table");
      const firstCell = table?.querySelector("tbody th[scope='row'], tbody td");
      const lastTh = table?.querySelector("thead th:last-child");
      const btn = document.querySelector("main button");
      const cardRect = document.querySelector("main .cg-card")?.getBoundingClientRect();
      let thTextClip = -99;
      if (lastTh?.firstChild && cardRect) {
        const range = document.createRange();
        range.selectNodeContents(lastTh);
        thTextClip = cardRect.right - range.getBoundingClientRect().right;
      }
      const btnText = btn?.querySelector("span > span");
      const btnSvg = btn?.querySelector("svg");
      return {
        firstTdPadLeft: firstCell ? parseFloat(getComputedStyle(firstCell).paddingLeft) : 0,
        lastThPadRight: lastTh ? parseFloat(getComputedStyle(lastTh).paddingRight) : 0,
        wrapScrollOverflow: wrap ? wrap.scrollWidth - wrap.clientWidth : 99,
        thTextClip,
        btnSvgY: btnSvg?.getBoundingClientRect().top ?? 0,
        btnTextY: btnText?.getBoundingClientRect().top ?? 0,
        btnH: btn?.getBoundingClientRect().height ?? 99,
      };
    });
    assert(accountsMetrics.firstTdPadLeft >= 14, `Expected >=14px left cell padding, got ${accountsMetrics.firstTdPadLeft}`);
    assert(accountsMetrics.lastThPadRight >= 14, `Expected >=14px right header padding, got ${accountsMetrics.lastThPadRight}`);
    assert(accountsMetrics.wrapScrollOverflow <= 1, `Accounts table overflows wrapper horizontally by ${accountsMetrics.wrapScrollOverflow}px`);
    assert(accountsMetrics.thTextClip >= 14, `Expected Action header text >=14px inside card, got ${accountsMetrics.thTextClip}`);
    assert(accountsMetrics.btnH <= 42, `Expected single-line button height <= 42px, got ${accountsMetrics.btnH}`);
    assert(Math.abs(accountsMetrics.btnSvgY - accountsMetrics.btnTextY) < 10, "Button icon and text must sit inline");
    await shot(page, "after-accounts-1440.png");

    // Verify Accounts "..." menu Escape & outside-click dismissal + Connect 3-step validation
    await page.locator('button[aria-label^="Account options for"]').first().click();
    await assert.doesNotReject(() => page.locator('button:has-text("Re-verify IAM role")').waitFor({ state: "visible" }));
    await page.mouse.click(700, 140);
    await page.waitForTimeout(100);
    assert.equal(await page.locator('button:has-text("Re-verify IAM role")').isVisible(), false, "Menu should close on outside click");

    await page.getByRole("button", { name: "Connect account", exact: true }).click();
    await page.fill("#acct-name", "   ");
    const step2Btn = page.getByRole("button", { name: "Continue to Step 2" });
    assert.equal(await step2Btn.isDisabled(), true, "Step 2 button must remain disabled for whitespace label");
    await page.fill("#acct-name", "staging-sandbox");
    assert.equal(await step2Btn.isDisabled(), false, "Step 2 button should enable for non-empty label");
    await step2Btn.click();
    await page.locator('text=Step 2 of 3').waitFor({ state: "visible", timeout: 5000 });
    await page.locator('[aria-label="Switch theme"], button[aria-label*="theme"], [role="button"]').first().click();
    await page.waitForTimeout(150);
    const launchBtn = page.locator('a:has-text("Launch CloudFormation Stack")');
    await launchBtn.waitFor({ state: "visible", timeout: 5000 });
    const launchCheck = await launchBtn.evaluate((el) => {
      const st = getComputedStyle(el);
      return {
        bg: st.backgroundColor,
        color: st.color,
        href: el.getAttribute("href") || "",
      };
    });
    assert(launchCheck.bg !== "rgba(0, 0, 0, 0)" && launchCheck.bg !== launchCheck.color, `Launch Stack button must have solid contrasting background, got bg=${launchCheck.bg} color=${launchCheck.color}`);
    assert(launchCheck.href.includes(".console.aws.amazon.com/cloudformation/home"), `Expected regional AWS CloudFormation console URL, got ${launchCheck.href}`);
    assert(launchCheck.href.includes("param_ExternalId=cg-ext-"), "Expected auto-filled ExternalId in launch URL");
    assert.equal(await page.locator('text=Trusted Principal').count(), 0, "Platform principal ARN must stay hidden in onboarding UI");
    await shot(page, "after-accounts-step2-light.png");
    await page.locator('[aria-label="Switch theme"], button[aria-label*="theme"], [role="button"]').first().click();
    await page.waitForTimeout(100);
    await page.getByRole("button", { name: "Cancel", exact: true }).click();
    const continueBtn = page.getByRole("button", { name: "Continue setup", exact: true }).first();
    await continueBtn.waitFor({ state: "visible", timeout: 5000 });
    await continueBtn.click();
    await page.locator('text=Step 2 of 3').waitFor({ state: "visible", timeout: 5000 });
    await page.getByRole("button", { name: "Enter Role ARN", exact: true }).click();
    await page.locator('text=Step 3 of 3').waitFor({ state: "visible", timeout: 5000 });
    await page.getByRole("button", { name: "Cancel", exact: true }).click();
    await continueBtn.waitFor({ state: "visible", timeout: 5000 });
    await shot(page, "after-accounts-1440.png");

    // 3. Visit every authenticated route cleanly
    for (const r of [
      "/dashboard",
      "/findings",
      "/findings?tab=approvals",
      "/owners",
      "/policies",
      "/activity",
      "/scans",
      "/audit-logs",
      "/settings",
      "/notifications",
      "/billing",
      "/onboarding",
    ]) {
      await page.goto(`${baseUrl}${r}`, { waitUntil: "networkidle" });
      await page.waitForTimeout(200);
      const st = await page.evaluate(() => ({
        scrollW: document.documentElement.scrollWidth,
        innerW: window.innerWidth,
        crashed: document.body.innerText.includes("Something broke in the UI"),
      }));
      assert.equal(st.crashed, false, `Error boundary triggered on ${r}`);
      assert(st.scrollW <= st.innerW + 1, `Horizontal overflow on ${r}: ${st.scrollW} > ${st.innerW}`);
    }

    // 4. Dashboard KPIs & Do this next quick review -> click Review (<= 3 clicks)
    await page.goto(`${baseUrl}/dashboard`, { waitUntil: "networkidle" });
    await shot(page, "after-dashboard-1440.png");
    await page.locator('button:has-text("Review")').first().click();
    await page.locator("dialog[open]").waitFor({ state: "visible", timeout: 5000 });
    await page.keyboard.press("Escape");

    // 5. Findings: sidebar reset from Approvals, URL filters, Ignore+Undo, FindingDetail (zero 422s!)
    await page.goto(`${baseUrl}/findings?tab=approvals`, { waitUntil: "networkidle" });
    await page.locator('aside a[href="/findings"]').click();
    await page.waitForSelector('section[aria-label="Waste findings table"] tbody tr', { timeout: 10000 });
    const allFindingsSelected = await page.locator('button[role="tab"]:has-text("All Findings")').getAttribute("aria-selected");
    assert.equal(allFindingsSelected, "true", "Sidebar Findings link must reset Approvals tab back to All Findings");

    await page.selectOption('select[aria-label="Filter by status"]', "ignored");
    await page.waitForTimeout(250);
    assert(page.url().includes("status=ignored"), `Expected URL to persist status=ignored, got ${page.url()}`);
    await page.reload({ waitUntil: "networkidle" });
    assert.equal(await page.locator('select[aria-label="Filter by status"]').inputValue(), "ignored");
    await page.locator('button:has-text("Open")').first().click();
    await page.waitForSelector('section[aria-label="Waste findings table"] tbody tr', { timeout: 10000 });
    await shot(page, "after-findings-1440.png");

    // Ignore & Undo workflow
    await page.locator('button[aria-label^="More actions for"]').first().click();
    await page.getByRole("button", { name: "Ignore finding", exact: true }).click();
    await page.getByRole("button", { name: "Undo", exact: true }).waitFor({ state: "visible", timeout: 5000 });
    await page.getByRole("button", { name: "Undo", exact: true }).click();
    await page.waitForTimeout(300);

    // Inspect FindingDetailPage for advisory finding (#1 row: db-warehouse-bench-01) and remediable finding (#2)
    await page.getByRole("button", { name: "Review", exact: true }).first().click();
    await page.locator("dialog[open]").waitFor({ state: "visible", timeout: 5000 });
    await page.locator('dialog[open] a:has-text("Full page")').click();
    await page.waitForURL("**/findings/**", { timeout: 10000 });
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(400);
    await page.reload({ waitUntil: "networkidle" });
    await shot(page, "after-finding-detail-1440.png");

    await page.goto(`${baseUrl}/findings`, { waitUntil: "networkidle" });
    await page.waitForSelector('section[aria-label="Waste findings table"] tbody tr', { timeout: 10000 });
    await page.locator('button[aria-label^="More actions for"]').nth(1).click();
    await page.locator('a:has-text("Open full page")').click();
    await page.waitForURL("**/findings/**", { timeout: 10000 });
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(300);

    // 6. Policies rule + Advanced guardrails
    await page.goto(`${baseUrl}/policies`, { waitUntil: "networkidle" });
    await page.locator('button:has-text("Advanced guardrails")').first().click();
    await page.locator('text=Min consecutive scans').first().waitFor({ state: "visible" });

    // 7. Notifications channel client-side validation
    await page.goto(`${baseUrl}/notifications`, { waitUntil: "networkidle" });
    await page.locator('button:has-text("Add channel")').click();
    await page.fill('input[placeholder="Channel name"]', "Ops Alert");
    await page.selectOption('select[aria-label="Channel type"]', "email");
    await page.fill('input[placeholder="ops@company.com"]', "not-an-email");
    await page.evaluate(() => document.querySelector("main form")?.setAttribute("novalidate", "true"));
    await page.locator('button:has-text("Save channel")').click();
    await page.locator('text=Enter a valid email address.').waitFor({ state: "visible", timeout: 3000 });

    // 8. Settings Theme Toggle
    await page.goto(`${baseUrl}/settings`, { waitUntil: "networkidle" });
    const initialTheme = await page.evaluate(() => document.documentElement.dataset.theme || "dark");
    await page.locator('main [role="button"], main button[aria-label*="theme"], main button[aria-label*="mode"]').first().click();
    await page.waitForTimeout(150);
    const toggledTheme = await page.evaluate(() => document.documentElement.dataset.theme || "dark");
    assert.notEqual(toggledTheme, initialTheme, "ThemeToggle must switch data-theme");

    // 9. Command Palette (Ctrl+K) & Shortcuts modal
    await page.keyboard.press("Control+k");
    const cmdInput = page.locator('input[placeholder*="Jump to page"]');
    await cmdInput.waitFor({ state: "visible", timeout: 3000 });
    await page.keyboard.press("Escape");

    // 10. Mobile (375px) & Tablet (768px) layout check
    for (const width of [375, 768]) {
      await page.setViewportSize({ width, height: 812 });
      for (const r of ["/dashboard", "/findings", "/accounts", "/policies", "/activity", "/settings", "/billing", "/notifications", "/owners"]) {
        await page.goto(`${baseUrl}${r}`, { waitUntil: "networkidle" });
        await page.waitForTimeout(200);
        const ov = await page.evaluate(() => ({
          scrollW: document.documentElement.scrollWidth,
          innerW: window.innerWidth,
        }));
        assert(ov.scrollW <= ov.innerW + 1, `Overflow at ${width}px on ${r}: ${ov.scrollW} > ${ov.innerW}`);
        if (width === 375 && r === "/accounts") {
          const wrapOv = await page.evaluate(() => {
            const w = document.querySelector(".cg-table-wrap");
            return w ? w.scrollWidth - w.clientWidth : 99;
          });
          assert(wrapOv <= 1, `Accounts mobile cards overflowed horizontally by ${wrapOv}px`);
          await shot(page, "after-accounts-375.png");
        }
      }
    }
    await page.setViewportSize({ width: 1440, height: 900 });

    // 11. Mid-session 401 session expiry triggers sign-in redirect
    await page.goto(`${baseUrl}/dashboard`, { waitUntil: "networkidle" });
    allowSessionExpiry401 = true;
    await page.route("**/api/v1/auth/refresh", (route) =>
      route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "Expired" }) }),
    );
    await page.route("**/api/v1/findings**", (route) =>
      route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "Expired" }) }),
    );
    await page.locator('aside a[href="/findings"]').click();
    await page.waitForURL("**/signin?next=%2Ffindings", { timeout: 10000 });
    await page.unroute("**/api/v1/auth/refresh");
    await page.unroute("**/api/v1/findings**");
    allowSessionExpiry401 = false;

    // 12. Owner Re-login returns to ?next=/findings -> Sign Out -> Browser Back Button stays logged out
    await page.fill('input[type="email"]', "demo@costguard.dev");
    await page.fill('input[type="password"]', "DemoUser#2026!");
    await page.click('button[type="submit"]');
    await page.waitForURL("**/findings", { timeout: 15000 });
    await page.locator('button[aria-haspopup="menu"]').click();
    await page.locator('button[role="menuitem"]:has-text("Sign Out")').click();
    await page.waitForURL("**/signin**", { timeout: 10000 });
    await page.goBack();
    await page.waitForTimeout(300);
    assert(page.url().includes("/signin"), `Back button after logout leaked workspace: ${page.url()}`);

    // 13. Viewer RBAC enforcement
    await page.fill('input[type="email"]', "viewer@costguard.dev");
    await page.fill('input[type="password"]', "ViewerPass#2026!");
    await page.click('button[type="submit"]');
    await page.waitForURL("**/dashboard", { timeout: 15000 });
    await page.goto(`${baseUrl}/accounts`, { waitUntil: "networkidle" });
    assert.equal(await page.getByRole("button", { name: "Connect account", exact: true }).count(), 0, "Viewer must not see Connect account");
    await page.goto(`${baseUrl}/billing`, { waitUntil: "networkidle" });
    await page.locator("text=Only the organization Owner").waitFor({ state: "visible", timeout: 5000 });

    assert.deepEqual(consoleErrors, [], `Unexpected console errors: ${consoleErrors.join("; ")}`);
    assert.deepEqual(failedApiCalls, [], `Unexpected API >=400 errors: ${failedApiCalls.join("; ")}`);

    console.log("PASS: All post-login E2E checks passed (auth, 13 routes, RBAC, session expiry, mobile/tablet/desktop, zero console/API errors).");
    await context.close();
  } finally {
    await browser.close();
    server.close();
    backendProc.kill();
    await new Promise((r) => setTimeout(r, 300));
    try {
      rmSync(dbPath, { force: true });
    } catch {}
  }
}

run().catch((err) => {
  console.error("FAIL:", err);
  process.exit(1);
});
