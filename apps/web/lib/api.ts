export class ApiError extends Error {
  readonly status: number;
  readonly correlationId: string | null;

  constructor(message: string, status: number, correlationId: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.correlationId = correlationId;
  }
}

const actionKeys = new Map<string, string>();

/** UUID v7. Timestamp in the high bits, random in the rest. */
export function uuid7(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  let timestamp = Date.now();
  for (let index = 5; index >= 0; index -= 1) {
    bytes[index] = timestamp % 256;
    timestamp = Math.floor(timestamp / 256);
  }
  bytes[6] = (bytes[6] & 0x0f) | 0x70;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function actionId(method: string, path: string, body: BodyInit | null | undefined): string {
  return `${method.toUpperCase()} ${path} ${typeof body === "string" ? body : ""}`;
}

/** One key per in-flight or failed user action. A later success drops it so the next action gets a new key. */
export function idempotencyKeyFor(method: string, path: string, body?: BodyInit | null): string {
  const id = actionId(method, path, body);
  const existing = actionKeys.get(id);
  if (existing) return existing;
  const key = uuid7();
  actionKeys.set(id, key);
  return key;
}

export function releaseIdempotencyKey(method: string, path: string, body?: BodyInit | null): void {
  actionKeys.delete(actionId(method, path, body));
}

export function resetIdempotencyKeys(): void {
  actionKeys.clear();
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const csrf = document.cookie
    .split("; ")
    .find((part) => part.startsWith("sf_csrf="))
    ?.slice("sf_csrf=".length);
  const headers = new Headers(init.headers);
  const method = init.method ?? "GET";
  if (init.body) headers.set("content-type", "application/json");
  if (csrf && method !== "GET") headers.set("x-csrf-token", decodeURIComponent(csrf));
  const mutating = method !== "GET";
  const callerKey = headers.has("idempotency-key");
  if (mutating && !callerKey) {
    headers.set("idempotency-key", idempotencyKeyFor(method, path, init.body));
  }
  const response = await fetch(path, { ...init, headers, credentials: "include" });
  const text = await response.text();
  let body: { detail?: string; title?: string; correlationId?: string } | null = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (!response.ok) {
    const correlationId = body?.correlationId || response.headers.get("x-correlation-id");
    throw new ApiError(body?.detail || body?.title || `Request failed (${response.status})`, response.status, correlationId);
  }
  if (mutating && !callerKey) releaseIdempotencyKey(method, path, init.body);
  return body as T;
}
