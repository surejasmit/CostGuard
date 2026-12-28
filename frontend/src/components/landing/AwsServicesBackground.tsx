import { useEffect, useRef } from "react";
import {
  AWS_ICON_PATHS,
  AWS_SERVICES,
  type AwsServiceItem,
} from "@/content/awsServices";

interface LaneSlot {
  service: AwsServiceItem;
  startDist: number;
  width: number;
}

interface LaneGeometry {
  laneIndex: number;
  normalOffset: number;
  sEnter: number;
  sExit: number;
  visibleSpan: number;
  loopLength: number;
  waveAmp: number;
  waveFreq: number;
  wavePhase: number;
  slots: LaneSlot[];
  poolIndices: number[];
}

interface SceneGeometry {
  vw: number;
  vh: number;
  isMobile: boolean;
  cosTheta: number;
  sinTheta: number;
  baseTiltDeg: number;
  speedPxPerSec: number;
  lanes: LaneGeometry[];
}

interface PooledBoxNode {
  root: HTMLDivElement;
  badge: HTMLSpanElement;
  path: SVGPathElement;
  label: HTMLSpanElement;
  assignedServiceName: string;
}

const SVG_NS = "http://www.w3.org/2000/svg";
const SPEED_DESKTOP_PX_PER_SEC = 38;
const SPEED_MOBILE_PX_PER_SEC = 30;
const MAX_TILT_DEG = 11.5;

function estimateBoxWidth(name: string, isMobile: boolean): number {
  const charWidth = isMobile ? 6.6 : 7.4;
  // Account for 20px (16px mobile) AWS service icon badge + gap + horizontal padding.
  const iconAndPadding = isMobile ? 48 : 58;
  return Math.round(name.length * charWidth + iconAndPadding);
}

function buildSceneGeometry(vw: number, vh: number): SceneGeometry {
  const isMobile = vw < 640;
  const isTablet = vw >= 640 && vw < 1024;
  const laneCount = isMobile ? 5 : isTablet ? 6 : 7;

  // Direction vector u = (-cosTheta, sinTheta): flows from upper-right toward lower-left.
  const thetaDeg = isMobile ? 30 : 23;
  const thetaRad = (thetaDeg * Math.PI) / 180;
  const cosTheta = Math.cos(thetaRad);
  const sinTheta = Math.sin(thetaRad);

  // Normal vector n = (sinTheta, cosTheta) spans from top-left (0,0) to bottom-right (vw,vh).
  const pMax = vw * sinTheta + vh * cosTheta;
  const edgePad = isMobile ? 16 : 24;
  const usableP = Math.max(120, pMax - edgePad * 2);
  const laneStep = usableP / Math.max(1, laneCount - 1);

  const waveAmp = Math.min(isMobile ? 16 : 24, laneStep * 0.24);
  const offscreenMargin = isMobile ? 210 : 280;
  const slotGap = isMobile ? 32 : 44;

  // Partition all AWS_SERVICES across all lanes so every service appears.
  const laneBuckets: AwsServiceItem[][] = Array.from({ length: laneCount }, () => []);
  AWS_SERVICES.forEach((service, idx) => {
    laneBuckets[idx % laneCount].push(service);
  });

  const lanes: LaneGeometry[] = [];
  for (let i = 0; i < laneCount; i += 1) {
    const p = edgePad + i * laneStep;

    // Intersect P(s) = s * u + p * n with padded viewport [-M, vw+M] x [-M, vh+M]
    const sXMin = (p * sinTheta - (vw + offscreenMargin)) / cosTheta;
    const sXMax = (p * sinTheta + offscreenMargin) / cosTheta;
    const sYMin = (-offscreenMargin - p * cosTheta) / sinTheta;
    const sYMax = (vh + offscreenMargin - p * cosTheta) / sinTheta;

    const sEnter = Math.max(sXMin, sYMin);
    const sExit = Math.min(sXMax, sYMax);
    const visibleSpan = Math.max(400, sExit - sEnter);

    const services = laneBuckets[i];
    const slots: LaneSlot[] = [];
    let cursor = 0;
    for (const service of services) {
      const width = estimateBoxWidth(service.name, isMobile);
      slots.push({ service, startDist: cursor, width });
      cursor += width + slotGap;
    }

    // Ensure loop circumference strictly exceeds visibleSpan so wrapping occurs off-screen.
    let loopLength = cursor;
    if (loopLength < visibleSpan + slotGap * 2) {
      const extraScale = (visibleSpan + slotGap * 2) / Math.max(1, loopLength);
      let scaledCursor = 0;
      for (const slot of slots) {
        slot.startDist = scaledCursor;
        scaledCursor += (slot.width + slotGap) * extraScale;
      }
      loopLength = scaledCursor;
    }

    // Stagger initial lane phase so adjacent lanes look organic and non-uniform.
    const initialShift = ((i * 0.37) % 1) * loopLength;
    for (const slot of slots) {
      slot.startDist = (slot.startDist + initialShift) % loopLength;
    }

    const wavePeriod = Math.max(760, visibleSpan * 0.92);
    lanes.push({
      laneIndex: i,
      normalOffset: p,
      sEnter,
      sExit,
      visibleSpan,
      loopLength,
      waveAmp,
      waveFreq: (Math.PI * 2) / wavePeriod,
      wavePhase: i * 0.85,
      slots,
      poolIndices: [],
    });
  }

  return {
    vw,
    vh,
    isMobile,
    cosTheta,
    sinTheta,
    baseTiltDeg: isMobile ? -8 : -7,
    speedPxPerSec: isMobile ? SPEED_MOBILE_PX_PER_SEC : SPEED_DESKTOP_PX_PER_SEC,
    lanes,
  };
}

