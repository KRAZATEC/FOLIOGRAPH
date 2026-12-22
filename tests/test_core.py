import io
from zipfile import ZipFile

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin

from foliograph import bundle
from foliograph import evidence as e
from foliograph.api import api
from foliograph.components import mesh
from foliograph.store import Vault


@pytest.fixture
def tree(tmp_path):
    v = Vault(tmp_path)
    key = Ed25519PrivateKey.generate()

    def add(s, *parents):
        return v.add(io.BytesIO(s.encode()), s, parents, key=key)

    root = add("root")
    end = add("merge", add("a", root), add("b", root))
    yield v, root, end
    v.db.close()


def test_policy(tree):
    v, a, b = tree
    p, h = v.get(b)
    key = p["actor_key_id"]
    r = v.report(b, h)
    assert e.status(r) == 1 and len(r["claims"]) == 4
    v.decide(key, "trust")
    assert e.status(v.report(b, h)) == 0
    assert e.status(v.report(b)) == 1
    assert e.status(v.report(b, v.get(a)[1])) == 2
    v.decide(key, "revoke")
    assert v.report(b, h)["claims"][0]["trust"] == "REVOKED_BY_LOCAL_POLICY"


@pytest.mark.parametrize("kind", ["blobs", "snapshots", "claims"])
def test_damage(tree, kind):
    v, a, b = tree
    p, h = v.get(a)
    o = p["outputs"][0]
    path = v.path(
        kind, {"blobs": o["blob_digest"], "snapshots": o["snapshot"], "claims": h}[kind]
    )
    path.write_bytes(b"damaged")
    assert v.report(b)["lineage"] == "INVALID"
    path.unlink()
    assert v.report(b)["lineage"] == "INCOMPLETE"


def test_signature(tree):
    v, a, b = tree
    h = v.get(a)[1]
    f = v.path("claims", h)
    d = e.parse(f.read_bytes())
    d["signature"] = e.encode(bytes(64))
    f.write_bytes(e.canonical(d))
    assert any(c["signature"] == "INVALID_SIGNATURE" for c in v.report(b)["claims"])


def test_dedup(tree):
    v, a, _b = tree
    other = v.add(io.BytesIO(b"root"), "root")
    assert (
        v.get(other)[0]["outputs"][0]["asset_id"]
        != v.get(a)[0]["outputs"][0]["asset_id"]
    )
    assert len(list((v.root / "blobs").glob("*/*"))) == 4


def test_bundle(tree, tmp_path):
    v, _a, b = tree
    for proof in (True, False):
        path = tmp_path / f"{proof}.zip"
        root = bundle.export(v, b, path, proof)
        report = bundle.inspect(path, {}, root)
        assert report["lineage"] == (
            "INCOMPLETE" if proof else "COMPLETE_FOR_DECLARED_SCOPE"
        )
        assert e.status(report) == 1
        with ZipFile(path, "a") as z:
            z.writestr("../danger", "x")
        with pytest.raises(ValueError):
            bundle.inspect(path, {})


def test_indexes(tree):
    v, a, b = tree
    h = v.get(b)[1]
    v.db.execute("update versions set manifest=? where id=?", (h, a))
    assert v.report(a)["lineage"] == "INVALID"
    assert v.report(b)["lineage"] == "COMPLETE_FOR_DECLARED_SCOPE"


def test_vectors():
    assert e.canonical({"z": 1, "a": "ä"}) == '{"a":"ä","z":1}'.encode()
    with pytest.raises(ValueError):
        e.parse(b'{"a":0,"a":1}')
    key = Ed25519PrivateKey.from_private_bytes(
        bytes.fromhex(
            "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"
        )
    )
    assert (
        key.sign(b"").hex()
        == "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
    )


def test_images(tree):
    v, _, _ = tree

    def image(s):
        b = io.BytesIO()
        meta = PngImagePlugin.PngInfo()
        meta.add_text("title", s)
        Image.new("RGB", (16, 16), "red").save(b, "PNG", pnginfo=meta)
        b.seek(0)
        return v.add(b, "image.png")

    a, b = image("a"), image("b")
    assert v.snapshot(a) == v.snapshot(b)
    assert (
        v.get(a)[0]["outputs"][0]["blob_digest"]
        != v.get(b)[0]["outputs"][0]["blob_digest"]
    )
    with pytest.raises(ValueError):
        mesh(bytes(32))


def test_api(tmp_path, monkeypatch):
    monkeypatch.setenv("FOLIO_HOME", str(tmp_path))
    with TestClient(api, base_url="http://127.0.0.1:18765") as c:
        assert (
            c.get(
                "/api/v1/library", headers={"origin": "https://example.org"}
            ).status_code
            == 403
        )
        assert c.post("/api/v1/assets/import").status_code == 403
        r = c.post(
            "/api/v1/assets/import",
            files={"file": ("asset.bin", b"abc")},
            headers={"x-foliograph": "studio"},
        )
        assert r.status_code == 201, r.text
        assert c.get("/api/v1/library").json()["items"][0]["manifest"] is None
