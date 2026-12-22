import json
import os
import tempfile
import time
import zipfile
from getpass import getpass
from pathlib import Path

import typer
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from . import bundle, credentials
from . import evidence as e
from .demo import demo as populate
from .store import Vault

app = typer.Typer(no_args_is_help=True, pretty_exceptions_enable=False)
keys = typer.Typer()
packages = typer.Typer()
app.add_typer(keys, name="key")
app.add_typer(packages, name="bundle")
media = typer.Typer()
app.add_typer(media, name="c2pa")


@media.command("verify")
def credential_verify(path: Path, anchors: Path | None = None):
    """Read an embedded credential offline. Provide a PEM trust store for private roots."""
    fmt = credentials.FORMATS.get(path.suffix.lower().lstrip("."))
    roots = credentials.bounded(anchors, 1024**2).decode() if anchors else None
    report = credentials.validate(credentials.bounded(path), fmt, roots)
    show(report)
    raise typer.Exit(
        0 if report.get("trusted") else 2 if report["external"] == "INVALID" else 1
    )


@media.command("preflight")
def credential_preflight(certificate: Path, private_key: Path, anchors: Path):
    """Validate an encrypted signer using disposable in-memory PNG and JPEG samples."""
    if not typer.confirm(
        "Sign two synthetic images in memory and check the supplied trust anchors?"
    ):
        raise typer.Abort()
    try:
        key = ser.load_pem_private_key(
            credentials.bounded(private_key, 65536),
            password=getpass("Unlock C2PA key: ").encode(),
        )
        show(
            credentials.preflight(
                credentials.bounded(certificate, 1024**2),
                key,
                credentials.bounded(anchors, 1024**2).decode(),
            )
        )
    except Exception as exc:
        typer.echo(
            "Preflight failed. Check certificate validity, encrypted key and supplied anchors.",
            err=True,
        )
        raise typer.Exit(1) from exc


@media.command("embed")
def credential_embed(
    version: str, certificate: Path, private_key: Path, anchors: Path, destination: Path
):
    """Create a derivative using a caller-supplied encrypted ES256 signing key."""
    if destination.exists():
        raise typer.BadParameter("Destination must be new")
    with Vault() as vault:
        p, _ = vault.get(version)
        show(p)
        if destination.suffix.lower() != Path(p["outputs"][0]["name"]).suffix.lower():
            raise typer.BadParameter("Use the original media extension")
        if not typer.confirm("Embed a credential in a new copy and record a draft?"):
            raise typer.Abort()
        key = ser.load_pem_private_key(
            credentials.bounded(private_key, 65536),
            password=getpass("Unlock C2PA key: ").encode(),
        )
        report = credentials.capture(
            vault,
            version,
            credentials.bounded(certificate, 1024**2),
            key,
            credentials.bounded(anchors, 1024**2).decode(),
        )
        digest = report["validation"]["blob_digest"]
        data = credentials.bounded(vault.path("blobs", digest))
        if e.digest(data) != digest:
            raise ValueError("Changed output")
        with destination.open("xb") as f:
            f.write(data)
        show(report)


@app.command("mesh-study")
def mesh_study():
    from .mesh_study import run

    show(run())


def show(d):
    print(json.dumps(d, indent=2))


@app.command()
def init():
    print(Vault().root.resolve())


@app.command()
def doctor():
    v = Vault()
    show(
        {
            "database": v.db.execute("pragma quick_check").fetchone()[0],
            "signer": "locked",
            "c2pa": credentials.readiness(),
            "versions": len(v.items()),
        }
    )


@keys.command()
def generate():
    pwd = getpass("New passphrase: ")
    if len(pwd) < 12 or pwd != getpass("Confirm: "):
        raise typer.BadParameter("Enter 12+ matching characters")
    k = Ed25519PrivateKey.generate()
    b = k.private_bytes(
        ser.Encoding.PEM,
        ser.PrivateFormat.PKCS8,
        ser.BestAvailableEncryption(pwd.encode()),
    )
    with os.fdopen(
        os.open(
            Vault().root / "signer.pem", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600
        ),
        "wb",
    ) as f:
        f.write(b)
    print(e.fingerprint(k.public_key().public_bytes_raw()))


