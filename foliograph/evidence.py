"""Detached statements. This module needs no workspace, network or signer state."""

import base64
import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import uuid4

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import BaseModel, ConfigDict, Field

canonical = rfc8785.dumps
CLAIM_ERRORS = (
    ValueError,
    OSError,
    KeyError,
    IndexError,
    TypeError,
    InvalidSignature,
    NotImplementedError,
    RecursionError,
    OverflowError,
    rfc8785.CanonicalizationError,
)
DOMAIN = b"FOLIOGRAPH-MANIFEST-V1\x00"
LIMIT = 256 * 1024**2


def now():
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def uid():
    return str(uuid4())


def digest(b):
    return "sha256:" + hashlib.sha256(b).hexdigest()


def fingerprint(raw):
    return "ed25519-" + digest(raw)


def encode(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def decode(s, n):
    b = base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    if len(b) != n or encode(b) != s:
        raise ValueError("Invalid base64url")
    return b


def unique(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return out


def parse(b):
    return json.loads(
        b.decode("utf8"),
        object_pairs_hook=unique,
        parse_constant=int,
    )


Id = Annotated[str, Field(pattern=r"^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$")]
Hash = Annotated[str, Field(pattern=r"^sha256:[a-f0-9]{64}$")]
Key = Annotated[str, Field(pattern=r"^ed25519-sha256:[a-f0-9]{64}$")]
Label = Annotated[
    str, Field(min_length=1, max_length=180, pattern=r"^[^\x00-\x1f\x7f]+$")
]


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Ref(Strict):
    version_id: Id
    blob_digest: Hash
    role: Literal["asset"]
    manifest_digest: Hash


class Output(Strict):
    version_id: Id
    asset_id: Id
    blob_digest: Hash
    role: Literal["asset"]
    name: Label
    size: int = Field(ge=0, le=LIMIT)
    snapshot: Hash


class Payload(Strict):
    schema_version: Literal[1]
    project: Label
    activity_id: Id
    actor_key_id: Key
    claimed_at: str
    action: Literal["IMPORT", "EDIT", "MERGE", "EXPORT"]
    capture_method: Literal["USER_DECLARED", "TOOL_OBSERVED"]
    tool: Label
    parameters: dict[Label, Label] = Field(max_length=32)
    inputs: list[Ref] = Field(max_length=32)
    outputs: list[Output] = Field(min_length=1, max_length=32)
    limitations: list[Label] = Field(max_length=32)


class Envelope(Strict):
    algorithm: Literal["Ed25519"]
    public: str
    signature: str
    payload: Payload


def sign(fields, key):
    raw = key.public_key().public_bytes_raw()
    p = Payload(**fields, actor_key_id=fingerprint(raw)).model_dump()
    return canonical(
        {
            "algorithm": "Ed25519",
            "public": encode(raw),
            "signature": encode(key.sign(DOMAIN + canonical(p))),
            "payload": p,
        }
    )


def check(b, expected):
    if len(b) > 1024**2:
        raise ValueError("Oversized envelope")
    d = parse(b)
    if canonical(d) != b:
        raise ValueError("Noncanonical evidence")
    if type(d["payload"]["schema_version"]) is not int:
        raise ValueError("Invalid schema version")
    if d["algorithm"] != "Ed25519" or d["payload"]["schema_version"] != 1:
        raise NotImplementedError
    e = Envelope.model_validate(d)
    p = e.payload
    datetime.strptime(p.claimed_at, "%Y-%m-%dT%H:%M:%SZ")
    raw = decode(e.public, 32)
    body = canonical(d["payload"])
    if digest(body) != expected or fingerprint(raw) != p.actor_key_id:
        raise InvalidSignature
    Ed25519PublicKey.from_public_bytes(raw).verify(
        decode(e.signature, 64), DOMAIN + body
    )
    return d["payload"]


def filehash(f):
    h = hashlib.sha256()
    size = 0
    while chunk := f.read(1024**2):
        size += len(chunk)
        if size > LIMIT:
            raise ValueError("Size limit exceeded")
        h.update(chunk)
    return "sha256:" + h.hexdigest(), size


def scope(key, project, action):
    return "scope:" + digest(canonical([key, project, action]))


def decision(policy, p):
    key = p["actor_key_id"]
    values = [
        policy.get(key),
        policy.get(scope(key, p["project"], "*")),
        policy.get(scope(key, p["project"], p["action"])),
    ]
    if "revoke" in values:
        return "revoke"
    if "trust" in values:
        return "trust"
    return None


def verify(root, read, policy, expected=None):
    """read(kind,digest) returns envelope bytes or (file digest, size)."""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", root):
        raise ValueError("Invalid root")
    rows = {}
    owners = {}
    activities = set()
    checked_files = {}
    issues = []
    active = set()
    todo = [(root, None, 0)]
    invalid = False
    incomplete = False
    if expected and expected != root:
        invalid = True
        issues.append("Unexpected root")
    while todo:
        h, ref, depth = todo.pop()
        if depth < 0:
            active.remove(h)
            continue
        if depth > 256 or (h not in rows and len(rows) >= 1024):
            raise ValueError("Graph limit")
        if h in active:
            issues.append("Cycle " + h)
            invalid = True
            continue
        if h not in rows:
            r = rows[h] = {
                "manifest": h,
                "signature": "MISSING",
                "trust": "NOT_EVALUATED",
                "outputs": [],
            }
            try:
                p = check(read("claims", h), h)
            except FileNotFoundError:
                incomplete = True
                issues.append("Missing manifest " + h)
                continue
            except CLAIM_ERRORS as exc:
                r["signature"] = (
                    "INVALID_SIGNATURE"
                    if isinstance(exc, InvalidSignature)
                    else "UNSUPPORTED"
                    if isinstance(exc, NotImplementedError)
                    else "MALFORMED"
                )
                invalid = True
                issues.append(r["signature"] + " " + h)
                continue
            if p["activity_id"] in activities or len(
                {i["version_id"] for i in p["inputs"]}
            ) != len(p["inputs"]):
                invalid = True
                issues.append("Duplicate activity or input " + h)
            activities.add(p["activity_id"])
            r.update(
                signature="VALID_SIGNATURE",
                key=p["actor_key_id"],
                trust={
                    "trust": "TRUSTED_BY_LOCAL_POLICY",
                    "revoke": "REVOKED_BY_LOCAL_POLICY",
                }.get(decision(policy, p), "UNKNOWN_SIGNER"),
                project=p["project"],
            )
            for o in p["outputs"]:
                v = o["version_id"]
                if v in owners:
                    invalid = True
                    issues.append("Conflicting version " + v)
                owners[v] = h
                result = dict(o)
                for field, kind, target in [
                    ("bytes", "blobs", o["blob_digest"]),
                    ("components", "snapshots", o["snapshot"]),
                ]:
                    try:
                        if (kind, target) not in checked_files:
                            checked_files[kind, target] = read(kind, target)
                        actual, size = checked_files[kind, target]
                        ok = actual == target and (kind != "blobs" or size == o["size"])
                        result[field] = "MATCH" if ok else "MISMATCH"
                        invalid |= not ok
                    except FileNotFoundError:
                        result[field] = "MISSING"
                        incomplete = True
                    if result[field] != "MATCH":
                        issues.append(v + " " + field + " " + result[field])
                r["outputs"].append(result)
            active.add(h)
            todo.append((h, None, -1))
            todo.extend(
                (i["manifest_digest"], dict(i, project=p["project"]), depth + 1)
                for i in p["inputs"]
            )
        r = rows[h]
        if (
            ref
            and r["outputs"]
            and (
                ref["project"] != r["project"]
                or not any(
                    all(o[k] == ref[k] for k in ("version_id", "blob_digest", "role"))
                    for o in r["outputs"]
                )
            )
        ):
            invalid = True
            issues.append("Broken parent binding " + ref["version_id"])
    return {
        "root": root,
        "anchored": bool(expected and expected == root),
        "checked_at": now(),
        "policy": digest(canonical(policy)),
        "lineage": "INVALID"
        if invalid
        else "INCOMPLETE"
        if incomplete
        else "COMPLETE_FOR_DECLARED_SCOPE",
        "claims": list(rows.values()),
        "issues": issues,
        "external": "NOT_CHECKED",
    }


def status(report):
    if report["lineage"] == "INVALID":
        return 2
    return (
        0
        if report["anchored"]
        and report["lineage"].startswith("COMPLETE")
        and all(r["trust"] == "TRUSTED_BY_LOCAL_POLICY" for r in report["claims"])
        else 1
    )
