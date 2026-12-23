# DocuMind

Ask questions about your PDFs and get answers that point back to the exact page they came from.

Live demo: https://ali-documind.duckdns.org

## What it does

- Sign up, upload a PDF, and ask questions about it once it's processed.
- Every answer lists its sources: the page number and the passage it was based on.
- Follow-up questions work. "What about contractors?" is understood in the context of the previous question.
- Conversations are saved, so they're still there after a reload.

## How it works

When a PDF is uploaded, the API stores the file in S3 and queues it. A Celery worker extracts the text, splits it into chunks, creates embeddings with OpenAI, and saves them in PostgreSQL with pgvector.

When a question comes in, the backend first rewrites it into a standalone question using the recent conversation, finds the most relevant chunks with a vector search, and asks the model to answer using only those chunks. The answer is saved together with its citations.

The browser only talks to the Next.js app. Its `/api` routes forward requests to FastAPI and pass the session cookie along.

## Stack

- **Backend:** Python, FastAPI, SQLAlchemy, Alembic, Celery, LangChain
- **Data:** PostgreSQL with pgvector, Redis, S3
- **Frontend:** Next.js, TypeScript, Tailwind CSS, TanStack Query
- **Infrastructure:** Docker, Terraform, AWS (EC2, S3, ECR, CloudWatch, Parameter Store), Caddy, GitHub Actions

## Project structure

```
backend/          FastAPI app, Celery worker, dispatcher, migrations, tests
frontend/         Next.js app
infrastructure/
  terraform/      AWS resources (state bucket in bootstrap/, everything else in app/)
  deploy/         Production Compose file, Caddyfile, deploy and backup scripts
  localstack/     Local S3 setup
```

## Running locally

You need Docker with the Compose plugin, and Node.js 24 for the frontend.

1. Copy `.env.example` to `.env` in the repository root, and `backend/.env.example` to `backend/.env`. Add your LocalStack auth token to `.env` and your OpenAI key to `backend/.env`.
2. Start the backend from the repository root:

   ```bash
   docker compose up -d --build --wait --wait-timeout 180
   ```

   This starts PostgreSQL, Redis and LocalStack, runs the migrations, and starts the API, worker and dispatcher. The API listens on `http://127.0.0.1:8000`.

3. Start the frontend by following [frontend/README.md](frontend/README.md).

The Postgres password in the root `.env` is inserted into a database URL, so stick to letters, digits, `-`, `.`, `_` and `~`.

After changing backend code, rebuild:

```bash
docker compose stop api worker dispatcher
docker compose up -d --build --wait --wait-timeout 180
```

`docker compose stop` keeps your data. `docker compose down --volumes` deletes it.

## Tests

Backend unit tests, linting and type checks, from `backend/`:

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy
.venv/bin/pytest -m "not integration"
```

Integration tests run against real PostgreSQL, Redis and LocalStack containers and read their settings from `backend/.env.test`:

```bash
docker compose -f compose.test.yml up -d --wait --wait-timeout 180
cd backend
set -a; source .env.test; set +a
.venv/bin/alembic upgrade head
.venv/bin/pytest -m integration
```

The test database lives in memory, so run the migration again whenever the test containers are restarted.

## Deployment

Production runs on a single EC2 instance in AWS. Terraform creates everything: the server, an S3 bucket for documents and backups, two ECR repositories, the IAM roles, a CloudWatch log group, and the settings in Parameter Store. The server has no SSH access; administration goes through Session Manager.

Every merge to `main` runs the tests, builds ARM images for the backend and frontend, pushes them to ECR, and deploys them to the server through Session Manager. GitHub Actions signs in to AWS with OIDC, so no AWS keys are stored in GitHub. Caddy sits in front of the app and takes care of HTTPS.

### Production settings

Secrets such as the database password and the OpenAI key live in Parameter Store under `/documind/production/` and never touch the repository.

With `DOCUMIND_ENVIRONMENT=production`, the backend won't start if:

- `DOCUMIND_DATABASE_URL` still points to the local default database
- `DOCUMIND_RATE_LIMIT_STORAGE_URL` isn't a shared Redis
- `DOCUMIND_OPENAI_API_KEY` or `DOCUMIND_ANSWER_MODEL` is missing
- any of the S3 endpoint or access key settings are set (the server uses its IAM role instead)

### Logs and rate limits

All services log JSON to stdout, which ends up in CloudWatch. API log lines include a `request_id`, also returned in the `X-Request-ID` response header, which makes it easy to follow a single request.

Questions, uploads and sign-in attempts are rate limited. The defaults are in `backend/.env.example` and can be changed with `DOCUMIND_QUESTION_RATE_LIMIT`, `DOCUMIND_UPLOAD_RATE_LIMIT` and `DOCUMIND_LOGIN_RATE_LIMIT`. Going over a limit returns 429 with a `Retry-After` header.

### Backups

The database is backed up to `s3://<documents bucket>/backups/postgres/` every night at about 03:30 UTC, and backups are kept for 30 days. To run one right away, open a Session Manager terminal on the server:

```bash
sudo systemctl start documind-backup.service
sudo journalctl -u documind-backup.service --since today
```

To restore one:

```bash
cd /opt/documind/current
sudo docker compose --env-file .env -f compose.production.yml stop api worker dispatcher
sudo aws s3 cp s3://<documents bucket>/backups/postgres/<backup file> /var/tmp/restore.dump
sudo docker compose --env-file .env -f compose.production.yml exec -T postgres pg_restore --username documind --dbname documind --clean --if-exists < /var/tmp/restore.dump
sudo rm /var/tmp/restore.dump
sudo docker compose --env-file .env -f compose.production.yml start api worker dispatcher
```

## Conversation API

`POST /documents/{document_id}/answer` answers a question and saves it, the answer and the citations together. If something fails, nothing is saved.

Follow-ups are resolved using the last 10 question-and-answer pairs (`DOCUMIND_CONVERSATION_HISTORY_MAX_TURNS`, 1 to 50). The history only helps interpret the question; the answer itself is based on the retrieved passages.

`GET /documents/{document_id}/history` returns the messages and citations in order. It takes `limit` (1 to 100, default 50) and `before_position` for paging back; use `next_before_position` while `has_more` is true.

If two answers are generated from the same history at the same time, only one is saved and the other gets a 409.
