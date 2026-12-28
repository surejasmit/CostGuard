import { QueryClientProvider } from "@tanstack/react-query";
import { LazyMotion, MotionConfig } from "motion/react";
import { lazy, Suspense, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Toaster } from "sonner";
import { Layout } from "./components/Layout";
import { RouteSeo } from "./components/RouteSeo";
import { TableSkeleton } from "./components/UiPrimitives";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { PreferencesProvider } from "./context/PreferencesContext";
import { ThemeProvider, useTheme } from "./context/ThemeContext";
import { WorkspaceAccountProvider } from "./context/WorkspaceAccountContext";
import { CALM_TRANSITION } from "./components/MotionPrimitives";
import { queryClient } from "./lib/queryClient";

const loadMotionFeatures = () => import("./lib/motionFeatures").then((m) => m.default);

const LandingPage = lazy(() =>
  import("./pages/LandingPage").then((m) => ({ default: m.LandingPage })),
);
const SigninPage = lazy(() =>
  import("./pages/SigninPage").then((m) => ({ default: m.SigninPage })),
);
const SignupPage = lazy(() =>
  import("./pages/SignupPage").then((m) => ({ default: m.SignupPage })),
);
const ForgotPasswordPage = lazy(() =>
  import("./pages/ForgotPasswordPage").then((m) => ({ default: m.ForgotPasswordPage })),
);
const ResetPasswordPage = lazy(() =>
  import("./pages/ResetPasswordPage").then((m) => ({ default: m.ResetPasswordPage })),
);
const VerifyEmailPage = lazy(() =>
  import("./pages/VerifyEmailPage").then((m) => ({ default: m.VerifyEmailPage })),
);
const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })),
);
const OwnersPage = lazy(() =>
  import("./pages/OwnersPage").then((m) => ({ default: m.OwnersPage })),
);
const FindingsPage = lazy(() =>
  import("./pages/FindingsPage").then((m) => ({ default: m.FindingsPage })),
);
const PoliciesPage = lazy(() =>
  import("./pages/PoliciesPage").then((m) => ({ default: m.PoliciesPage })),
);
const AccountsPage = lazy(() =>
  import("./pages/AccountsPage").then((m) => ({ default: m.AccountsPage })),
);
const ScansPage = lazy(() =>
  import("./pages/ActivityPage").then((m) => ({
    default: () => <m.ActivityPage defaultFilter="scans" />,
  })),
);
const NotificationsPage = lazy(() =>
  import("./pages/NotificationsPage").then((m) => ({ default: m.NotificationsPage })),
);
const AuditLogPage = lazy(() =>
  import("./pages/ActivityPage").then((m) => ({
    default: () => <m.ActivityPage defaultFilter="audit" />,
  })),
);
const ActivityPage = lazy(() =>
  import("./pages/ActivityPage").then((m) => ({ default: m.ActivityPage })),
);
const FindingDetailPage = lazy(() =>
  import("./pages/FindingDetailPage").then((m) => ({ default: m.FindingDetailPage })),
);
const SettingsPage = lazy(() =>
  import("./pages/SettingsPage").then((m) => ({ default: m.SettingsPage })),
);
const BillingPage = lazy(() =>
  import("./pages/BillingPage").then((m) => ({ default: m.BillingPage })),
);
const OnboardingPage = lazy(() =>
  import("./pages/OnboardingPage").then((m) => ({ default: m.OnboardingPage })),
);
const PricingPage = lazy(() =>
  import("./pages/PricingPage").then((m) => ({ default: m.PricingPage })),
);
const SecurityPage = lazy(() =>
  import("./pages/SecurityPage").then((m) => ({ default: m.SecurityPage })),
);
const HowItWorksPage = lazy(() =>
  import("./pages/HowItWorksPage").then((m) => ({ default: m.HowItWorksPage })),
);
const DocsPage = lazy(() =>
  import("./pages/DocsPage").then((m) => ({ default: m.DocsPage })),
);
const ChangelogPage = lazy(() =>
  import("./pages/ChangelogPage").then((m) => ({ default: m.ChangelogPage })),
);
const StatusPage = lazy(() =>
  import("./pages/StatusPage").then((m) => ({ default: m.StatusPage })),
);
const ContactPage = lazy(() =>
  import("./pages/ContactPage").then((m) => ({ default: m.ContactPage })),
);
const PrivacyPage = lazy(() =>
  import("./pages/LegalPages").then((m) => ({ default: m.PrivacyPage })),
);
const TermsPage = lazy(() =>
  import("./pages/LegalPages").then((m) => ({ default: m.TermsPage })),
);
const RefundPolicyPage = lazy(() =>
  import("./pages/LegalPages").then((m) => ({ default: m.RefundPolicyPage })),
);
const NotFoundPage = lazy(() =>
  import("./pages/ErrorPages").then((m) => ({ default: m.NotFoundPage })),
);
const ServerErrorPage = lazy(() =>
  import("./pages/ErrorPages").then((m) => ({ default: m.ServerErrorPage })),
);
import { AppErrorBoundary } from "./pages/ErrorPages";

