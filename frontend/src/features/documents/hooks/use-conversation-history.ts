import { useInfiniteQuery } from "@tanstack/react-query";

import { getDocumentHistory } from "../api/get-document-history";
import type { ConversationMessage } from "../api/get-document-history";
import type { DocumentAnswer } from "../lib/document-answer";

export type ConversationTurn = {
  id: string;
  question: string;
  answer: DocumentAnswer;
};

export const conversationHistoryPageSize = 50;

export function getConversationHistoryQueryKey(documentId: string) {
  return ["conversation-history", documentId] as const;
}

function messagesToTurns(messages: ConversationMessage[]): ConversationTurn[] {
  const turns: ConversationTurn[] = [];

  for (let index = 0; index < messages.length; index += 2) {
    const question = messages[index];
    const answer = messages[index + 1];
    turns.push({
      id: question.id,
      question: question.content,
      answer: { answer: answer.content, sources: answer.citations },
    });
  }

  return turns;
}

export function useConversationHistory(documentId: string) {
  const query = useInfiniteQuery({
    queryKey: getConversationHistoryQueryKey(documentId),
    queryFn: ({ pageParam, signal }) =>
      getDocumentHistory(documentId, conversationHistoryPageSize, pageParam, signal),
    initialPageParam: null as number | null,
    getNextPageParam: (lastPage) => lastPage.has_more
      ? lastPage.next_before_position
      : undefined,
    staleTime: 30000,
    retry: false,
  });

  const messages = query.data?.pages.slice().reverse().flatMap((page) => page.messages) ?? [];
  return { ...query, turns: messagesToTurns(messages) };
}
