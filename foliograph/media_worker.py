"""One-shot parser process for browser uploads and credential inspection.
Protocol is strict JSON and raw bytes. There is no object deserialization.
"""

import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

SLOTS = threading.BoundedSemaphore(2)
LIMIT = 32 * 1024**2


def run(path, name, op):
    if op not in ("snapshot", "preview", "credentials"):
        raise ValueError("Invalid media operation")
    suffix = name.rsplit(".", 1)[-1].lower()
    if suffix not in ("png", "jpg", "jpeg", "webp", "gltf", "glb"):
        return {"profile": "bytes-only-v1"} if op == "snapshot" else None
    allowed = {"SYSTEMROOT", "TEMP", "TMP", "WINDIR", "LANG", "LC_ALL"}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    with (
        SLOTS,
        tempfile.TemporaryDirectory() as cwd,
        tempfile.TemporaryFile() as output,
    ):
        try:
            child = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(Path(__file__).resolve()),
                    str(path.resolve()),
                    suffix,
                    op,
                ],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.DEVNULL,
                cwd=cwd,
                timeout=30,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Media inspection timed out") from exc
        if child.returncode or output.tell() > LIMIT:
            raise ValueError("Media inspection failed")
        output.seek(0)
        reply = json.load(output)
        if "png" in reply:
            return base64.b64decode(reply["png"], validate=True)
        return reply["result"]


def main():
    if sys.platform.startswith("linux"):
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
        resource.setrlimit(resource.RLIMIT_CPU, (20, 21))
        resource.setrlimit(resource.RLIMIT_FSIZE, (LIMIT, LIMIT))
    # Isolated Python excludes working directories. Use only our package's installation.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from foliograph import components, credentials

    path, ext, op = sys.argv[1:]
    if op == "credentials":
        result = credentials.validate(
            credentials.bounded(path), credentials.FORMATS[ext]
        )
    else:
        snapshot, preview = components.inspect(Path(path), "asset." + ext)
        result = snapshot if op == "snapshot" else preview
    response = (
        {"png": base64.b64encode(result).decode()}
        if isinstance(result, bytes)
        else {"result": result}
    )
    sys.stdout.buffer.write(
        json.dumps(response, allow_nan=False, separators=(",", ":")).encode()
    )


if __name__ == "__main__":
    main()
