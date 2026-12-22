import io
import os

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from foliograph.maintenance import collect
from foliograph.store import Vault


def test_collection(tmp_path):
    with Vault(tmp_path) as vault:
        key = Ed25519PrivateKey.generate()
        v = vault.add(io.BytesIO(b"shared"), "a", key=key)
        vault.add(io.BytesIO(b"shared"), "b")
        h, _ = vault.put("blobs", io.BytesIO(b"unreferenced"))
        for path in (tmp_path / "blobs").glob("*/*"):
            os.utime(path, (1, 1))
        plan = collect(vault)
        assert plan["objects"] == [["blobs", h, 12]]
        vault.add(io.BytesIO(b"unreferenced"), "reused")
        with pytest.raises(ValueError):
            collect(vault, plan["plan"])
        fresh, _ = vault.put("blobs", io.BytesIO(b"unused"))
        assert collect(vault)["objects"] == []
        path = vault.path("blobs", fresh)
        os.utime(path, (1, 1))
        collect(vault, collect(vault)["plan"])
        assert not path.exists() and vault.path("blobs", h).exists()
        assert vault.report(v)["lineage"] == "COMPLETE_FOR_DECLARED_SCOPE"
