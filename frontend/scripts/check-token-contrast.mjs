import { readFileSync } from "node:fs";
import { join } from "node:path";

const CSS_PATH = join(process.cwd(), "src", "index.css");
const css = readFileSync(CSS_PATH, "utf8");

function parseTokens(selectorRegex, label) {
  const match = css.match(selectorRegex);
  if (!match) {
    console.error(`ERROR: Could not find ${label} block in src/index.css`);
    process.exit(1);
  }
  const map = {};
  const varRe = /--([a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})\b/g;
  let m;
  while ((m = varRe.exec(match[1])) !== null) {
    map[m[1]] = m[2].toLowerCase();
  }
  return map;
}

function srgbToLin(c) {
  const s = c / 255;
  return s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
}

function relLuminance(hex) {
  const clean = hex.replace("#", "");
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return 0.2126 * srgbToLin(r) + 0.7152 * srgbToLin(g) + 0.0722 * srgbToLin(b);
}

function contrastRatio(hexA, hexB) {
  const la = relLuminance(hexA);
  const lb = relLuminance(hexB);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

const checks = [
  ["foreground", "background", 4.5, "Body text on background"],
  ["card-foreground", "card", 4.5, "Card text on card"],
  ["popover-foreground", "popover", 4.5, "Popover text on popover"],
  ["muted-foreground", "background", 4.5, "Muted text on background"],
  ["muted-foreground", "card", 4.5, "Muted text on card"],
  ["muted-foreground", "muted", 4.5, "Muted text on muted surface"],
  ["primary-foreground", "primary", 4.5, "Text on primary button"],
  ["primary", "card", 4.5, "Primary link/metric on card"],
  ["secondary-foreground", "secondary", 4.5, "Text on secondary control"],
  ["mint-foreground", "mint", 4.5, "Ink on Mint Signal highlight"],
  ["accent-foreground", "accent", 4.5, "Accent label on accent wash"],
  ["destructive-foreground", "destructive", 4.5, "Text on destructive control"],
  ["destructive", "card", 4.5, "Destructive label/icon on card"],
  ["destructive", "muted", 4.5, "Destructive pill text on muted badge"],
  ["warning-foreground", "warning", 4.5, "Text on warning pill"],
  ["warning", "card", 4.5, "Warning label/icon on card"],
  ["warning", "muted", 4.5, "Warning pill text on muted badge"],
  ["sidebar-foreground", "sidebar", 4.5, "Sidebar nav text on sidebar"],
  ["sidebar-primary", "sidebar", 4.5, "Active sidebar highlight"],
  ["sidebar-accent-foreground", "sidebar-accent", 4.5, "Sidebar accent label"],
  ["input", "card", 3.0, "Input & interactive boundary on card (WCAG 1.4.11)"],
  ["input", "background", 3.0, "Input boundary on background (WCAG 1.4.11)"],
  ["ring", "card", 3.0, "Focus ring on card (WCAG 1.4.11)"],
  ["chart-1", "card", 3.0, "Chart 1 series on card"],
  ["chart-2", "card", 3.0, "Chart 2 series on card"],
  ["chart-3", "card", 3.0, "Chart 3 series on card"],
  ["chart-4", "card", 3.0, "Chart 4 series on card"],
  ["chart-5", "card", 3.0, "Chart 5 series on card"],
];

const themes = [
  { name: "Dark (:root)", tokens: parseTokens(/:root\s*\{([\s\S]*?)\n\}/, ":root") },
  {
    name: 'Light (:root[data-theme="light"])',
    tokens: parseTokens(/:root\[data-theme="light"\]\s*\{([\s\S]*?)\n\}/, ':root[data-theme="light"]'),
  },
];

let failed = false;
for (const { name, tokens } of themes) {
  console.log(`\nMint Signal Token Contrast Audit — ${name}:`);
  for (const [fgKey, bgKey, minRatio, desc] of checks) {
    const fg = tokens[fgKey];
    const bg = tokens[bgKey];
    if (!fg || !bg) {
      console.error(`MISSING TOKEN in ${name}: --${fgKey}=${fg} or --${bgKey}=${bg}`);
      failed = true;
      continue;
    }
    const ratio = contrastRatio(fg, bg);
    const ok = ratio >= minRatio;
    if (!ok) failed = true;
    console.log(
      `  ${ok ? "PASS" : "FAIL"}  ${ratio.toFixed(2).padStart(5)}:1 (min ${minRatio}:1)  --${fgKey} (${fg}) on --${bgKey} (${bg})  [${desc}]`,
    );
  }
}

if (failed) {
  process.exit(1);
}
console.log(`\nPASS: All ${checks.length * themes.length} semantic token pairs across ${themes.length} themes satisfy WCAG AA thresholds.`);
