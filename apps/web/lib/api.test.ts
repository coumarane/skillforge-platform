import { afterEach, describe, expect, it, vi } from "vitest";
import { api, resetIdempotencyKeys, uuid7 } from "./api";

afterEach(() => {
  resetIdempotencyKeys();
});

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

function keyOf(call: unknown[]): string | null {
  const headers = new Headers((call[1] as RequestInit | undefined)?.headers);
  return headers.get("idempotency-key");
}

describe("uuid7", () => {
  it("sets the version and variant bits", () => {
    const value = uuid7();
    expect(value).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  });
});

describe("api idempotency", () => {
  it("reuses the same key when the same action is retried after a failure", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(json({ title: "unavailable" }, 503))
      .mockResolvedValueOnce(json({ id: "inv-1" }, 201));
    const init = { method: "POST", body: JSON.stringify({ eventId: "e-1", email: "casey@example.test" }) };
    await expect(api("/api/v1/invitations", init)).rejects.toMatchObject({ status: 503 });
    await expect(api("/api/v1/invitations", init)).resolves.toEqual({ id: "inv-1" });
    expect(keyOf(fetchMock.mock.calls[0])).toBe(keyOf(fetchMock.mock.calls[1]));
    expect(keyOf(fetchMock.mock.calls[0])).toMatch(/-7[0-9a-f]{3}-/);
  });

  it("issues a new key for a later successful action with the same body", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async () => json({ id: "inv-1" }, 201));
    const init = { method: "POST", body: JSON.stringify({ eventId: "e-1", email: "casey@example.test" }) };
    await api("/api/v1/invitations", init);
    await api("/api/v1/invitations", init);
    expect(keyOf(fetchMock.mock.calls[0])).not.toBe(keyOf(fetchMock.mock.calls[1]));
  });

  it("issues a new key when the request body changes", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(json({ title: "unavailable" }, 503))
      .mockResolvedValueOnce(json({ id: "inv-2" }, 201));
    await expect(
      api("/api/v1/invitations", { method: "POST", body: JSON.stringify({ eventId: "e-1", email: "a@example.test" }) }),
    ).rejects.toMatchObject({ status: 503 });
    await api("/api/v1/invitations", { method: "POST", body: JSON.stringify({ eventId: "e-1", email: "b@example.test" }) });
    expect(keyOf(fetchMock.mock.calls[0])).not.toBe(keyOf(fetchMock.mock.calls[1]));
  });

  it("keeps a caller-supplied key", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ ok: true }));
    await api("/api/v1/attempts/att-1:submit", { method: "POST", headers: { "idempotency-key": "caller-key" } });
    expect(keyOf(fetchMock.mock.calls[0])).toBe("caller-key");
  });
});
