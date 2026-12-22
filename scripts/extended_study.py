"""Seeded, out-of-family retrieval and large-library measurements."""

import io
import json
import platform
import tempfile
import time
from pathlib import Path

import numpy as np
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from foliograph import graph
from foliograph.mesh_study import shape, trial
from foliograph.similarity import describe, distance
from foliograph.store import Vault


def sample(family, n):
    kind, i = divmod(family, 5)
    if kind == 0:
        return shape(6 + i, n, n // 3)
    u, v = np.meshgrid(
        np.arange(n) * 2 * np.pi / n, np.linspace(-1, 1, n // 2 + 1), indexing="ij"
    )
    if kind == 1:
        # Distinct vessel profiles with open rims.
        r = 0.65 + 0.16 * np.sin((i + 1) * np.pi * v) + 0.11 * v
        x, y, z = r * np.cos(u), r * np.sin(u), v * (1 + 0.21 * i)
    elif kind == 2:
        # Twisted fluted columns.
        r = 0.7 + 0.16 * np.cos((3 + i) * u + v * 2)
        x, y, z = r * np.cos(u), r * np.sin(u), v * (1.8 - 0.22 * i)
    elif kind == 3:
        # Ovoids with two poles.
        r = np.sqrt(np.maximum(0, 1 - v * v))
        x, y, z = r * np.cos(u), r * np.sin(u) * (0.56 + 0.1 * i), v * (0.8 + 0.29 * i)
    else:
        # Closed radial waves with a central depression.
        r = np.sqrt(np.maximum(0, 1 - v * v)) * (1 + 0.15 * np.cos((3 + i) * u))
        x, y, z = r * np.cos(u), r * np.sin(u), v * (0.35 + 0.09 * i) + 0.2 * r**2
    idx = np.arange(u.size).reshape(u.shape)
    a, b = idx[:, :-1], idx[:, 1:]
    c, d = np.roll(a, -1, 0), np.roll(b, -1, 0)
    faces = np.stack((a, c, b, c, d, b), -1).reshape(-1, 3)
    p = np.stack((x, y, z), -1).reshape(-1, 3)
    tri = p[faces]
    areas = np.linalg.norm(
        np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1
    )
    return p, faces[areas > 1e-10]


def study():
    cutoff = max(r["distance"] for r in trial(range(6), 7))
    gallery = [describe(*sample(i, 64)) for i in range(25)]
    rows = []
    for seed in [17, 31, 53]:
        rng = np.random.default_rng(seed)
        for i in range(25):
            x, t = sample(i, 64)
            rotation = np.linalg.qr(rng.normal(size=(3, 3)))[0]
            order = rng.permutation(len(x))
            for label, (p, faces) in {
                "remesh": sample(i, 28),
                "noise": (x + rng.normal(scale=0.012, size=x.shape), t),
                "partial": (x, t[rng.random(len(t)) > 0.18]),
                "pose": (x[order] @ rotation * 2.4 + [2, -4, 1], np.argsort(order)[t]),
                "stretch": (x * [1.1, 0.95, 1], t),
            }.items():
                q = describe(p, faces)
                scores = [distance(q, c) for c in gallery]
                rank = sorted(range(len(scores)), key=scores.__getitem__).index(i) + 1
                rows.append(
                    {
                        "seed": seed,
                        "source": i,
                        "case": label,
                        "rank": rank,
                        "miss": scores[i] > cutoff,
                        "false_candidate": any(
                            s <= cutoff for j, s in enumerate(scores) if j != i
                        ),
                    }
                )

    def summary(group):
        return {
            "queries": len(group),
            "top1": sum(r["rank"] == 1 for r in group),
            "top3": sum(r["rank"] <= 3 for r in group),
            "misses": sum(r["miss"] for r in group),
            "unrelated_under_cutoff": sum(r["false_candidate"] for r in group),
        }

    return {
        "cutoff": cutoff,
        "summary": summary(rows),
        "by_case": {
            case: summary([r for r in rows if r["case"] == case])
            for case in sorted({r["case"] for r in rows})
        },
        "by_seed": {
            seed: summary([r for r in rows if r["seed"] == seed])
            for seed in (17, 31, 53)
        },
        "trials": rows,
    }


def scale():
    with tempfile.TemporaryDirectory() as tmp, Vault(Path(tmp).resolve()) as v:
        key = Ed25519PrivateKey.generate()
        versions = []
        for i in range(1000):
            versions.append(
                v.add(
                    io.BytesIO(str(i).encode()),
                    str(i),
                    versions[-1:] if i % 25 else [],
                    key=key,
                )
            )
        before = None
        elapsed = []
        seen = []
        while True:
            start = time.perf_counter()
            page = v.page(before)
            elapsed.append(round(1000 * (time.perf_counter() - start), 2))
            seen.extend(x["outputs"][0]["version_id"] for x in page["items"])
            before = page["next"]
            if before is None:
                break
        assert seen == versions[::-1]
        start = time.perf_counter()
        result = graph.lineage(v, versions[-1])
        assert len(result["ancestors"]) == 24
        return {
            "versions": len(seen),
            "pages": len(elapsed),
            "page_ms": elapsed,
            "impact_ms": round(1000 * (time.perf_counter() - start), 2),
        }


if __name__ == "__main__":
    result = {
        "platform": platform.system(),
        "python": platform.python_version(),
        "mesh": study(),
        "scale": scale(),
    }
    print(result["mesh"]["summary"], result["scale"])
    (Path(__file__).resolve().parents[1] / "docs/extended-study.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
