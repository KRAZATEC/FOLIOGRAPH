import io
from datetime import UTC, datetime, timedelta

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from PIL import Image

from foliograph.credentials import embed, validate


def local_chain():
    authority = ec.generate_private_key(ec.SECP256R1())
    leaf = ec.generate_private_key(ec.SECP256R1())

    def name(label):
        return x509.Name(
            [
                x509.NameAttribute(
                    NameOID.ORGANIZATION_NAME, "Foliograph offline tests"
                ),
                x509.NameAttribute(NameOID.COMMON_NAME, label),
            ]
        )

    def cert(key, ca):
        now = datetime.now(UTC)
        builder = (
            x509.CertificateBuilder()
            .subject_name(name("Test root" if ca else "Test signer"))
            .issuer_name(name("Test root"))
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=2))
            .add_extension(
                x509.BasicConstraints(ca=ca, path_length=None), critical=True
            )
            .add_extension(
                x509.KeyUsage(not ca, False, False, False, False, ca, ca, False, False),
                critical=True,
            )
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(key.public_key()),
                critical=False,
            )
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(
                    authority.public_key()
                ),
                critical=False,
            )
        )
        if not ca:
            builder = builder.add_extension(
                x509.ExtendedKeyUsage([ExtendedKeyUsageOID.EMAIL_PROTECTION]),
                critical=True,
            )
        return builder.sign(authority, hashes.SHA256()).public_bytes(
            serialization.Encoding.PEM
        )

    return cert(leaf, False), leaf, cert(authority, True).decode()


@pytest.mark.parametrize("fmt", ["png", "jpeg"])
def test_credential(fmt):
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), "purple").save(buf, fmt)
    mime = "image/" + fmt
    raw = buf.getvalue()
    assert not validate(raw, mime)["trusted"]
    cert, key, roots = local_chain()
    signed, report = embed(raw, mime, cert, key, roots)
    assert report["external"] == "VALIDATED_BY_TOOL" and report["trusted"]
    assert not validate(signed, mime, local_chain()[2])["trusted"]
    assert signed != raw and buf.getvalue() == raw
    damaged = bytearray(signed)
    damaged[-14] ^= 1
    assert validate(bytes(damaged), mime, roots)["external"] != "VALIDATED_BY_TOOL"


def test_credential_derivative_and_cli(tmp_path, monkeypatch):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from typer.testing import CliRunner

    from foliograph import cli, evidence
    from foliograph.store import Vault

    monkeypatch.setenv("FOLIO_HOME", str(tmp_path / "private"))
    monkeypatch.setattr(cli, "getpass", lambda _: "tests-only-passphrase")
    cert, key, roots = local_chain()
    certificate, private, anchors, dest = [
        tmp_path / name for name in ("chain.pem", "key.pem", "roots.pem", "signed.png")
    ]
    certificate.write_bytes(cert)
    anchors.write_text(roots)
    private.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.BestAvailableEncryption(b"tests-only-passphrase"),
        )
    )
    source = tmp_path / "source.png"
    Image.new("RGB", (32, 32), "yellow").save(source)
    before = source.read_bytes()
    with Vault() as vault:
        i = vault.capture(source, key=Ed25519PrivateKey.generate())
        runner = CliRunner()
        preflight = runner.invoke(
            cli.app,
            ["c2pa", "preflight", str(certificate), str(private), str(anchors)],
            input="y\n",
        )
        assert preflight.exit_code == 0, preflight.output
        assert (
            "leaf_sha256" in preflight.output and "PRIVATE KEY" not in preflight.output
        )
        assert len(vault.items()) == 1
        cmd = [
            "c2pa",
            "embed",
            i,
            str(certificate),
            str(private),
            str(anchors),
            str(dest),
        ]
        result = runner.invoke(cli.app, cmd, input="y\n")
        assert result.exit_code == 0, (result.output, result.exception)
        assert "PRIVATE KEY" not in result.output
        assert source.read_bytes() == before and dest.read_bytes() != before
        draft = vault.items()[0]
        assert draft["manifest"] is None and draft["inputs"][0]["version_id"] == i
        assert draft["outputs"][0]["blob_digest"] == evidence.digest(dest.read_bytes())
        assert runner.invoke(cli.app, cmd).exit_code != 0
        assert (
            runner.invoke(
                cli.app, ["c2pa", "verify", str(dest), "--anchors", str(anchors)]
            ).exit_code
            == 0
        )
