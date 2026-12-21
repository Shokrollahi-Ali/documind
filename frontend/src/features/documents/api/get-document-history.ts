import { checkSession } from "@/lib/client/session-expired";
import { getDocumentHistoryPath } from "./document-routes";

export type ConversationCitation = {
  chunk_index: number;
  page_number: number;
  text: string;
};

export type ConversationMessage = {
  id: string;
  position: number;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  citations: ConversationCitation[];
};

export type ConversationPage = {
  document_id: string;
  messages: ConversationMessage[];
  has_more: boolean;
  next_before_position: number | null;
};

function isCitation(value: unknown): value is ConversationCitation {
  if (typeof value !== "object" || value === null) return false;
  const citation = value as Record<string, unknown>;
  return Number.isInteger(citation.chunk_index) && Number(citation.chunk_index) >= 0 &&
    Number.isInteger(citation.page_number) && Number(citation.page_number) > 0 &&
    typeof citation.text === "string" && citation.text.trim().length > 0;
}

function isMessage(value: unknown): value is ConversationMessage {
  if (typeof value !== "object" || value === null) return false;
  const message = value as Record<string, unknown>;
  return typeof message.id === "string" && message.id.length > 0 &&
    Number.isSafeInteger(message.position) && Number(message.position) > 0 &&
    (message.role === "user" || message.role === "assistant") &&
    typeof message.content === "string" && message.content.trim().length > 0 &&
    typeof message.created_at === "string" && message.created_at.length > 0 &&
    Array.isArray(message.citations) && message.citations.every(isCitation);
}

function isConversationPage(value: unknown): value is ConversationPage {
  if (typeof value !== "object" || value === null) return false;
  const page = value as Record<string, unknown>;
  return typeof page.document_id === "string" &&
    Array.isArray(page.messages) && page.messages.every(isMessage) &&
    typeof page.has_more === "boolean" &&
    (page.next_before_position === null ||
      (Number.isSafeInteger(page.next_before_position) && Number(page.next_before_position) > 0));
}

export async function getDocumentHistory(
  documentId: string,
  limit: number,
  beforePosition: number | null,
  signal: AbortSignal,
): Promise<ConversationPage> {
  const query = new URLSearchParams({ limit: String(limit) });
  if (beforePosition !== null) query.set("before_position", String(beforePosition));

  const response = await fetch(`${getDocumentHistoryPath(documentId)}?${query}`, {
    signal,
    cache: "no-store",
  });
  checkSession(response);
  if (!response.ok) throw new Error("Could not load this conversation. Please try again.");

  const page: unknown = await response.json().catch(() => null);
  if (!isConversationPage(page) || page.document_id !== documentId || page.messages.length > limit) {
    throw new Error("The document service returned an unexpected response.");
  }
  return page;
}
