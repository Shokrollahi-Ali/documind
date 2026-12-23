# documind
RAG-based document Q&amp;A app built with FastAPI, PostgreSQL/pgvector, and LangChain. Upload documents and query them with natural language.

## Local backend with Docker

The backend runs as three long-running services using one image: the FastAPI API, a Celery worker, and the processing dispatcher. A separate migration service applies Alembic migrations before those services start.

This Compose setup is for local development. It uses LocalStack and exposes the API only on the host's loopback interface. Production hosting and HTTPS are separate deployment work.

### Configuration

Use Docker Engine with the Compose and Buildx plugins. Create the root `.env` and `backend/.env` from their respective `.env.example` files if they do not already exist. Keep existing configuration when upgrading an existing checkout.

The root `.env` supplies `POSTGRES_PASSWORD`, `LOCALSTACK_AUTH_TOKEN`, `DOCUMIND_S3_BUCKET`, and `DOCUMIND_S3_REGION`. The database password must match the existing PostgreSQL volume. The local Compose database URL interpolates this password directly, so use URL-unreserved characters: letters, digits, hyphens, periods, underscores, and tildes.

The backend reads its remaining settings from `backend/.env`, including `DOCUMIND_OPENAI_API_KEY`, `DOCUMIND_ANSWER_MODEL`, and the local S3 credentials. Compose overrides database, Redis, and S3 addresses with Docker service names. Environment files are supplied at runtime and are excluded from the image.

Optional root `.env` settings:

| Setting | Default | Purpose |
| --- | --- | --- |
| `DOCUMIND_WORKER_CONCURRENCY` | `2` | Number of Celery worker processes. |
| `DOCUMIND_WORKER_STOP_GRACE_PERIOD` | `5m` | Time allowed for worker shutdown before Docker force-stops it. |

### Start and verify

Stop API, Celery worker, and dispatcher processes started manually before switching to Compose. This frees port 8000 and ensures jobs are handled by the containerized worker.

Run from the repository root:

```bash
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 180
docker compose ps --all
docker compose logs --tail=100 migrate api worker dispatcher
```

The `migrate` container should finish with exit code 0. The API should become healthy, and the worker and dispatcher should remain running. The API health check uses `/ready` to check database connectivity. A running worker or dispatcher still requires a functional check: upload a text-based PDF through the frontend, wait for Ready to ask, then ask a question and check its sources.

Start the frontend separately using [its instructions](frontend/README.md). Its backend URL remains `http://127.0.0.1:8000`.

### Updates and shutdown

After backend code or dependency changes, rebuild and recreate the backend services. Stop them first so migrations run without the previous application version processing requests:

```bash
docker compose stop api worker dispatcher
docker compose up -d --build --wait --wait-timeout 180
```

To stop the full stack while retaining its data:

```bash
docker compose stop
```

Named volumes retain PostgreSQL, Redis, and LocalStack data. Do not use `docker compose down --volumes` unless you intend to delete that data.

Long-running services use `restart: unless-stopped`. Docker must itself start on boot; explicitly stopped containers stay stopped. Compose dependency checks apply during Compose startup, not Docker daemon restart, and restart policies do not restart a container merely because its health check fails.

## Production configuration

With `DOCUMIND_ENVIRONMENT=production`, the backend refuses to start unless:

- `DOCUMIND_DATABASE_URL` points to a production database, not the local default.
- `DOCUMIND_RATE_LIMIT_STORAGE_URL` points to a shared Redis, so every API container uses the same counters.
- `DOCUMIND_OPENAI_API_KEY` and `DOCUMIND_ANSWER_MODEL` are set.
- `DOCUMIND_S3_ENDPOINT_URL`, `DOCUMIND_S3_ACCESS_KEY_ID`, and `DOCUMIND_S3_SECRET_ACCESS_KEY` are not set. Containers reach S3 through their IAM role.

The frontend requires `DOCUMIND_APP_ORIGIN` in production.

All services write JSON logs to standard output. API log lines include a `request_id`, which is also returned in the `X-Request-ID` response header.

Questions, uploads, and sign-in attempts are rate limited. Defaults are set in `backend/.env.example` and can be changed with `DOCUMIND_QUESTION_RATE_LIMIT`, `DOCUMIND_UPLOAD_RATE_LIMIT`, and `DOCUMIND_LOGIN_RATE_LIMIT`. A request over the limit returns 429 with a `Retry-After` header.

### Database backups

The production server backs up PostgreSQL every day at about 03:30 UTC to `s3://<documents bucket>/backups/postgres/`. Backups older than 30 days are deleted automatically. To run a backup now, open a Session Manager terminal on the server and run:

```bash
sudo systemctl start documind-backup.service
sudo journalctl -u documind-backup.service --since today
```

To restore a backup, stop the services that write to the database, copy the dump from S3, and restore it into the running PostgreSQL container:

```bash
cd /opt/documind/current
sudo docker compose --env-file .env -f compose.production.yml stop api worker dispatcher
sudo aws s3 cp s3://<documents bucket>/backups/postgres/<backup file> /var/tmp/restore.dump
sudo docker compose --env-file .env -f compose.production.yml exec -T postgres pg_restore --username documind --dbname documind --clean --if-exists < /var/tmp/restore.dump
sudo rm /var/tmp/restore.dump
sudo docker compose --env-file .env -f compose.production.yml start api worker dispatcher
```

## Document conversation history

Each document has one conversation. `POST /documents/{document_id}/answer` saves the original question, answer, and source citations together after a successful response is generated. Failed requests save no partial turn. The response format remains unchanged.

For follow-up questions, the backend uses the most recent 10 question-and-answer pairs to resolve references such as "it" before retrieving document passages. Set `DOCUMIND_CONVERSATION_HISTORY_MAX_TURNS` in `backend/.env` to change this window (1–50). The complete history stays in PostgreSQL. Prior messages help interpret the question; retrieved passages remain the evidence for the answer. Follow-ups use an additional model request to resolve the question.

`GET /documents/{document_id}/history` returns messages and their citations in chronological order. It accepts `limit` (1–100, default 50) and `before_position` for older messages. Use `next_before_position` when `has_more` is true. A document with no messages returns an empty history. Both endpoints require the document owner's session. Deleting the document deletes its history.

If two requests generate answers from the same history, only one turn is saved; the other receives HTTP 409. Reload history before retrying. Database connections are released during model requests.

This backend milestone supports follow-ups through the existing question form. Loading saved history into the frontend after a page reload is a separate milestone.

### Backend checks

Run lint, formatting, types, and unit tests from `backend`:

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy
.venv/bin/pytest -m "not integration"
```

Integration tests read `backend/.env.test`; explicit environment variables take precedence. The configuration must select the test environment, `documind_test` database, and `documind-documents-test` bucket. Start test services from the repository root, then apply migrations using the test configuration:

```bash
docker compose -f compose.test.yml up -d --wait --wait-timeout 180
cd backend
set -a
source .env.test
set +a
.venv/bin/alembic upgrade head
.venv/bin/pytest -m integration
```
