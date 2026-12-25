import type { TokenResponse, User } from "../types/api";

const API_BASE = import.meta.env?.VITE_API_BASE_URL || "/api/v1";

// Non-secret client state: JWT access/refresh tokens live strictly in httpOnly SameSite cookies.
let accessExpiresAtMs: number | null = null;
let refreshInFlight: Promise<boolean> | null = null;

export function makeIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2, 11)}`;
}

export function getCookieValue(name: string): string | null {
  if (typeof document === "undefined" || !document.cookie) return null;
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const idx = part.indexOf("=");
    if (idx === -1) continue;
    if (part.slice(0, idx).trim() === name) {
      return decodeURIComponent(part.slice(idx + 1).trim());
    }
  }
  return null;
}

export function hasActiveSessionCookie(): boolean {
  return Boolean(getCookieValue("cg_csrf_token"));
}

export function recordSessionExpiry(expiresInSeconds: number): void {
  accessExpiresAtMs = Date.now() + expiresInSeconds * 1000;
}

export function clearSessionState(): void {
  accessExpiresAtMs = null;
}

export function isSessionExpiringSoon(skewSeconds = 30): boolean {
  if (accessExpiresAtMs === null) return false;
  return Date.now() + skewSeconds * 1000 >= accessExpiresAtMs;
}

export const SESSION_EXPIRED_EVENT = "cg:session-expired";

function notifySessionExpired(): void {
  clearSessionState();
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT));
  }
}

export async function tryRefresh(): Promise<boolean> {
  if (refreshInFlight) return refreshInFlight;
  refreshInFlight = (async () => {
    const csrf = getCookieValue("cg_csrf_token");
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (csrf) headers["X-CSRF-Token"] = csrf;
    try {
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers,
        body: "{}",
      });
      if (!res.ok) {
        notifySessionExpired();
        return false;
      }
      const data = (await res.json()) as TokenResponse;
      if (typeof data.expires_in === "number") {
        recordSessionExpiry(data.expires_in);
      }
      return true;
    } catch {
      return false;
    }
  })().finally(() => {
    refreshInFlight = null;
  });
  return refreshInFlight;
}

export interface ApiRequestOptions extends RequestInit {
  idempotencyKey?: string;
}

export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
  retry = true,
): Promise<T> {
  const isAuthExchange =
    path === "/auth/login" ||
    path === "/auth/register" ||
    path === "/auth/refresh" ||
    path === "/auth/forgot-password" ||
    path === "/auth/reset-password" ||
    path === "/auth/verify-email";

  if (!isAuthExchange && retry && hasActiveSessionCookie() && isSessionExpiringSoon()) {
    await tryRefresh();
  }

  const { idempotencyKey, ...fetchOptions } = options;
  const method = (fetchOptions.method || "GET").toUpperCase();
  const headers = new Headers(fetchOptions.headers || {});
  if (!headers.has("Content-Type") && fetchOptions.body) {
    headers.set("Content-Type", "application/json");
  }
  if (idempotencyKey && !headers.has("X-Idempotency-Key")) {
    headers.set("X-Idempotency-Key", idempotencyKey);
  }
  if (method !== "GET" && method !== "HEAD" && method !== "OPTIONS") {
    const csrf = getCookieValue("cg_csrf_token");
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...fetchOptions,
    credentials: "include",
    headers,
  });
  if (res.status === 401 && retry && !isAuthExchange && hasActiveSessionCookie()) {
    const ok = await tryRefresh();
    if (ok) {
      return apiRequest<T>(path, options, false);
    }
  } else if (res.status === 401 && !isAuthExchange && path !== "/auth/me") {
    notifySessionExpired();
  }
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(errBody.detail || `Request failed (${res.status})`);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export async function fetchCurrentUser(signal?: AbortSignal): Promise<User> {
  return apiRequest<User>("/auth/me", { signal });
}
