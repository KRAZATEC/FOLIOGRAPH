import io

import pytest
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from foliograph import keyring
from foliograph.store import Vault


def test_policy_scopes(tmp_path):
    with Vault(tmp_path) as v:
        key = Ed25519PrivateKey.generate()
        fp = keyring.fingerprint(key)
        a = v.add(io.BytesIO(b"one"), "base", project="one", key=key)
        b = v.add(io.BytesIO(b"two"), "modified", [a], project="one", key=key)
        c = v.add(io.BytesIO(b"three"), "other", project="two", key=key)
        assert v.project("one") == v.project("one") != v.project("two")
        v.scoped(fp, "trust", "one", "IMPORT", "approved source")
        pin = v.audit()["checkpoint"]
        assert [r["trust"] for r in v.report(b)["claims"]] == [
            "UNKNOWN_SIGNER",
            "TRUSTED_BY_LOCAL_POLICY",
        ]
        assert v.report(c)["claims"][0]["trust"] == "UNKNOWN_SIGNER"
        v.decide(fp, "revoke")
        assert v.report(a)["claims"][0]["trust"] == "REVOKED_BY_LOCAL_POLICY"
        assert v.audit(pin)["verified_prefix"]
        with v.db:
            v.db.execute("update decisions set reason='changed' where sequence=1")
        with pytest.raises(ValueError):
            v.audit(pin)
        with v.db:
            v.db.execute("delete from scopes")
        with pytest.raises(ValueError):
            v.audit()


def test_rotation(tmp_path):
    with Vault(tmp_path) as vault:
        key = Ed25519PrivateKey.generate()
        encoded = key.private_bytes(
            ser.Encoding.PEM,
            ser.PrivateFormat.PKCS8,
            ser.BestAvailableEncryption(b"old-test-passphrase"),
        )
        path = tmp_path / "signer.pem"
        path.write_bytes(encoded)
        with pytest.raises(ValueError):
            keyring.rotate(vault, b"wrong", b"new-test-passphrase")
        assert path.read_bytes() == encoded
        previous = keyring.fingerprint(key)
        vault.decide(previous, "trust")
        rotation = keyring.rotate(vault, b"old-test-passphrase", b"new-test-passphrase")
        assert (tmp_path / rotation["retired_file"]).read_bytes() == encoded
        assert rotation["active"] != rotation["previous"] == previous
        assert vault.policy() == {previous: "trust"}
        assert (
            keyring.fingerprint(
                ser.load_pem_private_key(
                    path.read_bytes(), password=b"new-test-passphrase"
                )
            )
            == rotation["active"]
        )
