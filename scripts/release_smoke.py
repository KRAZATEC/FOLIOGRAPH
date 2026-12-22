"""Run inside a clean wheel installation. No checkout imports or development dependencies."""

import io
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from foliograph import bundle, demo, evidence, recovery
from foliograph.api import dist
from foliograph.store import Vault

assert (dist / "index.html").is_file() and list((dist / "assets").glob("Viewer*.js"))
with TemporaryDirectory() as tmp:
    root = Path(tmp).resolve(strict=True)
    with Vault(root / "sender") as sender:
        selected = demo.demo(sender)
        obj = io.BytesIO()
        pin = bundle.export(sender, selected, obj)
        package = obj.getvalue()
    with Vault(root / "receiver") as receiver:
        receipt = bundle.review(receiver, io.BytesIO(package), pin)
        assert evidence.status(receipt) == 1
        bundle.review(receiver, io.BytesIO(package), pin, receipt["archive_digest"])
        backup = recovery.snapshot(receiver, root / "backup")
    recovery.restore(root / "backup", root / "restored", backup)
    with Vault(root / "restored") as restored:
        assert (
            restored.report(selected, pin)["lineage"] == "COMPLETE_FOR_DECLARED_SCOPE"
        )
        print(
            version("foliograph"),
            len(restored.items()),
            "signed versions, packaged UI and restore passed",
        )
