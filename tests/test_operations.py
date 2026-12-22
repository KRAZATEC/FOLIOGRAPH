import io
import sqlite3
import time
import zipfile

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from foliograph import bundle, graph, jobs, permissions, recovery
from foliograph import evidence as e
from foliograph.api import api
from foliograph.store import Vault


@pytest.fixture
def scene(tmp_path):
    with Vault(tmp_path / "studio") as v:
        key = Ed25519PrivateKey.generate()
        a = v.add(io.BytesIO(b"one"), "one", key=key)
        b = v.add(io.BytesIO(b"two"), "two", [a], key=key)
        yield v, a, b


def test_migrate(tmp_path):
    db = sqlite3.connect(tmp_path / "index.sqlite")
    db.executescript(
        "create table versions(id text primary key,draft blob,manifest text);create table policy(key text primary key,decision text,updated text);insert into policy values('k','revoke','old')"
    )
    db.close()
    for _ in range(2):
        with Vault(tmp_path) as v:
            assert v.policy() == {"k": "revoke"}
            assert v.db.execute("select count(*) from decisions").fetchone() == (1,)


def test_restore(scene, tmp_path):
    v, _, b = scene
    (v.root / "signer.pem").write_bytes(b"sentinel")
    v.add(io.BytesIO(b"one"), "draft")
    target = tmp_path / "snapshot"
    pin = recovery.snapshot(v, target)
    assert not (target / "signer.pem").exists()
    assert recovery.restore(target, tmp_path / "fresh", pin) > 0
    with Vault(tmp_path / "fresh") as fresh:
        assert len(fresh.items()) == 3
        assert fresh.report(b)["lineage"] == "COMPLETE_FOR_DECLARED_SCOPE"
    next((target / "blobs").glob("*/*")).write_bytes(b"changed")
    with pytest.raises(ValueError):
        recovery.restore(target, tmp_path / "rejected", pin)
    assert not (tmp_path / "rejected").exists()


def test_impact_and_rebuild(scene):
    v, a, b = scene
    assert graph.lineage(v, a)["declared_descendants"] == [b]
    with v.db:
        v.db.execute("delete from versions where id=?", (a,))
    assert graph.lineage(v, b)["missing_bindings"]
    assert a in graph.rebuild(v)["changes"]
    graph.rebuild(v, True)
    assert graph.lineage(v, b)["ancestors"] == [a]


def test_review_and_replay(scene, tmp_path):
    v, a, b = scene
    memory = io.BytesIO()
    root = bundle.export(v, b, memory)
    with Vault(tmp_path / "recipient") as other:
        r = bundle.review(other, io.BytesIO(memory.getvalue()), root)
        assert not other.items()
        with pytest.raises(ValueError):
            bundle.review(
                other, io.BytesIO(memory.getvalue() + b"!"), root, r["archive_digest"]
            )
        for _ in range(2):
            bundle.review(
                other, io.BytesIO(memory.getvalue()), root, r["archive_digest"]
            )
        assert other.policy() == {} and len(other.items()) == 2
        assert other.get(a) == v.get(a)
        with other.db:
            other.db.execute("update versions set manifest=null where id=?", (a,))
        with pytest.raises(FileExistsError):
            bundle.review(
                other, io.BytesIO(memory.getvalue()), root, r["archive_digest"]
            )


def test_selective(scene):
    v, a, b = scene
    mem = io.BytesIO()
    root = bundle.export(v, b, mem, omit=[v.get(a)[0]["outputs"][0]["blob_digest"]])
    r = bundle.inspect(mem, {}, root)
    assert r["lineage"] == "INCOMPLETE"
    assert r["claims"][0]["outputs"][0]["bytes"] == "MATCH"
    assert r["claims"][1]["outputs"][0]["bytes"] == "MISSING"


def test_unsafe_entry():
    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("inventory.json", bytes(100000))
    with pytest.raises(ValueError):
        bundle.inspect(mem, {})


def test_leases(scene):
    v, _, b = scene
    params = {"version": b, "root": v.get(b)[1]}
    job = jobs.submit(v, "once", "verify", params)
    assert jobs.submit(v, "once", "verify", params) == job
    with pytest.raises(FileExistsError):
        jobs.submit(v, "once", "benchmark", {})
    old = jobs.claim(v)
    with v.db:
        v.db.execute("update jobs set lease=0")
    with Vault(v.root) as restarted:
        assert jobs.run_one(restarted)
    assert not jobs.publish(v, job, old[-1], {})
    assert jobs.lookup(v, job)["attempts"] == 2
    assert jobs.lookup(v, job)["result"]["lineage"] == "COMPLETE_FOR_DECLARED_SCOPE"
    for running in (False, True):
        job = jobs.submit(v, str(running), "benchmark", {})
        if running:
            token = jobs.claim(v)[-1]
        assert jobs.cancel(v, job)["state"] == "cancelled"
        if running:
            assert not jobs.publish(v, job, token, {})


def test_api_operations(scene, monkeypatch):
    v, a, b = scene
    monkeypatch.setenv("FOLIO_HOME", str(v.root))
    headers = {"x-foliograph": "studio", "idempotency-key": "check"}
    with TestClient(api, base_url="http://127.0.0.1:18765", headers=headers) as c:
        dest = "/api/v1/"
        linked = c.post(
            dest + "assets/import",
            files={"file": ("linked.bin", b"child")},
            data={"parent": a, "project": "Studio"},
            headers={"idempotency-key": "linked"},
        )
        assert linked.status_code == 201, linked.text
        assert [i["version_id"] for i in v.get(linked.json())[0]["inputs"]] == [a]
        key = v.get(a)[0]["actor_key_id"]
        url = dest + "trust/trust/" + key
        assert c.post(url).status_code == 403
        auth = {"Authorization": "Bearer " + permissions.issue(v, "trust", key)}
        assert c.post(url, headers=auth).status_code == 200
        assert c.post(url, headers=auth).status_code == 403
        first = c.post(dest + "assets/import", files={"file": ("foo", b"abc")})
        assert first.status_code == 201
        assert (
            first.json()
            == c.post(dest + "assets/import", files={"file": ("foo", b"abc")}).json()
        )
        assert (
            c.post(dest + "assets/import", files={"file": ("foo", b"def")}).status_code
            == 409
        )
        job = c.post(
            dest + "verify", data={"version": b, "expected": v.get(b)[1]}
        ).json()["id"]
        for _ in range(80):
            row = c.get(dest + "jobs/" + job).json()
            if row["state"] == "succeeded":
                break
            time.sleep(0.05)
        assert e.status(row["result"]) == 0
        assert c.get(dest + "versions/" + a + "/lineage").json()[
            "declared_descendants"
        ] == [b]
