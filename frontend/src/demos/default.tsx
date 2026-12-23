import { MemoryRouter } from "react-router-dom";
import { ParallaxScrolling } from "@/components/ui/parallax-scrolling";

/**
 * Standalone demo wrapper showcasing the CostGuard ParallaxScrolling hero component.
 */
export function ParallaxScrollingDemo() {
  return (
    <MemoryRouter>
      <div className="cg-landing-page">
        <ParallaxScrolling
          titlePrefix="Stop paying for AWS you"
          titleHighlight="don't use."
          subtitle="CostGuard finds wasted cloud spend in minutes and cleans it up safely, with approvals, backups, and a full audit trail."
          primaryCtaLabel="Start saving free"
          primaryCtaTo="/signup"
          secondaryCtaLabel="See how it works"
          secondaryCtaHref="#demo-content"
          layerSpeeds={{ far: 65, mid: 48, title: 28, near: 10 }}
        >
          <section id="demo-content" className="mx-auto max-w-4xl px-6 py-24 text-center">
            <p className="cg-eyebrow">CostGuard Parallax Component</p>
            <h2 className="cg-font-display mt-3 text-3xl font-bold text-foreground">
              Scoped GSAP ScrollTrigger + Lenis Hero
            </h2>
            <p className="mt-4 text-muted-foreground leading-relaxed">
              Configured for compositor-only transforms, React StrictMode safety, touch-device Lenis disable, and reduced-motion static fallback.
            </p>
          </section>
        </ParallaxScrolling>
      </div>
    </MemoryRouter>
  );
}

export default ParallaxScrollingDemo;
