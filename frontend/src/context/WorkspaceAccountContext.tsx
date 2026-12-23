import { useQuery } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useAuth } from "./AuthContext";
import { apiRequest } from "../lib/api";
import { queryKeys } from "../lib/queryClient";
import type { AwsAccount } from "../types/api";

const STORAGE_KEY = "cg_workspace_account_id_v1";

interface WorkspaceAccountContextValue {
  accounts: AwsAccount[];
  selectedAccountId: string;
  selectedAccount: AwsAccount | null;
  setSelectedAccountId: (accountId: string) => void;
  isLoading: boolean;
}

const WorkspaceAccountContext = createContext<WorkspaceAccountContextValue | null>(null);

export function WorkspaceAccountProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const [selectedAccountId, setSelectedAccountIdState] = useState<string>(() => {
    try {
      return sessionStorage.getItem(STORAGE_KEY) || "";
    } catch {
      return "";
    }
  });

  const accountsQuery = useQuery({
    queryKey: queryKeys.accounts,
    enabled: Boolean(user),
    queryFn: ({ signal }) => apiRequest<AwsAccount[]>("/accounts", { signal }),
    staleTime: 60_000,
  });

  const accounts = accountsQuery.data ?? [];

  const setSelectedAccountId = useCallback((accountId: string) => {
    setSelectedAccountIdState(accountId);
    try {
      if (accountId) {
        sessionStorage.setItem(STORAGE_KEY, accountId);
      } else {
        sessionStorage.removeItem(STORAGE_KEY);
      }
    } catch {
      // Ignore storage quota errors
    }
  }, []);

  // Reset stale account filter if account was disconnected
  useEffect(() => {
    if (!accountsQuery.isSuccess || !selectedAccountId) return;
    if (!accounts.some((acct) => acct.id === selectedAccountId)) {
      setSelectedAccountId("");
    }
  }, [accountsQuery.isSuccess, accounts, selectedAccountId, setSelectedAccountId]);

  const selectedAccount = useMemo(
    () => accounts.find((acct) => acct.id === selectedAccountId) ?? null,
    [accounts, selectedAccountId],
  );

  const value = useMemo<WorkspaceAccountContextValue>(
    () => ({
      accounts,
      selectedAccountId,
      selectedAccount,
      setSelectedAccountId,
      isLoading: accountsQuery.isLoading,
    }),
    [accounts, selectedAccountId, selectedAccount, setSelectedAccountId, accountsQuery.isLoading],
  );

  return <WorkspaceAccountContext.Provider value={value}>{children}</WorkspaceAccountContext.Provider>;
}

export function useWorkspaceAccount(): WorkspaceAccountContextValue {
  const ctx = useContext(WorkspaceAccountContext);
  if (!ctx) {
    throw new Error("useWorkspaceAccount must be used within WorkspaceAccountProvider");
  }
  return ctx;
}
