import { useMutation, useMutationState, useQueryClient } from "@tanstack/react-query";

import { AnswerConflictError, askDocument } from "../api/ask-document";
import { getConversationHistoryQueryKey } from "./use-conversation-history";

export function getDocumentAnswerMutationKey(documentId: string) {
  return ["document-answer", documentId] as const;
}

export function useDocumentConversation(documentId: string) {
  const queryClient = useQueryClient();
  const mutationKey = getDocumentAnswerMutationKey(documentId);
  const requests = useMutationState({
    filters: { mutationKey, exact: true },
    select: (mutation) => ({
      status: mutation.state.status,
      question: typeof mutation.state.variables === "string" ? mutation.state.variables : undefined,
      errorMessage: mutation.state.error?.message ?? null,
    }),
  });
  const latestRequest = requests.at(-1);
  const isAsking = latestRequest?.status === "pending";

  const asking = useMutation({
    mutationKey,
    mutationFn: (question: string) => askDocument(documentId, question),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: getConversationHistoryQueryKey(documentId) });
    },
    onError: async (error) => {
      if (error instanceof AnswerConflictError) {
        await queryClient.invalidateQueries({ queryKey: getConversationHistoryQueryKey(documentId) });
      }
    },
    retry: false,
  });

  function askQuestion(question: string, onAnswered: () => void) {
    if (queryClient.isMutating({ mutationKey, exact: true }) > 0) return;
    asking.mutate(question, { onSuccess: onAnswered });
  }

  return {
    askQuestion,
    isAsking,
    pendingQuestion: isAsking ? latestRequest.question : undefined,
    errorMessage: latestRequest?.errorMessage ?? null,
  };
}
