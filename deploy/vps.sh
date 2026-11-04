#!/bin/bash
# Run the cloud image on an always-on server (Ubuntu 24.04, amd64, e.g. Hetzner CX23). Runs as root on the server;
# deploy/move_to_vps.sh calls it over ssh, so you rarely run it by hand.
#   setup:   once: Docker, a firewall that only lets ssh in, 4 GB of swap, and the settings folder
#   build:   build the image (~15 min the first time), then clear the build cache
#   start:   start the site and the Cloudflare Tunnel (reuses existing containers)
#   restart: recreate both containers so they pick up a new image or changed settings
# Settings (the former Codespaces secrets) live in $ENV_FILE, readable by root only. The site listens on
# 127.0.0.1:7860 only; visitors arrive through the outbound Cloudflare Tunnel, so no web port is opened.
set -euo pipefail
ENV_FILE="${NIMBOTICS_ENV_FILE:-/etc/nimbotics/env}"
# Small servers (4 GB RAM, 40 GB disk, e.g. Hetzner CX23): swap absorbs the image build and render peaks, and the
# build cache (~10 GB) is cleared after each build so a rebuild fits beside the running image.
SWAP_FILE=/swapfile
SWAP_SIZE=4G
cd "$(dirname "$0")/.."

add_swap() {
  if swapon --show=NAME --noheadings | grep -qx "$SWAP_FILE"; then
    return
  fi
  fallocate -l "$SWAP_SIZE" "$SWAP_FILE"
  chmod 600 "$SWAP_FILE"
  mkswap "$SWAP_FILE"
  swapon "$SWAP_FILE"
  grep -q "^$SWAP_FILE " /etc/fstab || echo "$SWAP_FILE none swap sw 0 0" >> /etc/fstab
}

load_settings() {
  if [ ! -s "$ENV_FILE" ]; then
    echo "missing $ENV_FILE: run deploy/move_to_vps.sh prepare first" >&2
    exit 1
  fi
  set -a
  # shellcheck disable=SC1090
  . "$ENV_FILE"
  set +a
  # A fixed session secret keeps visitors signed in across restarts; codespace.sh would otherwise make a new one.
  if [ -z "${NIMBOTICS_SESSION_SECRET:-}" ] || [ -z "${NIMBOTICS_PUBLIC_URL:-}" ]; then
    echo "$ENV_FILE needs NIMBOTICS_SESSION_SECRET and NIMBOTICS_PUBLIC_URL" >&2
    exit 1
  fi
  export NIMBOTICS_PUBLISH=127.0.0.1:7860:7860
}

case "${1:-}" in
  setup)
    apt-get update
    apt-get install -y --no-install-recommends docker.io docker-buildx ufw curl openssl
    systemctl enable --now docker
    ufw allow OpenSSH
    ufw --force enable
    add_swap
    install -d -m 700 /etc/nimbotics
    ;;
  build)
    docker builder prune -af
    bash deploy/codespace.sh build
    docker builder prune -af
    docker image prune -f
    df -h / | tail -1
    ;;
  start)
    load_settings
    bash deploy/codespace.sh start
    ;;
  restart)
    load_settings
    docker rm -f nimbotics nimbotics-tunnel 2>/dev/null || true
    bash deploy/codespace.sh start
    ;;
  *)
    echo "usage: deploy/vps.sh setup|build|start|restart" >&2
    exit 2
    ;;
esac
