import { afterEach, expect, it, vi } from "vitest";

import { SessionExpiredError } from "@/lib/client/session-expired";
import { getDocumentHistory } from "./get-document-history";

const documentId = "fdc6e6a9-4585-477e-b53a-2576edb7a0e1";
const page = {
  document_id: documentId,
  messages: [
    {
      id: "4fad948a-3958-4aa5-b14b-ef475e049a8f",
      position: 2,
      role: "assistant",
      content: "Sixty days [chunk 1].",
      created_at: "2026-12-21T12:00:00Z",
      citations: [{ chunk_index: 1, page_number: 4, text: "Sixty days notice." }],
    },
  ],
  has_more: true,
  next_before_position: 2,
};

afterEach(() => vi.unstubAllGlobals());

it("loads a page with its cursor and passes cancellation", async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json(page));
  vi.stubGlobal("fetch", fetchMock);
  const signal = new AbortController().signal;

  await expect(getDocumentHistory(documentId, 50, 3, signal)).resolves.toEqual(page);
  expect(fetchMock).toHaveBeenCalledWith(
    `/api/documents/${documentId}/history?limit=50&before_position=3`,
    { signal, cache: "no-store" },
  );
});

it("reports an expired session", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 401 })));

  await expect(getDocumentHistory(documentId, 50, null, new AbortController().signal))
    .rejects.toBeInstanceOf(SessionExpiredError);
});

it.each([
  { ...page, document_id: "another-document" },
  { ...page, messages: [{ ...page.messages[0], role: "system" }] },
  { ...page, messages: [{ ...page.messages[0], citations: [{ chunk_index: 1, page_number: 0, text: "Invalid" }] }] },
  { ...page, next_before_position: "2" },
])("rejects malformed history", async (payload) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(payload)));

  await expect(getDocumentHistory(documentId, 50, null, new AbortController().signal))
    .rejects.toThrow("unexpected response");
});

it("reports a failed history request", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ detail: "Unavailable" }, { status: 503 })));

  await expect(getDocumentHistory(documentId, 50, null, new AbortController().signal))
    .rejects.toThrow("Could not load this conversation");
});
