import { ArrowRight } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  ParallaxFarSky,
  ParallaxMidClouds,
  ParallaxNearForeground,
} from "@/components/landing/ParallaxLayers";
import { ProductScreenshot } from "@/components/ProductScreenshot";
import "@/styles/landing.css";

export interface ParallaxLayerSpeeds {
  far?: number;
  mid?: number;
  title?: number;
  near?: number;
}

export interface ParallaxScrollingProps {
  titlePrefix?: string;
  titleHighlight?: string;
  subtitle?: string;
  primaryCtaLabel?: string;
  primaryCtaTo?: string;
  onPrimaryCtaClick?: () => void;
  secondaryCtaLabel?: string;
  secondaryCtaHref?: string;
  onSecondaryCtaClick?: () => void;
  exampleFootnote?: string;
  layerSpeeds?: ParallaxLayerSpeeds;
  enableSmoothScroll?: boolean;
  children?: ReactNode;
}

export interface ParallaxDeps {
  gsap: {
    registerPlugin: (...args: unknown[]) => void;
    context: (fn: () => void, scope?: Element | object) => { revert: () => void };
    matchMedia: () => {
      add: (
        queries: Record<string, string>,
        callback: (ctx: { conditions?: Record<string, boolean> }) => void,
      ) => void;
      revert: () => void;
    };
    from: (targets: Element[] | NodeListOf<Element>, vars: Record<string, unknown>) => unknown;
    timeline: (vars?: Record<string, unknown>) => {
      to: (
        targets: NodeListOf<Element> | Element[],
        vars: Record<string, unknown>,
        position?: number,
      ) => unknown;
    };
    ticker: {
      add: (fn: (time: number) => void) => void;
      remove: (fn: (time: number) => void) => void;
      lagSmoothing: (threshold: number) => void;
    };
  };
  ScrollTrigger: {
    update: () => void;
  };
  Lenis: new () => {
    on: (event: string, cb: () => void) => void;
    raf: (time: number) => void;
    destroy: () => void;
  };
}

export function setupParallaxController({
  deps,
  rootEl,
  triggerEl,
  layerSpeeds,
  enableSmoothScroll = true,
  isTouchDevice = false,
  prefersReducedMotion = false,
  lowPowerDevice = false,
}: {
  deps: ParallaxDeps;
  rootEl: HTMLElement;
  triggerEl: HTMLElement | null;
  layerSpeeds?: ParallaxLayerSpeeds;
  enableSmoothScroll?: boolean;
  isTouchDevice?: boolean;
  prefersReducedMotion?: boolean;
  lowPowerDevice?: boolean;
}): () => void {
  const { gsap, ScrollTrigger, Lenis } = deps;
  gsap.registerPlugin(ScrollTrigger);

  const speeds = {
    far: layerSpeeds?.far ?? 40,
    mid: layerSpeeds?.mid ?? 24,
    title: layerSpeeds?.title ?? 12,
    near: layerSpeeds?.near ?? 6,
  };

  let scopedCtx: { revert: () => void } | null = null;
  const mm = gsap.matchMedia();

  mm.add(
    {
      reduceMotion: "(prefers-reduced-motion: reduce)",
      desktop: "(prefers-reduced-motion: no-preference) and (min-width: 1024px)",
      tablet: "(prefers-reduced-motion: no-preference) and (min-width: 768px) and (max-width: 1023px)",
      mobile: "(prefers-reduced-motion: no-preference) and (max-width: 767px)",
    },
    (context) => {
      const cond = context.conditions ?? {};
      if (cond.reduceMotion || prefersReducedMotion) {
        return;
      }

      const scaleFactor = cond.desktop ? 1 : cond.tablet ? 0.55 : 0.25;
      scopedCtx = gsap.context(() => {
        if (triggerEl) {
          const tl = gsap.timeline({
            scrollTrigger: {
              trigger: triggerEl,
              start: "0% 0%",
              end: "100% 0%",
              scrub: 0,
            },
          });

          const layers = [
            { layer: "1", yPercent: speeds.far * scaleFactor },
            { layer: "2", yPercent: speeds.mid * scaleFactor },
            { layer: "3", yPercent: speeds.title * scaleFactor * 0.4 },
            { layer: "4", yPercent: speeds.near * scaleFactor },
          ];

          for (const item of layers) {
            const targets = triggerEl.querySelectorAll(`[data-parallax-layer="${item.layer}"]`);
            if (targets.length > 0) {
              tl.to(targets, { yPercent: item.yPercent, ease: "none" }, 0);
            }
          }
        }
      }, rootEl);
    },
  );

  let lenisInstance: InstanceType<ParallaxDeps["Lenis"]> | null = null;
  let tickCallback: ((time: number) => void) | null = null;

  if (enableSmoothScroll && !isTouchDevice && !prefersReducedMotion && !lowPowerDevice) {
    lenisInstance = new Lenis();
    lenisInstance.on("scroll", ScrollTrigger.update);
    tickCallback = (time: number) => {
      lenisInstance?.raf(time * 1000);
    };
    gsap.ticker.add(tickCallback);
    gsap.ticker.lagSmoothing(0);
  }

  return () => {
    if (tickCallback) {
      gsap.ticker.remove(tickCallback);
      tickCallback = null;
    }
    if (lenisInstance) {
      lenisInstance.destroy();
      lenisInstance = null;
    }
    scopedCtx?.revert();
    mm.revert();
  };
}