@keys.command()
def rotate():
    """Retain the former encrypted signer and replace the active key. No trust is inherited."""
    from .keyring import rotate as switch

    if not typer.confirm(
        "Replace the active signing key and retain an encrypted backup of the previous key?"
    ):
        raise typer.Abort()
    old = getpass("Current passphrase: ")
    new = getpass("New passphrase: ")
    if not new or new != getpass("Confirm new passphrase: "):
        raise typer.BadParameter("Passphrases must match")
    with Vault() as vault:
        show(switch(vault, old.encode(), new.encode()))


@keys.command()
def trust(fingerprint: str):
    Vault().decide(fingerprint, "trust")


@keys.command()
def revoke(fingerprint: str):
    Vault().decide(fingerprint, "revoke")


@keys.command("list")
def keylist():
    with Vault() as vault:
        show(
            {
                "global": vault.policy(False),
                "scopes": [
                    dict(
                        zip(
                            ("key", "project", "activity", "decision"), row, strict=True
                        )
                    )
                    for row in vault.db.execute(
                        "select key,project,activity,decision from scopes"
                    )
                ],
            }
        )


@keys.command("scope")
def scope_key(
    fingerprint: str, decision: str, project: str, activity: str, reason: str
):
    """Set one local trust decision for a signed project label and activity."""
    with Vault() as vault:
        vault.scoped(fingerprint, decision, project, activity, reason)


@keys.command("audit")
def audit_keys(checkpoint: str | None = None):
    """Compare the policy log to an external checkpoint and its local projection."""
    with Vault() as vault:
        show(vault.audit(checkpoint))


@app.command()
def sign(version: str, together: list[str] | None = None):
    v = Vault()
    versions = [version, *(together or [])]
    reviewed, _ = v.prepare_group(versions)
    show(reviewed)
    if not typer.confirm("Sign these declarations?"):
        raise typer.Abort()
    k = ser.load_pem_private_key(
        (v.root / "signer.pem").read_bytes(), password=getpass("Unlock: ").encode()
    )
    print(v.sign_group(versions, k, reviewed))


@app.command("import")
@app.command("transform")
@app.command()
def capture(
    path: Path,
    parent: list[str] | None = None,
    project: str = "Studio",
    tool: str = "Foliograph",
):
    print(Vault().capture(path, parent or (), project, tool=tool))


@app.command()
def graph(prov: bool = False):
    rows = Vault().items()
    if not prov:
        return show(rows)
    data = {
        k: {}
        for k in (
            "entity",
            "agent",
            "activity",
            "used",
            "wasDerivedFrom",
            "wasGeneratedBy",
            "wasAssociatedWith",
        )
    }
    for p in rows:
        if not p.get("manifest"):
            continue
        a = p["activity_id"]
        o = p["outputs"][0]
        v = o["version_id"]
        k = p["actor_key_id"]
        data["entity"][v] = o
        data["activity"][a] = {"action": p["action"], "origin": p["capture_method"]}
        data["agent"][k] = {}
        data["wasGeneratedBy"][v] = {"entity": v, "activity": a}
        data["wasAssociatedWith"][a] = {"activity": a, "agent": k}
        for i in p["inputs"]:
            u = i["version_id"]
            data["used"][a + u] = {"activity": a, "entity": u}
            data["wasDerivedFrom"][v + u] = {"generatedEntity": v, "usedEntity": u}
    show(data)


@app.command()
def compare(first: str, second: str):
    from .similarity import compare_versions

    with Vault() as v:
        show(compare_versions(v, first, second))


@app.command()
def similar(version: str, k: int = 5):
    """Rank mesh candidates without modifying ancestry."""
    from .similarity import nearest

    with Vault() as v:
        show(nearest(v, version, k))


@app.command()
def demo():
    v = Vault()
    i = populate(v)
    show({"version": i, "root": v.get(i)[1], "signer": "ephemeral, unknown"})


@app.command()
def verify(version: str, expected: str = ""):
    r = Vault().report(version, expected)
    show(r)
    raise typer.Exit(e.status(r))


@app.command()
def export(version: str, path: Path, proof: bool = False):
    print(bundle.export(Vault(), version, path, proof))


