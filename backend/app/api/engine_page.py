"""A small page at / on an engine, for a person who opens http://127.0.0.1:17860 directly (D110)."""

from __future__ import annotations

from html import escape

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.engine_version import engine_version

router = APIRouter(tags=["engine"])

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Nimbotics engine</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:36rem;margin:4rem auto;padding:0 1rem;color:#1d1d1f}}
a{{color:#0a5bd8}}code{{font-size:.9em}}</style></head>
<body><h1>Nimbotics engine</h1>
<p>The Nimbotics engine is running on this computer (version {version}). It simulates for the Lab and answers only
this computer.</p>
<p><a href="{lab}">Open the Lab</a> and it finds the engine by itself.</p>
<p>To stop the engine, press <code>Ctrl+C</code> in its terminal window, or close that window.</p>
</body></html>
"""


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def engine_home(request: Request) -> Response:
    # An engine that holds the Lab's pages (the Mac app's, D125) opens on the Lab, not on the site's home page.
    if request.app.state.serves_lab:
        return RedirectResponse("/lab")
    lab = escape(f"{request.app.state.site_origin}/lab", quote=True)
    return HTMLResponse(PAGE.format(version=escape(engine_version()), lab=lab))
