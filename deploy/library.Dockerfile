# Nimbotics Library image: the website and the Library API only (NIMBOTICS_MODE=library). It never simulates, so
# there is no URSim, no robot models and no OpenGL; simulations run in each person's engine (DECISIONS.md D104,
# D119). Made for hosts that stop the server between visits and keep no disk (Cloud Run): every record is in
# Postgres and every file in R2, and library_start.sh refuses to start without both. Built from the repo root:
#   docker build -f deploy/library.Dockerfile -t nimbotics-library .

# ---- website: static export, served by the API from the same address (one origin keeps sign-in cookies simple)
FROM --platform=$BUILDPLATFORM node:22-bookworm-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN NEXT_OUTPUT=export NEXT_DIST_DIR=out NEXT_PUBLIC_API_BASE= NEXT_TELEMETRY_DISABLED=1 npx next build

FROM ghcr.io/astral-sh/uv:0.8.22 AS uv

# ---- runtime
FROM python:3.13-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
# The versions `make test` runs (uv.lock), every one hash-checked; the project itself goes in after, without deps.
COPY backend/pyproject.toml backend/uv.lock backend/
RUN cd backend && uv export --locked --no-dev --no-emit-project -o /tmp/requirements.txt \
 && uv venv --python /usr/local/bin/python3.13 /app/venv \
 && uv pip install --python /app/venv/bin/python --require-hashes -r /tmp/requirements.txt \
 && rm /tmp/requirements.txt
COPY backend/app backend/app
RUN uv pip install --python /app/venv/bin/python --no-deps ./backend

COPY --from=web /web/out /app/web
COPY deploy/library_start.sh /app/deploy/library_start.sh
RUN chmod +x /app/deploy/library_start.sh && useradd --uid 1000 --create-home nimbotics \
 && mkdir -p /app/runtime && chown -R 1000:1000 /app/runtime

USER 1000
# The disk here is a cache only: files the Library serves come from R2 and are fetched again after a restart.
ENV NIMBOTICS_MODE=library NIMBOTICS_WEB_DIR=/app/web \
    NIMBOTICS_DB_PATH=/app/runtime/nimbotics.db NIMBOTICS_ARTIFACT_DIR=/app/runtime/artifacts \
    META_MODEL_ID=muse-spark-1.3-contributor NIMBOTICS_SCOUT_DAILY_MODEL_CALLS=200 PORT=8080
EXPOSE 8080
CMD ["/app/deploy/library_start.sh"]
