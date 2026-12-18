"""An engine started with the Lab's pages serves them itself, so the Mac app needs no website to show the Lab (D125)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

SITE = "https://library.test"


def _lab_dir(tmp_path: Path) -> Path:
    root = tmp_path / "lab-pages"
    (root / "_next").mkdir(parents=True)
    (root / "index.html").write_text("<html>site home</html>")
    (root / "lab.html").write_text("<html>the lab</html>")
    (root / "404.html").write_text("<html>missing</html>")
    (root / "_next" / "app.js").write_text("console.log('lab')")
    return root


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[TestClient]:
    app = create_app(mode="engine", site_origin=SITE, lab_dir=_lab_dir(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1:17860", follow_redirects=False) as client:
        yield client


def test_an_engine_with_lab_pages_serves_the_lab(engine: TestClient) -> None:
    answer = engine.get("/lab")
    assert answer.status_code == 200
    assert "the lab" in answer.text


def test_its_front_door_goes_to_the_lab_not_the_site_home(engine: TestClient) -> None:
    answer = engine.get("/")
    assert answer.status_code == 307
    assert answer.headers["location"] == "/lab"


def test_page_scripts_are_served(engine: TestClient) -> None:
    assert engine.get("/_next/app.js").status_code == 200


def test_the_api_still_answers_as_an_engine(engine: TestClient) -> None:
    health = engine.get("/api/health").json()
    assert health["mode"] == "engine"
    assert engine.get("/api/nope").status_code == 404


def test_health_says_the_lab_is_inside(engine: TestClient) -> None:
    assert engine.get("/api/health").json()["engine"]["lab"] is True


def test_an_engine_without_lab_pages_keeps_its_small_page() -> None:
    with TestClient(create_app(mode="engine", site_origin=SITE), base_url="http://localhost") as client:
        home = client.get("/")
        assert home.status_code == 200
        assert f"{SITE}/lab" in home.text
        assert client.get("/lab").status_code == 404
        assert client.get("/api/health").json()["engine"]["lab"] is False


def test_only_an_engine_serves_lab_pages(tmp_path: Path) -> None:
    with TestClient(create_app(mode="library", web_dir=None, lab_dir=_lab_dir(tmp_path))) as client:
        assert client.get("/lab").status_code == 404
