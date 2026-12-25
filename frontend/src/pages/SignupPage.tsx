import { useQuery } from "@tanstack/react-query";
import { AlertCircle, Check, Eye, EyeOff } from "lucide-react";
import React, { useId, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { AuthShell } from "../components/AuthShell";
import { NoticeBanner } from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";
import { evaluatePasswordStrength, isValidEmailFormat, sanitizeRedirectTarget } from "../lib/passwordStrength";
import type { AuthConfig } from "../types/api";

export function SignupPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const nextTarget = sanitizeRedirectTarget(searchParams.get("next"));

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [orgName, setOrgName] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [acceptedTerms, setAcceptedTerms] = useState(false);

  const [touched, setTouched] = useState<Record<string, boolean>>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const nameRef = useRef<HTMLInputElement>(null);
  const emailRef = useRef<HTMLInputElement>(null);
  const orgRef = useRef<HTMLInputElement>(null);
  const pwRef = useRef<HTMLInputElement>(null);
  const termsRef = useRef<HTMLInputElement>(null);

  const nameId = useId();
  const emailId = useId();
  const orgId = useId();
  const pwId = useId();
  const pwHelpId = useId();
  const termsId = useId();

  const authConfig = useQuery({
    queryKey: ["auth-config"],
    queryFn: ({ signal }) => apiRequest<AuthConfig>("/auth/config", { signal }),
    staleTime: 5 * 60_000,
  });

  const strength = useMemo(() => evaluatePasswordStrength(password), [password]);

  const fieldErrors = useMemo(() => {
    const errs: Record<string, string> = {};
    if (!fullName.trim()) errs.fullName = "Enter your full name.";
    if (!isValidEmailFormat(email)) errs.email = "Enter a valid work email address.";
    if (!orgName.trim()) errs.orgName = "Enter your team or organization name.";
    if (password.length < 10) errs.password = "Use at least 10 characters with letters and numbers.";
    if (!acceptedTerms) errs.terms = "Confirm you agree to the service terms before creating an account.";
    return errs;
  }, [fullName, email, orgName, password, acceptedTerms]);

  const markBlur = (field: string) => setTouched((prev) => ({ ...prev, [field]: true }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setTouched({ fullName: true, email: true, orgName: true, password: true, terms: true });

    if (fieldErrors.fullName) {
      nameRef.current?.focus();
      return;
    }
    if (fieldErrors.email) {
      emailRef.current?.focus();
      return;
    }
    if (fieldErrors.orgName) {
      orgRef.current?.focus();
      return;
    }
    if (fieldErrors.password) {
      pwRef.current?.focus();
      return;
    }
    if (fieldErrors.terms) {
      termsRef.current?.focus();
      return;
    }

    setSubmitError(null);
    setSubmitting(true);
    try {
      await register({
        email: email.trim(),
        password,
        full_name: fullName.trim(),
        organization_name: orgName.trim(),
      });
      toast.success("Account created. Check your email for your verification link, then sign in.");
      navigate(
        `/verify-email?pending=1&email=${encodeURIComponent(email.trim())}&next=${encodeURIComponent(nextTarget)}`,
        { replace: true },
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not create account";
      setSubmitError(msg);
      toast.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthShell
      title="Create your CostGuard workspace"
      subtitle="Start scanning AWS waste safely in minutes. No credit card or AWS keys required."
    >
      {submitError && (
        <div className="mb-4">
          <NoticeBanner tone="error" message={submitError} />
        </div>
      )}

      {authConfig.data?.oauth_enabled && (
        <div className="grid grid-cols-2 gap-2.5 mb-5">
          <Button variant="secondary" type="button" onClick={() => toast.info("OAuth SSO configured per tenant")}>
            Continue with Google
          </Button>
          <Button variant="secondary" type="button" onClick={() => toast.info("OAuth SSO configured per tenant")}>
            Continue with GitHub
          </Button>
        </div>
      )}

      <form noValidate onSubmit={handleSubmit} className="space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label htmlFor={nameId} className="block text-xs font-medium text-foreground mb-1.5">
              Full name <span aria-hidden="true">*</span>
            </label>
            <input
              ref={nameRef}
              id={nameId}
              name="full_name"
              type="text"
              autoFocus
              required
              autoComplete="name"
              value={fullName}
              aria-invalid={touched.fullName && fieldErrors.fullName ? "true" : undefined}
              onChange={(e) => setFullName(e.target.value)}
              onBlur={() => markBlur("fullName")}
              placeholder="Avery Patel"
              className="cg-input w-full min-h-[42px] px-3 py-2 rounded-[var(--radius-sm)] text-sm"
            />
            {touched.fullName && fieldErrors.fullName && (
              <p role="alert" className="text-xs text-destructive mt-1 flex items-center gap-1">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                {fieldErrors.fullName}
              </p>
            )}
          </div>

          <div>
            <label htmlFor={orgId} className="block text-xs font-medium text-foreground mb-1.5">
              Organization name <span aria-hidden="true">*</span>
            </label>
            <input
              ref={orgRef}
              id={orgId}
              name="organization_name"
              type="text"
              required
              autoComplete="organization"
              value={orgName}
              aria-invalid={touched.orgName && fieldErrors.orgName ? "true" : undefined}
              onChange={(e) => setOrgName(e.target.value)}
              onBlur={() => markBlur("orgName")}
              placeholder="Payments Platform"
              className="cg-input w-full min-h-[42px] px-3 py-2 rounded-[var(--radius-sm)] text-sm"
            />
            {touched.orgName && fieldErrors.orgName && (
              <p role="alert" className="text-xs text-destructive mt-1 flex items-center gap-1">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                {fieldErrors.orgName}
              </p>
            )}
          </div>
        </div>

        <div>
          <label htmlFor={emailId} className="block text-xs font-medium text-foreground mb-1.5">
            Work email <span aria-hidden="true">*</span>
          </label>
          <input
            ref={emailRef}
            id={emailId}
            name="email"
            type="email"
            required
            autoComplete="email"
            spellCheck={false}
            autoCapitalize="none"
            value={email}
            aria-invalid={touched.email && fieldErrors.email ? "true" : undefined}
            onChange={(e) => setEmail(e.target.value)}
            onBlur={() => markBlur("email")}
            placeholder="you@company.com"
            className="cg-input w-full min-h-[42px] px-3 py-2 rounded-[var(--radius-sm)] text-sm"
          />
          {touched.email && fieldErrors.email && (
            <p role="alert" className="text-xs text-destructive mt-1 flex items-center gap-1">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              {fieldErrors.email}
            </p>
          )}
        </div>

        <div>
          <label htmlFor={pwId} className="block text-xs font-medium text-foreground mb-1.5">
            Password <span aria-hidden="true">*</span>
          </label>
          <div className="relative">
            <input
              ref={pwRef}
              id={pwId}
              name="password"
              type={showPassword ? "text" : "password"}
              required
              minLength={10}
              autoComplete="new-password"
              aria-describedby={pwHelpId}
              aria-invalid={touched.password && fieldErrors.password ? "true" : undefined}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onBlur={() => markBlur("password")}
              placeholder="At least 10 characters"
              className="cg-input w-full min-h-[42px] pl-3 pr-11 py-2 rounded-[var(--radius-sm)] text-sm"
            />
            <button
              type="button"
              onClick={() => setShowPassword((s) => !s)}
              aria-pressed={showPassword}
              aria-label={showPassword ? "Hide password" : "Show password"}
              className="absolute right-1.5 top-1/2 -translate-y-1/2 inline-flex h-8 w-8 items-center justify-center rounded-[var(--radius-sm)] text-muted-foreground hover:text-foreground cursor-pointer"
            >
              {showPassword ? (
                <EyeOff className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Eye className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          </div>

          {/* Live Password Strength Meter */}
          <div id={pwHelpId} className="mt-2 space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <span className="text-muted-foreground">Password strength</span>
              <span
                className={`font-semibold ${
                  strength.score >= 3
                    ? "text-primary"
                    : strength.score === 2
                      ? "text-warning"
                      : "text-muted-foreground"
                }`}
              >
                {password.length === 0 ? "Minimum 10 characters" : strength.label}
              </span>
            </div>
            <progress
              aria-label="Password strength"
              max={100}
              value={strength.percent}
              className="w-full h-1.5 rounded-full overflow-hidden"
            />
            <ul className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px] text-muted-foreground pt-0.5">
              {[
                [strength.checks.minLength, "10+ characters"],
                [strength.checks.hasMixedCase, "Upper & lowercase"],
                [strength.checks.hasNumber, "Contains a number"],
                [strength.checks.hasSymbol, "Contains a symbol"],
              ].map(([ok, label]) => (
                <li key={String(label)} className={`inline-flex items-center gap-1 ${ok ? "text-primary font-medium" : ""}`}>
                  <Check className="h-3 w-3 shrink-0" aria-hidden="true" />
                  <span>{label}</span>
                </li>
              ))}
            </ul>
          </div>

          {touched.password && fieldErrors.password && (
            <p role="alert" className="text-xs text-destructive mt-1 flex items-center gap-1">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              {fieldErrors.password}
            </p>
          )}
        </div>

        <div>
          <label htmlFor={termsId} className="flex items-start gap-2.5 text-xs text-muted-foreground cursor-pointer">
            <input
              ref={termsRef}
              id={termsId}
              name="terms"
              type="checkbox"
              checked={acceptedTerms}
              aria-invalid={touched.terms && fieldErrors.terms ? "true" : undefined}
              onChange={(e) => setAcceptedTerms(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded accent-primary"
            />
            <span>
              I understand CostGuard connects via cross-account IAM roles and requires explicit confirmation before destructive remediation actions.
            </span>
          </label>
          {touched.terms && fieldErrors.terms && (
            <p role="alert" className="text-xs text-destructive mt-1">
              {fieldErrors.terms}
            </p>
          )}
        </div>

        <Button
          type="submit"
          size="lg"
          loading={submitting}
          loadingText="Creating workspace..."
          className="w-full"
        >
          Create account
        </Button>

        <p className="text-center text-xs text-muted-foreground pt-1">
          Already have a workspace?{" "}
          <Link
            to={`/signin${nextTarget !== "/dashboard" ? `?next=${encodeURIComponent(nextTarget)}` : ""}`}
            className="font-semibold text-primary hover:underline"
          >
            Sign in
          </Link>
        </p>
      </form>
    </AuthShell>
  );
}
