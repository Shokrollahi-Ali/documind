# DocuMind frontend

The frontend is a Next.js app built with TypeScript, Tailwind CSS, and TanStack Query. Users can create an account, upload PDFs, see when a document is ready, and ask questions about it. Answers link to the pages and passages used to write them.

## What the app does

- Keeps the session in an HttpOnly cookie. The browser does not store a token in JavaScript or local storage.
- Uploads one PDF as soon as the user selects it, then shows whether processing is still underway, finished, or failed.
- Lists documents from newest to oldest and lets the user delete one after confirmation.
- Shows saved questions, answers, and citations for each document. Older messages can be loaded when needed.


## Run locally

Use Node.js 24. Set up and start the backend as described in the [project README](../README.md). From the repository root, the backend starts with:

```bash
docker compose up -d --build --wait --wait-timeout 180
```

To ask questions, set `DOCUMIND_OPENAI_API_KEY` and `DOCUMIND_ANSWER_MODEL` in `backend/.env`.

Then, from `frontend/`:

```bash
cp .env.example .env.local
npm run dev
```

Restart the dev server after changing an environment setting.


## Request flow

The frontend forwards authentication requests to `/auth/...` and document requests to `/documents/...`. This includes upload, list, delete, answers, and conversation history.


The document list refreshes every three seconds while a document is processing and stops refreshing when the tab is hidden. Only one question per document can be in progress at a time. A 401 response sends the user back to sign-in.


## Checks

Run these commands from `frontend/`:

```bash
npm run lint
npm test
npm run typecheck
npm run build
```
