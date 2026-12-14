// One typed client for every request. Errors follow the backend contract:
// { error: { code, message, details, request_id } }.
const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api";

export interface FieldIssue { field: (string | number)[]; message: string; type?: string }
export interface ApiErrorBody {
  code: string;
  message: string;
  details: Record<string, unknown> | null;
  request_id: string | null;
}

export class ApiError extends Error {
  status: number;
  code: string;
  details: Record<string, unknown> | null;
  requestId: string | null;
  constructor(status: number, body: ApiErrorBody) {
    super(body.message);
    this.status = status;
    this.code = body.code;
    this.details = body.details ?? null;
    this.requestId = body.request_id && body.request_id !== "-" ? body.request_id : null;
  }
  /** Field issues from FastAPI request validation, keyed by last path segment. */
  get issues(): FieldIssue[] {
    const raw = this.details?.issues;
    return Array.isArray(raw) ? (raw as FieldIssue[]) : [];
  }
  issueFor(field: string): string | undefined {
    return this.issues.find((i) => i.field[i.field.length - 1] === field)?.message;
  }
  /** True when the outcome of a mutation is unknown (no usable response). */
  get uncertain(): boolean {
    return this.status === 0 || this.status >= 500;
  }
}

export class NetworkError extends ApiError {
  constructor(message = "Could not reach the server. Check that the backend is running and try again.") {
    super(0, { code: "network_error", message, details: null, request_id: null });
  }
}

async function toError(res: Response): Promise<ApiError> {
  let body: ApiErrorBody | null = null;
  try {
    const json = await res.json();
    if (json?.error?.code) body = json.error as ApiErrorBody;
  } catch { /* not JSON */ }
  return new ApiError(
    res.status,
    body ?? {
      code: `http_${res.status}`,
      message: res.status === 502 || res.status === 504
        ? "The backend is not reachable through the proxy."
        : `Request failed (${res.status}).`,
      details: null,
      request_id: res.headers.get("x-request-id"),
    },
  );
}

async function send(path: string, init: RequestInit): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, init);
  } catch (e) {
    if ((e as Error)?.name === "AbortError") throw e;
    throw new NetworkError();
  }
  if (!res.ok) throw await toError(res);
  return res;
}

export function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  return (await send(path, { signal, headers: { Accept: "application/json" } })).json();
}
export async function sendJson<T>(method: "POST" | "PATCH" | "DELETE", path: string, body?: unknown): Promise<T> {
  const res = await send(path, {
    method,
    headers: { Accept: "application/json", ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  return res.json();
}
/** Multipart upload. The browser sets the boundary, so no Content-Type header here. */
export async function sendForm<T>(path: string, form: FormData): Promise<T> {
  return (await send(path, { method: "POST", body: form, headers: { Accept: "application/json" } })).json();
}

export interface Download { blob: Blob; filename: string | null }
export async function getBlob(path: string): Promise<Download> {
  const res = await send(path, {});
  const cd = res.headers.get("content-disposition") ?? "";
  const m = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(cd);
  const raw = m?.[1] ?? m?.[2] ?? null;
  let filename: string | null = null;
  if (raw) { try { filename = decodeURIComponent(raw); } catch { filename = raw; } }
  return { blob: await res.blob(), filename };
}
