"""Nimbotics FastAPI application."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import (
    auth, benchmarks, blog, cloud, controller, demo, engine_page, health, imports, library, link, pairings,
    password_auth, real_data, robots, runs, sharing, skills, tasks, tokens, transfers, verifications,
)
from app.api import billing as billing_api
from app.artifact_files import ArtifactFiles
from app.canonical_host import WwwRedirect
from app.config import (ARTIFACT_DIR, CORS_ORIGIN_REGEX, DATABASE, LAB_DIR, LIBRARY_URL, MODE, ORIGIN_SECRET,
                        PUBLIC_URL, SITE_ORIGIN, WEB_DIR)
from app.modes import ENGINE_HOSTS, EngineOriginGuard, Mode, cors_origin_regex, parse_mode, simulates
from app.origin_secret import OriginSecretGuard
from app.services.daily_counts import DailyCounts
from app.services.librarian.scout import use_budget
from app.services import storage
from app.services.billing.settings import BillingSettings, load_billing
from app.services.billing.store import BillingStore
from app.services.billing.stripe_api import StripeClient
from app.services.library_link import new_client
from app.services.fleet import ensure_passports, fleet_ids
from app.services.model_store import ensure_catalog_models
from app.services.robot_catalog import ROBOTS
from app.services.uploads import load_uploaded
from app.services.task_design import load_designed
from app.engine_version import engine_version
from app.services.jobs import SimulationWorker, fail_interrupted_runs
from app.services.registry import Registry
from app.web import mount_web

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    log = logging.getLogger(__name__)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    app.state.registry = Registry(DATABASE)
    # Subscriptions live next to the Library's registry; an engine has none (D117).
    app.state.billing_store = None if app.state.mode == "engine" else BillingStore(app.state.registry.engine)
    # The daily model-call cap lives in the database, so a restart (every cold start on Cloud Run) cannot reset it.
    previous_budget = use_budget(DailyCounts(app.state.registry.engine))
    # The hosted Library never simulates: no worker, and passports come from the stored registry (D104).
    app.state.worker = SimulationWorker() if simulates(app.state.mode) else None
    missing = load_uploaded(app.state.registry.uploaded_robots())
    if missing:
        log.warning("Uploaded robots with missing files skipped: %s", missing)
    skipped = load_designed(app.state.registry.designed_tasks())
    if skipped:
        log.warning("Designed task types that failed the layout checks: %s", skipped)
    if app.state.mode == "engine":
        # One engine per home (engine_cli's lock), so a run left unfinished here can only be from a stopped engine.
        interrupted = await app.state.worker.call(fail_interrupted_runs, app.state.registry)
        if interrupted:
            log.warning("Runs marked failed because the engine stopped before they finished: %s", interrupted)
    if app.state.worker is not None:
        catalog = [rid for rid in fleet_ids(app.state.registry) if ROBOTS[rid].source == "menagerie"]
        unfetched = ensure_catalog_models(catalog)
        if unfetched:
            log.warning("Catalog arms whose model files are missing: %s", unfetched)
        await app.state.worker.call(ensure_passports, app.state.worker, app.state.registry)
    log.info("Nimbotics running in %s mode", app.state.mode)
    yield
    if app.state.worker is not None:
        app.state.worker.shutdown()
    storage.wait_for_pushes()
    use_budget(previous_budget)


def create_app(
    web_dir: Path | None = WEB_DIR, public_url: str | None = PUBLIC_URL, mode: str | None = MODE,
    site_origin: str = SITE_ORIGIN, library_client: httpx.Client | None = None,
    billing: BillingSettings | None = None, stripe_transport: httpx.BaseTransport | None = None,
    origin_secret: str | None = ORIGIN_SECRET, lab_dir: Path | None = LAB_DIR,
) -> FastAPI:
    server_mode: Mode = parse_mode(mode)
    app = FastAPI(title="Nimbotics", version=engine_version(), lifespan=lifespan)
    app.state.mode = server_mode
    app.state.site_origin = site_origin
    # Only an engine serves the Lab's pages (D125); a folder that is not there is treated as not given.
    engine_lab = lab_dir if server_mode == "engine" and lab_dir is not None and lab_dir.is_dir() else None
    app.state.serves_lab = engine_lab is not None
    # Read from the environment unless a test passes settings; an engine never bills (D117).
    app.state.billing = load_billing(server_mode=server_mode) if billing is None else billing
    app.state.stripe = (StripeClient(app.state.billing.secret_key, transport=stripe_transport)
                        if app.state.billing.enabled and server_mode != "engine" else None)
    if public_url:
        app.add_middleware(WwwRedirect, public_url=public_url)
    origins = cors_origin_regex(server_mode, CORS_ORIGIN_REGEX, site_origin)
    app.add_middleware(
        CORSMiddleware, allow_origin_regex=origins,
        allow_methods=["*"], allow_headers=["*"], allow_credentials=True,
        # Chrome asks before a public page may call http://localhost; only an engine says yes.
        allow_private_network=server_mode == "engine",
    )
    if server_mode == "engine":
        app.state.library_client = library_client or new_client(LIBRARY_URL)
        app.add_middleware(EngineOriginGuard, allow_origin_regex=origins)
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=ENGINE_HOSTS)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(password_auth.router)
    app.include_router(robots.router)
    app.include_router(runs.router)
    app.include_router(skills.router)
    app.include_router(transfers.router)
    app.include_router(demo.router)
    app.include_router(benchmarks.router)
    app.include_router(library.router)
    app.include_router(controller.router)
    app.include_router(real_data.router)
    app.include_router(tasks.router)
    app.include_router(blog.router)
    app.include_router(sharing.router)
    # An engine calls the Library; the Library (and a full server) takes what engines share (D107).
    if server_mode == "engine":
        app.include_router(link.router)
        app.include_router(engine_page.router)
    else:
        app.include_router(tokens.router)
        app.include_router(pairings.router)
        app.include_router(imports.router)
        app.include_router(verifications.router)
        app.include_router(billing_api.router)
        app.include_router(cloud.router)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/artifacts", ArtifactFiles(directory=ARTIFACT_DIR), name="artifacts")
    if engine_lab is not None:
        mount_web(app, engine_lab)
    elif web_dir is not None:
        mount_web(app, web_dir)
    # Added last, so it runs first: nothing else answers a request that skipped Cloudflare (D119).
    if origin_secret and server_mode != "engine":
        app.add_middleware(OriginSecretGuard, secret=origin_secret)
    return app


app = create_app()
