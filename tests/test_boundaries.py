"""Negative tests for the local evidence format using only generated fixtures."""

import io
import stat
import zipfile

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from PIL import Image

from foliograph import bundle
from foliograph import evidence as e
from foliograph.api import api
from foliograph.store import Vault


@pytest.fixture
def files(tmp_path):
    with Vault(tmp_path) as v:
        key = Ed25519PrivateKey.generate()
        i = v.add(io.BytesIO(b"local synthetic file"), "sample.bin", key=key)
        output = io.BytesIO()
        bundle.export(v, i, output)
        with zipfile.ZipFile(output) as z:
            return {name: z.read(name) for name in z.namelist()}


def package(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        for k, b in files.items():
            z.writestr(k, b)
    return stream


@pytest.mark.parametrize(
    "extra",
    [
        "../a",
        "a/b",
        "a\\b",
        "/root",
        "INVENTORY.JSON",
        "claims/" + "0" * 63,
        "C:/evidence",
        "./inventory.json",
    ],
)
def test_reject_paths(files, extra):
    files[extra] = b"x"
    with pytest.raises(ValueError):
        bundle.inspect(package(files), {})


def test_link(files):
    item = zipfile.ZipInfo("blobs/" + "0" * 64)
    item.create_system = 3
    item.external_attr = (stat.S_IFLNK | 0o777) << 16
    files[item] = b"ignored"
    with pytest.raises(ValueError, match="Unsafe"):
        bundle.inspect(package(files), {})


def test_duplicate(files):
    stream = package(files)
    with pytest.warns(UserWarning), zipfile.ZipFile(stream, "a") as z:
        z.writestr("inventory.json", files["inventory.json"])
    with pytest.raises(ValueError):
        bundle.inspect(stream, {})


@pytest.mark.parametrize("kind", ["blobs", "snapshots", "claims"])
def test_inventory_alone_cannot_replace_signed_content(files, kind):
    name = next(k for k in files if k.startswith(kind + "/"))
    inv = e.parse(files["inventory.json"])
    if kind == "claims":
        claim = e.parse(files[name])
        claim["signature"] = e.encode(bytes(64))
        files[name] = e.canonical(claim)
    else:
        files[name] += b"!"
    inv["files"][name] = [e.digest(files[name]), len(files[name])]
    files["inventory.json"] = e.canonical(inv)
    report = bundle.inspect(package(files), {}, inv["root"])
    assert report["lineage"] == "INVALID"


def test_nested(files):
    name = next(k for k in files if k.startswith("blobs/"))
    files[name] = package({"fixture": b"abc"}).getvalue()
    with pytest.raises(ValueError, match="Nested"):
        bundle.inspect(package(files), {})


def test_api_limits(tmp_path, monkeypatch):
    monkeypatch.setenv("FOLIO_HOME", str(tmp_path))
    with TestClient(
        api, base_url="http://127.0.0.1:18765", headers={"x-foliograph": "studio"}
    ) as client:
        for headers, status in [
            ({"Host": "example.org"}, 403),
            ({"sec-fetch-site": "cross-site"}, 403),
            ({"Content-Length": str(2**32)}, 413),
        ]:
            assert (
                client.post("/api/v1/assets/import", headers=headers).status_code
                == status
            )
        response = client.post(
            "/api/v1/assets/import", files={"file": ("test.png", b"not an image")}
        )
        assert response.status_code == 422 and str(tmp_path) not in response.text
        assert client.get("/api/v1/library").json()["items"] == []
        b = io.BytesIO()
        Image.new("RGB", (3, 3), "blue").save(b, "PNG")
        stored = client.post(
            "/api/v1/assets/import", files={"file": ("test.png", b.getvalue())}
        )
        assert stored.status_code == 201, stored.text
        v = stored.json()
        assert client.get("/api/v1/preview/" + v).headers["content-type"] == "image/png"
        check = client.post("/api/v1/versions/" + v + "/credentials")
        assert check.status_code == 200, check.text
        assert check.json()["reason"] == "NO_EMBEDDED_MANIFEST"


def test_unsafe_index_path(tmp_path):
    with Vault(tmp_path) as v:
        for h in ("../data", "sha256:..", "sha256:" + "A" * 64):
            with pytest.raises(ValueError):
                v.path("blobs", h)
