import assert from "node:assert/strict";
import { unlinkSync } from "node:fs";
import { dirname, resolve } from "node:path";
import test from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";

import { QueryClient } from "@tanstack/react-query";
import { buildSync } from "esbuild";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

const __dirname = dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = resolve(__dirname, "..");
const TMP_OUT = resolve(FRONTEND_ROOT, ".tmp-button-test.mjs");
const TMP_API_OUT = resolve(FRONTEND_ROOT, ".tmp-api-test.mjs");
const TMP_PW_OUT = resolve(FRONTEND_ROOT, ".tmp-pw-test.mjs");

async function loadButtonModule() {
  buildSync({
    entryPoints: [resolve(FRONTEND_ROOT, "src/components/ui/Button.tsx")],
    bundle: true,
    packages: "external",
    format: "esm",
    jsx: "automatic",
    target: "es2022",
    outfile: TMP_OUT,
  });
  return import(pathToFileURL(TMP_OUT).href);
}

async function loadApiModule() {
  buildSync({
    entryPoints: [resolve(FRONTEND_ROOT, "src/lib/api.ts")],
    bundle: true,
    packages: "external",
    format: "esm",
    target: "es2022",
    define: { "import.meta.env": "{}" },
    outfile: TMP_API_OUT,
  });
  return import(pathToFileURL(TMP_API_OUT).href);
}

async function loadPasswordStrengthModule() {
  buildSync({
    entryPoints: [resolve(FRONTEND_ROOT, "src/lib/passwordStrength.ts")],
    bundle: true,
    packages: "external",
    format: "esm",
    target: "es2022",
    outfile: TMP_PW_OUT,
  });
  return import(pathToFileURL(TMP_PW_OUT).href);
}

test.after(() => {
  for (const tmp of [TMP_OUT, TMP_API_OUT, TMP_PW_OUT]) {
    try {
      unlinkSync(tmp);
    } catch {}
  }
});

test("Button renders default, loading, disabled, and success states with stable label footprint", async () => {
  const { Button } = await loadButtonModule();

  const idleHtml = renderToStaticMarkup(
    React.createElement(Button, { variant: "primary" }, "Save Changes"),
  );
  assert.match(idleHtml, /Save Changes/);
  assert.doesNotMatch(idleHtml, /aria-busy="true"/);
  assert.doesNotMatch(idleHtml, /disabled=""/);

  const loadingHtml = renderToStaticMarkup(
    React.createElement(
      Button,
      { variant: "primary", loading: true, loadingText: "Saving..." },
      "Save Changes",
    ),
  );
  assert.match(loadingHtml, /aria-busy="true"/);
  assert.match(loadingHtml, /disabled=""/);
  assert.match(loadingHtml, /Saving\.\.\./);
  // Idle label remains in invisible span so button width does not jump
  assert.match(loadingHtml, /invisible/);
  assert.match(loadingHtml, /Save Changes/);

  const successHtml = renderToStaticMarkup(
    React.createElement(
      Button,
      { variant: "secondary", success: true, successText: "Saved" },
      "Save Changes",
    ),
  );
  assert.match(successHtml, /Saved/);
});

test("Button onClick handler blocks duplicate clicks while loading or disabled", async () => {
  const { Button } = await loadButtonModule();
  let calls = 0;
  const el = React.createElement(
    Button,
    {
      loading: true,
      onClick: () => {
        calls += 1;
      },
    },
    "Run Scan",
  );
  // Invoke the rendered <button> element's onClick guard directly
  const rendered = el.type.render(el.props, null);
  let prevented = false;
  rendered.props.onClick({
    preventDefault: () => {
      prevented = true;
    },
  });
  assert.equal(calls, 0);
  assert.equal(prevented, true);
});

test("Optimistic mutation pattern updates cache immediately and rolls back on error", async () => {
  const qc = new QueryClient();
  const key = ["findings", "list"];
  const initial = {
    total: 1,
    items: [{ id: "f-1", status: "open" }],
  };
  qc.setQueryData(key, initial);

  // Simulate onMutate optimistic update
  await qc.cancelQueries({ queryKey: key });
  const previous = qc.getQueryData(key);
  qc.setQueryData(key, (old) => ({
    ...old,
    items: old.items.map((item) => (item.id === "f-1" ? { ...item, status: "ignored" } : item)),
  }));

  assert.equal(qc.getQueryData(key).items[0].status, "ignored");

  // Simulate onError rollback when API fails
  qc.setQueryData(key, previous);
  assert.equal(qc.getQueryData(key).items[0].status, "open");
});

