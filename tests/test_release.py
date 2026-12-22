import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image, UnidentifiedImageError

from foliograph.api import api
from foliograph.components import inspect
from foliograph.store import Vault


def test_cursor_keeps_order_across_writes(tmp_path):
    with Vault(tmp_path) as v:
        versions = [v.add(io.BytesIO(b"test"), str(i)) for i in range(103)]
        page = v.page()
        v.add(io.BytesIO(b"new"), "new")
        seen = []
        while True:
            assert 0 < len(page["items"]) <= 48
            seen.extend(p["outputs"][0]["version_id"] for p in page["items"])
            if page["next"] is None:
                break
            page = v.page(page["next"])
        assert seen == versions[::-1]


def test_redact_bad_fields_and_guard_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("FOLIO_HOME", str(tmp_path))
    with TestClient(api, base_url="http://127.0.0.1:18765") as c:
        for value in ("private-value", "101", "-1"):
            r = c.get("/api/v1/library", params={"limit": value})
            assert r.status_code == 422 and r.json()["code"] == "INVALID_REQUEST"
            assert "private-value" not in r.text
            assert r.headers["cache-control"] == "no-store"
        r = c.get("/api/v1/library", headers={"Origin": "https://example.org"})
        assert (
            r.status_code == 403
            and r.headers["cross-origin-resource-policy"] == "same-origin"
        )


@pytest.mark.parametrize("fmt", ["TIFF", "JPEG", "BMP"])
def test_reject_mislabeled_raster(tmp_path, fmt):
    path = tmp_path / "sample.png"
    Image.new("RGB", (2, 2)).save(path, fmt)
    with pytest.raises(UnidentifiedImageError):
        inspect(path, path.name)
