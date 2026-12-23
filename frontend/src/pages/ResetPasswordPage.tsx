import { AlertCircle, Eye, EyeOff } from "lucide-react";
import React, { useId, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { AuthShell } from "../components/AuthShell";
import { NoticeBanner } from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { apiRequest } from "../lib/api";
import { evaluatePasswordStrength } from "../lib/passwordStrength";

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const urlToken = searchParams.get("token") || "";

  const [token, setToken] = useState(urlToken);
  const [newPassword, setNewPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [touched, setTouched] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const tokenId = useId();
  const pwId = useId();
  const pwRef = useRef<HTMLInputElement>(null);
  const strength = useMemo(() => evaluatePasswordStrength(newPassword), [newPassword]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (!token.trim() || newPassword.length < 10) {
      pwRef.current?.focus();
      return;
    }
    setErr(null);
    setSubmitting(true);
    try {
      await apiRequest(
        "/auth/reset-password",
        {
          method: "POST",
          body: JSON.stringify({ token: token.trim(), new_password: newPassword }),
        },
        false,
      );
      toast.success("Password updated. Sign in with your new password.");
      navigate("/signin", { replace: true });
    } catch (e2) {
      const msg = e2 instanceof Error ? e2.message : "Could not reset password";
      setErr(msg);
      toast.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthShell
      title="Choose a new password"
      subtitle="All previous browser sessions will be revoked once your password updates."
    >
      {err && (
        <div className="mb-4">
          <NoticeBanner tone="error" message={err} />
        </div>
      )}

      <form noValidate onSubmit={handleSubmit} className="space-y-4">
        {!urlToken && (
          <div>
            <label htmlFor={tokenId} className="block text-xs font-medium text-foreground mb-1.5">
              Reset token
            </label>
            <input
              id={tokenId}
              name="token"
              type="text"
              required
              spellCheck={false}
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Paste token from email"
              className="cg-input w-full min-h-[42px] px-3 py-2 rounded-[var(--radius-sm)] font-mono text-xs"
            />
          </div>
        )}

        <div>
          <label htmlFor={pwId} className="block text-xs font-medium text-foreground mb-1.5">
            New password
          </label>
          <div className="relative">
            <input
              ref={pwRef}
              id={pwId}
              name="new_password"
              type={showPassword ? "text" : "password"}
              autoFocus={Boolean(urlToken)}
              required
              minLength={10}
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              onBlur={() => setTouched(true)}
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

          <div className="mt-2 space-y-1">
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>Strength</span>
              <span className="font-semibold text-foreground">{strength.label}</span>
            </div>
            <progress max={100} value={strength.percent} className="w-full h-1.5 rounded-full" />
          </div>

          {touched && newPassword.length < 10 && (
            <p role="alert" className="text-xs text-destructive mt-1 flex items-center gap-1">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              Use at least 10 characters.
            </p>
          )}
        </div>

        <Button
          type="submit"
          size="lg"
          loading={submitting}
          loadingText="Updating password..."
          className="w-full"
        >
          Update password
        </Button>

        <p className="text-center text-xs text-muted-foreground">
          <Link to="/signin" className="font-semibold text-primary hover:underline">
            Return to sign in
          </Link>
        </p>
      </form>
    </AuthShell>
  );
}