function evaluateLanePosition(
  scene: SceneGeometry,
  lane: LaneGeometry,
  localDist: number,
): { x: number; y: number; tiltDeg: number } {
  const s = lane.sEnter + localDist;
  const waveOffset = lane.waveAmp * Math.sin(s * lane.waveFreq + lane.wavePhase);
  const dWaveDs = lane.waveAmp * lane.waveFreq * Math.cos(s * lane.waveFreq + lane.wavePhase);

  const p = lane.normalOffset + waveOffset;
  const x = -s * scene.cosTheta + p * scene.sinTheta;
  const y = s * scene.sinTheta + p * scene.cosTheta;

  // Bounded gentle tilt aligned with S-wave slope (capped within +/-11.5deg).
  const waveSlopeDeg = (Math.atan(dWaveDs) * 180) / Math.PI;
  const rawTilt = scene.baseTiltDeg - waveSlopeDeg;
  const tiltDeg = Math.max(-MAX_TILT_DEG, Math.min(MAX_TILT_DEG, rawTilt));

  return { x, y, tiltDeg };
}

function createPooledBoxNode(): PooledBoxNode {
  const root = document.createElement("div");
  root.className = "cg-aws-box";
  root.style.opacity = "0";
  root.style.transform = "translate3d(-9999px, -9999px, 0)";

  const badge = document.createElement("span");
  badge.className = "cg-aws-badge";

  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 64 64");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "cg-aws-svg");

  const path = document.createElementNS(SVG_NS, "path");
  path.setAttribute("fill", "currentColor");
  svg.appendChild(path);
  badge.appendChild(svg);

  const label = document.createElement("span");
  label.className = "cg-aws-label";

  root.appendChild(badge);
  root.appendChild(label);

  return {
    root,
    badge,
    path,
    label,
    assignedServiceName: "",
  };
}

/**
 * Fixed, curved AWS service logo + label background rendered exclusively on the landing page.
 * Uses a single requestAnimationFrame loop with translate3d and only updates boxes
 * currently intersecting or near the viewport.
 */
