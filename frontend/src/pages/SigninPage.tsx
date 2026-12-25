import { useQuery } from "@tanstack/react-query";
import { AlertCircle, Eye, EyeOff } from "lucide-react";
import React, { useId, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { AuthShell } from "../components/AuthShell";
import { NoticeBanner } from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";
import { isValidEmailFormat, sanitizeRedirectTarget } from "../lib/passwordStrength";
import type { AuthConfig } from "../types/api";

export function SigninPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const nextTarget = sanitizeRedirectTarget(searchParams.get("next"));
  const registeredJustNow = searchParams.get("registered") === "1";

  const [email, setEmail] = useState(() => searchParams.get("email") ?? "");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(true);
  const [showPassword, setShowPassword] = useState(false);

  const [touched, setTouched] = useState<Record<string, boolean>>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const emailRef = useRef<HTMLInputElement>(null);
  const pwRef = useRef<HTMLInputElement>(null);

  const emailId = useId();
  const pwId = useId();
  const rememberId = useId();

  const authConfig = useQuery({
    queryKey: ["auth-config"],
    queryFn: ({ signal }) => apiRequest<AuthConfig>("/auth/config", { signal }),
    staleTime: 5 * 60_000,
  });

  const fieldErrors = useMemo(() => {
    const errs: Record<string, string> = {};
    if (!isValidEmailFormat(email)) errs.email = "Enter a valid work email address.";
    if (!password) errs.password = "Enter your password.";
    return errs;
  }, [email, password]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setTouched({ email: true, password: true });

    if (fieldErrors.email) {
      emailRef.current?.focus();
      return;
    }
    if (fieldErrors.password) {
      pwRef.current?.focus();
      return;
    }

    setSubmitError(null);
    setSubmitting(true);
    try {
      await login(email.trim(), password, rememberMe);
      toast.success("Signed in to CostGuard");
      navigate(nextTarget, { replace: true });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Invalid email or password";
      setSubmitError(msg);
      toast.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthShell
      title="Sign in to your workspace"
      subtitle="Review AWS waste findings, approve remediations, and track savings across accounts."
    >
      {registeredJustNow && (
        <div className="mb-4">
          <NoticeBanner
            tone="success"
            message="Workspace created. Verify your email if needed, then sign in with your email and password to open your dashboard."
          />
        </div>
      )}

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
        <div>
          <label htmlFor={emailId} className="block text-xs font-medium text-foreground mb-1.5">
            Work email
          </label>
          <input
            ref={emailRef}
            id={emailId}
            name="email"
            type="email"
            autoFocus
            required
            autoComplete="username"
            spellCheck={false}
            autoCapitalize="none"
            value={email}
            aria-invalid={touched.email && fieldErrors.email ? "true" : undefined}
            onChange={(e) => setEmail(e.target.value)}
            onBlur={() => setTouched((p) => ({ ...p, email: true }))}
            placeholder="you@company.com"
            className="cg-input w-full min-h-[42px] px-3 py-2 rounded-lg text-sm"
          />
          {touched.email && fieldErrors.email && (
            <p role="alert" className="text-xs text-destructive mt-1 flex items-center gap-1">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              {fieldErrors.email}
            </p>
          )}
        </div>

        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label htmlFor={pwId} className="block text-xs font-medium text-foreground">
              Password
            </label>
            <Link to="/forgot-password" className="text-xs font-medium text-primary hover:underline">
              Forgot password?
            </Link>
          </div>
          <div className="relative">
            <input
              ref={pwRef}
              id={pwId}
              name="password"
              type={showPassword ? "text" : "password"}
              required
              autoComplete="current-password"
              aria-invalid={touched.password && fieldErrors.password ? "true" : undefined}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onBlur={() => setTouched((p) => ({ ...p, password: true }))}
              placeholder="••••••••••••"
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
          {touched.password && fieldErrors.password && (
            <p role="alert" className="text-xs text-destructive mt-1 flex items-center gap-1">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              {fieldErrors.password}
            </p>
          )}
        </div>

        <label htmlFor={rememberId} className="inline-flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
          <input
            id={rememberId}
            name="remember_me"
            type="checkbox"
            checked={rememberMe}
            onChange={(e) => setRememberMe(e.target.checked)}
            className="h-4 w-4 rounded accent-primary"
          />
          <span>Keep me signed in on this browser (7 days)</span>
        </label>

        <Button
          type="submit"
          size="lg"
          loading={submitting}
          loadingText="Signing in..."
          className="w-full"
        >
          Sign in
        </Button>

        <p className="text-center text-xs text-muted-foreground pt-1">
          New to CostGuard?{" "}
          <Link
            to={`/signup${nextTarget !== "/dashboard" ? `?next=${encodeURIComponent(nextTarget)}` : ""}`}
            className="font-semibold text-primary hover:underline"
          >
            Create an account
          </Link>
        </p>
      </form>
    </AuthShell>
  );
}
