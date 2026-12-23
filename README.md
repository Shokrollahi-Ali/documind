# DocuMind

DocuMind lets you upload a PDF and ask questions about it. Answers include the page and passage they came from, so you can check the source. You can also ask follow-up questions, and your conversation stays available after you reload the page.

Live demo: https://ali-documind.duckdns.org

## How it works

The backend stores each PDF in S3 and sends it to a Celery worker. The worker extracts the text, splits it into chunks, creates embeddings with OpenAI, and saves them in PostgreSQL with pgvector.

When you ask a question, the backend uses recent conversation history to understand follow-ups. It searches the saved chunks, sends the relevant passages to the model, and saves the answer with its citations.

The browser sends requests to the Next.js app. Its `/api` routes forward them to FastAPI and pass along the session cookie.

## Tech stack

- **Backend:** Python, FastAPI, SQLAlchemy, Alembic, Celery, LangChain
- **Data:** PostgreSQL with pgvector, Redis, S3
- **Frontend:** Next.js, TypeScript, Tailwind CSS, TanStack Query
- **Operations:** Docker, Terraform, AWS, Caddy, GitHub Actions

## Project layout

- `backend/`: API, document processing, database migrations, and tests
- `frontend/`: web app
- `infrastructure/terraform/`: AWS resources
- `infrastructure/deploy/`: production deployment and backup files
- `infrastructure/localstack/`: local S3 setup

## Run locally

You need Docker with the Compose plugin and Node.js 24.

1. Copy `.env.example` to `.env` in the repository root. Copy `backend/.env.example` to `backend/.env`. Add your LocalStack auth token to the root `.env` and your OpenAI key to `backend/.env`.
2. From the repository root, start the backend services:

   ```bash
   docker compose up -d --build --wait --wait-timeout 180
   ```

   Compose starts PostgreSQL, Redis, LocalStack, the API, the worker, and the dispatcher. It also runs the database migrations. The API is available at `http://127.0.0.1:8000`.

3. Follow [frontend/README.md](frontend/README.md) to start the web app.

The PostgreSQL password in the root `.env` becomes part of a database URL. Use only letters, digits, `-`, `.`, `_`, and `~`.

For backend development, tests, and production details, see [backend/README.md](backend/README.md).

## Deployment

Production runs on one AWS EC2 instance. Terraform manages the server, S3 bucket, ECR repositories, IAM roles, CloudWatch logs, and settings in Parameter Store. Caddy handles HTTPS. Administration uses Session Manager rather than SSH.

Merges to `main` run checks, build backend and frontend images, push them to ECR, and deploy them through Session Manager. GitHub Actions uses OIDC to sign in to AWS.
