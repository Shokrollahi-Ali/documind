import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";

import { askDocument } from "../api/ask-document";
import { getDocumentHistory } from "../api/get-document-history";
import type { ConversationMessage, ConversationPage } from "../api/get-document-history";
import type { DocumentAnswer } from "../lib/document-answer";
import QuestionPanel from "./question-panel";

vi.mock("../api/ask-document", () => ({
  askDocument: vi.fn(),
  AnswerConflictError: class extends Error {},
}));
vi.mock("../api/get-document-history", () => ({ getDocumentHistory: vi.fn() }));

const documentId = "fdc6e6a9-4585-477e-b53a-2576edb7a0e1";
const noticeAnswer: DocumentAnswer = {
  answer: "Sixty days [chunk 1].",
  sources: [{ chunk_index: 1, page_number: 4, text: "Sixty days notice." }],
};

let savedMessages: ConversationMessage[] = [];

function saveTurn(question: string, answer: DocumentAnswer) {
  const position = savedMessages.length + 1;
  savedMessages.push(
    {
      id: String(position), position, role: "user", content: question,
      created_at: "2026-12-21T12:00:00Z", citations: [],
    },
    {
      id: String(position + 1), position: position + 1, role: "assistant", content: answer.answer,
      created_at: "2026-12-21T12:00:00Z", citations: answer.sources,
    },
  );
}

function historyPage(messages = savedMessages): ConversationPage {
  return { document_id: documentId, messages: [...messages], has_more: false, next_before_position: null };
}

function renderPanel() {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <QuestionPanel documentId={documentId} />
    </QueryClientProvider>,
  );
}

async function askQuestion(question: string) {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Your question"), question);
  await user.click(screen.getByRole("button", { name: "Ask" }));
}

beforeEach(() => {
  savedMessages = [];
  vi.mocked(askDocument).mockReset();
  vi.mocked(getDocumentHistory).mockReset();
  vi.mocked(getDocumentHistory).mockImplementation(async () => historyPage());
});

it("loads saved history when the panel opens", async () => {
  saveTurn("What is the notice period?", noticeAnswer);
  const firstPanel = renderPanel();

  expect(await screen.findByText("What is the notice period?")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Source 1" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Ask" })).toBeEnabled();

  firstPanel.unmount();
  renderPanel();

  expect(await screen.findByText("What is the notice period?")).toBeInTheDocument();
  expect(getDocumentHistory).toHaveBeenCalledTimes(2);
});

it("invites the user to ask once an empty history has loaded", async () => {
  renderPanel();

  expect(await screen.findByText(/Ask anything about this document/)).toBeInTheDocument();
  expect(screen.getByLabelText("Your question")).toHaveValue("");
});

it("shows progress, then refreshes the saved answer and sources", async () => {
  let finishAnswer!: (value: DocumentAnswer) => void;
  vi.mocked(askDocument).mockImplementation((_id, question) => new Promise((resolve) => {
    finishAnswer = (answer) => { saveTurn(question, answer); resolve(answer); };
  }));
  renderPanel();
  await screen.findByText(/Ask anything about this document/);

  await askQuestion("What is the notice period?");

  expect(screen.getByRole("status")).toHaveTextContent("Reading the document");
  expect(screen.getByRole("button", { name: "Asking…" })).toBeDisabled();

  await act(async () => finishAnswer(noticeAnswer));

  expect(await screen.findByRole("button", { name: "Source 1" })).toBeInTheDocument();
  expect(askDocument).toHaveBeenCalledWith(documentId, "What is the notice period?");
  await waitFor(() => expect(screen.getByRole("button", { name: "Ask" })).toBeEnabled());
  expect(screen.getByText("What is the notice period?")).toBeInTheDocument();
  expect(screen.getByLabelText("Your question")).toHaveValue("");
});

it("keeps earlier saved turns when another question is answered", async () => {
  vi.mocked(askDocument).mockImplementation(async (_id, question) => {
    saveTurn(question, noticeAnswer);
    return noticeAnswer;
  });
  renderPanel();
  await screen.findByText(/Ask anything about this document/);

  await askQuestion("First question?");
  await waitFor(() => expect(screen.getByRole("button", { name: "Ask" })).toBeEnabled());
  await askQuestion("Second question?");

  await waitFor(() => expect(screen.getByRole("button", { name: "Ask" })).toBeEnabled());
  expect(screen.getByText("Second question?")).toBeInTheDocument();
  expect(screen.getByText("First question?")).toBeInTheDocument();
});

it("loads older turns when requested", async () => {
  saveTurn("First question?", noticeAnswer);
  saveTurn("Follow-up?", noticeAnswer);
  const older = savedMessages.slice(0, 2);
  const newest = savedMessages.slice(2);
  vi.mocked(getDocumentHistory).mockImplementation(async (_id, _limit, beforePosition) =>
    beforePosition === null
      ? { ...historyPage(newest), has_more: true, next_before_position: 3 }
      : historyPage(older),
  );
  renderPanel();
  const user = userEvent.setup();

  await user.click(await screen.findByRole("button", { name: "Load older messages" }));

  expect(await screen.findByText("First question?")).toBeInTheDocument();
  expect(screen.getByText("Follow-up?")).toBeInTheDocument();
  expect(vi.mocked(getDocumentHistory).mock.calls.map((call) => call[2])).toEqual([null, 3]);
});

it("can retry a failed history load", async () => {
  vi.mocked(getDocumentHistory)
    .mockRejectedValueOnce(new Error("Could not load this conversation. Please try again."))
    .mockImplementation(async () => historyPage());
  renderPanel();
  const user = userEvent.setup();

  expect(await screen.findByRole("alert")).toHaveTextContent("Could not load this conversation");
  expect(screen.getByRole("button", { name: "Ask" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Retry loading" }));

  expect(await screen.findByText(/Ask anything about this document/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Ask" })).toBeEnabled();
});

it("does not send an empty question", async () => {
  const user = userEvent.setup();
  renderPanel();
  await screen.findByText(/Ask anything about this document/);

  await user.click(screen.getByRole("button", { name: "Ask" }));

  expect(screen.getByRole("alert")).toHaveTextContent("Enter a question first.");
  expect(askDocument).not.toHaveBeenCalled();
});

it("shows an answer error and keeps the question for retry", async () => {
  vi.mocked(askDocument).mockRejectedValue(new Error("A valid answer could not be generated"));
  renderPanel();
  await screen.findByText(/Ask anything about this document/);

  await askQuestion("What is the notice period?");

  expect(await screen.findByRole("alert")).toHaveTextContent("A valid answer could not be generated");
  expect(screen.getByLabelText("Your question")).toHaveValue("What is the notice period?");
  expect(screen.getByRole("button", { name: "Ask" })).toBeEnabled();
});
