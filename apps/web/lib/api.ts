export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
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
  const body = text ? JSON.parse(text) : null;
  if (!response.ok) {
    throw new ApiError(body?.detail || `${response.status}`, response.status);
  }
  return body as T;
}
