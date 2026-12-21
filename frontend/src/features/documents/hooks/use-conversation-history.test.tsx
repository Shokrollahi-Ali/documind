import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, expect, it, vi } from "vitest";

import { getDocumentHistory } from "../api/get-document-history";
import type { ConversationMessage, ConversationPage } from "../api/get-document-history";
import { useConversationHistory } from "./use-conversation-history";

vi.mock("../api/get-document-history", () => ({ getDocumentHistory: vi.fn() }));

const documentId = "fdc6e6a9-4585-477e-b53a-2576edb7a0e1";

function message(position: number, role: ConversationMessage["role"], content: string): ConversationMessage {
  return {
    id: String(position),
    position,
    role,
    content,
    created_at: "2026-12-21T12:00:00Z",
    citations: role === "assistant"
      ? [{ chunk_index: 1, page_number: 4, text: "Source passage." }]
      : [],
  };
}

const newestPage: ConversationPage = {
  document_id: documentId,
  messages: [message(3, "user", "Follow-up?"), message(4, "assistant", "Second answer [chunk 1].")],
  has_more: true,
  next_before_position: 3,
};

const olderPage: ConversationPage = {
  document_id: documentId,
  messages: [message(1, "user", "First question?"), message(2, "assistant", "First answer [chunk 1].")],
  has_more: false,
  next_before_position: null,
};

function createWrapper() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
  };
}

beforeEach(() => vi.mocked(getDocumentHistory).mockReset());

it("loads the latest conversation and then older turns in order", async () => {
  vi.mocked(getDocumentHistory).mockImplementation(async (_documentId, _limit, beforePosition) =>
    beforePosition === null ? newestPage : olderPage,
  );
  const { result } = renderHook(() => useConversationHistory(documentId), { wrapper: createWrapper() });

  await waitFor(() => expect(result.current.turns).toHaveLength(1));
  expect(result.current.turns[0]).toEqual({
    id: "3",
    question: "Follow-up?",
    answer: {
      answer: "Second answer [chunk 1].",
      sources: [{ chunk_index: 1, page_number: 4, text: "Source passage." }],
    },
  });

  await act(async () => { await result.current.fetchNextPage(); });

  await waitFor(() =>
    expect(result.current.turns.map((turn) => turn.question)).toEqual(["First question?", "Follow-up?"]),
  );
  expect(result.current.hasNextPage).toBe(false);
  expect(vi.mocked(getDocumentHistory).mock.calls.map((call) => call[2])).toEqual([null, 3]);
});

it("offers a retry when loading fails", async () => {
  vi.mocked(getDocumentHistory)
    .mockRejectedValueOnce(new Error("Could not load this conversation. Please try again."))
    .mockResolvedValueOnce({ ...olderPage, messages: [] });
  const { result } = renderHook(() => useConversationHistory(documentId), { wrapper: createWrapper() });

  await waitFor(() => expect(result.current.isError).toBe(true));
  await act(async () => { await result.current.refetch(); });

  await waitFor(() => expect(result.current.isSuccess).toBe(true));
  expect(result.current.turns).toEqual([]);
});
