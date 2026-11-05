"""The exported site as crawlers see it: X reads robots.txt and may send HEAD before it builds a link card."""

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.web import mount_web

# Next's export saves the data for the /robots page as robots.txt, which is not a robots file.
PAGE_DATA = '1:"$Sreact.fragment"\n0:{"P":null}\n'
IMAGE = b"\x89PNG not really"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    (tmp_path / "index.html").write_text("<title>home</title>")
    (tmp_path / "lab.html").write_text("<title>lab</title>")
    (tmp_path / "404.html").write_text("<title>missing</title>")
    (tmp_path / "robots.txt").write_text(PAGE_DATA)
    (tmp_path / "opengraph-image.png").write_bytes(IMAGE)
    app = FastAPI()
    mount_web(app, tmp_path)
    return TestClient(app)


def test_robots_txt_is_a_real_robots_file_that_allows_crawlers(client: TestClient) -> None:
    response = client.get("/robots.txt")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert response.text.splitlines() == ["User-agent: *", "Allow: /"]


@pytest.mark.parametrize("path", ["/", "/lab", "/opengraph-image.png", "/robots.txt"])
def test_head_answers_like_get_without_a_body(client: TestClient, path: str) -> None:
    got = client.get(path)
    head = client.head(path)
    assert head.status_code == got.status_code == 200
    assert head.headers["content-type"] == got.headers["content-type"]
    assert head.content == b""


def test_head_on_a_missing_page_is_404(client: TestClient) -> None:
    assert client.head("/nope").status_code == 404


@pytest.mark.parametrize("method", ["get", "head"])
def test_api_paths_never_fall_through_to_the_site(client: TestClient, method: str) -> None:
    assert getattr(client, method)("/api/nope").status_code == 404


def test_share_image_is_served_with_its_cache_busting_query(client: TestClient) -> None:
    response = client.get("/opengraph-image.png?opengraph-image.abc.png")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content == IMAGE
