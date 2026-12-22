import io
import math
import re
import struct

from PIL import Image, ImageOps

from .evidence import canonical, digest, parse
from .similarity import describe


def require(test):
    if not test:
        raise ValueError("Unsupported or invalid geometry")


def resources(d):
    missing = []
    for kind in ("buffers", "images"):
        for i, resource in enumerate(d.get(kind, [])):
            if "uri" not in resource:
                continue
            uri = resource["uri"]
            require(
                isinstance(uri, str)
                and re.fullmatch(r"[A-Za-z0-9._ /-]{1,256}", uri)
                and not any(part in ("", ".", "..") for part in uri.split("/"))
            )
            missing.append(f"{kind}/{i}")
    return missing


def mesh(b):
    require(28 <= len(b) <= 32000000)
    magic, version, length, n, kind = struct.unpack_from("<4sIII4s", b)
    require(
        magic == b"glTF"
        and version == 2
        and length == len(b)
        and n <= min(2**20, len(b) - 28)
        and n % 4 == 0
        and kind == b"JSON"
    )
    d = parse(b[20 : 20 + n])
    missing = resources(d)
    size, tag = struct.unpack_from("<I4s", b, 20 + n)
    buf = b[28 + n :]
    require(
        tag == b"BIN\0"
        and size == len(buf)
        and len(d["buffers"]) == 1
        and "uri" not in d["buffers"][0]
        and d["asset"]["version"] == "2.0"
        and size % 4 == 0
        and 0 <= size - d["buffers"][0]["byteLength"] <= 3
    )
    buf = buf[: d["buffers"][0]["byteLength"]]
    budget = 900000

    def get(i, pos):
        nonlocal budget
        require(type(i) == int and i >= 0)
        a = d["accessors"][i]
        require(
            "sparse" not in a
            and a["bufferView"] >= 0
            and a["type"] == ("VEC3" if pos else "SCALAR")
        )
        v = d["bufferViews"][a["bufferView"]]
        fmt = (
            "<"
            + ({5126: "fff"} if pos else {5121: "B", 5123: "H", 5125: "I"})[
                a["componentType"]
            ]
        )
        width = struct.calcsize(fmt)
        stride = v.get("byteStride", width)
        off = v.get("byteOffset", 0)
        start = a.get("byteOffset", 0)
        count = a["count"]
        budget -= count
        require(
            v["buffer"] == 0
            and budget >= 0
            and 0 < count <= 300000
            and width <= stride <= 252
            and min(start, off) >= 0
            and start + (count - 1) * stride + width
            <= v["byteLength"]
            <= len(buf) - off
        )
        return b"".join(
            buf[j : j + width]
            for j in range(off + start, off + start + count * stride, stride)
        ), fmt

    mats = d.get("materials", [])
    primitives = []
    preview = None
    for mi, item in enumerate(d["meshes"]):
        for pi, m in enumerate(item["primitives"]):
            require(len(primitives) < 256 and m.get("mode", 4) == 4)
            raw, fmt = get(m["attributes"]["POSITION"], True)
            points = list(struct.iter_unpack(fmt, raw))
            require(all(math.isfinite(x) and abs(x) < 1e9 for p in points for x in p))
            if "indices" in m:
                idx, f = get(m["indices"], False)
                indices = [i[0] for i in struct.iter_unpack(f, idx)]
            else:
                indices = list(range(len(points)))
            require(len(indices) % 3 == 0 and max(indices) < len(points))
            if "material" in m:
                require(0 <= m["material"] < len(mats))
            primitives.append(
                {
                    "path": f"meshes/{mi}/primitives/{pi}",
                    "positions": digest(raw),
                    "topology": digest(canonical(indices)),
                    "material": m.get("material"),
                    "vertices": len(points),
                    "triangles": len(indices) // 3,
                    "ignored": sorted(set(m["attributes"]) - {"POSITION"}),
                }
            )
            if preview is None:
                preview = (m, points, indices)
    require(preview is not None)
    m, points, indices = preview
    images = []
    image_budget = 32000000
    for image in d.get("images", []):
        require(len(images) < 256)
        if "uri" in image:
            images.append("MISSING")
            continue
        require(image["bufferView"] >= 0)
        view = d["bufferViews"][image["bufferView"]]
        off = view.get("byteOffset", 0)
        length = view["byteLength"]
        image_budget -= length
        require(
            image_budget >= 0
            and view["buffer"] == 0
            and off >= 0
            and 0 < length <= len(buf) - off
        )
        images.append(digest(buf[off : off + length]))
    mat = mats[m["material"]] if "material" in m else {}
    rgb = mat.get("pbrMetallicRoughness", {}).get(
        "baseColorFactor", [0.56, 0.6, 0.68, 1]
    )[:3]
    require(len(rgb) == 3 and all(0 <= c <= 1 for c in rgb))
    bounds = [max(axis) - min(axis) for axis in zip(*points)]
    require(max(bounds) > 0)
    snap = dict(
        profile="glb-triangle-inventory-v3",
        surface=describe(points, indices),
        primitive_details=primitives,
        image_digests=images,
        missing_resources=missing,
        unsupported_extensions=d.get("extensionsUsed", []),
        node_digest=digest(canonical(d.get("nodes", []))),
        texture_bindings=digest(canonical(d.get("textures", []))),
        positions=primitives[0]["positions"],
        topology=primitives[0]["topology"],
        materials=digest(canonical(mats)),
        vertices=sum(p["vertices"] for p in primitives),
        triangles=sum(p["triangles"] for p in primitives),
        proportions=[round(1000 * x / max(bounds)) for x in bounds],
        **{
            k: len(d.get(k, []))
            for k in ["nodes", "meshes", "images", "animations", "scenes", "textures"]
        },
    )
    require(len(canonical(snap)) <= 2**20)
    return snap, {
        "positions": [x for p in points for x in p],
        "indices": indices,
        "color": rgb,
    }


