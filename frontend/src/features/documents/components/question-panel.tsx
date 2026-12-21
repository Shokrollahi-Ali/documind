"use client";

import Button from "@/components/button";

import { useConversationHistory } from "../hooks/use-conversation-history";
import { useDocumentConversation } from "../hooks/use-document-conversation";
import ConversationThread from "./conversation-thread";
import QuestionForm from "./question-form";
import styles from "./document-workspace.module.css";

export default function QuestionPanel({ documentId }: { documentId: string }) {
  const history = useConversationHistory(documentId);
  const { askQuestion, isAsking, pendingQuestion, errorMessage } = useDocumentConversation(documentId);

  return (
    <div className={styles.questionPanel}>
      <div className={styles.messages} role="region" aria-label="Conversation messages" tabIndex={0}>
        {history.isPending && <p role="status" className="text-sm text-zinc-600 dark:text-zinc-400">Loading conversation…</p>}
        {history.isError && !history.isFetchNextPageError && (
          <div role="alert">
            <p>{history.error.message}</p>
            <Button size="sm" className="mt-2" onClick={() => void history.refetch()}>Retry loading</Button>
          </div>
        )}
        {history.data && (
          <>
            {history.hasNextPage && (
              <Button
                size="sm"
                className="mb-4"
                disabled={history.isFetchingNextPage}
                onClick={() => void history.fetchNextPage()}
              >
                {history.isFetchingNextPage ? "Loading older messages…" : "Load older messages"}
              </Button>
            )}
            {history.isFetchNextPageError && <p role="alert">Older messages could not be loaded. Try again.</p>}
            <ConversationThread turns={history.turns} pendingQuestion={pendingQuestion} />
          </>
        )}
      </div>
      <div className={styles.composer}>
        <QuestionForm
          isAsking={isAsking}
          isDisabled={!history.data}
          errorMessage={errorMessage}
          onAsk={askQuestion}
        />
      </div>
    </div>
  );
}
