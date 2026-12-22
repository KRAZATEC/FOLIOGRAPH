"""Deterministic surface measurements. All results are navigation hints."""

import math

import numpy as np

PROFILE = "surface-quadrature-v1"
BINS = 32


def _hist(values, weights, upper):
    # Linear splatting keeps a small numerical change from crossing a hard boundary.
    x = np.clip(values * ((BINS - 1) / upper), 0, BINS - 1)
    lo = x.astype(np.int32)
    delta = x - lo
    counts = np.bincount(lo, weights=weights * (1 - delta), minlength=BINS)
    counts += np.bincount(
        np.minimum(lo + 1, BINS - 1), weights=weights * delta, minlength=BINS
    )
    return np.rint(counts * 1000000 / counts.sum()).astype(int).tolist()


def describe(points, indices):
    """Three-point area quadrature, unordered triangles, no RNG or object transforms."""
    tri = np.asarray(points, dtype=np.float64).reshape(-1, 3)[
        np.asarray(indices).reshape(-1, 3)
    ]
    edges = tri[:, 1:] - tri[:, :1]
    cross = np.cross(edges[:, 0], edges[:, 1])
    area = np.linalg.norm(cross, axis=1)
    keep = area > 0
    if not keep.any():
        return None
    area = area[keep]
    normals = cross[keep] / area[:, None]
    w = area / area.sum()
    tri = tri[keep]
    centroid = tri.mean(axis=1)
    center = np.sum(centroid * w[:, None], axis=0)
    samples = (tri + centroid[:, None, :]) * 0.5 - center
    flat = samples.reshape(-1, 3)
    weights = np.repeat(w / 3, 3)
    cov = flat.T @ (flat * weights[:, None])
    sq = float(np.trace(cov))
    if not math.isfinite(sq) or sq <= 0:
        return None
    spectrum = np.maximum(np.linalg.eigvalsh(cov / sq), 0)
    radius = np.linalg.norm(flat, axis=1)
    normal_dot = np.abs(np.einsum("ijk,ik->ij", samples, normals)).reshape(-1)
    cosine = normal_dot / np.maximum(radius, math.sqrt(sq) * 1e-12)
    return {
        "profile": PROFILE,
        "radii": _hist(radius / math.sqrt(sq), weights, 3),
        "normal_angles": _hist(cosine, weights, 1),
        "spectrum": np.rint(spectrum * 1000000).astype(int).tolist(),
        "area_ratio": round(float(area.sum() / (2 * sq)), 6),
    }


def distance(a, b):
    if not a or not b or a.get("profile") != PROFILE or b.get("profile") != PROFILE:
        return None

    def metric(name, n):
        p, q = (np.asarray(x[name], dtype=float) for x in (a, b))
        if any(
            x.shape != (n,)
            or not np.isfinite(x).all()
            or x.min() < 0
            or abs(x.sum() - 1000000) > n
            for x in (p, q)
        ):
            raise ValueError("Invalid surface profile")
        return float(np.linalg.norm(np.sqrt(p) - np.sqrt(q)) / math.sqrt(2000000))

    ratios = [float(x["area_ratio"]) for x in (a, b)]
    if not all(math.isfinite(r) and r > 0 for r in ratios):
        raise ValueError("Invalid area")
    d = (
        0.40 * metric("radii", BINS)
        + 0.25
        * metric(
            "normal_angles",
            BINS,
        )
        + 0.25 * metric("spectrum", 3)
        + 0.1 * (1 - min(ratios) / max(ratios))
    )
    return round(d, 6)


def signature(vault, version):
    snap = vault.snapshot(version)
    if not snap["profile"].startswith("glb-"):
        return None
    if "surface" in snap:
        return snap["surface"]
    # Legacy signed snapshots stay immutable. Re-derive from digest-checked bytes.
    preview = vault.preview(version)
    return describe(preview["positions"], preview["indices"]) if preview else None


def align(reference, other):
    """Least-squares similarity fit for shared triangle indexing, without reflection."""
    if (
        not reference
        or not other
        or reference["indices"] != other["indices"]
        or len(reference["positions"]) != len(other["positions"])
    ):
        return None
    x = np.asarray(reference["positions"], float).reshape(-1, 3)
    y = np.asarray(other["positions"], float).reshape(-1, 3)
    origin = x.mean(axis=0)
    x = x - origin
    y = y - y.mean(axis=0)
    u, s, vt = np.linalg.svd(y.T @ x)
    if s[0] <= 0 or s[1] < s[0] * 1e-8 or np.linalg.det(u @ vt) < 0:
        return None
    aligned = (y @ (u @ vt)) * (s.sum() / np.sum(y * y))
    rms = math.sqrt(float(np.sum((aligned - x) ** 2) / np.sum(x * x)))
    if not math.isfinite(rms) or rms > 0.08:
        return None
    return {"rms": round(rms, 7), "positions": (aligned + origin).ravel().tolist()}


def compare_versions(vault, first, second, overlay=False):
    from .components import compare

    a, b = vault.snapshot(first), vault.snapshot(second)
    result = compare(a, b)
    if all(s["profile"].startswith("glb-") for s in (a, b)):
        if overlay and a.get("topology") == b.get("topology"):
            result["alignment"] = align(vault.preview(first), vault.preview(second))
        result.update(
            surface_distance=distance(
                signature(vault, first), signature(vault, second)
            ),
            profile=PROFILE,
            scope="First primitive in mesh-local coordinates",
        )
    return result


def nearest(vault, version, k=5):
    if not 1 <= k <= 50:
        raise ValueError("Invalid result limit")
    ref = signature(vault, version)
    if not ref:
        raise ValueError("No supported mesh")
    rows = []
    skipped = []
    candidates = vault.db.execute(
        "select id from versions where id!=? order by rowid desc limit 257", (version,)
    ).fetchall()
    for (other,) in candidates[:256]:
        try:
            p, _ = vault.get(other)
            if not p["outputs"][0]["name"].lower().endswith(".glb"):
                continue
            d = distance(ref, signature(vault, other))
            if d is not None:
                rows.append(
                    {"version": other, "distance": d, "name": p["outputs"][0]["name"]}
                )
        except (ValueError, KeyError, TypeError, OSError):
            skipped.append(other)
    rows.sort(key=lambda x: (x["distance"], x["version"]))
    return {
        "candidate_only": True,
        "profile": PROFILE,
        "results": rows[:k],
        "skipped": skipped,
        "truncated": len(candidates) > 256,
    }
