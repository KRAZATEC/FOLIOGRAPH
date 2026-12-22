"""Explicit local key rotation. Encrypted historical keys never enter the CAS."""

import os
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from . import evidence as e


def fingerprint(key):
    return e.fingerprint(key.public_key().public_bytes_raw())


def rotate(vault, current_passphrase, new_passphrase):
    active = vault.root / "signer.pem"
    if (
        active.is_symlink()
        or active.resolve() != active.absolute()
        or not active.is_file()
    ):
        raise ValueError("Invalid local key path")
    if len(new_passphrase) < 12:
        raise ValueError("Use at least twelve characters")
    with vault.db:
        vault.db.execute("begin immediate")
        encoded = active.read_bytes()
        prior = ser.load_pem_private_key(encoded, password=current_passphrase)
        if not isinstance(prior, Ed25519PrivateKey):
            raise TypeError("Expected Ed25519")
        key = Ed25519PrivateKey.generate()
        encrypted = key.private_bytes(
            ser.Encoding.PEM,
            ser.PrivateFormat.PKCS8,
            ser.BestAvailableEncryption(new_passphrase),
        )
        old, new = fingerprint(prior), fingerprint(key)
        # Persist the encrypted former key before replacing the active key.
        backup = vault.root / ("retired-" + old.split(":")[1] + ".pem")
        if backup.is_symlink():
            raise ValueError("Invalid backup path")
        if not backup.exists():
            with os.fdopen(
                os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
            ) as f:
                f.write(encoded)
                f.flush()
                os.fsync(f.fileno())
        if backup.read_bytes() != encoded:
            raise ValueError("Retired key conflict")
        with tempfile.TemporaryDirectory(dir=vault.root) as folder:
            next_key = Path(folder) / "next.pem"
            with os.fdopen(
                os.open(next_key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
            ) as f:
                f.write(encrypted)
                f.flush()
                os.fsync(f.fileno())
            if (
                fingerprint(
                    ser.load_pem_private_key(
                        next_key.read_bytes(), password=new_passphrase
                    )
                )
                != new
            ):
                raise ValueError("Key round trip failed")
            if active.read_bytes() != encoded:
                raise ValueError("Key changed during rotation")
            os.replace(next_key, active)
        return {
            "previous": old,
            "active": new,
            "retired_file": backup.name,
            "policy": "unchanged",
        }