export function AwsServicesBackground() {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container || typeof window === "undefined") return;

    const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    let reduceMotion = motionQuery.matches;
    let rafId = 0;
    let resizeRafId = 0;
    let startTimeMs: number | null = null;
    let scene: SceneGeometry | null = null;
    let boxPool: PooledBoxNode[] = [];

    const createPool = (nextScene: SceneGeometry) => {
      container.replaceChildren();
      boxPool = [];
      const fragment = document.createDocumentFragment();

      for (const lane of nextScene.lanes) {
        const minSlot = Math.min(...lane.slots.map((s) => s.width + 24));
        const poolSize = Math.min(
          lane.slots.length,
          Math.ceil(lane.visibleSpan / Math.max(85, minSlot)) + 2,
        );
        lane.poolIndices = [];
        for (let k = 0; k < poolSize; k += 1) {
          const node = createPooledBoxNode();
          fragment.appendChild(node.root);
          lane.poolIndices.push(boxPool.length);
          boxPool.push(node);
        }
      }

      container.appendChild(fragment);
    };

    const renderFrame = (elapsedSec: number) => {
      if (!scene) return;
      const travel = reduceMotion ? 0 : elapsedSec * scene.speedPxPerSec;

      for (const lane of scene.lanes) {
        let poolCursor = 0;
        const poolLen = lane.poolIndices.length;

        for (let i = 0; i < lane.slots.length; i += 1) {
          const slot = lane.slots[i];
          const localDist = (slot.startDist + travel) % lane.loopLength;

          if (localDist >= 0 && localDist <= lane.visibleSpan && poolCursor < poolLen) {
            const boxIdx = lane.poolIndices[poolCursor++];
            const node = boxPool[boxIdx];
            if (node.assignedServiceName !== slot.service.name) {
              node.assignedServiceName = slot.service.name;
              node.badge.dataset.cat = slot.service.category;
              node.path.setAttribute("d", AWS_ICON_PATHS[slot.service.icon]);
              node.label.textContent = slot.service.name;
            }
            const { x, y, tiltDeg } = evaluateLanePosition(scene, lane, localDist);
            node.root.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0) translate(-50%, -50%) rotate(${tiltDeg.toFixed(2)}deg)`;
            node.root.style.opacity = "";
          }
        }

        while (poolCursor < poolLen) {
          const boxIdx = lane.poolIndices[poolCursor++];
          boxPool[boxIdx].root.style.opacity = "0";
        }
      }
    };

    const tick = (nowMs: number) => {
      if (startTimeMs === null) startTimeMs = nowMs;
      const elapsedSec = (nowMs - startTimeMs) / 1000;
      renderFrame(elapsedSec);
      if (!reduceMotion) {
        rafId = window.requestAnimationFrame(tick);
      }
    };

    const rebuild = () => {
      const rect = container.getBoundingClientRect();
      const vw = Math.max(Math.round(rect.width), window.innerWidth || 320);
      const vh = Math.max(Math.round(rect.height), 420);
      scene = buildSceneGeometry(vw, vh);
      createPool(scene);
      const elapsedSec = startTimeMs === null ? 0 : (performance.now() - startTimeMs) / 1000;
      renderFrame(elapsedSec);
    };

    const scheduleRebuild = () => {
      if (resizeRafId) window.cancelAnimationFrame(resizeRafId);
      resizeRafId = window.requestAnimationFrame(() => {
        resizeRafId = 0;
        rebuild();
      });
    };

    const handleMotionChange = (e: MediaQueryListEvent) => {
      reduceMotion = e.matches;
      if (rafId) {
        window.cancelAnimationFrame(rafId);
        rafId = 0;
      }
      if (reduceMotion) {
        renderFrame(0);
      } else {
        startTimeMs = performance.now();
        rafId = window.requestAnimationFrame(tick);
      }
    };

    rebuild();
    if (!reduceMotion) {
      rafId = window.requestAnimationFrame(tick);
    }

    const resizeObserver =
      typeof ResizeObserver !== "undefined" ? new ResizeObserver(scheduleRebuild) : null;
    resizeObserver?.observe(container);
    window.addEventListener("resize", scheduleRebuild, { passive: true });
    motionQuery.addEventListener("change", handleMotionChange);

    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
      if (resizeRafId) window.cancelAnimationFrame(resizeRafId);
      resizeObserver?.disconnect();
      window.removeEventListener("resize", scheduleRebuild);
      motionQuery.removeEventListener("change", handleMotionChange);
      container.replaceChildren();
    };
  }, []);

  return <div ref={containerRef} className="cg-aws-bg" aria-hidden="true" />;
}