def inspect(path, name):
    suffix = name.lower().split(".")[-1]
    if suffix in ("jpg", "jpeg", "png", "webp"):
        decoder = "JPEG" if suffix in ("jpg", "jpeg") else suffix.upper()
        with Image.open(path, formats=[decoder]) as im:
            if im.width * im.height > 16000000:
                raise ValueError("Pixel limit")
            rgba = ImageOps.exif_transpose(im).convert("RGBA")
            small = rgba.convert("L").resize((9, 8))
            dh = sum(
                (small.getpixel((x, y)) > small.getpixel((x + 1, y))) << (x + y * 8)
                for y in range(8)
                for x in range(8)
            )
            snap = {
                "profile": "rgba-first-frame-exif-v1",
                "width": rgba.width,
                "height": rgba.height,
                "pixels": digest(rgba.tobytes()),
                "dhash": f"{dh:016x}",
            }
            rgba.thumbnail((960, 960))
            rgba.info.clear()
            out = io.BytesIO()
            rgba.save(out, "PNG")
            return snap, out.getvalue()
    if suffix in ("glb", "gltf") and path.stat().st_size <= 32000000:
        if suffix == "glb":
            return mesh(path.read_bytes())
        if path.stat().st_size <= 2**20:
            d = parse(path.read_bytes())
            require(d["asset"]["version"] == "2.0")
            return {
                "profile": "gltf-inventory-only-v1",
                "missing_resources": resources(d),
                "unsupported_extensions": d.get("extensionsUsed", []),
                "nodes": len(d.get("nodes", [])),
                "meshes": len(d.get("meshes", [])),
                "materials": digest(canonical(d.get("materials", []))),
            }, None
    return {"profile": "bytes-only-v1"}, None


def compare(a, b):
    result = {
        "changes": [k for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k)],
        "candidate_only": True,
    }
    if "dhash" in a and "dhash" in b:
        result["hamming_distance"] = (
            int(a["dhash"], 16) ^ int(b["dhash"], 16)
        ).bit_count()
    if "proportions" in a and "proportions" in b:
        result["axis_distance"] = sum(
            abs(x - y) for x, y in zip(a["proportions"], b["proportions"])
        )
    return result
