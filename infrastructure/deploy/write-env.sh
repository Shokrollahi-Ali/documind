#!/bin/bash
set -euo pipefail

settings_path="$1"
env_file="$2"
region="$3"

temporary_file="$(mktemp)"
trap 'rm -f "$temporary_file"' EXIT
chmod 600 "$temporary_file"

aws ssm get-parameters-by-path \
  --region "$region" \
  --path "$settings_path" \
  --with-decryption \
  --query "Parameters[].[Name,Value]" \
  --output text |
  while IFS=$'\t' read -r name value; do
    echo "${name##*/}=${value}"
  done >"$temporary_file"

mv "$temporary_file" "$env_file"
