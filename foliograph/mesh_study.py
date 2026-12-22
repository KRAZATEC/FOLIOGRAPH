"""Held-out geometry comparison workload, independent of any provenance decision."""

import time

import numpy as np

from .similarity import PROFILE, describe, distance


def shape(family, n, m):
    u, v = np.meshgrid(
        np.arange(n) * 2 * np.pi / n, np.arange(m) * 2 * np.pi / m, indexing="ij"
    )
    f = family
    r = 0.28 + 0.023 * f
    major = 1 + 0.12 * np.cos((3 + f % 5) * u)
    z = 0.14 * np.sin((2 + f % 3) * u) + r * np.sin(v)
    p = np.stack(
        (
            (major + r * np.cos(v)) * np.cos(u),
            (major + r * np.cos(v)) * np.sin(u) * (1 - 0.035 * f),
            z,
        ),
        axis=2,
    )
    indices = np.arange(n * m).reshape(n, m)
    a, b, c, d = (
        indices,
        np.roll(indices, -1, 0),
        np.roll(indices, -1, 1),
        np.roll(np.roll(indices, -1, 0), -1, 1),
    )
    return p.reshape(-1, 3), np.stack((a, b, c, c, b, d), axis=-1).reshape(-1, 3)


def trial(families, seed):
    rng = np.random.default_rng(seed)
    gallery = {f: describe(*shape(f, 80, 22)) for f in families}
    rows = []
    for f in families:
        points, faces = shape(f, 80, 22)
        order = rng.permutation(len(points))
        inv = np.argsort(order)
        rotate = np.linalg.qr(rng.normal(size=(3, 3)))[0]
        variants = {
            "reindex": (points[order], inv[faces[::-1]]),
            "rigid_scale": (points @ rotate * 3.2 + [1, -1, 0.5], faces),
            "lower_resolution": shape(f, 36, 12),
            "perturbation": (
                points + rng.normal(scale=0.007, size=points.shape),
                faces,
            ),
        }
        for label, (p, i) in variants.items():
            desc = describe(p, i)
            rankings = sorted((distance(desc, x), k) for k, x in gallery.items())
            rows.append(
                {
                    "family": f,
                    "case": label,
                    "top": rankings[0][1],
                    "rank": 1 + next(j for j, (_, k) in enumerate(rankings) if k == f),
                    "distance": distance(desc, gallery[f]),
                    "nearest_other": min(d for d, k in rankings if k != f),
                }
            )
    return rows


def run():
    start = time.perf_counter()
    validation = trial(range(6), 7)
    threshold = max(r["distance"] for r in validation)
    rows = trial(range(6, 14), 67)
    matches = sum(r["rank"] == 1 for r in rows)
    return {
        "profile": PROFILE,
        "calibration": "Maximum matching distance on families 0–5, seed 7",
        "threshold": threshold,
        "test": "Procedural torus variants, families 6–13, seed 67",
        "queries": len(rows),
        "precision_at_1": matches / len(rows),
        "recall_at_1": matches / len(rows),
        "recall_at_3": sum(r["rank"] <= 3 for r in rows) / len(rows),
        "false_candidate_query_rate": sum(r["nearest_other"] <= threshold for r in rows)
        / len(rows),
        "miss_rate": sum(r["distance"] > threshold for r in rows) / len(rows),
        "elapsed_ms": round(1000 * (time.perf_counter() - start), 2),
        "candidate_only": True,
        "limits": "One relevant candidate per query. Symmetric shapes and reflections may coincide. No inference of ancestry.",
        "validation": validation,
        "held_out": rows,
    }
