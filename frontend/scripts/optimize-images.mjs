import { existsSync, mkdirSync, readdirSync, unlinkSync } from "node:fs";
import { basename, extname, join } from "node:path";
import sharp from "sharp";

const FRONTEND_DIR = process.cwd();
const PHOTOS_DIR = join(FRONTEND_DIR, "public", "photos");
const SCREENS_DIR = join(FRONTEND_DIR, "public", "screenshots");

mkdirSync(PHOTOS_DIR, { recursive: true });
mkdirSync(SCREENS_DIR, { recursive: true });

// Remove any legacy unattributed photos
for (const name of [
  "hero-cloud-infrastructure.webp",
  "feature-analytics.webp",
  "feature-attribution.webp",
  "feature-security.webp",
  "feature-terminal.webp",
  "waste-compute.webp",
  "waste-network.webp",
  "waste-storage.webp",
  "workflow-ops.webp",
]) {
  const p = join(PHOTOS_DIR, name);
  if (existsSync(p)) unlinkSync(p);
}

// 1. Optimize licensed CERN data center photo if passed via --photo=<path> or present in scratch
const photoArg = process.argv.find((a) => a.startsWith("--photo="))?.slice(8);
if (photoArg && existsSync(photoArg)) {
  const meta = await sharp(photoArg).metadata();
  const stats = await sharp(photoArg).stats();
  console.log(
    `Photo source ${meta.width}x${meta.height}, dominant rgb(${stats.dominant.r},${stats.dominant.g},${stats.dominant.b})`,
  );
  for (const width of [800, 1600]) {
    const height = Math.round((width * (meta.height || 3719)) / (meta.width || 5579));
    await sharp(photoArg)
      .resize(width, height, { fit: "cover" })
      .modulate({ brightness: 0.62, saturation: 0.55 })
      .webp({ quality: 78, effort: 5 })
      .toFile(join(PHOTOS_DIR, `datacenter-aisle-${width}.webp`));
    await sharp(photoArg)
      .resize(width, height, { fit: "cover" })
      .modulate({ brightness: 0.62, saturation: 0.55 })
      .avif({ quality: 58, effort: 5 })
      .toFile(join(PHOTOS_DIR, `datacenter-aisle-${width}.avif`));
    console.log(`Wrote datacenter-aisle-${width}.{webp,avif} (${width}x${height})`);
  }
}

// 2. Optimize any raw PNG screenshots in public/screenshots into WebP + AVIF responsive pairs
if (existsSync(SCREENS_DIR)) {
  const pngs = readdirSync(SCREENS_DIR).filter((f) => extname(f).toLowerCase() === ".png");
  for (const file of pngs) {
    const src = join(SCREENS_DIR, file);
    const stem = basename(file, ".png");
    const meta = await sharp(src).metadata();
    const w = meta.width || 1280;
    for (const targetW of [800, 1440]) {
      const resizeW = Math.min(w, targetW);
      await sharp(src)
        .resize(resizeW)
        .webp({ quality: 86, effort: 5 })
        .toFile(join(SCREENS_DIR, `${stem}-${targetW}.webp`));
      await sharp(src)
        .resize(resizeW)
        .avif({ quality: 68, effort: 5 })
        .toFile(join(SCREENS_DIR, `${stem}-${targetW}.avif`));
    }
    // Also generate a clean single .webp for og/docs
    await sharp(src).webp({ quality: 88, effort: 5 }).toFile(join(SCREENS_DIR, `${stem}.webp`));
    console.log(`Optimized screenshot ${stem} -> webp/avif`);
  }
}
