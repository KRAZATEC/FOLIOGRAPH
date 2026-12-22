import hashlib
import io
import os
import re
import sqlite3
import tempfile
from pathlib import Path

from . import evidence as e
from .components import inspect
from .schema import migrate


class Vault:
    def __init__(self, root=None, *, isolate=False):
        self.isolate = isolate
        self.root = Path(root or os.getenv("FOLIO_HOME", "data"))
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        index = self.root / "index.sqlite"
        if index.resolve() != index.absolute() or index.is_symlink():
            raise ValueError("Unsafe workspace")
        self.db = sqlite3.connect(index, timeout=10)
        migrate(self.db)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.db.close()

    def policy(self, include_scopes=True):
        policy = dict(self.db.execute("select key,decision from policy"))
        if include_scopes:
            for key, project, activity, decision in self.db.execute(
                "select key,project,activity,decision from scopes"
            ):
                policy[e.scope(key, project, activity)] = decision
        return policy

    def project(self, name):
        from pydantic import TypeAdapter

        TypeAdapter(e.Label).validate_python(name, strict=True)
        with self.db:
            self.db.execute(
                "insert or ignore into projects values(?,?)", (e.uid(), name)
            )
            return self.db.execute(
                "select id from projects where name=?", (name,)
            ).fetchone()[0]

    def scoped(self, key, decision, project, activity, reason):
        from pydantic import TypeAdapter

        for value in (project, reason):
            TypeAdapter(e.Label).validate_python(value, strict=True)
        TypeAdapter(e.Key).validate_python(key, strict=True)
        if decision not in ("trust", "revoke", "forget") or activity not in (
            "IMPORT",
            "EDIT",
            "EXPORT",
            "MERGE",
            "*",
        ):
            raise ValueError("Invalid scoped decision")
        with self.db:
            self.db.execute(
                "insert into decisions(key,decision,updated,project,activity,reason) values(?,?,?,?,?,?)",
                (key, decision, e.now(), project, activity, reason),
            )
            self.db.execute(
                "insert or replace into scopes values(?,?,?,?)",
                (key, project, activity, decision),
            )

    def audit(self, checkpoint=None):
        """Verify policy projection and optionally a separately preserved prefix."""
        running = e.digest(b"FOLIOGRAPH-POLICY-LOG-V1")
        projection = {}
        count = 0
        anchored = False
        for seq, key, choice, updated, project, action, reason in self.db.execute(
            "select sequence,key,decision,updated,project,activity,reason from decisions order by sequence"
        ):
            count += 1
            if count != seq:
                raise ValueError("Decision log gap")
            projection[e.scope(key, project, action) if project else key] = choice
            running = e.digest(
                e.canonical(
                    [running, seq, key, choice, updated, project, action, reason]
                )
            )
            if checkpoint == f"{seq}/{running}":
                anchored = True
        if checkpoint == f"0/{e.digest(b'FOLIOGRAPH-POLICY-LOG-V1')}":
            anchored = True
        if checkpoint and not anchored:
            raise ValueError("Policy checkpoint mismatch")
        if self.policy() != projection:
            raise ValueError("Policy projection mismatch")
        return {
            "checkpoint": f"{count}/{running}",
            "verified_prefix": anchored,
            "events": count,
        }

    def decide(self, key, decision):
        if not re.fullmatch("ed25519-sha256:[0-9a-f]{64}", key) or decision not in (
            "trust",
            "revoke",
            "forget",
        ):
            raise ValueError("Invalid decision")
        with self.db:
            self.db.execute(
                "insert into decisions(key,decision,updated) values(?,?,?)",
                (key, decision, e.now()),
            )
            self.db.execute(
                "insert or replace into policy values(?,?,?)", (key, decision, e.now())
            )

    def path(self, kind, h):
        if not re.fullmatch("sha256:[0-9a-f]{64}", h) or kind not in (
            "blobs",
            "claims",
            "snapshots",
        ):
            raise ValueError("Invalid reference")
        p = self.root / kind / h[7:9] / h[9:]
        if p.resolve() != p.absolute() or p.is_symlink():
            raise ValueError("Unsafe path")
        return p

    def read(self, kind, h):
        with self.path(kind, h).open("rb") as f:
            return f.read(2**20 + 1) if kind == "claims" else e.filehash(f)

    def put(self, kind, f, identity=None):
        total = 0
        sha = hashlib.sha256()
        with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as tmp:
            stage = Path(tmp.name)
            try:
                while chunk := f.read(1024**2):
                    total += len(chunk)
                    if total > e.LIMIT:
                        raise ValueError("File too large")
                    tmp.write(chunk)
                    sha.update(chunk)
                tmp.flush()
                os.fsync(tmp.fileno())
                tmp.close()
                h = "sha256:" + sha.hexdigest()
                dest = self.path(kind, identity or h)
                dest.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.link(stage, dest)
                except FileExistsError:
                    pass
                with dest.open("rb") as existing:
                    if e.filehash(existing) != (h, total):
                        raise ValueError("Vault conflict")
                return identity or h, total
            finally:
                tmp.close()
                stage.unlink(missing_ok=True)

    def get(self, v):
        row = self.db.execute(
            "select draft,manifest from versions where id=?", (v,)
        ).fetchone()
        if not row:
            raise KeyError(v)
        draft, h = row
        p = e.check(self.read("claims", h), h) if h else e.parse(draft)
        if not any(o["version_id"] == v for o in p["outputs"]):
            raise ValueError("Index conflict")
        p["outputs"].sort(key=lambda o: o["version_id"] != v)
        return p, h

    def items(self, ids=None):
        rows = []
        if ids is None:
            ids = (
                row[0]
                for row in self.db.execute(
                    "select id from versions order by rowid desc"
                )
            )
        for v in ids:
            try:
                p, h = self.get(v)
                rows.append(dict(**p, manifest=h))
            except e.CLAIM_ERRORS:
                rows.append({"error": "Unreadable or invalid claim", "version_id": v})
        return rows

    def page(self, before=None, limit=48):
        if not 1 <= limit <= 100:
            raise ValueError("Invalid page size")
        rows = self.db.execute(
            "select rowid,id from versions where rowid < ? order by rowid desc limit ?",
            (before if before is not None else 2**63 - 1, limit + 1),
        ).fetchall()
        return {
            "items": self.items(row[1] for row in rows[:limit]),
            "next": rows[limit - 1][0] if len(rows) > limit else None,
        }

    def capture(self, path, *args, **kwargs):
        path = Path(path).absolute()
        if path.resolve() != path or path.is_symlink() or not path.is_file():
            raise ValueError("Expected regular file")
        with path.open("rb") as f:
            return self.add(f, path.name, *args, source=path, **kwargs)

    def add(
        self,
        f,
        name,
        parents=(),
        project="Studio",
        key=None,
        tool="Foliograph",
        params=None,
        observed=False,
        source=None,
        expected=None,
        checkpoint=None,
        export=False,
        request_key=None,
    ):
        if source:
            before = os.fstat(f.fileno())
        if name.lower().endswith((".pem", ".key", ".pfx", ".p12")):
            raise ValueError("Key files excluded")
        h, size = self.put("blobs", f)
        parents = list(dict.fromkeys(parents))
        if request_key:
            if (
                not re.fullmatch("[a-zA-Z0-9._-]{1,128}", request_key)
                or key
                or observed
            ):
                raise ValueError("Invalid request key")
            fingerprint = e.digest(
                e.canonical(
                    [h, name, parents, project, tool, params, export]
                    + ([e.digest(e.canonical(checkpoint))] if checkpoint else [])
                )
            )
        if expected and expected != h:
            raise ValueError("Checkpoint digest mismatch")
        if source:
            after = source.stat()
            if (
                not os.path.samestat(before, after)
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_size != size
            ):
                raise ValueError("Source changed")
        path = self.path("blobs", h)
        if self.isolate:
            from .media_worker import run

            snapshot = run(path, name, "snapshot")
        else:
            snapshot, _ = inspect(path, name)
        if checkpoint:
            if checkpoint["source_digest"] != h:
                raise ValueError("Checkpoint mismatch")
            snapshot = checkpoint
        s, _ = self.put("snapshots", io.BytesIO(e.canonical(snapshot)))
        refs = []
        asset = e.uid()
        for v in dict.fromkeys(parents):
            parent, m = self.get(v)
            if not m or parent["project"] != project:
                raise ValueError("Expected signed parent in same project")
            o = parent["outputs"][0]
            if not refs:
                asset = o["asset_id"]
            refs.append(
                {
                    "version_id": v,
                    "blob_digest": o["blob_digest"],
                    "manifest_digest": m,
                    "role": "asset",
                }
            )
        version = e.uid()
        output = e.Output(
            version_id=version,
            asset_id=asset,
            blob_digest=h,
            role="asset",
            size=size,
            snapshot=s,
            name=name,
        ).model_dump()
        p = {
            "schema_version": 1,
            "activity_id": e.uid(),
            "project": project,
            "claimed_at": e.now(),
            "capture_method": "TOOL_OBSERVED" if observed else "USER_DECLARED",
            "action": "EXPORT"
            if export
            else "MERGE"
            if len(refs) > 1
            else "EDIT"
            if refs
            else "IMPORT",
            "tool": tool,
            "parameters": params or {},
            "inputs": refs,
            "outputs": [output],
            "limitations": [
                "External dependencies and intermediate edits excluded",
                snapshot["profile"],
            ],
        }
        e.Payload(**p, actor_key_id="ed25519-sha256:" + "0" * 64)
        with self.db:
            self.db.execute("begin immediate")
            self.db.execute(
                "insert or ignore into projects values(?,?)", (e.uid(), project)
            )
            if (
                not self.path("blobs", h).is_file()
                or not self.path("snapshots", s).is_file()
            ):
                raise ValueError("Capture interrupted by maintenance. Retry.")
            if request_key:
                prev = self.db.execute(
                    "select fingerprint,version from requests where key=?",
                    (request_key,),
                ).fetchone()
                if prev:
                    if prev[0] != fingerprint:
                        raise FileExistsError("Request conflict")
                    return prev[1]
            self.db.execute(
                "insert into versions values(?,?,null)", (version, e.canonical(p))
            )
            if request_key:
                self.db.execute(
                    "insert into requests values(?,?,?)",
                    (request_key, fingerprint, version),
                )
        if key:
            self.sign(version, key)
        return version

    def sign(self, v, key, reviewed=None):
        return self.sign_group([v], key, reviewed)

    def prepare_group(self, versions):
        if not 1 <= len(versions) <= 32 or len(set(versions)) != len(versions):
            raise ValueError("Provide 1 to 32 distinct drafts")
        drafts = []
        for version in versions:
            draft, root = self.get(version)
            if root or len(draft["outputs"]) != 1:
                raise ValueError("Already signed or invalid draft")
            drafts.append(draft)
        p = dict(drafts[0])
        for d in drafts[1:]:
            if any(
                d[field] != p[field]
                for field in (
                    "project",
                    "inputs",
                    "action",
                    "tool",
                    "parameters",
                    "capture_method",
                )
            ):
                raise ValueError("Drafts must describe the same activity")
        p["outputs"] = [d["outputs"][0] for d in drafts]
        p["limitations"] = list(
            dict.fromkeys(item for d in drafts for item in d["limitations"])
        )
        return p, drafts

    def sign_group(self, versions, key, reviewed):
        p, drafts = self.prepare_group(versions)
        if len(versions) > 1 and reviewed is None:
            raise ValueError("Review combined activity first")
        if reviewed is not None and e.canonical(reviewed) != e.canonical(p):
            raise ValueError("Draft changed since review")
        for ref in p["inputs"]:
            parent, root = self.get(ref["version_id"])
            if (
                root != ref["manifest_digest"]
                or parent["project"] != p["project"]
                or parent["outputs"][0]["blob_digest"] != ref["blob_digest"]
            ):
                raise ValueError("Parent binding changed")
        for o in p["outputs"]:
            if (
                self.read("blobs", o["blob_digest"]) != (o["blob_digest"], o["size"])
                or self.read("snapshots", o["snapshot"])[0] != o["snapshot"]
            ):
                raise ValueError("Changed draft")
        data = e.sign(p, key)
        h = e.digest(e.canonical(e.parse(data)["payload"]))
        e.check(data, h)
        self.put("claims", io.BytesIO(data), h)
        with self.db:
            for version, draft in zip(versions, drafts, strict=True):
                if not self.db.execute(
                    "update versions set manifest=? where id=? and manifest is null and draft=?",
                    (h, version, e.canonical(draft)),
                ).rowcount:
                    raise ValueError("Draft changed")
        return h

    def report(self, v, expected=None):
        row = self.db.execute(
            "select manifest from versions where id=?", (v,)
        ).fetchone()
        if not row or not row[0]:
            raise ValueError("Unsigned or unknown")
        r = e.verify(row[0], self.read, self.policy(), expected)
        if r["claims"][0]["outputs"] and not any(
            o["version_id"] == v for o in r["claims"][0]["outputs"]
        ):
            r["lineage"] = "INVALID"
            r["issues"].append("Index conflict")
        return r

    def snapshot(self, v):
        h = self.get(v)[0]["outputs"][0]["snapshot"]
        with self.path("snapshots", h).open("rb") as stream:
            b = stream.read(2**20 + 1)
        if len(b) > 2**20:
            raise ValueError("Snapshot limit")
        if e.digest(b) != h:
            raise ValueError("Changed snapshot")
        return e.parse(b)

    def preview(self, v):
        o = self.get(v)[0]["outputs"][0]
        h = o["blob_digest"]
        if self.read("blobs", h) != (h, o["size"]):
            raise ValueError("Changed asset")
        if self.isolate:
            from .media_worker import run

            return run(self.path("blobs", h), o["name"], "preview")
        return inspect(self.path("blobs", h), o["name"])[1]
