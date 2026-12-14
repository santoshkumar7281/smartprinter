/**
 * Centralized API & WebSocket configuration for SmartPrinter Web Platform.
 *
 * Production deployments support either:
 *  - Same-origin unified deployment (leave VITE_API_URL empty -> uses window.location.origin)
 *  - Split deployment via VITE_API_URL or VITE_API_BASE_URL (e.g. https://api.smartprinter.in)
 *
 * Production builds automatically ignore accidental localhost/127.0.0.1 API URLs.
 */

function sanitizeApiBase(raw: string | undefined): string {
  const trimmed = (raw || "").trim().replace(/\/+$/, "").replace(/\/api\/v1$/i, "");
  if (!trimmed) return "";

  if (import.meta.env.PROD) {
    try {
      const parsed = new URL(trimmed);
      if (parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1") {
        return "";
      }
      if (
        typeof window !== "undefined" &&
        window.location.protocol === "https:" &&
        parsed.protocol === "http:"
      ) {
        parsed.protocol = "https:";
        return parsed.toString().replace(/\/+$/, "");
      }
    } catch {
      return "";
    }
  }
  return trimmed;
}

export const API_BASE_URL = sanitizeApiBase(
  import.meta.env.VITE_API_URL || import.meta.env.VITE_API_BASE_URL
);

export const API_V1_PREFIX = `${API_BASE_URL}/api/v1`;

export function buildApiUrl(path: string): string {
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${API_V1_PREFIX}${normalized}`;
}

export function buildWsUrl(path: string): string {
  const normalized = path.startsWith("/") ? path : `/${path}`;
  const explicitWs = (import.meta.env.VITE_WS_BASE_URL || "").trim().replace(/\/+$/, "");
  if (explicitWs) {
    if (
      !import.meta.env.PROD ||
      (!explicitWs.includes("localhost") && !explicitWs.includes("127.0.0.1"))
    ) {
      return `${explicitWs}/api/v1${normalized}`;
    }
  }
  if (API_BASE_URL) {
    const wsFromApi = API_BASE_URL.replace(/^https:/i, "wss:").replace(/^http:/i, "ws:");
    return `${wsFromApi}/api/v1${normalized}`;
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/api/v1${normalized}`;
}

// Used ONLY on the shop owner's Windows PC during Step 3 printer auto-detection
export const LOCAL_DESKTOP_BRIDGE_URL =
  import.meta.env.VITE_LOCAL_DESKTOP_BRIDGE_URL || "http://127.0.0.1:47891";
