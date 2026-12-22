"""Record discovered dependency metadata without inferring licensing permissions."""

import hashlib
import importlib.metadata
import json
from pathlib import Path

from foliograph.api import api

root = Path(__file__).resolve().parents[1]
docs = root / "docs"


def write(name, data):
    (docs / name).write_text(
        json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf8",
    )


wheel = (
    root
    / "dist"
    / f"foliograph-{importlib.metadata.version('foliograph')}-py3-none-any.whl"
)
runtime = []
for dist in importlib.metadata.distributions():
    m = dist.metadata
    runtime.append(
        {
            "name": m["Name"],
            "version": dist.version,
            "license_metadata": m.get("License-Expression")
            or (m.get("License") or "").split("\n")[0]
            or None,
            "license_files": m.get_all("License-File") or [],
        }
    )
packages = json.loads((root / "frontend" / "package-lock.json").read_text())["packages"]
web = [
    {
        "package": name,
        "version": meta.get("version"),
        "license_metadata": meta.get("license"),
        "dev": meta.get("dev", False),
        "integrity": meta.get("integrity"),
    }
    for name, meta in packages.items()
    if name
]
write(
    "dependency-inventory.json",
    {
        "wheel": wheel.name,
        "sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
        "runtime": sorted(runtime, key=lambda x: x["name"]),
        "frontend_lock": web,
        "scope": "Installed wheel environment and entire npm lock including optional platforms. Review metadata and actual license files before redistribution.",
    },
)
write("openapi.json", api.openapi())
notices = [
    "Third-party notices collected from installed runtime distributions and production npm packages. Review bundled native code and platform differences before redistribution."
]


def collect(identifier, files):
    if identifier == "c2pa-python 0.39.2":
        files = [*files, docs / "LICENSE-MIT-c2pa-python-0.39.2"]
        notices.append(
            "Source https://github.com/contentauth/c2pa-python/blob/v0.39.2/LICENSE-MIT"
        )
    files = sorted(
        (
            f
            for f in files
            if f.name.upper().startswith(
                ("LICENSE", "LICENCE", "NOTICE", "COPYING", "COPYRIGHT")
            )
            and f.is_file()
        ),
        key=str,
    )
    notices.append("==== " + identifier + " ====")
    if not files:
        print("Review missing license text", identifier)
        notices.append("No license file discovered. Manual review required.")
    for f in files:
        notices.append(f.name + "\n" + f.read_text(encoding="utf8", errors="replace"))


for dist in sorted(
    importlib.metadata.distributions(), key=lambda d: d.metadata["Name"]
):
    if dist.metadata["Name"].lower() != "foliograph":
        collect(
            dist.metadata["Name"] + " " + dist.version,
            (Path(dist.locate_file(f)) for f in dist.files or []),
        )
for pkg in web:
    if not pkg["dev"]:
        folder = root / "frontend" / pkg["package"]
        collect(pkg["package"] + " " + pkg["version"], folder.glob("*"))
(docs / "THIRD_PARTY_NOTICES.txt").write_text(
    "\n\n".join(notices) + "\n", encoding="utf8"
)
print(
    len(runtime),
    "Python distributions,",
    len(web),
    "npm lock entries,",
    len(api.openapi()["paths"]),
    "API paths",
)
