import json
import sys
import uuid
from pathlib import Path

import bpy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "blender_addon"))
import foliograph_capture as addon

addon.register()
base = root / "data" / str(uuid.uuid4())
base.mkdir(parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_torus_add(major_segments=36, minor_segments=18)
try:
    addon.checkpoint(bpy.context, True)
except ValueError:
    pass
else:
    raise AssertionError("Accepted unsaved scene")
assert len(addon.assign_ids(bpy.context)) == 1
bpy.ops.wm.save_as_mainfile(filepath=str(base / "torus.blend"))
folder = addon.checkpoint(bpy.context, True)
record = json.loads((folder / "checkpoint.json").read_text())
assert record["output_digest"] == addon.sha(folder / "selection.glb")
assert record["objects"][0]["positions"]
obj = bpy.context.active_object
base_position = obj.data.vertices[0].co.copy()
obj.data.vertices[0].co.z += 0.4
bpy.ops.wm.save_as_mainfile(filepath=str(base / "geometry.blend"))
geometry = addon.checkpoint(bpy.context, True)
obj.data.vertices[0].co = base_position
mat = bpy.data.materials.new(name="Ocean")
mat.diffuse_color = (0.1, 0.5, 0.8, 1)
obj.data.materials.append(mat)
bpy.ops.wm.save_as_mainfile(filepath=str(base / "material.blend"))
material = addon.checkpoint(bpy.context, True)


def component(path):
    return json.loads((path / "checkpoint.json").read_text())["objects"][0]


assert (
    component(geometry)["positions"]
    != component(folder)["positions"]
    == component(material)["positions"]
)
assert component(material)["materials"] != component(folder)["materials"]
assert component(geometry)["object_id"] == component(material)["object_id"]
obj.data.vertices[0].co.z += 0.4
bpy.ops.wm.save_as_mainfile(filepath=str(base / "merged.blend"))
merged = addon.checkpoint(bpy.context, True)
assert component(merged)["positions"] == component(geometry)["positions"]
assert component(merged)["material_colors"] == component(material)["material_colors"]
(base / "workflow.json").write_text(
    json.dumps([p.name for p in (geometry, material, merged)])
)
print("BLENDER_MERGE_OK", merged)
bpy.ops.object.duplicate()
bpy.ops.wm.save_as_mainfile(filepath=str(base / "duplicate.blend"))
try:
    addon.checkpoint(bpy.context, False)
except ValueError as exc:
    assert "Duplicate IDs" in str(exc)
else:
    raise AssertionError("Copied ID accepted")
assert len(addon.assign_ids(bpy.context)) == 1
print("BLENDER_BRANCHES_OK", geometry, material)
print("BLENDER_CAPTURE_OK", bpy.app.version_string, folder)
addon.unregister()