export function ParallaxScrolling({
  titlePrefix = "Find the AWS resources you forgot you were",
  titleHighlight = "paying for.",
  subtitle = "CostGuard connects with a read-only cross-account IAM role, prices idle resources from the AWS Price List API, and previews every cleanup with a dry run and backup snapshot.",
  primaryCtaLabel = "Start saving free",
  primaryCtaTo = "/signup",
  onPrimaryCtaClick,
  secondaryCtaLabel = "See how it works",
  secondaryCtaHref = "#how-it-works",
  onSecondaryCtaClick,
  exampleFootnote = "* Illustrative example figures shown for demo AWS resources.",
  layerSpeeds,
  enableSmoothScroll = true,
  children,
}: ParallaxScrollingProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLDivElement>(null);
  const headerRef = useRef<HTMLElement>(null);
  const sentinelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const rootEl = rootRef.current;
    if (!rootEl) return;

    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const isTouchDevice =
      window.matchMedia("(pointer: coarse)").matches ||
      (typeof navigator !== "undefined" && navigator.maxTouchPoints > 0);
    const navConn = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
    const lowPowerDevice =
      Boolean(navConn?.saveData) ||
      (typeof navigator.hardwareConcurrency === "number" && navigator.hardwareConcurrency <= 2);

    if (prefersReducedMotion) return;

    let cancelled = false;
    let started = false;
    let teardown: (() => void) | null = null;
    const useLenis = enableSmoothScroll && !isTouchDevice && !lowPowerDevice;

    const startParallax = () => {
      if (cancelled || started || !rootRef.current) return;
      started = true;
      window.removeEventListener("scroll", startParallax);
      window.removeEventListener("pointerdown", startParallax);
      window.removeEventListener("keydown", startParallax);
      window.removeEventListener("wheel", startParallax);
      Promise.all([
        import("gsap"),
        import("gsap/ScrollTrigger"),
        useLenis
          ? import("lenis")
          : Promise.resolve({
              default: class NoopLenis {
                on() {}
                raf() {}
                destroy() {}
              },
            }),
      ])
        .then(([gsapMod, stMod, lenisMod]) => {
          if (cancelled || !rootRef.current) return;
          teardown = setupParallaxController({
            deps: {
              gsap: gsapMod.gsap as unknown as ParallaxDeps["gsap"],
              ScrollTrigger: stMod.ScrollTrigger as unknown as ParallaxDeps["ScrollTrigger"],
              Lenis: lenisMod.default as unknown as ParallaxDeps["Lenis"],
            },
            rootEl: rootRef.current,
            triggerEl: triggerRef.current,
            layerSpeeds,
            enableSmoothScroll: useLenis,
            isTouchDevice,
            prefersReducedMotion,
            lowPowerDevice,
          });
        })
        .catch(() => undefined);
    };

    window.addEventListener("scroll", startParallax, { passive: true, once: true });
    window.addEventListener("pointerdown", startParallax, { passive: true, once: true });
    window.addEventListener("keydown", startParallax, { passive: true, once: true });
    window.addEventListener("wheel", startParallax, { passive: true, once: true });
    const timerId = window.setTimeout(startParallax, 2400);

    return () => {
      cancelled = true;
      window.clearTimeout(timerId);
      window.removeEventListener("scroll", startParallax);
      window.removeEventListener("pointerdown", startParallax);
      window.removeEventListener("keydown", startParallax);
      window.removeEventListener("wheel", startParallax);
      teardown?.();
      teardown = null;
    };
  }, [
    enableSmoothScroll,
    layerSpeeds?.far,
    layerSpeeds?.mid,
    layerSpeeds?.title,
    layerSpeeds?.near,
  ]);

  const prefixWords = titlePrefix.trim().split(/\s+/);

  return (
    <div ref={rootRef} className="parallax">
      <section ref={headerRef} className="parallax__header" aria-labelledby="hero-heading">
        <div ref={triggerRef} data-parallax-layers className="parallax__visuals">
          <div className="parallax__layers" aria-hidden="true">
            <div data-parallax-layer="1" className="parallax__layer parallax__layer--far">
              <picture>
                <source
                  type="image/avif"
                  srcSet="/photos/datacenter-aisle-800.avif 800w, /photos/datacenter-aisle-1600.avif 1600w"
                  sizes="100vw"
                />
                <source
                  type="image/webp"
                  srcSet="/photos/datacenter-aisle-800.webp 800w, /photos/datacenter-aisle-1600.webp 1600w"
                  sizes="100vw"
                />
                <img
                  src="/photos/datacenter-aisle-1600.webp"
                  alt=""
                  width={1600}
                  height={1067}
                  loading="eager"
                  decoding="async"
                  className="parallax__layer-img opacity-20"
                />
              </picture>
              <ParallaxFarSky />
            </div>
            <div data-parallax-layer="2" className="parallax__layer parallax__layer--mid">
              <ParallaxMidClouds />
            </div>
            <div data-parallax-layer="4" className="parallax__layer parallax__layer--near">
              <ParallaxNearForeground />
            </div>
          </div>

          <div
            data-parallax-layer="3"
            className="parallax__layer-title max-w-[1320px] px-4 sm:px-6 lg:px-8"
          >
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-10 items-center">
              <div className="lg:col-span-5">
                <p className="text-xs font-mono font-semibold uppercase tracking-wider text-primary mb-4">
                  Read-only IAM role · Zero AWS keys stored
                </p>

                <h1 id="hero-heading" className="parallax__title">
                  {prefixWords.map((word, idx) => (
                    <span key={`${word}-${idx}`} className="parallax__word mr-[0.24em]">
                      {word}
                    </span>
                  ))}
                  <span className="parallax__word parallax__highlight">
                    {titleHighlight}
                    <svg
                      className="parallax__underline"
                      viewBox="0 0 260 18"
                      preserveAspectRatio="none"
                      aria-hidden="true"
                    >
                      <path
                        className="parallax__underline-path"
                        d="M3 13C72 5 184 4 257 12"
                        stroke="var(--primary)"
                        strokeWidth="3.5"
                        strokeLinecap="round"
                        fill="none"
                      />
                    </svg>
                  </span>
                </h1>

                <p className="parallax__subtitle">{subtitle}</p>

                <div className="parallax__cta-row">
                  {onPrimaryCtaClick ? (
                    <button
                      type="button"
                      onClick={onPrimaryCtaClick}
                      className="parallax__primary-cta"
                    >
                      <span>{primaryCtaLabel}</span>
                      <ArrowRight className="h-4 w-4 parallax__cta-arrow" aria-hidden="true" />
                    </button>
                  ) : (
                    <Link to={primaryCtaTo} className="parallax__primary-cta">
                      <span>{primaryCtaLabel}</span>
                      <ArrowRight className="h-4 w-4 parallax__cta-arrow" aria-hidden="true" />
                    </Link>
                  )}

                  {onSecondaryCtaClick ? (
                    <button
                      type="button"
                      onClick={onSecondaryCtaClick}
                      className="parallax__ghost-cta"
                    >
                      <span>{secondaryCtaLabel}</span>
                    </button>
                  ) : (
                    <a href={secondaryCtaHref} className="parallax__ghost-cta">
                      <span>{secondaryCtaLabel}</span>
                    </a>
                  )}
                </div>

                <dl className="mt-8 pt-5 border-t border-border grid grid-cols-3 gap-4">
                  <div>
                    <dt className="text-[11px] text-muted-foreground">Scanners</dt>
                    <dd className="cg-font-mono mt-0.5 text-sm font-bold text-foreground">
                      11 checks
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[11px] text-muted-foreground">Auth Model</dt>
                    <dd className="cg-font-mono mt-0.5 text-sm font-bold text-foreground">
                      STS ExternalId
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[11px] text-muted-foreground">Safety Gate</dt>
                    <dd className="cg-font-mono mt-0.5 text-sm font-bold text-primary">
                      Dry-Run + Undo
                    </dd>
                  </div>
                </dl>

                <p className="mt-3 text-xs text-muted-foreground">
                  {exampleFootnote}
                </p>
              </div>

              <div className="lg:col-span-7 lg:-mr-16 xl:-mr-24">
                <ProductScreenshot
                  stem="dashboard-2x"
                  priority
                  alt="CostGuard FinOps Overview dashboard showing monthly AWS waste, realized savings, open findings, and regional breakdown with demo data"
                  caption="CostGuard Overview: AWS Price List monthly waste estimates, realized savings, and top actionable findings."
                  className="shadow-2xl"
                />
              </div>
            </div>
          </div>
        </div>
      </section>

      <div className="parallax__fade" aria-hidden="true" />

      <div className="parallax__content">
        <div ref={sentinelRef} className="parallax__sentinel" aria-hidden="true" />
        {children}
      </div>
    </div>
  );
}
