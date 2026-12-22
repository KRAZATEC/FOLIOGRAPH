"""Small reproducible raster workload. Ground truth is fixed before capture."""

import io
import platform
import random
import tempfile
import time
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PIL import Image, ImageDraw, PngImagePlugin

from . import evidence as e
from .components import compare
from .store import Vault


def fixture(seed, family):
    rng = random.Random(1000 * seed + family)
    im = Image.new("RGB", (128, 128), "#233044")
    draw = ImageDraw.Draw(im)
    for _ in range(8):
        x, y = rng.randrange(85), rng.randrange(85)
        draw.ellipse(
            (x, y, x + rng.randrange(15, 44), y + rng.randrange(15, 44)),
            fill=tuple(rng.randrange(90, 250) for _ in range(3)),
        )
    return im


def png(im, title="source"):
    buf = io.BytesIO()
    meta = PngImagePlugin.PngInfo()
    meta.add_text("title", title)
    im.save(buf, "PNG", pnginfo=meta)
    return buf.getvalue()


def run(tick=lambda _: None):
    runs = []
    for seed in [17, 31, 53]:
        with tempfile.TemporaryDirectory() as tmp, Vault(tmp) as v:
            key = Ed25519PrivateKey.generate()
            start = time.perf_counter()
            ground_truth = [(j, fixture(seed, j)) for j in range(8)]
            gallery = {}
            queries = []
            exact = []
            for j, image in ground_truth:
                tick(1 + 4 * (len(runs) * 8 + j))
                raw = png(image)
                root = v.add(io.BytesIO(raw), "base.png", key=key)
                gallery[j] = v.snapshot(root)
                small = png(image.resize((73, 73)))
                changed = v.add(io.BytesIO(small), "small.png", [root], key=key)
                queries.append((j, changed))
                exact.append(e.digest(raw))
            capture = time.perf_counter()
            reports = [v.report(i) for _, i in queries]
            end = time.perf_counter()
            hits = 0
            for j, query in queries:
                snap = v.snapshot(query)
                nearest = min(
                    gallery, key=lambda k: compare(snap, gallery[k])["hamming_distance"]
                )
                hits += nearest == j
            source = ground_truth[0][1]
            base = png(source)
            original = v.add(io.BytesIO(base), "source.png", key=key)
            a = v.snapshot(original)
            edit = source.copy()
            edit.putpixel((1, 1), (255, 0, 0))
            cases = []
            for label, b, renamed in [
                ("unchanged", base, False),
                ("rename", base, True),
                ("metadata", png(source, "revision"), False),
                ("pixel", png(edit), False),
                ("missing", None, False),
            ]:
                h = v.get(original)[0]["outputs"][0]["blob_digest"]
                path = v.path("blobs", h)
                if b is None:
                    path.unlink()
                else:
                    path.write_bytes(b)
                report = v.report(original)
                path.write_bytes(base)
                changed_fields = None
                if b is not None:
                    sample = v.add(io.BytesIO(b), "probe.png")
                    changed_fields = compare(a, v.snapshot(sample))["changes"]
                cases.append(
                    {
                        "case": label,
                        "changed_bytes": None
                        if b is None
                        else label in ("metadata", "pixel"),
                        "B0_name_time_flag": None if b is None else renamed,
                        "B1_hash_flag": None
                        if b is None
                        else e.digest(b) != e.digest(base),
                        "B2_signed_bytes": report["claims"][0]["outputs"][0]["bytes"],
                        "B3_changed_fields": changed_fields,
                    }
                )
            runs.append(
                {
                    "seed": seed,
                    "input_digests": exact,
                    "pairs": 8,
                    "hits_at_1": hits,
                    "precision_at_1": hits / 8,
                    "recall_at_1": hits / 8,
                    "false_candidate_rate": 1 - hits / 8,
                    "captured_steps": sum(len(r["claims"]) for r in reports),
                    "scripted_steps": 16,
                    "capture_and_fixture_ms": round(1000 * (capture - start), 3),
                    "verify_ms": round(1000 * (end - capture), 3),
                    "storage_bytes": sum(
                        p.stat().st_size for p in Path(tmp).rglob("*") if p.is_file()
                    ),
                    "cases": cases,
                }
            )
    return {
        "profile": "raster-smoke-v1",
        "python": platform.python_version(),
        "platform": platform.system(),
        "runs": runs,
        "limits": [
            "Synthetic circles only, no tuned threshold",
            "B0 assumes unchanged timestamps",
            "One relevant original per resized query",
            "B3 compares separately decoded snapshots. Missing bytes abstain.",
        ],
    }
