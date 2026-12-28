import assert from "node:assert/strict";
import { readFileSync, unlinkSync } from "node:fs";
import { dirname, resolve } from "node:path";
import test from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";

import { build } from "esbuild";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";

const __dirname = dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = resolve(__dirname, "..");
const TMP_PARALLAX_OUT = resolve(FRONTEND_ROOT, ".tmp-parallax-test.mjs");
const TMP_LANDING_OUT = resolve(FRONTEND_ROOT, ".tmp-landing-test.mjs");

const aliasPlugin = {
  name: "at-alias",
  setup(build) {
    build.onResolve({ filter: /^@\// }, (args) => {
      const sub = args.path.slice(2);
      if (sub.endsWith(".css")) {
        return { path: resolve(FRONTEND_ROOT, "src", sub), external: false };
      }
      for (const ext of [".tsx", ".ts", ".js"]) {
        const candidate = resolve(FRONTEND_ROOT, "src", `${sub}${ext}`);
        try {
          readFileSync(candidate);
          return { path: candidate };
        } catch {}
      }
      return null;
    });
  },
};

async function loadParallaxModule() {
  await build({
    entryPoints: [resolve(FRONTEND_ROOT, "src/components/ui/parallax-scrolling.tsx")],
    bundle: true,
    packages: "external",
    plugins: [aliasPlugin],
    loader: { ".css": "empty" },
    format: "esm",
    jsx: "automatic",
    target: "es2022",
    outfile: TMP_PARALLAX_OUT,
  });
  return import(pathToFileURL(TMP_PARALLAX_OUT).href);
}

async function loadLandingModule() {
  await build({
    entryPoints: [resolve(FRONTEND_ROOT, "src/pages/LandingPage.tsx")],
    bundle: true,
    packages: "external",
    plugins: [aliasPlugin],
    loader: { ".css": "empty" },
    format: "esm",
    jsx: "automatic",
    target: "es2022",
    outfile: TMP_LANDING_OUT,
  });
  return import(pathToFileURL(TMP_LANDING_OUT).href);
}

test.after(() => {
  for (const tmp of [TMP_PARALLAX_OUT, TMP_LANDING_OUT]) {
    try {
      unlinkSync(tmp);
    } catch {}
  }
});

function createSpyDeps(conditionOverrides = { desktop: true }) {
  const tickerFns = new Set();
  const timelines = [];
  const ctxReverts = [];
  const mmReverts = [];
  const lenisInstances = [];
  let killedAll = false;

  const mockLayer1 = { dataset: { parallaxLayer: "1" } };
  const mockLayer2 = { dataset: { parallaxLayer: "2" } };
  const mockLayer3 = { dataset: { parallaxLayer: "3" } };
  const mockLayer4 = { dataset: { parallaxLayer: "4" } };

  const querySelectorAll = (sel) => {
    if (sel === ".parallax__word") return [{}, {}];
    if (sel === '[data-parallax-layer="1"]') return [mockLayer1];
    if (sel === '[data-parallax-layer="2"]') return [mockLayer2];
    if (sel === '[data-parallax-layer="3"]') return [mockLayer3];
    if (sel === '[data-parallax-layer="4"]') return [mockLayer4];
    return [];
  };

  const gsap = {
    registerPlugin: () => {},
    context: (fn) => {
      fn();
      const ctxObj = {
        reverted: false,
        revert() {
          this.reverted = true;
        },
      };
      ctxReverts.push(ctxObj);
      return ctxObj;
    },
    matchMedia: () => {
      const mmObj = {
        reverted: false,
        add(_queries, cb) {
          cb({ conditions: conditionOverrides });
        },
        revert() {
          this.reverted = true;
        },
      };
      mmReverts.push(mmObj);
      return mmObj;
    },
    from: () => {},
    timeline: (vars) => {
      const tweens = [];
      const tl = {
        vars,
        tweens,
        to(targets, toVars, pos) {
          tweens.push({ targets, toVars, pos });
          return tl;
        },
      };
      timelines.push(tl);
      return tl;
    },
    ticker: {
      add(fn) {
        tickerFns.add(fn);
      },
      remove(fn) {
        tickerFns.delete(fn);
      },
      lagSmoothing() {},
    },
  };

  const ScrollTrigger = {
    update: () => {},
    killAll: () => {
      killedAll = true;
    },
  };

  class LenisMock {
    constructor() {
      this.destroyed = false;
      this.listeners = [];
      lenisInstances.push(this);
    }
    on(event, cb) {
      this.listeners.push({ event, cb });
    }
    raf() {}
    destroy() {
      this.destroyed = true;
    }
  }

  return {
    deps: { gsap, ScrollTrigger, Lenis: LenisMock },
    rootEl: { querySelectorAll },
    triggerEl: { querySelectorAll },
    getState: () => ({
      activeTickers: tickerFns.size,
      timelines,
      ctxReverts,
      mmReverts,
      lenisInstances,
      killedAll,
    }),
  };
}

