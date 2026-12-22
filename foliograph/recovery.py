"""Portable, integrity-pinned workspace snapshots. Destinations must be new."""

import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from . import evidence as e
from .store import Vault


def inventory(vault, source):
    referenced = set()
    for v, h in vault.db.execute("select id,manifest from versions"):
        p = e.check(source.read("claims", h), h) if h else vault.get(v)[0]
        if h:
            referenced.add(("claims", h))
        else:
            e.Payload(**p, actor_key_id="ed25519-sha256:" + "0" * 64)
        for o in p["outputs"]:
            referenced.add(("blobs", o["blob_digest"]))
            referenced.add(("snapshots", o["snapshot"]))
    return sorted(referenced)


def validate(vault):
    if (
        vault.db.execute("pragma integrity_check").fetchone() != ("ok",)
        or vault.db.execute("pragma foreign_key_check").fetchone()
    ):
        raise ValueError("Index failed validation")
    checked = {}

    def read(kind, h):
        if (kind, h) not in checked:
            checked[kind, h] = vault.read(kind, h)
        return checked[kind, h]

    for v, h in vault.db.execute("select id,manifest from versions"):
        p, _ = vault.get(v)
        if h:
            if e.verify(h, read, {})["lineage"] != "COMPLETE_FOR_DECLARED_SCOPE":
                raise ValueError("Incomplete signed evidence")
        else:
            for o in p["outputs"]:
                if (
                    read("blobs", o["blob_digest"]) != (o["blob_digest"], o["size"])
                    or read("snapshots", o["snapshot"])[0] != o["snapshot"]
                ):
                    raise ValueError("Corrupt draft")
    return len(checked)


def copy_file(src, dst):
    if src.is_symlink() or src.absolute() != src.resolve() or not src.is_file():
        raise ValueError("Unsafe backup path")
    dst.parent.mkdir(exist_ok=True, parents=True)
    with src.open("rb") as f, dst.open("xb") as out:
        shutil.copyfileobj(f, out, 1024**2)
        out.flush()
        os.fsync(out.fileno())
    with dst.open("rb") as f:
        return list(e.filehash(f))


def snapshot(vault, destination):
    target = Path(destination).absolute()
    if target.exists() or target.resolve().is_relative_to(vault.root.resolve()):
        raise ValueError("Choose a new directory outside the vault")
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "snapshot"
        stage.mkdir(mode=0o700)
        index = stage / "index.sqlite"
        with closing(sqlite3.connect(index)) as db:
            vault.db.backup(db)
            with db:
                db.execute(
                    "update jobs set state='cancelled',worker=null,lease=null where state in ('queued','running')"
                )
        entries = {}
        with Vault(stage) as copied:
            for kind, h in inventory(copied, vault):
                dest = copied.path(kind, h)
                entries[dest.relative_to(stage).as_posix()] = copy_file(
                    vault.path(kind, h), dest
                )
            validate(copied)
            copied.db.execute("pragma wal_checkpoint(truncate)")
        with index.open("rb") as f:
            entries["index.sqlite"] = list(e.filehash(f))
        manifest = e.canonical({"format": 1, "entries": entries})
        (stage / "backup.json").write_bytes(manifest)
        stage.rename(target)
        return e.digest(manifest)


def restore(source, destination, expected):
    import re

    target = Path(destination).absolute()
    if target.exists():
        raise FileExistsError("Restore requires a new destination")
    root = Path(source).absolute()
    with (root / "backup.json").open("rb") as f:
        b = f.read(16 * 1024**2 + 1)
    if len(b) > 16 * 1024**2 or e.digest(b) != expected:
        raise ValueError("Wrong backup digest")
    info = e.parse(b)
    if info["format"] != 1 or "index.sqlite" not in info["entries"]:
        raise ValueError("Invalid backup")
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "restore"
        stage.mkdir(mode=0o700)
        for name, identity in info["entries"].items():
            if not re.fullmatch(
                r"index\.sqlite|(?:claims|snapshots|blobs)/[0-9a-f]{2}/[0-9a-f]{62}",
                name,
            ):
                raise ValueError("Unexpected backup path")
            if copy_file(root / name, stage / name) != identity:
                raise ValueError("Changed backup file")
        with Vault(stage) as restored:
            count = validate(restored)
        stage.rename(target)
        return count
