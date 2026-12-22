import hashlib
import re
import stat
import struct
import tempfile
import zipfile
from pathlib import Path

from . import evidence as e


def export(vault, v, target, proof=False, omit=()):
    if isinstance(target, (str, Path)):
        import os

        target = Path(target)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            staged = Path(tmp) / "bundle.zip"
            with staged.open("w+b") as f:
                root = export(vault, v, f, proof, omit)
            os.link(staged, target)
            return root
    report = vault.report(v)
    if not report["lineage"].startswith("COMPLETE"):
        raise ValueError("Incomplete or invalid source")
    inventory = {}
    omissions = []
    total = 0
    with zipfile.ZipFile(target, "x" if isinstance(target, (str, Path)) else "w") as z:

        def include(kind, h):
            nonlocal total
            name = kind + "/" + h[7:]
            if name in inventory:
                return
            path = vault.path(kind, h)
            size = path.stat().st_size
            total += size
            if total > 1023 * 1024**2 or len(inventory) >= 4095:
                raise ValueError("Package too large")
            with path.open("rb") as f:
                inventory[name] = list(e.filehash(f))
            z.write(path, name)

        for row in report["claims"]:
            include("claims", row["manifest"])
            for o in row["outputs"]:
                include("snapshots", o["snapshot"])
                if proof or o["blob_digest"] in omit:
                    omissions.append(
                        [
                            o["blob_digest"],
                            "Manifest-only export" if proof else "Selective disclosure",
                        ]
                    )
                else:
                    include("blobs", o["blob_digest"])
        z.writestr(
            "inventory.json",
            e.canonical(
                {
                    "version": 1,
                    "root": report["root"],
                    "files": inventory,
                    "omissions": omissions,
                }
            ),
        )
    target.seek(0)
    reviewed = inspect(target, {}, report["root"])
    if reviewed["lineage"] == "INVALID" or (
        not omissions and reviewed["lineage"] != "COMPLETE_FOR_DECLARED_SCOPE"
    ):
        raise ValueError("Export changed during capture")
    target.seek(0)
    return report["root"]


def inspect(source, policy, expected=None):
    if isinstance(source, (str, Path)):
        with Path(source).open("rb") as f:
            return inspect(f, policy, expected)
    # Native stored archives have a single disk, no ZIP64 and no comment.
    length = source.seek(0, 2)
    if not 22 <= length <= 1024**3:
        raise ValueError("Archive size limit")
    source.seek(-22, 2)
    signature, disk, start, count, entries, size, offset, comment = struct.unpack(
        "<4s4H2IH", source.read(22)
    )
    if (
        signature != b"PK\x05\x06"
        or disk
        or start
        or comment
        or count != entries
        or entries > 4096
        or size > 1024**2
        or offset + size + 22 != length
    ):
        raise ValueError("Invalid archive directory")
    source.seek(0)
    with zipfile.ZipFile(source) as z:
        if entries != len(z.infolist()):
            raise ValueError("Entry count mismatch")
        names = set()
        total = 0
        for item in z.infolist():
            name = item.orig_filename
            total += item.file_size
            if (
                len(names) >= 4096
                or name in names
                or total > 1024**3
                or item.file_size > e.LIMIT
                or item.compress_type
                or item.flag_bits & 1
                or item.file_size != item.compress_size
                or item.filename != name
                or name.startswith(("claims/", "snapshots/"))
                and item.file_size > 2**20
                or stat.S_ISLNK(item.external_attr >> 16)
                or not re.fullmatch(
                    r"inventory\.json|(?:claims|blobs|snapshots)/[0-9a-f]{64}", name
                )
            ):
                raise ValueError("Unsafe archive entry")
            names.add(name)
        if (
            "inventory.json" not in names
            or z.getinfo("inventory.json").file_size > 2**20
        ):
            raise ValueError("Missing or oversized inventory")
        inv = e.parse(z.read("inventory.json"))
        if (
            set(inv) != {"version", "root", "files", "omissions"}
            or type(inv["version"]) is not int
            or inv["version"] != 1
            or not isinstance(inv["files"], dict)
            or set(inv["files"]) != names - {"inventory.json"}
            or not isinstance(inv["omissions"], list)
        ):
            raise ValueError("Inventory conflict")
        for entry in inv["omissions"]:
            if (
                not isinstance(entry, list)
                or len(entry) != 2
                or not re.fullmatch(r"sha256:[a-f0-9]{64}", entry[0])
                or not isinstance(entry[1], str)
                or not 0 < len(entry[1]) <= 180
                or "blobs/" + entry[0][7:] in names
            ):
                raise ValueError("Invalid omission")
        used = set()
        observed = {}

        def read(kind, h):
            name = kind + "/" + h[7:]
            if name in observed:
                return observed[name]
            if name not in names:
                raise FileNotFoundError
            used.add(name)
            with z.open(name) as f:
                if f.read(4) in (b"PK\x03\x04", b"PK\x05\x06"):
                    raise ValueError("Nested archives not supported")
                f.seek(0)
                if kind == "claims":
                    b = f.read(2**20 + 1)
                    actual = (e.digest(b), len(b))
                else:
                    actual = e.filehash(f)
            if list(actual) != inv["files"][name]:
                raise ValueError("Inventory mismatch")
            observed[name] = b if kind == "claims" else actual
            return observed[name]

        report = e.verify(inv["root"], read, policy, expected)
        if names - {"inventory.json"} - used:
            report["issues"].append("Unreachable entries")
            report["lineage"] = "INVALID"
        report["declared_omissions"] = inv["omissions"]
        return report


def review(vault, stream, expected=None, commit_digest=None):
    """Re-upload on commit. Never use an earlier review as a trusted data source."""
    with tempfile.TemporaryFile() as stage:
        sha = hashlib.sha256()
        while block := stream.read(1024**2):
            if stage.tell() + len(block) > 1024**3:
                raise ValueError("Archive too large")
            stage.write(block)
            sha.update(block)
        identity = "sha256:" + sha.hexdigest()
        if commit_digest is not None and identity != commit_digest:
            raise ValueError("Package changed after review")
        stage.seek(0)
        report = inspect(stage, vault.policy(), expected)
        report["archive_digest"] = identity
        if commit_digest is None:
            return report
        if (
            not report["anchored"]
            or report["lineage"] != "COMPLETE_FOR_DECLARED_SCOPE"
            or report["declared_omissions"]
        ):
            raise ValueError("Only complete, expected evidence can be committed")
        rows = []
        with zipfile.ZipFile(stage) as z:
            for claim in reversed(report["claims"]):
                for o in claim["outputs"]:
                    rows.append((o["version_id"], claim["manifest"]))
            with vault.db:
                vault.db.execute("begin immediate")
                for v, h in rows:
                    existing = vault.db.execute(
                        "select manifest from versions where id=?", (v,)
                    ).fetchone()
                    if existing and existing != (h,):
                        raise FileExistsError("Version conflict")
                for name in sorted(z.namelist(), key=lambda s: s.startswith("claims/")):
                    if name == "inventory.json":
                        continue
                    kind, hex_digest = name.split("/")
                    with z.open(name) as f:
                        if kind == "snapshots":
                            snap = e.parse(f.read())
                            if not isinstance(snap, dict) or not isinstance(
                                snap.get("profile"), str
                            ):
                                raise ValueError("Invalid component report")
                            f.seek(0)
                        vault.put(kind, f, "sha256:" + hex_digest)
                vault.db.executemany(
                    "insert or ignore into versions values(?,null,?)", rows
                )
        report["imported_versions"] = [v for v, _ in rows]
        return report
