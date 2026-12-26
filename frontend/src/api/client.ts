function normalizeApiBase(raw: string | undefined): string {
  let cleaned = (raw || '/api').trim().replace(/\/+$/, '');
  if (!cleaned) return '/api';
  if (!/^https?:\/\//i.test(cleaned) && !cleaned.startsWith('/') && cleaned.includes('.')) {
    cleaned = `https://${cleaned}`;
  }
  // If user configured an origin-only URL (e.g. https://my-backend.onrender.com), append /api automatically
  if (/^https?:\/\/[^/]+$/i.test(cleaned)) {
    return `${cleaned}/api`;
  }
  return cleaned;
}

const API_BASE = normalizeApiBase(import.meta.env.VITE_API_BASE_URL);
const REQUEST_TIMEOUT_MS = 30000;

let cachedCsrfToken: string | null = null;

export function setCsrfToken(token: string | null) {
  cachedCsrfToken = token;
}

function readCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2]) : null;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

function formatErrorFallback(status: number, bodyText: string): string {
  if (status === 502 || status === 503 || status === 504) {
    if (bodyText.includes('DNS_HOSTNAME_NOT_FOUND')) {
      return 'Backend server URL is not configured or unreachable (HTTP 502: DNS_HOSTNAME_NOT_FOUND). Redeploy from the repository root (so /api/index.py handles /api/*) or set a valid backend URL in Vercel.';
    }
    if (bodyText.includes('FUNCTION_INVOCATION_FAILED')) {
      return 'Backend serverless function failed to start (HTTP 502/500). Check Vercel Runtime Logs and verify DATABASE_URL and JWT_SECRET_KEY are set.';
    }
    return `Backend server is temporarily unavailable or unreachable (HTTP ${status}). Please check that the backend service is running.`;
  }
  if (status === 404 && !bodyText.trim().startsWith('{')) {
    return 'API endpoint not found (HTTP 404). Verify VITE_API_BASE_URL or the Vercel /api rewrite destination.';
  }
  return `Request failed (${status})`;
}

export async function apiRequest<T = any>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  const headers = new Headers(options.headers || {});

  if (!(options.body instanceof FormData) && options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrf = cachedCsrfToken || readCookie('jnanasiri_csrf');
    if (csrf) {
      headers.set('X-CSRF-Token', csrf);
    }
  }

  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${normalizedPath}`, {
      ...options,
      method,
      headers,
      credentials: 'include',
      signal: options.signal || controller.signal,
    });
  } catch (err: any) {
    clearTimeout(timer);
    if (err?.name === 'AbortError') {
      throw new ApiError('Request timed out while contacting the server. Please try again.', 504);
    }
    throw new ApiError('Unable to reach the backend server. Please check your connection and backend URL.', 0);
  } finally {
    clearTimeout(timer);
  }

  if (!res.ok) {
    const bodyText = await res.text().catch(() => '');
    let msg = formatErrorFallback(res.status, bodyText);
    try {
      const data = JSON.parse(bodyText);
      if (typeof data.detail === 'string') {
        msg = data.detail;
      } else if (Array.isArray(data.detail) && data.detail[0]?.msg) {
        msg = data.detail[0].msg;
      }
    } catch {
      // Keep meaningful fallback message for HTML/text gateway errors
    }
    throw new ApiError(msg, res.status);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return res.json();
}

export async function apiFetchBytes(path: string): Promise<ArrayBuffer> {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const res = await fetch(`${API_BASE}${normalizedPath}`, {
    method: 'GET',
    credentials: 'include',
    cache: 'no-store',
  });
  if (!res.ok) {
    let msg = `Unable to load document (HTTP ${res.status})`;
    try {
      const err = await res.json();
      msg = err.detail || msg;
    } catch {
      // ignore
    }
    throw new ApiError(msg, res.status);
  }
  return res.arrayBuffer();
}

export async function apiDownloadReport(path: string, filename: string): Promise<void> {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const res = await fetch(`${API_BASE}${normalizedPath}`, {
    method: 'GET',
    credentials: 'include',
  });
  if (!res.ok) {
    throw new ApiError(`Failed to export report (HTTP ${res.status}).`, res.status);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
