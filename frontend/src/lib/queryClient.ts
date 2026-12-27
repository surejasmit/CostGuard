import { QueryClient } from "@tanstack/react-query";
import { apiRequest } from "./api";
import type {
  AuditLogEntry,
  AwsAccount,
  BillingStatusResponse,
  DashboardOverview,
  FindingListResponse,
  NotificationChannel,
  RemediationJob,
  RemediationPolicy,
  ScanJob,
  ScanSchedule,
} from "../types/api";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      gcTime: 5 * 60_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export const queryKeys = {
  overview: ["dashboard", "overview"] as const,
  overviewScoped: (accountId: string) => ["dashboard", "overview", accountId] as const,
  accounts: ["accounts"] as const,
  scans: ["scans"] as const,
  findings: (filters: { status: string; risk: string; type: string }) =>
    ["findings", filters] as const,
  topFindings: ["findings", "top"] as const,
  remediations: ["remediations"] as const,
  policies: ["policies"] as const,
  notifications: ["notifications"] as const,
  schedules: ["schedules"] as const,
  auditLogs: (action: string) => ["audit-logs", action] as const,
  owners: (accountId: string) => ["attribution", accountId, "owners"] as const,
  ownerResources: (accountId: string, owner: string, offset: number) =>
    ["attribution", accountId, "resources", owner, offset] as const,
  attributionSummary: (accountId: string) => ["attribution", accountId, "summary"] as const,
  attributionSettings: (accountId: string) => ["attribution", accountId, "settings"] as const,
  ownerMappings: (accountId: string) => ["attribution", accountId, "mappings"] as const,
  billing: ["billing"] as const,
  billingSupportQueries: ["billing", "support-queries"] as const,
};

export function prefetchRouteData(route: string): void {
  switch (route) {
    case "/dashboard":
      void queryClient.prefetchQuery({
        queryKey: queryKeys.overviewScoped("all"),
        queryFn: ({ signal }) => apiRequest<DashboardOverview>("/dashboard/overview", { signal }),
      });
      void queryClient.prefetchQuery({
        queryKey: queryKeys.topFindings,
        queryFn: ({ signal }) =>
          apiRequest<FindingListResponse>(
            "/findings?status=open&sort_by=savings_desc&limit=10",
            { signal },
          ),
      });
      break;
    case "/findings":
      void queryClient.prefetchQuery({
        queryKey: queryKeys.findings({ status: "open", risk: "", type: "" }),
        queryFn: ({ signal }) => apiRequest<FindingListResponse>("/findings?status=open", { signal }),
      });
      void queryClient.prefetchQuery({
        queryKey: queryKeys.remediations,
        queryFn: ({ signal }) => apiRequest<RemediationJob[]>("/remediations", { signal }),
      });
      break;
    case "/policies":
      void queryClient.prefetchQuery({
        queryKey: queryKeys.policies,
        queryFn: ({ signal }) => apiRequest<RemediationPolicy[]>("/policies", { signal }),
      });
      break;
    case "/accounts":
    case "/owners":
      void queryClient.prefetchQuery({
        queryKey: queryKeys.accounts,
        queryFn: ({ signal }) => apiRequest<AwsAccount[]>("/accounts", { signal }),
      });
      break;
    case "/activity":
      void queryClient.prefetchQuery({
        queryKey: queryKeys.scans,
        queryFn: ({ signal }) => apiRequest<ScanJob[]>("/scans", { signal }),
      });
      void queryClient.prefetchQuery({
        queryKey: queryKeys.auditLogs(""),
        queryFn: ({ signal }) =>
          apiRequest<{ items: AuditLogEntry[] }>("/audit-logs", { signal }),
      });
      break;
    case "/scans":
      void queryClient.prefetchQuery({
        queryKey: queryKeys.scans,
        queryFn: ({ signal }) => apiRequest<ScanJob[]>("/scans", { signal }),
      });
      void queryClient.prefetchQuery({
        queryKey: queryKeys.accounts,
        queryFn: ({ signal }) => apiRequest<AwsAccount[]>("/accounts", { signal }),
      });
      break;
    case "/notifications":
      void queryClient.prefetchQuery({
        queryKey: queryKeys.notifications,
        queryFn: ({ signal }) => apiRequest<NotificationChannel[]>("/notifications", { signal }),
      });
      void queryClient.prefetchQuery({
        queryKey: queryKeys.schedules,
        queryFn: ({ signal }) => apiRequest<ScanSchedule[]>("/schedules", { signal }),
      });
      break;
    case "/audit-logs":
      void queryClient.prefetchQuery({
        queryKey: queryKeys.auditLogs(""),
        queryFn: ({ signal }) =>
          apiRequest<{ items: AuditLogEntry[] }>("/audit-logs", { signal }),
      });
      break;
    case "/billing":
    case "/settings":
      void queryClient.prefetchQuery({
        queryKey: queryKeys.billing,
        queryFn: ({ signal }) => apiRequest<BillingStatusResponse>("/billing", { signal }),
      });
      break;
  }
}
