import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { GET } from "./route";

const documentId = "fdc6e6a9-4585-477e-b53a-2576edb7a0e1";

function loadHistory(id = documentId, query = "limit=20&before_position=5") {
  return GET(new Request(`http://localhost/api/documents/${id}/history?${query}`, {
    headers: { Cookie: "private-cookie=value; documind_session=history-session" },
  }), {
    params: Promise.resolve({ documentId: id }),
  });
}

beforeEach(() => {
  vi.stubEnv("DOCUMIND_API_URL", "http://backend:8000/api/");
  vi.stubEnv("DOCUMIND_SESSION_COOKIE_NAME", "documind_session");
  vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

it("forwards pagination with only the session cookie", async () => {
  const page = { document_id: documentId, messages: [], has_more: false, next_before_position: null };
  const fetchMock = vi.fn().mockResolvedValue(Response.json(page));
  vi.stubGlobal("fetch", fetchMock);

  const response = await loadHistory();

  expect(response.status).toBe(200);
  expect(response.headers.get("cache-control")).toBe("no-store");
  expect(await response.json()).toEqual(page);
  const [url, options] = fetchMock.mock.calls[0];
  expect(url.toString()).toBe(`http://backend:8000/api/documents/${documentId}/history?limit=20&before_position=5`);
  expect(options).toMatchObject({ cache: "no-store", redirect: "error" });
  expect(options.headers.get("cookie")).toBe("documind_session=history-session");
});

it("sends the default limit when no pagination is given", async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({}));
  vi.stubGlobal("fetch", fetchMock);

  await loadHistory(documentId, "");

  const [url] = fetchMock.mock.calls[0];
  expect(url.toString()).toBe(`http://backend:8000/api/documents/${documentId}/history?limit=50`);
});

it.each([401, 404, 503])("preserves backend status %i", async (status) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ detail: "Rejected" }, { status })));

  const response = await loadHistory();

  expect(response.status).toBe(status);
  expect(await response.json()).toEqual({ detail: "Rejected" });
});

it.each(["limit=0", "limit=101", "limit=abc", "before_position=0", "before_position=abc"])(
  "rejects invalid pagination %s",
  async (query) => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    expect((await loadHistory(documentId, query)).status).toBe(422);
    expect(fetchMock).not.toHaveBeenCalled();
  },
);

it("rejects unsafe document IDs before contacting the backend", async () => {
  const fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);

  expect((await loadHistory("../other")).status).toBe(422);
  expect(fetchMock).not.toHaveBeenCalled();
});

it("returns a safe error when the backend is unavailable", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("private backend details")));

  const response = await loadHistory();

  expect(response.status).toBe(502);
  expect(await response.text()).not.toContain("private backend details");
});

it("aborts a request that exceeds the history timeout", async () => {
  vi.stubEnv("DOCUMIND_API_TIMEOUT_MS", "10");
  vi.stubGlobal("fetch", vi.fn((_url: URL, options: RequestInit) => new Promise((_resolve, reject) => {
    options.signal?.addEventListener("abort", () => reject(options.signal?.reason), { once: true });
  })));

  expect((await loadHistory()).status).toBe(504);
});