test("StrictMode double mount/unmount leaves zero leaked ScrollTriggers, ticker callbacks, or Lenis instances", async () => {
  const { setupParallaxController } = await loadParallaxModule();
  const spy = createSpyDeps({ desktop: true });

  // StrictMode cycle 1
  const cleanup1 = setupParallaxController({
    deps: spy.deps,
    rootEl: spy.rootEl,
    triggerEl: spy.triggerEl,
    enableSmoothScroll: true,
    isTouchDevice: false,
    prefersReducedMotion: false,
  });
  assert.equal(spy.getState().activeTickers, 1);
  assert.equal(spy.getState().lenisInstances.length, 1);
  cleanup1();
  assert.equal(spy.getState().activeTickers, 0);
  assert.equal(spy.getState().lenisInstances[0].destroyed, true);
  assert.equal(spy.getState().ctxReverts[0].reverted, true);
  assert.equal(spy.getState().mmReverts[0].reverted, true);

  // StrictMode cycle 2
  const cleanup2 = setupParallaxController({
    deps: spy.deps,
    rootEl: spy.rootEl,
    triggerEl: spy.triggerEl,
    enableSmoothScroll: true,
    isTouchDevice: false,
    prefersReducedMotion: false,
  });
  assert.equal(spy.getState().activeTickers, 1);
  cleanup2();
  assert.equal(spy.getState().activeTickers, 0);
  assert.equal(spy.getState().lenisInstances[1].destroyed, true);
  assert.equal(spy.getState().killedAll, false, "Must never call global ScrollTrigger.killAll()");
});

test("Reduced-motion fallback skips ScrollTrigger timelines, ticker callbacks, and Lenis", async () => {
  const { setupParallaxController } = await loadParallaxModule();
  const spy = createSpyDeps({ reduceMotion: true });

  const cleanup = setupParallaxController({
    deps: spy.deps,
    rootEl: spy.rootEl,
    triggerEl: spy.triggerEl,
    prefersReducedMotion: true,
  });

  const state = spy.getState();
  assert.equal(state.timelines.length, 0);
  assert.equal(state.lenisInstances.length, 0);
  assert.equal(state.activeTickers, 0);
  cleanup();
  assert.equal(state.mmReverts[0].reverted, true);
});

test("Touch device and low-power mode disable Lenis while tablet scales layer speeds", async () => {
  const { setupParallaxController } = await loadParallaxModule();
  const tabletSpy = createSpyDeps({ tablet: true });

  const cleanup = setupParallaxController({
    deps: tabletSpy.deps,
    rootEl: tabletSpy.rootEl,
    triggerEl: tabletSpy.triggerEl,
    layerSpeeds: { far: 60, mid: 40, title: 20, near: 10 },
    isTouchDevice: true,
    lowPowerDevice: true,
  });

  const state = tabletSpy.getState();
  assert.equal(state.lenisInstances.length, 0, "Touch/low-power must skip Lenis");
  assert.equal(state.timelines.length, 1);
  // Tablet uses 0.55 scale factor -> far = 60 * 0.55 = 33
  assert.equal(Math.round(state.timelines[0].tweens[0].toVars.yPercent), 33);
  cleanup();
});

test("ParallaxScrolling keeps decorative SVG layers aria-hidden and renders clickable CTAs without Osmo branding", async () => {
  const { ParallaxScrolling } = await loadParallaxModule();
  const html = renderToStaticMarkup(
    React.createElement(
      MemoryRouter,
      null,
      React.createElement(ParallaxScrolling, {
        onPrimaryCtaClick: () => {},
        onSecondaryCtaClick: () => {},
      }),
    ),
  );

  assert.match(html, /class="parallax__layers" aria-hidden="true"/);
  assert.match(html, /Start for free/);
  assert.match(html, /See how it works/);
  assert.match(html, /<button type="button" class="parallax__primary-cta">/);
  assert.match(html, /Illustrative example/);
  assert.doesNotMatch(html, /Osmo/i);
});

test("LandingPage renders semantic H1, all sections, accessible sliders, <details> FAQ, scanner coverage table, and AWS disclaimer", async () => {
  const { LandingPage } = await loadLandingModule();
  const html = renderToStaticMarkup(
    React.createElement(MemoryRouter, null, React.createElement(LandingPage)),
  );

  const h1Matches = html.match(/<h1\b/g) || [];
  assert.equal(h1Matches.length, 1, "LandingPage must expose exactly one H1");
  assert.match(html, /href="#main-content"/);
  assert.match(html, /id="waste-overview"/);
  assert.match(html, /id="how-it-works"/);
  assert.match(html, /id="features"/);
  assert.match(html, /id="security"/);
  assert.match(html, /id="pricing"/);
  assert.match(html, /id="faq"/);
  assert.match(html, /<details class="cg-faq-item">/);
  assert.match(html, /type="range"/);
  assert.match(html, /EBS Volumes/);
  assert.doesNotMatch(html, /cg-marquee/);
  assert.match(html, /class="cg-aws-bg" aria-hidden="true"/);
  assert.doesNotMatch(html, /<img\b/i, "LandingPage must not render decorative <img> tags");
  assert.match(
    html,
    /AWS and Amazon Web Services are trademarks of Amazon\.com, Inc\. or its affiliates\. Cloudora by SaveYourCred is an independent product and is not affiliated with or endorsed by Amazon\./,
  );
});
