import { CheckCircle2, Mail } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { AuthShell } from "../components/AuthShell";
import { NoticeBanner } from "../components/UiPrimitives";
import { Button } from "../components/ui/Button";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";
import { sanitizeRedirectTarget } from "../lib/passwordStrength";

export function VerifyEmailPage() {
  const { user, refreshUser } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token");
  const emailHint = searchParams.get("email") || user?.email || "";
  const nextTarget = sanitizeRedirectTarget(searchParams.get("next"));

  const [status, setStatus] = useState<"idle" | "verifying" | "verified" | "error">(
    token ? "verifying" : user?.email_verified ? "verified" : "idle",
  );
  const [err, setErr] = useState<string | null>(null);
  const [resending, setResending] = useState(false);
  const [devVerifyPath, setDevVerifyPath] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let active = true;
    setStatus("verifying");
    apiRequest<{ status: string }>(
      "/auth/verify-email",
      { method: "POST", body: JSON.stringify({ token }) },
      false,
    )
      .then(async () => {
        if (!active) return;
        setStatus("verified");
        toast.success("Email verified");
        if (user) await refreshUser().catch(() => undefined);
      })
      .catch((e) => {
        if (!active) return;
        setStatus("error");
        setErr(e instanceof Error ? e.message : "Verification link expired or invalid.");
      });
    return () => {
      active = false;
    };
  }, [token, user, refreshUser]);

  useEffect(() => {
    if (token || !emailHint || status === "verified") return;
    apiRequest<Array<{ action_url?: string | null; subject: string }>>(
      `/auth/dev-outbox?email=${encodeURIComponent(emailHint)}`,
    )
      .then((items) => {
        const match = items.find((i) => i.action_url?.includes("/verify-email"));
        if (match?.action_url) {
          const parsed = new URL(match.action_url, window.location.origin);
          setDevVerifyPath(`${parsed.pathname}${parsed.search}`);
        }
      })
      .catch(() => undefined);
  }, [emailHint, token, status]);

  const handleResend = async () => {
    setResending(true);
    try {
      await apiRequest("/auth/resend-verification", { method: "POST", body: "{}" });
      toast.success("Verification email sent");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Unable to resend verification email");
    } finally {
      setResending(false);
    }
  };

  return (
    <AuthShell
      title="Verify your email address"
      subtitle="Confirm your inbox to receive scan summaries, approval links, and alert notifications."
    >
      {status === "verifying" && (
        <div role="status" className="text-sm text-foreground py-4">
          Confirming your verification link...
        </div>
      )}

      {status === "verified" && (
        <div className="space-y-4">
          <div className="rounded-[var(--radius)] border border-primary/45 bg-accent p-4 flex items-start gap-3 text-sm text-accent-foreground">
            <CheckCircle2 className="h-5 w-5 text-primary shrink-0 mt-0.5" aria-hidden="true" />
            <div>
              <div className="font-semibold">Your email address is verified</div>
              <p className="text-xs mt-1">
                Continue to your workspace onboarding checklist to connect an AWS account or load sample data.
              </p>
            </div>
          </div>
          <Button
            size="lg"
            variant="primary"
            className="w-full"
            onClick={() =>
              navigate(
                user
                  ? nextTarget
                  : `/signin${nextTarget !== "/dashboard" ? `?next=${encodeURIComponent(nextTarget)}` : ""}`,
                { replace: true },
              )
            }
          >
            {user ? "Continue" : "Continue to sign in"}
          </Button>
        </div>
      )}

      {status === "error" && (
        <div className="space-y-4">
          <NoticeBanner tone="error" message={err || "Verification link expired or invalid."} />
          {user && (
            <Button
              variant="secondary"
              loading={resending}
              loadingText="Sending..."
              onClick={() => void handleResend()}
            >
              Send new verification link
            </Button>
          )}
        </div>
      )}

      {status === "idle" && (
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">
            We sent a verification link to{" "}
            <strong className="font-semibold text-foreground">{emailHint || "your email"}</strong>. Open it to mark your email verified.
          </p>

          {devVerifyPath && (
            <div className="rounded-[var(--radius)] border border-secondary bg-accent/60 p-4 text-xs text-foreground space-y-2">
              <div className="font-semibold text-primary flex items-center gap-1.5">
                <Mail className="h-3.5 w-3.5" aria-hidden="true" />
                Local Sandbox Email Preview
              </div>
              <p>Click below to verify immediately in development mode:</p>
              <Link
                to={`${devVerifyPath}&next=${encodeURIComponent(nextTarget)}`}
                className="inline-flex items-center font-mono font-semibold text-primary hover:underline break-all"
              >
                Confirm verification link
              </Link>
            </div>
          )}

          <div className="flex flex-wrap gap-2 pt-2">
            {user && (
              <>
                <Button
                  variant="primary"
                  onClick={() => navigate(nextTarget, { replace: true })}
                >
                  Continue to dashboard
                </Button>
                <Button
                  variant="secondary"
                  loading={resending}
                  loadingText="Sending..."
                  onClick={() => void handleResend()}
                >
                  Resend verification email
                </Button>
              </>
            )}
          </div>
        </div>
      )}
    </AuthShell>
  );
}
