import { Menu, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink } from "react-router-dom";
import { BrandLogo } from "./BrandLogo";
import { ThemeToggle } from "./ui/theme-toggle";

const HEADER_LINKS = [
  { to: "/how-it-works", label: "How it works" },
  { to: "/security", label: "Security" },
  { to: "/pricing", label: "Pricing" },
  { to: "/docs", label: "Docs" },
  { to: "/changelog", label: "Changelog" },
];

export function MarketingHeader() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [logoReplay, setLogoReplay] = useState(0);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileOpen]);

  return (
    <header className="sticky top-0 z-40 h-16 border-b border-border bg-background/95 backdrop-blur-sm">
      <div className="max-w-[1320px] mx-auto h-full px-4 sm:px-6 lg:px-8 flex items-center justify-between lg:grid lg:grid-cols-[1fr_auto_1fr] lg:items-center gap-4">
        <Link
          to="/"
          onMouseEnter={() => setLogoReplay((n) => n + 1)}
          className="inline-flex items-center min-h-[40px] lg:justify-self-start"
          aria-label="Cloudora home"
        >
          <BrandLogo size={30} animate replayToken={logoReplay} />
        </Link>

        <nav
          aria-label="Primary site navigation"
          className="hidden lg:flex lg:justify-self-center items-center justify-center gap-1.5 whitespace-nowrap"
        >
          {HEADER_LINKS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `cg-font-subheading inline-flex items-center justify-center h-10 min-h-[40px] px-4 rounded-full text-[13px] font-medium leading-none whitespace-nowrap transition-colors ${
                  isActive
                    ? "bg-accent text-accent-foreground"
                    : "text-muted-foreground hover:text-foreground hover:bg-muted/70"
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="hidden lg:flex lg:justify-self-end items-center gap-2 whitespace-nowrap shrink-0">
          <ThemeToggle className="mr-1 shrink-0" />
          <Link
            to="/signin"
            className="cg-font-subheading inline-flex items-center justify-center h-10 min-h-[40px] px-4 rounded-full text-[13px] font-medium leading-none text-muted-foreground hover:text-foreground hover:bg-muted/70 transition-colors whitespace-nowrap"
          >
            Sign in
          </Link>
          <Link
            to="/signup"
            className="cg-font-subheading inline-flex items-center justify-center h-10 min-h-[40px] px-5 rounded-full text-[13px] font-semibold leading-none bg-primary text-primary-foreground hover:opacity-90 transition-opacity whitespace-nowrap"
          >
            Start for free
          </Link>
        </div>

        <div className="flex lg:hidden items-center gap-2 shrink-0">
          <ThemeToggle />
          <button
            type="button"
            className="inline-flex items-center justify-center h-11 w-11 shrink-0 rounded-full border border-input bg-card text-foreground shadow-xs hover:bg-muted transition-colors cursor-pointer"
            aria-expanded={mobileOpen}
            aria-controls="marketing-mobile-nav"
            aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
            onClick={() => setMobileOpen((v) => !v)}
          >
            {mobileOpen ? (
              <X className="h-5 w-5" strokeWidth={2.25} aria-hidden="true" />
            ) : (
              <Menu className="h-5 w-5" strokeWidth={2.25} aria-hidden="true" />
            )}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div
          id="marketing-mobile-nav"
          className="lg:hidden absolute inset-x-0 top-full z-50 border-b border-border bg-card px-4 py-4 space-y-3 shadow-xl"
        >
          <nav aria-label="Mobile navigation" className="grid gap-1">
            {HEADER_LINKS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setMobileOpen(false)}
                className="min-h-[44px] flex items-center px-3 rounded-[var(--radius-md)] text-sm font-medium text-muted-foreground hover:text-foreground hover:bg-muted"
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="pt-3 border-t border-border flex items-center gap-2.5">
            <Link
              to="/signin"
              onClick={() => setMobileOpen(false)}
              className="flex-1 min-h-[44px] inline-flex items-center justify-center rounded-full border border-input bg-background text-sm font-semibold text-foreground hover:bg-muted"
            >
              Sign in
            </Link>
            <Link
              to="/signup"
              onClick={() => setMobileOpen(false)}
              className="flex-1 min-h-[44px] inline-flex items-center justify-center rounded-full bg-primary text-sm font-semibold text-primary-foreground hover:opacity-90"
            >
              Start free
            </Link>
          </div>
        </div>
      )}
    </header>
  );
}

export function MarketingFooter() {
  return (
    <footer className="border-t border-border bg-background text-sm">
      <div className="max-w-[1320px] mx-auto px-4 sm:px-6 lg:px-8 py-12">
        <div className="grid grid-cols-2 md:grid-cols-12 gap-8">
          <div className="col-span-2 md:col-span-4 space-y-3">
            <BrandLogo size={28} subtitle="AWS Waste Detection & Guarded Remediation" />
            <p className="text-xs text-muted-foreground max-w-xs leading-relaxed">
              Read-only cross-account IAM scanning by default. Dry-run execution plans, snapshot backups, and one-click rollback on every approved change.
            </p>
          </div>

          <div className="md:col-span-2 space-y-2.5">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-foreground">Product</h3>
            <ul className="space-y-2 text-xs text-muted-foreground">
              <li><Link to="/how-it-works" className="hover:text-foreground">How it works</Link></li>
              <li><Link to="/pricing" className="hover:text-foreground">Pricing</Link></li>
              <li><Link to="/changelog" className="hover:text-foreground">Changelog</Link></li>
              <li><Link to="/signup" className="hover:text-foreground">Create workspace</Link></li>
            </ul>
          </div>

          <div className="md:col-span-3 space-y-2.5">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-foreground">Developers &amp; Trust</h3>
            <ul className="space-y-2 text-xs text-muted-foreground">
              <li><Link to="/docs" className="hover:text-foreground">Documentation</Link></li>
              <li><Link to="/docs/iam-permissions" className="hover:text-foreground">IAM Permission Reference</Link></li>
              <li><Link to="/security" className="hover:text-foreground">Security Architecture</Link></li>
              <li><Link to="/status" className="hover:text-foreground">System Status</Link></li>
            </ul>
          </div>

          <div className="md:col-span-3 space-y-2.5">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-foreground">Company &amp; Legal</h3>
            <ul className="space-y-2 text-xs text-muted-foreground">
              <li><Link to="/contact" className="hover:text-foreground">Contact &amp; Support</Link></li>
              <li><Link to="/privacy" className="hover:text-foreground">Privacy Policy</Link></li>
              <li><Link to="/terms" className="hover:text-foreground">Terms of Service</Link></li>
              <li><Link to="/refund-policy" className="hover:text-foreground">Refund Policy</Link></li>
            </ul>
          </div>
        </div>

        <div className="mt-10 pt-6 border-t border-border text-xs text-muted-foreground space-y-2">
          <p>
            AWS and Amazon Web Services are trademarks of Amazon.com, Inc. or its affiliates. Cloudora by SaveYourCred is an independent product and is not affiliated with or endorsed by Amazon.
          </p>
          <p>© {new Date().getFullYear()} Cloudora by SaveYourCred.</p>
        </div>
      </div>
    </footer>
  );
}

export function MarketingShell({ children }: { children: ReactNode }) {
  return (
    <div className="cg-landing-page min-h-screen flex flex-col bg-background text-foreground">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-full focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-primary-foreground"
      >
        Skip to main content
      </a>
      <MarketingHeader />
      <main id="main-content" className="flex-1">
        {children}
      </main>
      <MarketingFooter />
    </div>
  );
}
