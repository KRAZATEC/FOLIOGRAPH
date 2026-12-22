"""Offline C2PA adapter. Only caller-provided credentials are used for embedding."""

import io
import json
from importlib.metadata import version
from pathlib import Path

from . import evidence as e

MAX_MEDIA = 32 * 1024**2
FORMATS = {"png": "image/png", "jpeg": "image/jpeg", "jpg": "image/jpeg"}


def readiness():
    try:
        import c2pa

        with settings():
            return (
                "offline SDK " + version("c2pa-python")
                if c2pa.Reader
                else "unavailable"
            )
    except (ImportError, OSError, RuntimeError):
        return "unavailable"


def check_version(vault, version_id, anchors=None):
    p, _ = vault.get(version_id)
    o = p["outputs"][0]
    fmt = FORMATS.get(Path(o["name"]).suffix.lower().lstrip("."))
    if not fmt:
        return {"external": "UNSUPPORTED"}
    data = bounded(vault.path("blobs", o["blob_digest"]))
    if e.digest(data) != o["blob_digest"]:
        raise ValueError("Source changed")
    return validate(data, fmt, anchors)


def settings(anchors=None):
    import c2pa

    options = {
        "verify": {
            "verify_after_reading": True,
            "verify_after_sign": True,
            "verify_trust": True,
            "remote_manifest_fetch": False,
            "ocsp_fetch": False,
        },
        "builder": {"thumbnail": {"enabled": False}},
    }
    if anchors is not None:
        if not anchors.strip() or "-----BEGIN CERTIFICATE-----" not in anchors:
            raise ValueError("PEM trust anchors required")
        options["trust"] = {"trust_anchors": anchors}
    return c2pa.Context.from_dict(options)


def bounded(path, limit=MAX_MEDIA):
    path = Path(path).absolute()
    if path.is_symlink() or path.resolve() != path or not path.is_file():
        raise ValueError("Expected regular file")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("File exceeds credential limit")
    return data


def validate(data, fmt, anchors=None):
    import c2pa

    report = {
        "tool": "c2pa-python",
        "version": version("c2pa-python"),
        "format": fmt,
        "blob_digest": e.digest(data),
        "trust_store": e.digest(anchors.encode()) if anchors else "SDK_DEFAULT",
        "network": "disabled",
        "trusted": False,
    }
    if fmt not in FORMATS.values():
        return dict(report, external="UNSUPPORTED")
    if len(data) > MAX_MEDIA:
        raise ValueError("File too large")
    try:
        with (
            settings(anchors) as ctx,
            c2pa.Reader(fmt, io.BytesIO(data), context=ctx) as reader,
        ):
            result = json.loads(reader.json())
            state = result.get("validation_state")
            embedded = reader.is_embedded()
            valid = bool(
                embedded
                and result.get("active_manifest")
                and state in ("Trusted", "Valid")
            )
            return dict(
                report,
                external="VALIDATED_BY_TOOL" if valid else "INVALID",
                state=state,
                embedded=embedded,
                trusted=valid and state == "Trusted",
                active_manifest=result.get("active_manifest"),
                validation_codes=[
                    s.get("code") for s in result.get("validation_status", [])
                ],
            )
    except c2pa.C2paError.ManifestNotFound:
        return dict(report, external="NOT_CHECKED", reason="NO_EMBEDDED_MANIFEST")
    except c2pa.C2paError.RemoteManifest:
        return dict(report, external="NOT_CHECKED", reason="REMOTE_DISABLED")
    except c2pa.C2paError.NotSupported:
        return dict(report, external="UNSUPPORTED")
    except c2pa.C2paError as exc:
        return dict(report, external="INVALID", reason=type(exc).__name__)


def signer_status(certificate, key):
    from datetime import UTC, datetime

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes

    chain = x509.load_pem_x509_certificates(certificate)
    leaf = chain[0]
    now = datetime.now(UTC)
    if not leaf.public_key() == key.public_key():
        raise ValueError("Signing key does not match certificate")
    if any(
        not cert.not_valid_before_utc <= now < cert.not_valid_after_utc
        for cert in chain
    ):
        raise ValueError("Certificate outside its validity period")
    if leaf.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
        raise ValueError("Expected an end-entity signing certificate")
    return {
        "leaf_sha256": leaf.fingerprint(hashes.SHA256()).hex(),
        "expires": leaf.not_valid_after_utc.isoformat(),
        "days_remaining": (leaf.not_valid_after_utc - now).days,
    }


def preflight(certificate, key, anchors):
    """Sign two disposable synthetic samples and validate in a fresh SDK context."""
    from PIL import Image

    report = signer_status(certificate, key)
    report["formats"] = {}
    for fmt in ("png", "jpeg"):
        sample = io.BytesIO()
        Image.new("RGB", (48, 48), "teal").save(sample, fmt)
        _, verified = embed(sample.getvalue(), FORMATS[fmt], certificate, key, anchors)
        report["formats"][fmt] = verified["trusted"]
        report["trust_store"] = verified["trust_store"]
    report["scope"] = "Offline validation against supplied anchors only"
    return report


def embed(data, fmt, certificate, key, anchors):
    import c2pa

    if fmt not in FORMATS.values() or len(data) > MAX_MEDIA or not anchors:
        raise ValueError("Unsupported input or missing anchors")
    from cryptography.hazmat.primitives import serialization as ser
    from cryptography.hazmat.primitives.asymmetric import ec

    if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(
        key.curve, ec.SECP256R1
    ):
        raise TypeError("Expected ES256 signer")
    signer_status(certificate, key)
    info = c2pa.C2paSignerInfo(
        c2pa.C2paSigningAlg.ES256,
        certificate,
        key.private_bytes(
            ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()
        ),
        None,
    )
    output = io.BytesIO()
    with (
        settings(anchors) as ctx,
        c2pa.Signer.from_info(info) as signer,
        c2pa.Builder(
            {
                "claim_generator_info": [
                    {"name": "Foliograph", "version": version("foliograph")}
                ],
                "title": "Foliograph credential",
            },
            context=ctx,
        ) as builder,
    ):
        builder.set_intent(c2pa.C2paBuilderIntent.EDIT)
        builder.sign(signer, fmt, io.BytesIO(data), output)
    final = output.getvalue()
    checked = validate(final, fmt, anchors)
    if not checked.get("trusted"):
        raise ValueError("Embedded credential failed configured trust verification")
    return final, checked


def capture(vault, source_id, certificate, key, anchors):
    p, root = vault.get(source_id)
    if not root:
        raise ValueError("Sign the source first")
    order = p["outputs"][0]
    fmt = FORMATS[Path(order["name"]).suffix.lower().lstrip(".")]
    data = bounded(vault.path("blobs", order["blob_digest"]))
    if e.digest(data) != order["blob_digest"]:
        raise ValueError("Source changed")
    final, report = embed(data, fmt, certificate, key, anchors)
    new = vault.add(
        io.BytesIO(final),
        "credential-" + order["name"],
        [source_id],
        p["project"],
        tool="c2pa-python " + version("c2pa-python"),
        params={"operation": "embed credential"},
        observed=True,
    )
    return {"source": source_id, "draft": new, "validation": report}
