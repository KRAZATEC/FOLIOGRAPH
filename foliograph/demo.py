"""Procedural studio specimens, generated entirely locally."""

import io
import struct
from math import cos, sin, sqrt, tau

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .evidence import canonical


def unit(v):
    return [x / sqrt(sum(a * a for a in v)) for x in v]


def cross(a, b):
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


def sculpture(lobes, flute, color):
    def point(t):
        r = 1.45 + 0.56 * cos(lobes * t)
        return (r * sin(2 * t), r * cos(2 * t), 0.78 * sin(lobes * t))

    points = []
    faces = []
    n, m = 240, 72
    for i in range(n):
        t = tau * i / n
        p = point(t)
        tangent = unit([x - y for x, y in zip(point(t + 0.0001), point(t - 0.0001))])
        a = unit(cross(tangent, [0, 0, 1]))
        b = cross(tangent, a)
        for j in range(m):
            u = j * tau / m
            radius = 0.46 + flute * cos(12 * u + 24 * t)
            points.append(
                [x + radius * (cos(u) * y + sin(u) * z) for x, y, z in zip(p, a, b)]
            )
            x = i * m + j
            y = i * m + (j + 1) % m
            faces.extend(
                [x, y, (y + m) % (n * m), x, (y + m) % (n * m), (x + m) % (n * m)]
            )
    pos = b"".join(struct.pack("<3f", *p) for p in points)
    buf = pos + struct.pack(f"<{len(faces)}H", *faces)
    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [
            {
                "primitives": [
                    {"attributes": {"POSITION": 0}, "indices": 1, "material": 0}
                ]
            }
        ],
        "materials": [
            {
                "pbrMetallicRoughness": {
                    "baseColorFactor": color + [1],
                    "metallicFactor": 0.36,
                    "roughnessFactor": 0.32,
                }
            }
        ],
        "buffers": [{"byteLength": len(buf)}],
        "bufferViews": [
            {"buffer": 0, "byteLength": len(pos)},
            {"buffer": 0, "byteOffset": len(pos), "byteLength": len(buf) - len(pos)},
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": len(points),
                "type": "VEC3",
                "min": list(map(min, zip(*points))),
                "max": list(map(max, zip(*points))),
            },
            {
                "bufferView": 1,
                "componentType": 5123,
                "count": len(faces),
                "type": "SCALAR",
            },
        ],
    }
    js = canonical(doc)
    js += b" " * (-len(js) % 4)
    return io.BytesIO(
        struct.pack("<4sIII4s", b"glTF", 2, 28 + len(js) + len(buf), len(js), b"JSON")
        + js
        + struct.pack("<I4s", len(buf), b"BIN\0")
        + buf
    )


def demo(vault):
    key = Ed25519PrivateKey.generate()

    def create(name, l, f, c, *parents):
        return vault.add(
            sculpture(l, f, c),
            name + ".glb",
            parents,
            "Form studies",
            key,
            "Foliograph generator v1",
            {"lobes": str(l), "fluting": str(f)},
            True,
        )

    clay = [0.72, 0.64, 0.56]
    iris = [0.44, 0.29, 0.94]
    base = create("Torus base", 3, 0, clay)
    form = create("Fluted surface", 3, 0.052, clay, base)
    glaze = create("Iris glaze", 3, 0, iris, base)
    create("Copper weave", 5, 0.025, [0.92, 0.28, 0.09])
    create("Sea glass", 5, 0, [0.09, 0.67, 0.55])
    return create("Iris knot", 3, 0.052, iris, form, glaze)
