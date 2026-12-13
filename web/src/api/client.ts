import type { AuthTokenResponse } from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const API_PREFIX = `${API_BASE}/api/v1`;

export const TOKEN_STORAGE_KEY = "sp_access_token";
export const REFRESH_STORAGE_KEY = "sp_refresh_token";

export function getAccessToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setTokens(access: string, refresh: string): void {
  localStorage.setItem(TOKEN_STORAGE_KEY, access);
  localStorage.setItem(REFRESH_STORAGE_KEY, refresh);
}

export function clearTokens(): void {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
  localStorage.removeItem(REFRESH_STORAGE_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function tryRefreshTokens(): Promise<boolean> {
  const refresh = localStorage.getItem(REFRESH_STORAGE_KEY);
  if (!refresh) return false;
  try {
    const resp = await fetch(`${API_PREFIX}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
    });
    if (!resp.ok) {
      clearTokens();
      return false;
    }
    const data: AuthTokenResponse = await resp.json();
    setTokens(data.access_token, data.refresh_token);
    return true;
  } catch {
    return false;
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { auth?: boolean; retryOn401?: boolean } = {}
): Promise<T> {
  const { auth = true, retryOn401 = true, headers: customHeaders, body, ...rest } = options;
  const headers = new Headers(customHeaders || {});

  if (auth) {
    const token = getAccessToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
  }
  if (body && !(body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(`${API_PREFIX}${path}`, {
    ...rest,
    headers,
    body,
  });

  if (resp.status === 401 && auth && retryOn401) {
    const refreshed = await tryRefreshTokens();
    if (refreshed) {
      return apiRequest<T>(path, { ...options, retryOn401: false });
    }
  }

  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    try {
      const errBody = await resp.json();
      if (typeof errBody?.detail === "string") {
        detail = errBody.detail;
      } else if (Array.isArray(errBody?.detail)) {
        detail = errBody.detail.map((d: { msg?: string }) => d.msg || "").filter(Boolean).join("; ");
      }
    } catch {
      // ignore non-json errors
    }
    throw new ApiError(detail, resp.status);
  }

  if (resp.status === 204) {
    return undefined as unknown as T;
  }
  return (await resp.json()) as T;
}

export async function apiDownloadBlob(path: string, auth = true): Promise<Blob> {
  const headers = new Headers();
  if (auth) {
    const token = getAccessToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
  }
  const resp = await fetch(`${API_PREFIX}${path}`, { headers });
  if (!resp.ok) {
    let detail = `Download failed (${resp.status})`;
    try {
      const err = await resp.json();
      if (err?.detail) detail = err.detail;
    } catch {
      // ignore
    }
    throw new ApiError(detail, resp.status);
  }
  return await resp.blob();
}

export function buildWsUrl(path: string): string {
  const configured = (import.meta.env.VITE_WS_BASE_URL || "").replace(/\/$/, "");
  if (configured) {
    return `${configured}/api/v1${path}`;
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/api/v1${path}`;
}

export const LOCAL_DESKTOP_BRIDGE_URL =
  import.meta.env.VITE_LOCAL_DESKTOP_BRIDGE_URL || "http://127.0.0.1:47891";
