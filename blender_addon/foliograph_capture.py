"""Explicit saved-scene checkpoints. No background handlers or network access."""

import hashlib
import json
import math
import struct
import uuid
from pathlib import Path

import bpy

bl_info = {
    "name": "Foliograph capture",
    "author": "Foliograph",
    "version": (0, 1, 0),
    "blender": (5, 0, 0),
    "category": "Import-Export",
    "location": "3D View > Sidebar > Foliograph",
}


def sha(path):
    with path.open("rb") as f:
        return "sha256:" + hashlib.file_digest(f, "sha256").hexdigest()


def facet(values):
    h = hashlib.sha256()
    for v in values:
        if not math.isfinite(v):
            raise ValueError("Non-finite component")
        h.update(struct.pack("<f", v))
    return "sha256:" + h.hexdigest()


def assign_ids(context):
    selected = sorted(context.selected_objects, key=lambda obj: obj.name)
    known = {o.get("foliograph_id") for o in context.scene.objects if o not in selected}
    changed = []
    for obj in selected:
        if obj.library:
            continue
        old = obj.get("foliograph_id")
        if not old or old in known:
            obj["foliograph_id"] = str(uuid.uuid4())
            changed.append(obj.name)
        known.add(obj["foliograph_id"])
    return changed


def checkpoint(context, export):
    source = Path(bpy.data.filepath)
    if not bpy.data.is_saved or bpy.data.is_dirty or not source.is_file():
        raise ValueError("Save the current scene before capture")
    if source.stat().st_size > 256 * 1024**2:
        raise ValueError("Scene too large")
    selected = sorted(context.selected_objects, key=lambda o: o.name)
    if not selected or context.mode != "OBJECT":
        raise ValueError("Select objects in Object Mode")
    folder = source.parent / ("foliograph-" + uuid.uuid4().hex)
    original = sha(source)
    objects = []
    dependencies = {}
    ids = [
        o.get("foliograph_id") for o in context.scene.objects if o.get("foliograph_id")
    ]
    for obj in selected:
        stable = obj.get("foliograph_id")
        if stable and ids.count(stable) > 1:
            raise ValueError("Duplicate IDs. Assign IDs on the copy and save first.")
        item = {
            "name": obj.name,
            "object_id": stable,
            "type": obj.type,
            "transform": facet(x for row in obj.matrix_world for x in row),
            "modifiers": [m.type for m in obj.modifiers],
        }
        if obj.type == "MESH":
            m = obj.data
            if len(m.vertices) > 2000000 or len(m.loops) > 6000000:
                raise ValueError("Mesh exceeds checkpoint limit")
            for slot in obj.material_slots:
                material = slot.material
                if not material or not material.node_tree:
                    continue
                for node in material.node_tree.nodes:
                    image = getattr(node, "image", None)
                    if image:
                        dependencies[image.name] = (
                            "packed"
                            if image.packed_file
                            else "external reference"
                            if image.filepath
                            else "generated or missing"
                        )
            item.update(
                positions=facet(x for v in m.vertices for x in v.co),
                topology=hashlib.sha256(
                    b"".join(
                        struct.pack("<I", len(p.vertices))
                        + struct.pack(f"<{len(p.vertices)}I", *p.vertices)
                        for p in m.polygons
                    )
                ).hexdigest(),
                materials=[s.name for s in obj.material_slots],
                material_colors=[
                    facet(s.material.diffuse_color) if s.material else None
                    for s in obj.material_slots
                ],
                uv=[
                    facet(x for p in layer.data for x in p.uv) for layer in m.uv_layers
                ],
            )
        objects.append(item)
    record = {
        "event_id": uuid.uuid4().hex,
        "profile": "selected-original-mesh-v1",
        "source": source.name,
        "source_digest": original,
        "tool": bpy.app.version_string,
        "objects": objects,
        "image_references": dependencies,
        "units": context.scene.unit_settings.system,
        "limitations": [
            "External dependencies excluded",
            "Original local geometry only",
            "Object names are snapshot-local",
        ],
    }
    folder.mkdir()
    if export:
        path = folder / "selection.glb"
        result = bpy.ops.export_scene.gltf(
            filepath=str(path),
            export_format="GLB",
            use_selection=True,
            export_extras=False,
        )
        if "FINISHED" not in result or not path.is_file():
            raise ValueError("No completed GLB")
        record.update(output=path.name, output_digest=sha(path))
    if sha(source) != original:
        raise ValueError("Source changed during capture")
    with (folder / "checkpoint.json").open("x", encoding="utf8") as f:
        json.dump(record, f, allow_nan=False, sort_keys=True)
    return folder


class FOLIOGRAPH_OT_ids(bpy.types.Operator):
    bl_idname = "foliograph.assign_ids"
    bl_label = "Assign or repair selected object IDs"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012 - Blender registration metadata

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        changed = assign_ids(context)
        self.report({"INFO"}, f"{len(changed)} IDs assigned. Save before capture.")
        return {"FINISHED"}


class FOLIOGRAPH_OT_capture(bpy.types.Operator):
    bl_idname = "foliograph.capture"
    bl_label = "Create unsigned checkpoint"
    export_glb: bpy.props.BoolProperty(name="Export selected GLB", default=True)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=470)

    def draw(self, context):
        self.layout.label(
            text="Hash saved scene and record selected names and mesh digests"
        )
        self.layout.label(text=bpy.data.filepath or "Unsaved scene")
        self.layout.label(text="New adjacent folder. GLB may include textures.")
        self.layout.prop(self, "export_glb")

    def execute(self, context):
        try:
            folder = checkpoint(context, self.export_glb)
        except (
            RuntimeError,
            ValueError,
            OSError,
            OverflowError,
            struct.error,
        ) as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, "Unsigned checkpoint saved to " + str(folder))
        return {"FINISHED"}


class FOLIOGRAPH_PT_panel(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Foliograph"
    bl_label = "Foliograph"

    def draw(self, context):
        self.layout.label(text=f"{len(context.selected_objects)} selected")
        self.layout.operator("foliograph.assign_ids")
        self.layout.operator("foliograph.capture")


classes = (FOLIOGRAPH_OT_ids, FOLIOGRAPH_OT_capture, FOLIOGRAPH_PT_panel)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