test("apiRequest proactively refreshes expiring session once and attaches X-CSRF-Token on mutations", async () => {
  const origDoc = globalThis.document;
  const origFetch = globalThis.fetch;
  globalThis.document = { cookie: "cg_csrf_token=csrf-secret-123" };

  const { apiRequest, recordSessionExpiry } = await loadApiModule();
  // Mark access session cookie as already expiring within skew window
  recordSessionExpiry(-5);

  const calls = [];
  globalThis.fetch = async (url, init = {}) => {
    const hdrs = new Headers(init.headers);
    calls.push({
      url: String(url),
      method: (init.method || "GET").toUpperCase(),
      credentials: init.credentials,
      csrf: hdrs.get("X-CSRF-Token"),
    });
    if (String(url).endsWith("/auth/refresh")) {
      await new Promise((r) => setTimeout(r, 15));
      return new Response(
        JSON.stringify({
          access_token: "cookie",
          refresh_token: "cookie",
          token_type: "bearer",
          expires_in: 900,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }
    return new Response(JSON.stringify({ ok: true }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  };

  try {
    const res = await Promise.all([
      apiRequest("/auth/me"),
      apiRequest("/accounts"),
      apiRequest("/findings"),
      apiRequest("/scans", { method: "POST", body: JSON.stringify({ aws_account_id: "1" }) }),
    ]);
    assert.equal(res.length, 4);
    const refreshCalls = calls.filter((c) => c.url.endsWith("/auth/refresh"));
    const apiCalls = calls.filter((c) => !c.url.endsWith("/auth/refresh"));
    assert.equal(refreshCalls.length, 1);
    assert.equal(refreshCalls[0].csrf, "csrf-secret-123");
    assert.equal(refreshCalls[0].credentials, "include");
    assert.equal(apiCalls.length, 4);
    for (const c of apiCalls) {
      assert.equal(c.credentials, "include");
    }
    const postCall = apiCalls.find((c) => c.method === "POST");
    assert.equal(postCall?.csrf, "csrf-secret-123");
  } finally {
    globalThis.fetch = origFetch;
    globalThis.document = origDoc;
  }
});

test("Password strength meter, email validation, and redirect sanitization enforce security boundaries", async () => {
  const { evaluatePasswordStrength, isValidEmailFormat, sanitizeRedirectTarget } =
    await loadPasswordStrengthModule();

  assert.equal(evaluatePasswordStrength("").score, 0);
  assert.equal(evaluatePasswordStrength("short").label, "Too short");
  assert.equal(evaluatePasswordStrength("abcdefghij").score, 1);
  assert.equal(evaluatePasswordStrength("Abcdefghij1").label, "Good");
  assert.equal(evaluatePasswordStrength("C0stGuard!2026Ultra").score, 4);
  assert.equal(evaluatePasswordStrength("C0stGuard!2026Ultra").label, "Strong");

  assert.equal(isValidEmailFormat("finops@company.com"), true);
  assert.equal(isValidEmailFormat("not-an-email"), false);
  assert.equal(isValidEmailFormat("bad @domain.com"), false);

  assert.equal(sanitizeRedirectTarget("/findings?status=open"), "/findings?status=open");
  assert.equal(sanitizeRedirectTarget("//evil.example/phish"), "/dashboard");
  assert.equal(sanitizeRedirectTarget("https://evil.example"), "/dashboard");
  assert.equal(sanitizeRedirectTarget(null), "/dashboard");
});

test("Toggletip and Tabs render accessible ARIA and modern HTML attributes", async () => {
  const tmpTip = resolve(FRONTEND_ROOT, ".tmp-tip-test.mjs");
  const tmpTabs = resolve(FRONTEND_ROOT, ".tmp-tabs-test.mjs");
  try {
    buildSync({
      entryPoints: [resolve(FRONTEND_ROOT, "src/components/Toggletip.tsx")],
      bundle: true,
      packages: "external",
      format: "esm",
      jsx: "automatic",
      target: "es2022",
      outfile: tmpTip,
    });
    buildSync({
      entryPoints: [resolve(FRONTEND_ROOT, "src/components/Tabs.tsx")],
      bundle: true,
      packages: "external",
      format: "esm",
      jsx: "automatic",
      target: "es2022",
      outfile: tmpTabs,
    });

    const { Toggletip } = await import(pathToFileURL(tmpTip).href);
    const { Tabs } = await import(pathToFileURL(tmpTabs).href);

    const tipHtml = renderToStaticMarkup(
      React.createElement(Toggletip, { label: "Pricing method" }, "AWS Price List estimates"),
    );
    assert.match(tipHtml, /popover="hint"/);
    assert.match(tipHtml, /role="tooltip"/);
    assert.match(tipHtml, /popovertargetaction="show"/);

    const tabsHtml = renderToStaticMarkup(
      React.createElement(Tabs, {
        label: "Sample tabs",
        activeTabId: "a",
        onChange: () => undefined,
        tabs: [
          { id: "a", label: "Overview", content: React.createElement("p", null, "First") },
          { id: "b", label: "Details", content: React.createElement("p", null, "Second") },
        ],
      }),
    );
    assert.match(tabsHtml, /role="tablist"/);
    assert.match(tabsHtml, /aria-selected="true"/);
    assert.match(tabsHtml, /aria-selected="false"/);
    assert.match(tabsHtml, /role="tabpanel"/);
    assert.match(tabsHtml, /hidden=""/);
  } finally {
    try { unlinkSync(tmpTip); } catch {}
    try { unlinkSync(tmpTabs); } catch {}
  }
});
