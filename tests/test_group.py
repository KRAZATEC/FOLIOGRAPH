import io

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from foliograph import bundle
from foliograph.store import Vault


def test_group_roundtrip(tmp_path):
    key = Ed25519PrivateKey.generate()
    with Vault(tmp_path / "source") as v:
        pair = [v.add(io.BytesIO(name.encode()), name) for name in ("one", "two")]
        other = v.add(io.BytesIO(b"three"), "three", project="Other")
        for group in ([], pair + [other], pair * 2):
            with pytest.raises(ValueError):
                v.prepare_group(group)
        reviewed, _ = v.prepare_group(pair)
        with pytest.raises(ValueError):
            v.sign_group(pair[::-1], key, reviewed)
        assert all(not v.get(x)[1] for x in pair)
        root = v.sign_group(pair, key, reviewed)
        assert all(v.get(x)[1] == root for x in pair)
        child = v.add(io.BytesIO(b"child"), "child", pair, key=key)
        data = io.BytesIO()
        pin = bundle.export(v, child, data)
    with Vault(tmp_path / "target") as target:
        receipt = bundle.review(target, io.BytesIO(data.getvalue()), pin)
        bundle.review(
            target, io.BytesIO(data.getvalue()), pin, receipt["archive_digest"]
        )
        assert len(target.items()) == 3
        assert target.report(child, pin)["lineage"] == "COMPLETE_FOR_DECLARED_SCOPE"
        assert [target.get(x)[0]["outputs"][0]["name"] for x in pair] == ["one", "two"]
