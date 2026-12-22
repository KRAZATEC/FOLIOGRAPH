import struct

import pytest

from foliograph import components
from foliograph import evidence as e
from foliograph.demo import sculpture


def variant(edit):
    raw = sculpture(3, 0, [1, 0, 0]).getvalue()
    n = struct.unpack_from("<I", raw, 12)[0]
    d = e.parse(raw[20 : 20 + n])
    edit(d)
    data = e.canonical(d)
    data += b" " * (-len(data) % 4)
    buf = raw[20 + n :]
    return (
        struct.pack(
            "<4sIII4s", b"glTF", 2, 20 + len(data) + len(buf), len(data), b"JSON"
        )
        + data
        + buf
    )


def test_inventory():
    def edit(d):
        prim = d["meshes"][0]["primitives"]
        prim.append(prim[0])
        d["images"] = [{"uri": "texture.png"}]
        d["extensionsUsed"] = ["EXT_custom"]

    snap, preview = components.mesh(variant(edit))
    assert len(snap["primitive_details"]) == 2
    assert snap["missing_resources"] == ["images/0"]
    assert snap["unsupported_extensions"] == ["EXT_custom"]
    assert snap["triangles"] == len(preview["indices"]) * 2 // 3


@pytest.mark.parametrize(
    "uri",
    [
        "../local.png",
        "https://example.org/map.png",
        "C:/file.png",
        "file:///path",
        "%2e%2e/file.png",
    ],
)
def test_uri(uri):
    with pytest.raises(ValueError):
        components.resources({"images": [{"uri": uri}]})


def test_bounds():
    def edit(d):
        d["accessors"][0]["count"] = 999999999

    with pytest.raises(ValueError):
        components.mesh(variant(edit))
