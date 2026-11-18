#!/bin/sh
# Start the Library image (deploy/library.Dockerfile). Its disk does not outlast the container, so a Library without
# Postgres and R2 would lose every account, subscription and shared run the next time the host stops it: refuse.
set -eu

missing=""
for name in DATABASE_URL NIMBOTICS_S3_ENDPOINT NIMBOTICS_S3_BUCKET NIMBOTICS_S3_ACCESS_KEY_ID \
            NIMBOTICS_S3_SECRET_ACCESS_KEY NIMBOTICS_SESSION_SECRET NIMBOTICS_PUBLIC_URL NIMBOTICS_ORIGIN_SECRET; do
  eval "value=\${$name:-}"
  [ -n "$value" ] || missing="$missing $name"
done
if [ -n "$missing" ]; then
  echo "[library] not starting: these settings are missing:$missing" >&2
  echo "[library] this image keeps nothing on its own disk; deploy/README.md (Cloud Run) lists each one." >&2
  exit 1
fi

# Cloud Run sends SIGTERM and allows 10 s; queued uploads are awaited on shutdown (main.py lifespan).
exec /app/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8080}" --timeout-graceful-shutdown 8
