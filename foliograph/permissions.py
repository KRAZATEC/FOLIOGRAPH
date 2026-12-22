"""Short-lived local trust approvals stored as single-use digests outside backups."""

import os
import re
import secrets
import time

from . import evidence as e


def location(vault, decision, key, secret):
    if decision not in ("trust", "revoke", "forget") or not re.fullmatch(
        r"ed25519-sha256:[a-f0-9]{64}", key
    ):
        raise ValueError("Invalid trust decision")
    return vault.root / (
        "approval-" + e.digest(e.canonical([decision, key, secret]))[7:]
    )


def issue(vault, decision, key):
    token = secrets.token_urlsafe(32)
    path = location(vault, decision, key, token)
    with os.fdopen(
        os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
    ) as f:
        f.write(str(time.time() + 120))
    return token


def consume(vault, decision, key, authorization):
    if not authorization or not authorization.startswith("Bearer "):
        return False
    path = location(vault, decision, key, authorization[7:])
    try:
        if path.is_symlink():
            return False
        expiry = float(path.read_text())
        path.unlink()
        return time.time() < expiry
    except (OSError, ValueError):
        return False
