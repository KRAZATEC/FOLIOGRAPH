"""Verify signed Blender lineage in a separate working directory and exercise 100 claims."""

import io
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from foliograph import bundle, checkpoint
from foliograph import evidence as e
from foliograph.store import Vault

folder = Path(sys.argv[1]).resolve()
paths = (
    folder.parent / "torus.blend",
    folder / "checkpoint.json",
    folder / "selection.glb",
)
with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as clean:
    v = Vault(tmp)
    key = Ed25519PrivateKey.generate()
    signer = e.fingerprint(key.public_key().public_bytes_raw())
    output, h = checkpoint.ingest(
        v, *paths, key, checkpoint.review(*paths), "Blender smoke"
    )
    workflow = folder.parent / "workflow.json"
    expected_count = 2
    if workflow.exists():
        branches = []
        for name, directory in zip(
            ("geometry", "material", "merged"),
            json.loads(workflow.read_text()),
            strict=True,
        ):
            part = folder.parent / directory
            files = (
                folder.parent / (name + ".blend"),
                part / "checkpoint.json",
                part / "selection.glb",
            )
            args = (
                v,
                *files,
                key,
                checkpoint.review(*files),
                "Blender smoke",
                branches if name == "merged" else [output],
            )
            result_pair = checkpoint.ingest(*args)
            assert checkpoint.ingest(*args) == result_pair
            branches.append(result_pair[0])
        output, h = result_pair
        expected_count = 8
    path = Path(clean) / "evidence.zip"
    bundle.export(v, output, path)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "foliograph.cli",
            "bundle",
            "verify",
            str(path),
            "--expected",
            h,
            "--trust",
            signer,
        ],
        cwd=clean,
        check=True,
        capture_output=True,
        text=True,
    )
    assert len(json.loads(result.stdout)["claims"]) == expected_count
    assert not (Path(clean) / "data").exists()
    print("Standalone verification OK")
    prev = []
    for i in range(100):
        b = bytes(50 * 1024**2) if i == 99 else str(i).encode()
        prev = [v.add(io.BytesIO(b), f"asset-{i}", prev, key=key)]
    start = time.perf_counter()
    r = v.report(prev[0])
    assert len(r["claims"]) == 100 and r["lineage"] == "COMPLETE_FOR_DECLARED_SCOPE"
    print("100 claims incl. 50 MiB, ms", round(1000 * (time.perf_counter() - start), 2))
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Memory(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("faults", wintypes.DWORD),
                ("peak", ctypes.c_size_t),
                ("rest", ctypes.c_size_t * 7),
            ]

        memory = Memory()
        memory.cb = ctypes.sizeof(memory)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(-1), ctypes.byref(memory), memory.cb
        ):
            raise ctypes.WinError()
        print("Peak process working set, MiB", round(memory.peak / 2**20, 2))
    v.db.close()
