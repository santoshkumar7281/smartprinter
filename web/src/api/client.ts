import type { AuthTokenResponse } from "../types/api";
import { API_V1_PREFIX, buildApiUrl, buildWsUrl, LOCAL_DESKTOP_BRIDGE_URL } from "./config";

export { buildApiUrl, buildWsUrl, LOCAL_DESKTOP_BRIDGE_URL };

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
  isNetworkError: boolean;
  constructor(message: string, status: number, isNetworkError = false) {
    super(message);
    this.status = status;
    this.isNetworkError = isNetworkError;
  }
}

export function translateHttpStatusError(status: number, serverDetail?: string): string {
  if (serverDetail && serverDetail.trim()) {
    return serverDetail.trim();
  }
  if (status === 413) {
    return "Upload failed because the file exceeds the maximum allowed size (25 MB).";
  }
  if (status === 429) {
    return "Too many upload attempts. Please wait a moment and try again.";
  }
  if (status === 502 || status === 503 || status === 504) {
    return "Printing server is temporarily unavailable. Please try again in a few seconds.";
  }
  if (status >= 500) {
    return "Server encountered an unexpected error. Please try again.";
  }
  return `Request failed (${status}). Please try again.`;
}

export function translateNetworkError(err: unknown): ApiError {
  if (err instanceof ApiError) return err;

  if (typeof navigator !== "undefined" && navigator.onLine === false) {
    return new ApiError(
      "You appear to be offline. Please check your mobile data or Wi-Fi connection and retry.",
      0,
      true
    );
  }
  if (err instanceof DOMException && err.name === "AbortError") {
    return new ApiError(
      "The printing server took too long to respond. Please check your connection and try again.",
      0,
      true
    );
  }
  const rawMsg = err instanceof Error ? err.message : "";
  if (
    /failed to fetch|networkerror|load failed|network request failed|fetch/i.test(rawMsg) ||
    err instanceof TypeError
  ) {
    return new ApiError(
      "Cannot connect to printing server. Please check your internet connection and try again.",
      0,
      true
    );
  }
  return new ApiError(rawMsg || "Cannot connect to printing server. Please try again.", 0, true);
}

function extractErrorDetail(bodyText: string): string | undefined {
  if (!bodyText) return undefined;
  try {
    const parsed = JSON.parse(bodyText);
    if (typeof parsed?.detail === "string") return parsed.detail;
    if (Array.isArray(parsed?.detail)) {
      const joined = parsed.detail
        .map((d: { msg?: string }) => d.msg || "")
        .filter(Boolean)
        .join("; ");
      return joined || undefined;
    }
  } catch {
    // non-JSON proxy error page (e.g. 502/413 HTML)
  }
  return undefined;
}

async function tryRefreshTokens(): Promise<boolean> {
  const refresh = localStorage.getItem(REFRESH_STORAGE_KEY);
  if (!refresh) return false;
  try {
    const resp = await fetch(`${API_V1_PREFIX}/auth/refresh`, {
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
  options: RequestInit & { auth?: boolean; retryOn401?: boolean; timeoutMs?: number } = {}
): Promise<T> {
  const {
    auth = true,
    retryOn401 = true,
    timeoutMs = 30000,
    headers: customHeaders,
    body,
    ...rest
  } = options;
  const headers = new Headers(customHeaders || {});

  if (auth) {
    const token = getAccessToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
  }
  // Never manually set Content-Type for FormData so the browser sets the multipart boundary
  if (body && !(body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  let resp: Response;
  try {
    resp = await fetch(buildApiUrl(path), {
      ...rest,
      headers,
      body,
      signal: rest.signal || controller.signal,
    });
  } catch (err) {
    clearTimeout(timer);
    throw translateNetworkError(err);
  }
  clearTimeout(timer);

  if (resp.status === 401 && auth && retryOn401) {
    const refreshed = await tryRefreshTokens();
    if (refreshed) {
      return apiRequest<T>(path, { ...options, retryOn401: false });
    }
  }

  if (!resp.ok) {
    const text = await resp.text().catch(() => "");
    const detail = extractErrorDetail(text);
    throw new ApiError(translateHttpStatusError(resp.status, detail), resp.status);
  }

  if (resp.status === 204) {
    return undefined as unknown as T;
  }
  return (await resp.json()) as T;
}

/**
 * Reliable multipart/form-data upload helper using XMLHttpRequest.
 * - Reports real upload progress (0..100%) for mobile cellular connections
 * - Never overrides multipart Content-Type (browser attaches boundary)
 * - Avoids mobile Chromium HTTP/2 fetch(FormData) stream drops
 * - Sends X-Idempotency-Key so retries never create duplicate print requests
 */
export function apiUploadFormData<T>(
  path: string,
  formData: FormData,
  options: {
    auth?: boolean;
    timeoutMs?: number;
    idempotencyKey?: string;
    onProgress?: (percent: number) => void;
  } = {}
): Promise<T> {
  const { auth = false, timeoutMs = 180000, idempotencyKey, onProgress } = options;

  return new Promise<T>((resolve, reject) => {
    if (typeof navigator !== "undefined" && navigator.onLine === false) {
      reject(
        new ApiError(
          "You appear to be offline. Please check your mobile data or Wi-Fi connection and retry.",
          0,
          true
        )
      );
      return;
    }

    const xhr = new XMLHttpRequest();
    xhr.open("POST", buildApiUrl(path), true);
    xhr.timeout = timeoutMs;
    xhr.setRequestHeader("Accept", "application/json");

    if (auth) {
      const token = getAccessToken();
      if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    }
    if (idempotencyKey) {
      xhr.setRequestHeader("X-Idempotency-Key", idempotencyKey);
    }

    xhr.upload.onprogress = (ev) => {
      if (onProgress && ev.lengthComputable && ev.total > 0) {
        onProgress(Math.min(99, Math.round((ev.loaded / ev.total) * 100)));
      }
    };

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        if (onProgress) onProgress(100);
        try {
          resolve(JSON.parse(xhr.responseText) as T);
        } catch {
          reject(new ApiError("Server returned an unreadable response. Please refresh and check.", xhr.status));
        }
      } else {
        const detail = extractErrorDetail(xhr.responseText || "");
        reject(new ApiError(translateHttpStatusError(xhr.status, detail), xhr.status));
      }
    };

    xhr.ontimeout = () => {
      reject(
        new ApiError(
          "Upload timed out while sending your documents. Please check your signal and tap Retry.",
          0,
          true
        )
      );
    };

    xhr.onerror = () => {
      reject(
        new ApiError(
          "Cannot connect to printing server while uploading. Check your internet connection and tap Retry.",
          0,
          true
        )
      );
    };

    xhr.onabort = () => {
      reject(new ApiError("Document upload was interrupted. Please tap Retry.", 0, true));
    };

    try {
      xhr.send(formData);
    } catch (err) {
      reject(translateNetworkError(err));
    }
  });
}

export async function apiDownloadBlob(path: string, auth = true): Promise<Blob> {
  const headers = new Headers();
  if (auth) {
    const token = getAccessToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
  }
  let resp: Response;
  try {
    resp = await fetch(buildApiUrl(path), { headers });
  } catch (err) {
    throw translateNetworkError(err);
  }
  if (!resp.ok) {
    const text = await resp.text().catch(() => "");
    const detail = extractErrorDetail(text);
    throw new ApiError(translateHttpStatusError(resp.status, detail), resp.status);
  }
  return await resp.blob();
}
