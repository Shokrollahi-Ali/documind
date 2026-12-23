# DocuMind backend

The backend handles accounts, PDF uploads, document processing, search, and answers. It uses FastAPI for HTTP requests, Celery for background work, PostgreSQL with pgvector for document data and embeddings, Redis for the queue and rate limits, and S3 for PDF storage.

## Document flow

An upload saves the PDF in S3 and creates a processing request. The dispatcher sends that request to Celery. A worker extracts the text, splits it into chunks, creates embeddings, and stores the chunks in PostgreSQL.

When a user asks a question, the API uses recent conversation history to turn a follow-up into a standalone question. It searches for relevant chunks and asks the model to answer from those passages. The original question, answer, and citations are saved together after a successful response.

## Run locally

Copy `.env.example` to `.env` in this directory and add your OpenAI key. The root [README](../README.md) explains the LocalStack token and the full local setup.

From the repository root, start the stack:

```bash
docker compose up -d --build --wait --wait-timeout 180
```

The API runs at `http://127.0.0.1:8000`. After changing backend code, rebuild the services:

```bash
docker compose stop api worker dispatcher
docker compose up -d --build --wait --wait-timeout 180
```

`docker compose stop` keeps local data. `docker compose down --volumes` removes it.

## Checks

Run these commands from `backend/`:

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy
.venv/bin/pytest -m "not integration"
```

Integration tests use PostgreSQL, Redis, and LocalStack. From the repository root, start the test stack:

```bash
docker compose -f compose.test.yml up -d --wait --wait-timeout 180
```

Then run these commands from `backend/`:

```bash
set -a; source .env.test; set +a
.venv/bin/alembic upgrade head
.venv/bin/pytest -m integration
```

The test database is kept in memory, so run the migration again after restarting the test containers.


## Production

Production secrets, including the database password and OpenAI key, live in AWS Parameter Store under `/documind/production/`.

The database is backed up to `s3://<documents bucket>/backups/postgres/` each night at about 03:30 UTC. Backups are kept for 30 days. To run a backup now, open a Session Manager terminal on the server:

```bash
sudo systemctl start documind-backup.service
sudo journalctl -u documind-backup.service --since today
```

To restore a backup:

```bash
cd /opt/documind/current
sudo docker compose --env-file .env -f compose.production.yml stop api worker dispatcher
sudo aws s3 cp s3://<documents bucket>/backups/postgres/<backup file> /var/tmp/restore.dump
sudo docker compose --env-file .env -f compose.production.yml exec -T postgres pg_restore --username documind --dbname documind --clean --if-exists < /var/tmp/restore.dump
sudo rm /var/tmp/restore.dump
sudo docker compose --env-file .env -f compose.production.yml start api worker dispatcher
```
