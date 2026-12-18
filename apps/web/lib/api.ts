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

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const csrf = document.cookie
    .split("; ")
    .find((part) => part.startsWith("sf_csrf="))
    ?.slice("sf_csrf=".length);
  const headers = new Headers(init.headers);
  if (init.body) headers.set("content-type", "application/json");
  if (csrf && init.method && init.method !== "GET") headers.set("x-csrf-token", decodeURIComponent(csrf));
  if (init.method && init.method !== "GET" && !headers.has("idempotency-key")) {
    headers.set("idempotency-key", crypto.randomUUID());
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
  return body as T;
}
