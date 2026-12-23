#!/bin/bash
set -euo pipefail

release_directory="$1"
settings_path="$2"
region="$3"
backend_image="$4"
frontend_image="$5"

application_directory=/opt/documind
releases_to_keep=3
compose_file="$release_directory/compose.production.yml"
env_file="$release_directory/.env"

log() {
  echo "[deploy] $*"
}

write_settings() {
  log "Writing settings from $settings_path"
  bash "$release_directory/write-env.sh" "$settings_path" "$env_file" "$region"
  {
    echo "BACKEND_IMAGE=$backend_image"
    echo "FRONTEND_IMAGE=$frontend_image"
  } >>"$env_file"
}

sign_in_to_registry() {
  local registry="${backend_image%%/*}"
  log "Signing in to $registry"
  aws ecr get-login-password --region "$region" |
    docker login --username AWS --password-stdin "$registry"
}

start_release() {
  log "Pulling images"
  docker compose --env-file "$env_file" --file "$compose_file" pull --quiet

  log "Starting containers"
  docker compose --env-file "$env_file" --file "$compose_file" up \
    --detach \
    --remove-orphans \
    --wait \
    --wait-timeout 300
}

install_backup_timer() {
  log "Installing the daily database backup"
  install --mode 644 "$release_directory/systemd/documind-backup.service" /etc/systemd/system/
  install --mode 644 "$release_directory/systemd/documind-backup.timer" /etc/systemd/system/
  systemctl daemon-reload
  systemctl enable --now documind-backup.timer
}

mark_current_release() {
  ln -sfn "$release_directory" "$application_directory/current"
}

remove_old_releases() {
  log "Removing old releases and unused images"
  find "$application_directory/releases" -mindepth 1 -maxdepth 1 -type d -printf '%T@ %p\n' |
    sort -rn |
    tail -n +"$((releases_to_keep + 1))" |
    cut -d' ' -f2- |
    xargs -r rm -rf
  docker image prune --all --force
}

chmod 700 "$application_directory" "$release_directory"
write_settings
sign_in_to_registry
start_release
mark_current_release
install_backup_timer
remove_old_releases
log "Release is running: $release_directory"
