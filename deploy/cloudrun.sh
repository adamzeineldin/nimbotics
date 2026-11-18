#!/usr/bin/env bash
# Run the Library (website + Library API, no simulations) on Google Cloud Run (DECISIONS.md D119). Run on your computer.
#   deploy/cloudrun.sh build                         # build deploy/library.Dockerfile for amd64 and check it starts
#   deploy/cloudrun.sh first <project> <region> root@<server>   # first deploy: settings copied from the old server
#   deploy/cloudrun.sh update <project> <region>     # later deploys: new image, settings kept as they are
# Needs: gcloud signed in, a project with billing turned on, Docker. Only committed files are built (git archive), so
# .env and local data never leave this machine. Settings go from the server's root-only /etc/nimbotics/env straight
# into Cloud Run (a mode-600 temporary file, deleted at exit); they are never printed.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SERVICE=nimbotics
REPOSITORY=nimbotics
LOCAL_IMAGE=nimbotics-library:local
# Free-tier friendly: nothing runs between visits; at most two copies, so a traffic spike cannot run up a bill.
RUN_FLAGS=(--platform managed --port 8080 --cpu 1 --memory 1Gi --concurrency 40 --min-instances 0
           --max-instances 2 --timeout 120 --cpu-boost --execution-environment gen2 --allow-unauthenticated)
# The image refuses to start without the first seven (library_start.sh); the rest are optional.
SETTING_KEYS="DATABASE_URL NIMBOTICS_S3_ENDPOINT NIMBOTICS_S3_BUCKET NIMBOTICS_S3_ACCESS_KEY_ID
NIMBOTICS_S3_SECRET_ACCESS_KEY NIMBOTICS_SESSION_SECRET NIMBOTICS_PUBLIC_URL NIMBOTICS_S3_PUBLIC_URL
GOOGLE_CLIENT_ID GOOGLE_CLIENT_SECRET GITHUB_CLIENT_ID GITHUB_CLIENT_SECRET MODEL_API_KEY
NIMBOTICS_BILLING STRIPE_SECRET_KEY STRIPE_WEBHOOK_SECRET STRIPE_PRICE_ID NIMBOTICS_VERIFIER_KEY"

usage() {
  sed -n 2,5p "$0" >&2
  exit 2
}

build() {
  git -C "$ROOT" diff --quiet HEAD || echo "note: uncommitted changes are NOT built"
  local context
  context="$(mktemp -d)"
  trap 'rm -rf "$context"' RETURN
  git -C "$ROOT" archive HEAD | tar -x -C "$context"
  cp "$ROOT/.dockerignore" "$context/" 2>/dev/null || true
  echo "Building $(git -C "$ROOT" rev-parse --short HEAD) for linux/amd64 (Cloud Run runs amd64 only)"
  docker buildx build --platform linux/amd64 -f "$context/deploy/library.Dockerfile" -t "$LOCAL_IMAGE" --load "$context"
  # The start script must refuse an image with no Postgres or R2, rather than start on a disk that will vanish.
  if docker run --rm --platform linux/amd64 "$LOCAL_IMAGE" >/dev/null 2>&1; then
    echo "the image started without its settings; refusing to deploy it" >&2
    exit 1
  fi
}

registry_image() {  # <project> <region>
  echo "$2-docker.pkg.dev/$1/$REPOSITORY/$SERVICE:$(git -C "$ROOT" rev-parse --short HEAD)"
}

push() {  # <project> <region>
  local image
  image="$(registry_image "$1" "$2")"
  gcloud services enable run.googleapis.com artifactregistry.googleapis.com --project "$1"
  gcloud artifacts repositories describe "$REPOSITORY" --project "$1" --location "$2" >/dev/null 2>&1 \
    || gcloud artifacts repositories create "$REPOSITORY" --project "$1" --location "$2" --repository-format docker
  gcloud auth configure-docker "$2-docker.pkg.dev" --quiet
  docker tag "$LOCAL_IMAGE" "$image"
  docker push "$image"
}

settings_file() {  # <server> <file>: writes Cloud Run's YAML env file from the server's settings, never printing them
  local server="$1" out="$2"
  # The file is written with printf %q (move_to_vps.sh), so bash reads it there and hands over NUL-separated pairs.
  ssh -o BatchMode=yes "$server" "bash -c 'set -a && . /etc/nimbotics/env && env -0'" \
    | SETTING_KEYS="$SETTING_KEYS" python3 -I -c '
import json, os, secrets, sys
wanted = os.environ["SETTING_KEYS"].split()
found = {}
for pair in sys.stdin.buffer.read().split(b"\0"):
    key, sep, value = pair.decode("utf-8").partition("=")
    if sep and key in wanted and value:
        found[key] = value
missing = [k for k in wanted[:7] if k not in found]
if missing:
    sys.exit("the server has no value for: " + " ".join(missing))
found["NIMBOTICS_ORIGIN_SECRET"] = secrets.token_hex(32)
for key in found:  # JSON strings are valid YAML, whatever the value holds
    print(f"{key}: {json.dumps(found[key])}")
' >"$out"
}

first() {  # <project> <region> <server>
  local env_file
  env_file="$(mktemp)"
  chmod 600 "$env_file"
  trap 'rm -f "$env_file"' EXIT
  settings_file "$3" "$env_file"
  build
  push "$1" "$2"
  gcloud run deploy "$SERVICE" --project "$1" --region "$2" --image "$(registry_image "$1" "$2")" \
    "${RUN_FLAGS[@]}" --env-vars-file "$env_file"
  echo
  echo "Deployed. Now point nimbotics.net at it (deploy/README.md, \"Google Cloud Run\", steps 3 to 5)."
  echo "The Cloudflare header value is the service's NIMBOTICS_ORIGIN_SECRET; show it with:"
  echo "  gcloud run services describe $SERVICE --project $1 --region $2 --format=json | grep -A1 ORIGIN_SECRET"
}

update() {  # <project> <region>
  build
  push "$1" "$2"
  # No env flags: Cloud Run keeps the settings the service already has.
  gcloud run deploy "$SERVICE" --project "$1" --region "$2" --image "$(registry_image "$1" "$2")" "${RUN_FLAGS[@]}"
}

case "${1:-}" in
  build) [ $# -eq 1 ] || usage; build ;;
  first) [ $# -eq 4 ] || usage; first "$2" "$3" "$4" ;;
  update) [ $# -eq 3 ] || usage; update "$2" "$3" ;;
  *) usage ;;
esac
