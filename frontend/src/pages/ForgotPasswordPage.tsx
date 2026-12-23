import { AlertCircle, Mail } from "lucide-react";
import React, { useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { AuthShell } from "../components/AuthShell";
import { NoticeBanner } from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { apiRequest } from "../lib/api";
import { isValidEmailFormat } from "../lib/passwordStrength";

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [touched, setTouched] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submittedMsg, setSubmittedMsg] = useState<string | null>(null);
  const [devResetUrl, setDevResetUrl] = useState<string | null>(null);
  const emailRef = useRef<HTMLInputElement>(null);
  const emailId = useId();

  const emailInvalid = touched && !isValidEmailFormat(email);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (!isValidEmailFormat(email)) {
      emailRef.current?.focus();
      return;
    }
    setSubmitting(true);
    setDevResetUrl(null);
    try {
      const res = await apiRequest<{ message: string }>(
        "/auth/forgot-password",
        {
          method: "POST",
          body: JSON.stringify({ email: email.trim() }),
        },
        false,
      );
      setSubmittedMsg(res.message);
      toast.success("Password reset instructions processed");

      const outbox = await apiRequest<Array<{ action_url?: string | null; subject: string }>>(
        `/auth/dev-outbox?email=${encodeURIComponent(email.trim())}`,
      ).catch(() => []);
      const match = outbox.find((item) => item.action_url?.includes("/reset-password"));
      if (match?.action_url) {
        const parsed = new URL(match.action_url, window.location.origin);
        setDevResetUrl(`${parsed.pathname}${parsed.search}`);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Unable to request reset");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthShell
      title="Reset your password"
      subtitle="Enter your work email and we'll send a single-use reset link valid for 60 minutes."
    >
      {submittedMsg ? (
        <div className="space-y-4">
          <NoticeBanner tone="success" message={submittedMsg} />
          {devResetUrl && (
            <div className="rounded-[var(--radius)] border border-secondary bg-accent/60 p-4 text-xs text-foreground space-y-2">
              <div className="font-semibold text-primary flex items-center gap-1.5">
                <Mail className="h-3.5 w-3.5" aria-hidden="true" />
                Local Sandbox Email Preview
              </div>
              <p>Open the generated single-use reset link below:</p>
              <Link
                to={devResetUrl}
                className="inline-flex items-center font-mono font-semibold text-primary hover:underline break-all"
              >
                {devResetUrl}
              </Link>
            </div>
          )}
          <div className="pt-2">
            <Link to="/signin" className="text-xs font-semibold text-primary hover:underline">
              Back to sign in
            </Link>
          </div>
        </div>
      ) : (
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
              autoComplete="email"
              spellCheck={false}
              autoCapitalize="none"
              value={email}
              aria-invalid={emailInvalid ? "true" : undefined}
              onChange={(e) => setEmail(e.target.value)}
              onBlur={() => setTouched(true)}
              placeholder="you@company.com"
              className="cg-input w-full min-h-[42px] px-3 py-2 rounded-[var(--radius-sm)] text-sm"
            />
            {emailInvalid && (
              <p role="alert" className="text-xs text-destructive mt-1 flex items-center gap-1">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                Enter a valid work email address.
              </p>
            )}
          </div>

          <Button
            type="submit"
            size="lg"
            loading={submitting}
            loadingText="Sending reset link..."
            className="w-full"
          >
            Send reset link
          </Button>

          <p className="text-center text-xs text-muted-foreground">
            Remember your password?{" "}
            <Link to="/signin" className="font-semibold text-primary hover:underline">
              Back to sign in
            </Link>
          </p>
        </form>
      )}
    </AuthShell>
  );
}