@packages.command("verify")
def offline(
    path: Path,
    expected: str = "",
    trust: list[str] | None = None,
    revoke: list[str] | None = None,
):
    try:
        r = bundle.inspect(
            path,
            {
                **dict.fromkeys(trust or (), "trust"),
                **dict.fromkeys(revoke or (), "revoke"),
            },
            expected,
        )
    except (
        OSError,
        zipfile.BadZipFile,
        RuntimeError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
    ):
        print("Invalid or unreadable evidence package")
        raise typer.Exit(2)
    show(r)
    raise typer.Exit(e.status(r))


@app.command()
def benchmark():
    with tempfile.TemporaryDirectory() as folder:
        v = Vault(folder)
        start = time.perf_counter()
        i = populate(v)
        mid = time.perf_counter()
        r = v.report(i)
        end = time.perf_counter()
        show(
            {
                "generate_and_capture_ms": (mid - start) * 1000,
                "verification_ms": (end - mid) * 1000,
                "claims": len(r["claims"]),
                "lineage": r["lineage"],
                "storage_bytes": sum(
                    p.stat().st_size for p in Path(folder).rglob("*") if p.is_file()
                ),
            }
        )
        v.db.close()


@app.command()
def blender(
    scene: Path,
    receipt: Path,
    glb: Path,
    project: str = "Studio",
    parent: list[str] | None = None,
):
    from . import checkpoint

    record = checkpoint.review(scene, receipt, glb)
    show(record)
    show({"project": project, "parents": parent or []})
    if not typer.confirm(
        "Capture the whole saved scene, receipt and GLB and sign both user declarations?"
    ):
        raise typer.Abort()
    vault = Vault()
    key = ser.load_pem_private_key(
        (vault.root / "signer.pem").read_bytes(), password=getpass("Unlock: ").encode()
    )
    version, root = checkpoint.ingest(
        vault, scene, receipt, glb, key, record, project, parent or []
    )
    show({"version": version, "root": root})


@app.command()
def research():
    from .research import run

    show(run())


@app.command()
def cleanup(approve: str | None = None):
    """Plan removal of orphaned objects more than 24 hours old. Stop writers first."""
    from .maintenance import collect

    with Vault() as vault:
        plan = collect(vault)
        show(plan)
        if approve:
            if approve != plan["plan"]:
                raise typer.BadParameter("Review the new plan")
            if not typer.confirm("Permanently remove these unreferenced objects?"):
                raise typer.Abort()
            show(collect(vault, approve))


@app.command()
def backup(destination: Path):
    """Write a verified snapshot to a new directory and print its independent pin."""
    from .recovery import snapshot

    with Vault() as vault:
        print(snapshot(vault, destination))


@app.command()
def restore(source: Path, destination: Path, expected: str):
    """Restore a trusted local backup, never an incoming evidence package."""
    from .recovery import restore as recover

    show({"verified_objects": recover(source, destination, expected)})


@app.command()
def impact(version: str):
    from .graph import lineage

    with Vault() as vault:
        show(lineage(vault, version))


@app.command()
def rebuild(apply: bool = False):
    from .graph import rebuild as rebuild_index

    with Vault() as vault:
        show(rebuild_index(vault, apply))


@packages.command("import")
def import_evidence(path: Path, expected: str):
    with Vault() as vault, path.open("rb") as f:
        report = bundle.review(vault, f, expected)
        show(report)
        if report["lineage"] != "COMPLETE_FOR_DECLARED_SCOPE" or not report["anchored"]:
            raise typer.Exit(1)
        if not typer.confirm("Import these versions without changing signer trust?"):
            raise typer.Abort()
        f.seek(0)
        show(
            bundle.review(vault, f, expected, report["archive_digest"])[
                "imported_versions"
            ]
        )


@app.command()
def authorize(decision: str, fingerprint: str):
    """Issue a one-time approval for the specific trust operation shown."""
    from .permissions import issue

    if not typer.confirm(
        f"Allow {decision} for {fingerprint} once in the next two minutes?"
    ):
        raise typer.Abort()
    with Vault() as vault:
        print(issue(vault, decision, fingerprint))


@app.command()
def studio():
    import uvicorn

    from .api import PORT

    uvicorn.run("foliograph.api:api", host="127.0.0.1", port=PORT)


if __name__ == "__main__":
    app()
