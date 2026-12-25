import { CheckCircle2, Lock, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { BrandLogo } from "./BrandLogo";
import { ThemeToggle } from "./ui/theme-toggle";

export function AuthShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  const { pathname } = useLocation();
  const isSignIn = pathname === "/signin" || pathname === "/login";
  const isSignUp = pathname === "/signup";

  return (
    <div className="min-h-screen flex flex-col bg-background text-foreground">
      <header className="px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4 w-full border-b border-border">
        <NavLink to="/" className="inline-flex items-center" aria-label="CostGuard home">
          <BrandLogo size={30} />
        </NavLink>
        <nav aria-label="Authentication navigation" className="inline-flex items-center gap-1.5 sm:gap-2 shrink-0">
          <ThemeToggle className="shrink-0" />
          <NavLink
            to="/signin"
            className={`inline-flex items-center min-h-[38px] px-3 sm:px-4 py-1.5 rounded-full text-xs sm:text-sm font-medium transition-colors whitespace-nowrap ${
              isSignIn
                ? "bg-accent text-accent-foreground border border-primary/40 font-semibold"
                : "text-muted-foreground hover:bg-muted hover:text-foreground"
            }`}
          >
            Sign in
          </NavLink>
          <NavLink
            to="/signup"
            className={`inline-flex items-center min-h-[38px] px-3 sm:px-4 py-1.5 rounded-full text-xs sm:text-sm font-semibold transition-colors whitespace-nowrap ${
              isSignUp
                ? "bg-primary text-primary-foreground"
                : "border border-input bg-card text-foreground hover:bg-accent hover:text-accent-foreground"
            }`}
          >
            Sign up
          </NavLink>
        </nav>
      </header>

      <main className="flex-1 flex items-center justify-center px-4 sm:px-6 lg:px-8 py-8">
        <div className="w-full max-w-5xl grid grid-cols-1 lg:grid-cols-12 gap-8 items-stretch">
          <aside
            aria-label="CostGuard security guarantees"
            className="lg:col-span-5 cg-card overflow-hidden flex flex-col justify-between border-border"
          >
            <div>
              <div className="relative border-b border-border bg-background overflow-hidden">
                <picture>
                  <source
                    srcSet="/photos/datacenter-aisle-800.avif"
                    type="image/avif"
                  />
                  <source
                    srcSet="/photos/datacenter-aisle-800.webp"
                    type="image/webp"
                  />
                  <img
                    src="/photos/datacenter-aisle-800.webp"
                    alt="CERN data center storage racks representing isolated cross-account infrastructure"
                    width={800}
                    height={533}
                    decoding="async"
                    className="block w-full aspect-[16/9] object-cover opacity-80"
                  />
                </picture>
              </div>
              <div className="p-6 sm:p-7 space-y-4">
                <BrandLogo size={32} animate subtitle="AWS Cost Governance" />

                <div className="space-y-1.5">
                  <h1 className="text-lg font-bold text-foreground">
                    Read-only by default. Deletes only what you approve.
                  </h1>
                  <p className="text-xs sm:text-sm text-muted-foreground leading-relaxed">
                    Connect AWS accounts with a scoped IAM role, inspect AWS Price List savings math, and run dry-run previews before changing anything.
                  </p>
                </div>

                <ul className="space-y-2 text-xs text-foreground pt-3 border-t border-border">
                  {[
                    "Read-only cross-account STS role by default",
                    "Unique ExternalId trust check blocks confused deputy",
                    "Dry-run previews and EBS snapshot backups",
                    "Append-only audit log for every change",
                  ].map((line) => (
                    <li key={line} className="flex items-start gap-2">
                      <CheckCircle2 className="h-4 w-4 text-primary shrink-0 mt-0.5" aria-hidden="true" />
                      <span>{line}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            <div className="mx-6 sm:mx-7 mb-6 pt-3.5 border-t border-border flex items-center gap-2 text-xs text-muted-foreground">
              <ShieldCheck className="h-4 w-4 text-primary shrink-0" aria-hidden="true" />
              <span>httpOnly SameSite cookies, CSRF tokens, Argon2id hashing</span>
            </div>
          </aside>

          <section
            aria-labelledby="auth-form-heading"
            className="lg:col-span-7 cg-card p-6 sm:p-8"
          >
            <div className="flex items-start justify-between gap-4 mb-6">
              <div>
                <h2 id="auth-form-heading" className="text-xl font-bold text-foreground">
                  {title}
                </h2>
                <p className="text-xs sm:text-sm text-muted-foreground mt-1">{subtitle}</p>
              </div>
              <Lock className="h-5 w-5 text-muted-foreground shrink-0 mt-1" aria-hidden="true" />
            </div>
            {children}
          </section>
        </div>
      </main>
    </div>
  );
}
