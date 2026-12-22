"""Build the README's GitHub 3D preview from the synthetic demo only."""

import struct
from pathlib import Path

import numpy as np

from foliograph.components import mesh
from foliograph.demo import sculpture

_, preview = mesh(sculpture(3, 0.052, [0.44, 0.29, 0.94]).getvalue())
points = np.array(preview["positions"]).reshape(-1, 3)
faces = np.array(preview["indices"]).reshape(-1, 3)
triangles = points[faces]
normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
normals /= np.linalg.norm(normals, axis=1)[:, None]
assert np.isfinite(normals).all()
target = Path(__file__).resolve().parents[1] / "docs/gallery/iris-knot.stl"
with target.open("wb") as stream:
    stream.write(
        struct.pack(
            "<80sI", b"FOLIOGRAPH | Iris knot | synthetic geometry preview", len(faces)
        )
    )
    for normal, verts in zip(normals, triangles, strict=True):
        stream.write(struct.pack("<12fH", *normal, *verts.flat, 0))
assert target.stat().st_size == 84 + 50 * len(faces)
print(len(faces), "triangles")
