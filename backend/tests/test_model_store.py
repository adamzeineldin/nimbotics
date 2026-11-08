"""Catalog arm models in the file store: pushed once per Menagerie commit, fetched only when the hash matches."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from app.config import MENAGERIE_COMMIT
from app.menagerie_pin import managed_models_dir
from app.services import model_fetch, model_store, storage
from app.services.passports import model_dir_hash
from app.services.robot_catalog import ROBOTS

BUCKET = "nimbotics-models"


@pytest.fixture
def s3():
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket=BUCKET)
        previous = storage.use_store(storage.ObjectStore(client, BUCKET))
        try:
            yield client
        finally:
            storage.use_store(previous)


@pytest.fixture
def arm(tmp_path):
    """A catalog declaration whose (small, fake) model folder lives under tmp_path/src."""
    decl = replace(ROBOTS["lite6_01"], model_root=tmp_path / "src")
    (decl.model_path / "assets").mkdir(parents=True)
    decl.scene_path.write_text("<mujoco/>")
    (decl.model_path / "assets" / "link.stl").write_bytes(b"solid link")
    (decl.model_path / ".git").mkdir()
    (decl.model_path / ".git" / "HEAD").write_text("not a model file")
    return decl


def _on(decl, root):
    return replace(decl, model_root=root)


def test_push_stores_the_folder_and_its_hash_under_the_commit(s3, arm):
    result = model_store.push_catalog_model(arm)
    assert result.files == 2 and not result.skipped
    prefix = f"models/menagerie/{MENAGERIE_COMMIT}/{arm.model_dir}"
    keys = {o["Key"] for o in s3.list_objects_v2(Bucket=BUCKET)["Contents"]}
    assert keys == {f"{prefix}/{arm.scene_xml}", f"{prefix}/assets/link.stl", f"{prefix}.manifest.json"}
    assert model_store.push_catalog_model(arm).skipped  # same hash: nothing uploaded again


def test_a_fresh_machine_fetches_the_same_model(s3, arm, tmp_path):
    model_store.push_catalog_model(arm)
    fresh = _on(arm, tmp_path / "fresh")
    assert model_store.ensure_catalog_model(fresh)
    assert fresh.scene_path.read_text() == "<mujoco/>"
    assert model_dir_hash(fresh.model_path) == model_dir_hash(arm.model_path)
    assert [p.name for p in fresh.model_path.parent.iterdir()] == [arm.model_dir]  # no staging folder left


def test_a_stored_copy_that_does_not_match_is_refused(s3, arm, tmp_path):
    model_store.push_catalog_model(arm)
    key = f"{model_store.catalog_prefix(arm)}/assets/link.stl"
    s3.put_object(Bucket=BUCKET, Key=key, Body=b"tampered")
    fresh = _on(arm, tmp_path / "fresh")
    with pytest.raises(storage.StoreError, match="does not match"):
        model_store.ensure_catalog_model(fresh)
    assert not fresh.model_path.exists() and list(fresh.model_path.parent.iterdir()) == []
    assert model_store.ensure_catalog_models([]) == []


def test_nothing_stored_or_no_store_means_not_available(s3, arm, tmp_path):
    fresh = _on(arm, tmp_path / "fresh")
    assert not model_store.ensure_catalog_model(fresh)  # bucket has no manifest for it
    previous = storage.use_store(None)
    try:
        assert not model_store.ensure_catalog_model(fresh)
        assert model_store.ensure_catalog_model(arm)  # already on disk: nothing to fetch
    finally:
        storage.use_store(previous)


# ------------------------------------------------------------------ engines download from upstream; servers never do


class _NoNetwork:
    """Stands in for model_fetch.ensure_model and records any call, so a test can prove no download was tried."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, Path]] = []

    def __call__(self, model_dir: str, root: Path, **_: object) -> None:
        self.calls.append((model_dir, root))


@pytest.fixture
def fetch_calls(monkeypatch) -> _NoNetwork:
    recorder = _NoNetwork()
    monkeypatch.setattr(model_fetch, "ensure_model", recorder)
    return recorder


@pytest.mark.parametrize("mode", ["full", "library", None])
def test_a_server_never_downloads_models_from_upstream(monkeypatch, fetch_calls, arm, tmp_path, mode):
    monkeypatch.setattr(model_store, "MODE", mode)
    previous = storage.use_store(None)
    try:
        fresh = _on(arm, managed_models_dir(tmp_path / "home"))
        assert not model_store.ensure_catalog_model(fresh)
        assert model_store.ensure_catalog_models([]) == []
    finally:
        storage.use_store(previous)
    assert fetch_calls.calls == []


def test_an_engine_downloads_a_missing_arm(monkeypatch, fetch_calls, arm, tmp_path):
    monkeypatch.setattr(model_store, "MODE", "engine")
    root = managed_models_dir(tmp_path / "home")
    fresh = _on(arm, root)
    assert not model_store.ensure_catalog_model(fresh)  # the stand-in wrote nothing, so the scene is still absent
    assert fetch_calls.calls == [(arm.model_dir, root)]


def test_an_engine_reports_a_failed_download_as_missing_not_as_a_crash(monkeypatch, arm, tmp_path):
    def offline(model_dir: str, root: Path, **_: object) -> None:
        raise model_fetch.ModelFetchError("Could not download it after 3 tries. Check your internet connection.")

    monkeypatch.setattr(model_store, "MODE", "engine")
    monkeypatch.setattr(model_fetch, "ensure_model", offline)
    fresh = _on(arm, managed_models_dir(tmp_path / "home"))
    monkeypatch.setattr(model_store, "ROBOTS", {**model_store.ROBOTS, "lite6_01": fresh})
    with pytest.raises(storage.StoreError, match="internet"):
        model_store.ensure_catalog_model(fresh)
    assert model_store.ensure_catalog_models(["lite6_01"]) == ["lite6_01"]


def test_uploads_are_never_downloaded(monkeypatch, fetch_calls, arm):
    monkeypatch.setattr(model_store, "MODE", "engine")
    upload = replace(arm, source="upload")
    assert model_store.ensure_catalog_model(upload)
    assert fetch_calls.calls == []


def test_push_ignores_a_git_folder_only_inside_the_model(s3, arm, tmp_path):
    nested = _on(arm, tmp_path / ".git" / "models")
    shutil.copytree(arm.model_path, nested.model_path)
    assert model_store.push_catalog_model(nested).files == 2
