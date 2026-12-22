import io

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from typer.testing import CliRunner

from foliograph import cli
from foliograph import evidence as e
from foliograph.store import Vault


def test_unlock_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("FOLIO_HOME", str(tmp_path))
    monkeypatch.setattr(cli, "getpass", lambda _: "integration-only-password")
    runner = CliRunner()
    result = runner.invoke(cli.app, ["key", "generate"])
    assert result.exit_code == 0, result.output
    fingerprint = result.output.strip()
    assert (
        (tmp_path / "signer.pem")
        .read_bytes()
        .startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY")
    )
    src = tmp_path / "sample.bin"
    src.write_bytes(b"original")
    captured = runner.invoke(cli.app, ["import", str(src)])
    assert captured.exit_code == 0, captured.output
    v = captured.output.strip()
    signed = runner.invoke(cli.app, ["sign", v], input="y\n")
    assert signed.exit_code == 0, signed.output
    vault = Vault()
    root = vault.get(v)[1]
    vault.decide(fingerprint, "trust")
    assert e.status(vault.report(v, root)) == 0
    vault.db.close()


def test_wrong_signed_parent(tmp_path):
    v = Vault(tmp_path)
    key = Ed25519PrivateKey.generate()
    a = v.add(io.BytesIO(b"one"), "a", key=key)
    b = v.add(io.BytesIO(b"two"), "b", [a])
    p, _ = v.get(b)
    p["inputs"][0]["blob_digest"] = e.digest(b"wrong")
    data = e.sign(p, key)
    h = e.digest(e.canonical(e.parse(data)["payload"]))
    v.put("claims", io.BytesIO(data), h)
    r = e.verify(h, v.read, {}, h)
    assert r["lineage"] == "INVALID"
    assert all(c["signature"] == "VALID_SIGNATURE" for c in r["claims"])
    v.db.close()


def test_unknown_schema(tmp_path):
    v = Vault(tmp_path)
    a = v.add(io.BytesIO(b"one"), "a", key=Ed25519PrivateKey.generate())
    _, h = v.get(a)
    d = e.parse(v.read("claims", h))
    d["payload"]["schema_version"] = 2
    r = e.verify(h, lambda *_: e.canonical(d), {})
    assert r["claims"][0]["signature"] == "UNSUPPORTED"
    v.db.close()
