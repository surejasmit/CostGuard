import { useQuery } from "@tanstack/react-query";
import { apiRequest, hasActiveSessionCookie } from "../lib/api";
import { queryKeys } from "../lib/queryClient";
import type { BillingStatusResponse } from "../types/api";

export function useBilling() {
  return useQuery({
    queryKey: queryKeys.billing,
    queryFn: ({ signal }) => apiRequest<BillingStatusResponse>("/billing", { signal }),
    enabled: hasActiveSessionCookie(),
    staleTime: 30_000,
  });
}

export function hasEntitlement(
  billing: BillingStatusResponse | undefined,
  featureKey: string,
): boolean {
  if (!billing) return true;
  return Boolean(billing.features[featureKey]);
}
