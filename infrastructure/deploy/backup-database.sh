#!/bin/bash
set -euo pipefail

release_directory=/opt/documind/current
env_file="$release_directory/.env"
compose_file="$release_directory/compose.production.yml"

read_setting() {
  grep "^$1=" "$env_file" | cut -d= -f2-
}

bucket="$(read_setting DOCUMIND_S3_BUCKET)"
region="$(read_setting AWS_REGION)"
timestamp="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
backup_key="backups/postgres/documind-$timestamp.dump"

backup_file="$(mktemp --tmpdir=/var/tmp documind-backup.XXXXXX)"
trap 'rm -f "$backup_file"' EXIT
chmod 600 "$backup_file"

docker compose --env-file "$env_file" --file "$compose_file" exec -T postgres \
  pg_dump --username documind --format custom documind >"$backup_file"

aws s3 cp "$backup_file" "s3://$bucket/$backup_key" --region "$region" --only-show-errors
echo "Backup saved to s3://$bucket/$backup_key ($(stat --format %s "$backup_file") bytes)"