function RouteFallback() {
  return (
    <div className="space-y-4">
      <div className="h-8 w-56 rounded-[var(--radius-sm)] bg-muted cg-skeleton-shimmer" />
      <TableSkeleton rows={6} />
    </div>
  );
}

function sanitizeNext(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.startsWith("/\\")) {
    return "/dashboard";
  }
  return raw;
}

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background p-6">
        <div className="w-full max-w-5xl">
          <TableSkeleton rows={4} />
        </div>
      </div>
    );
  }
  if (!user) {
    const next = `${location.pathname}${location.search}${location.hash}`;
    const nextParam = next && next !== "/dashboard" ? `?next=${encodeURIComponent(next)}` : "";
    return <Navigate to={`/signin${nextParam}`} replace />;
  }
  return <>{children}</>;
}

function RedirectAuthenticated({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) {
    return <div className="min-h-screen bg-background" />;
  }
  if (user) {
    const params = new URLSearchParams(location.search);
    return <Navigate to={sanitizeNext(params.get("next"))} replace />;
  }
  return <>{children}</>;
}

function AppMotionShell({ children }: { children: ReactNode }) {
  return (
    <MotionConfig reducedMotion="user" transition={CALM_TRANSITION}>
      <LazyMotion features={loadMotionFeatures}>{children}</LazyMotion>
    </MotionConfig>
  );
}

function AppRoutes() {
  return (
    <Suspense fallback={<RouteFallback />}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/pricing" element={<PricingPage />} />
        <Route path="/security" element={<SecurityPage />} />
        <Route path="/how-it-works" element={<HowItWorksPage />} />
        <Route path="/docs" element={<DocsPage />} />
        <Route path="/docs/:slug" element={<DocsPage />} />
        <Route path="/changelog" element={<ChangelogPage />} />
        <Route path="/status" element={<StatusPage />} />
        <Route path="/contact" element={<ContactPage />} />
        <Route path="/privacy" element={<PrivacyPage />} />
        <Route path="/terms" element={<TermsPage />} />
        <Route path="/refund-policy" element={<RefundPolicyPage />} />
        <Route path="/404" element={<NotFoundPage />} />
        <Route path="/500" element={<ServerErrorPage />} />
        <Route
          path="/signin"
          element={
            <AppMotionShell>
              <RedirectAuthenticated>
                <SigninPage />
              </RedirectAuthenticated>
            </AppMotionShell>
          }
        />
        <Route path="/login" element={<Navigate to="/signin" replace />} />
        <Route
          path="/signup"
          element={
            <AppMotionShell>
              <SignupPage />
            </AppMotionShell>
          }
        />
        <Route
          path="/forgot-password"
          element={
            <AppMotionShell>
              <ForgotPasswordPage />
            </AppMotionShell>
          }
        />
        <Route
          path="/reset-password"
          element={
            <AppMotionShell>
              <ResetPasswordPage />
            </AppMotionShell>
          }
        />
        <Route
          path="/verify-email"
          element={
            <AppMotionShell>
              <VerifyEmailPage />
            </AppMotionShell>
          }
        />

        <Route
          element={
            <AppMotionShell>
              <RequireAuth>
                <Layout />
              </RequireAuth>
            </AppMotionShell>
          }
        >
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/app" element={<Navigate to="/dashboard" replace />} />
          <Route path="/owners" element={<OwnersPage />} />
          <Route path="/findings" element={<FindingsPage />} />
          <Route path="/findings/:id" element={<FindingDetailPage />} />
          <Route path="/policies" element={<PoliciesPage />} />
          <Route path="/accounts" element={<AccountsPage />} />
          <Route path="/activity" element={<ActivityPage />} />
          <Route path="/scans" element={<ScansPage />} />
          <Route path="/notifications" element={<NotificationsPage />} />
          <Route path="/audit-logs" element={<AuditLogPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/billing" element={<BillingPage />} />
          <Route path="/onboarding" element={<OnboardingPage />} />
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </Suspense>
  );
}

function AppToaster() {
  const { theme } = useTheme();
  return (
    <Toaster
      theme={theme}
      position="bottom-right"
      closeButton
      toastOptions={{
        classNames: {
          toast:
            "!bg-card !text-foreground !border !border-input !rounded-[var(--radius)] !shadow-lg",
          title: "!text-foreground font-semibold",
          description: "!text-muted-foreground",
          actionButton: "!bg-primary !text-primary-foreground !rounded-full",
          success: "!border-primary/50",
          error: "!border-destructive/50",
        },
      }}
    />
  );
}

export default function App() {
  return (
    <AppErrorBoundary>
      <ThemeProvider>
        <QueryClientProvider client={queryClient}>
          <BrowserRouter>
            <RouteSeo />
            <AuthProvider>
              <PreferencesProvider>
                <WorkspaceAccountProvider>
                  <AppRoutes />
                </WorkspaceAccountProvider>
              </PreferencesProvider>
              <AppToaster />
            </AuthProvider>
          </BrowserRouter>
        </QueryClientProvider>
      </ThemeProvider>
    </AppErrorBoundary>
  );
}
