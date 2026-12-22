"""Collect hash-checked locked wheels for the Ubuntu release test interpreter."""

import concurrent.futures
import hashlib
import sys
import tomllib
from pathlib import Path
from urllib.request import urlopen

from pip._vendor.packaging.tags import sys_tags
from pip._vendor.packaging.utils import parse_wheel_filename

out = Path(sys.argv[1])
out.mkdir(exist_ok=True)
tags = list(sys_tags())


def wheel(package):
    if package["name"] in {
        "foliograph",
        "playwright",
        "greenlet",
        "pyee",
        "ruff",
        "colorama",
        "uv",
        "httpx2",
    }:
        return
    candidates = []
    for item in package.get("wheels", []):
        name = item["url"].rsplit("/", 1)[-1]
        supported = parse_wheel_filename(name)[-1]
        rank = next((i for i, tag in enumerate(tags) if tag in supported), None)
        if rank is not None:
            candidates.append((rank, name, item))
    if not candidates:
        raise ValueError("No wheel for " + package["name"])
    _, name, item = min(candidates)
    dest = out / name
    for _ in range(3):
        try:
            if dest.exists():
                data = dest.read_bytes()
            else:
                with urlopen(item["url"], timeout=90) as response:
                    data = response.read()
            if "sha256:" + hashlib.sha256(data).hexdigest() != item["hash"]:
                raise ValueError("Hash mismatch " + name)
            dest.write_bytes(data)
            print("Verified", name, flush=True)
            return
        except OSError:
            continue
    raise OSError(name)


with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    list(pool.map(wheel, tomllib.loads(Path("uv.lock").read_text())["package"]))
