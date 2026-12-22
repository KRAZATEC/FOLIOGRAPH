"""Conservative garbage collection for orphaned objects. Never delete a signed claim."""

import time

from . import evidence as e
from .recovery import inventory


def collect(vault, approved=None):
    """Require a reviewed plan digest. Refuse cleanup if any evidence cannot be read."""
    with vault.db as db:
        db.execute("begin immediate")
        protected = set(inventory(vault, vault))
        # Protect blobs of all claims even after a publication interrupted before indexing.
        for path in (vault.root / "claims").glob("*/*"):
            h = "sha256:" + path.parent.name + path.name
            if path != vault.path("claims", h):
                raise ValueError("Unexpected claim path")
            claim = e.check(vault.read("claims", h), h)
            for output in claim["outputs"]:
                protected.update(
                    [
                        ("blobs", output["blob_digest"]),
                        ("snapshots", output["snapshot"]),
                    ]
                )
        candidates = []
        before = time.time() - 86400
        for kind in ("blobs", "snapshots"):
            for path in sorted((vault.root / kind).glob("*/*")):
                h = "sha256:" + path.parent.name + path.name
                if (kind, h) in protected:
                    continue
                if vault.path(kind, h) != path or not path.is_file():
                    raise ValueError("Unexpected object path")
                if path.stat().st_mtime > before:
                    continue
                actual, size = vault.read(kind, h)
                if actual != h:
                    raise ValueError("Unexpected contents. Inspect manually.")
                candidates.append([kind, h, size])
        plan = e.digest(e.canonical(candidates))
        if approved is not None:
            if approved != plan:
                raise ValueError("Cleanup plan changed")
            for kind, h, _ in candidates:
                vault.path(kind, h).unlink()
        return {
            "plan": plan,
            "objects": candidates,
            "bytes": sum(x[2] for x in candidates),
            "removed": approved is not None,
        }
