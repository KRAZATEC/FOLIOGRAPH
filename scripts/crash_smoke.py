"""Terminate a synthetic job owner after taking the lease, then run real recovery."""

import io
import os
import subprocess
import sys
import tempfile
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from foliograph import jobs
from foliograph.store import Vault

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, Vault(tmp) as vault:
        version = vault.add(
            io.BytesIO(b"test"), "test", key=Ed25519PrivateKey.generate()
        )
        job = jobs.submit(
            vault, "test", "verify", {"version": version, "root": vault.get(version)[1]}
        )
        process = subprocess.run(
            [
                sys.executable,
                "-c",
                "from foliograph import jobs;from foliograph.store import Vault;import os;assert jobs.claim(Vault());os._exit(17)",
            ],
            env={**os.environ, "FOLIO_HOME": tmp},
            check=False,
        )
        assert process.returncode == 17
        assert jobs.lookup(vault, job)["state"] == "running" and not jobs.run_one(vault)
        time.sleep(jobs.LEASE + 1)
        assert jobs.run_one(vault)
        result = jobs.lookup(vault, job)
        assert (
            result["attempts"] == 2
            and result["result"]["lineage"] == "COMPLETE_FOR_DECLARED_SCOPE"
        )
        print("Recovered committed lease after abrupt exit on attempt 2")
