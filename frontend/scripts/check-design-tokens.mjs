import { readdirSync, readFileSync, statSync } from "node:fs";
import { extname, join, relative } from "node:path";

const SRC_DIR = join(process.cwd(), "src");
const TOKEN_SOURCE_FILE = join(SRC_DIR, "index.css");

const ALLOWED_EXTS = new Set([".ts", ".tsx", ".css"]);

// Raw color literals (hex, rgb/a, hsl/a, oklch/oklab) forbidden outside src/index.css
const RAW_COLOR_RE =
  /(#[0-9a-fA-F]{3,8}\b|\brgba?\s*\(|\bhsla?\s*\(|\boklch\s*\(|\boklab\s*\()/g;

// Non-token Tailwind palette classes forbidden outside src/index.css
const FORBIDDEN_TW_CLASS_RE =
  /\b(?:bg|text|border|ring|accent|stroke|fill|from|via|to|divide|decoration|outline)-(?:white|black|slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)(?:-\d{2,3})?(?:\/\d{1,3})?\b/g;

function walk(dir, out = []) {
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    const st = statSync(full);
    if (st.isDirectory()) {
      walk(full, out);
    } else if (ALLOWED_EXTS.has(extname(entry))) {
      out.push(full);
    }
  }
  return out;
}

const files = walk(SRC_DIR);
const violations = [];

for (const file of files) {
  if (file === TOKEN_SOURCE_FILE) continue;
  const rel = relative(process.cwd(), file);
  const content = readFileSync(file, "utf8");
  const lines = content.split(/\r?\n/);

  lines.forEach((line, idx) => {
    // Strip URL fragments in href="#section" before scanning for #hex
    const stripped = line.replace(/(?:href|to)="[^"]*#[^"]*"/g, "");
    let m;
    RAW_COLOR_RE.lastIndex = 0;
    while ((m = RAW_COLOR_RE.exec(stripped)) !== null) {
      // Allow SVG url(#id) or SVG clipPath id references not matching #hex? Already excluded unless 3-8 hex chars;
      // explicitly ignore url(#...) IDs!
      const before = stripped.slice(Math.max(0, m.index - 4), m.index);
      if (before.endsWith("url(")) continue;
      violations.push(`${rel}:${idx + 1} raw color literal "${m[0]}"`);
    }

    FORBIDDEN_TW_CLASS_RE.lastIndex = 0;
    while ((m = FORBIDDEN_TW_CLASS_RE.exec(line)) !== null) {
      violations.push(`${rel}:${idx + 1} non-token Tailwind class "${m[0]}"`);
    }
  });
}

if (violations.length > 0) {
  console.error("FAIL: Hard-coded colors or non-token Tailwind classes found outside src/index.css:");
  for (const v of violations) {
    console.error(`  ${v}`);
  }
  process.exit(1);
}

console.log(`PASS: Zero hard-coded colors or non-token palette classes across ${files.length - 1} source files.`);
