# SPDX-License-Identifier: GPL-3.0-or-later
"""SolidWorks Link — initial engineering prototype, not a validated release."""
import json
import os
import uuid
from pathlib import Path
import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy_extras.io_utils import ImportHelper
from bpy.app.handlers import persistent
from . import core, backend

def source_root(ob):
    while ob is not None:
        if ob.get("swl_source"):
            return ob
        ob = ob.parent
    return None

def source_path(root):
    return Path(bpy.path.abspath(root["swl_source"]))

def objects(root):
    return [root, *root.children_recursive]

def cache_dir():
    # External libraries are only durable for a saved project.
    if not bpy.data.filepath:
        raise RuntimeError("Save the Blender project before using Link")
    p = Path(bpy.data.filepath).parent / ".swl_cache"
    p.mkdir(exist_ok=True)
    return p

def externalize(obs):
    """One immutable external library per generated mesh, shared by instances."""
    directory = cache_dir()
    remap = {}
    for ob in obs:
        if ob.type != "MESH" or ob.data.library:
            continue
        me = ob.data
        if me not in remap:
            # Immutable filenames avoid overwriting a library used by another scene.
            p = directory / (uuid.uuid4().hex + ".blend")
            bpy.data.libraries.write(str(p), {me}, fake_user=True, compress=True)
            with bpy.data.libraries.load(str(p), link=True, relative=True) as (src, dst):
                if me.name not in src.meshes:
                    raise RuntimeError("Mesh absent from external cache")
                dst.meshes = [me.name]
            if dst.meshes[0] is None:
                raise RuntimeError("Could not link external mesh")
            remap[me] = dst.meshes[0]
        ob.data = remap[me]
    for me in remap:
        if not me.users:
            bpy.data.meshes.remove(me)

def cleanup(obs):
    for ob in reversed(obs):
        if bpy.data.objects.get(ob.name) == ob:
            me = ob.data
            bpy.data.objects.remove(ob, do_unlink=True)
            if isinstance(me, bpy.types.Mesh) and not me.users:
                bpy.data.meshes.remove(me)

def status(root):
    try:
        if not source_path(root).is_file():
            return "MISSING"
        deps = json.loads(root["swl_dependencies"])
        for p, digest in deps.items():
            if not Path(p).is_file():
                return "MISSING"
            if core.fingerprint(p) != digest:
                return "CHANGED"
        return "CURRENT"
    except (OSError, ValueError, KeyError):
        return "ERROR"

def signature(obs):
    result = {}
    for ob in obs:
        if ob.type == "MESH":
            coords = [v.co for v in ob.data.vertices]
            if not coords:
                continue
            lo = [min(v[i] for v in coords) for i in range(3)]
            hi = [max(v[i] for v in coords) for i in range(3)]
            attr = ob.data.attributes.get("cad_face")
            faces = len({v.value for v in attr.data}) if attr else 0
            result[ob["swl_key"]] = (lo, hi, faces)
    return result

def record(root, path, deps, segments, warnings):
    root["swl_source"] = bpy.path.relpath(str(path)) if bpy.data.filepath else str(path)
    root["swl_dependencies"] = json.dumps(deps)
    root["swl_segments"] = segments
    root["swl_status"] = "CURRENT"
    root["swl_warnings"] = "\n".join(dict.fromkeys(warnings))
    root["swl_signature"] = json.dumps(signature(objects(root)))

def set_missing(root, missing):
    # Hide only meshes. Remember user's previous visibility independently.
    for ob in objects(root):
        if ob.type != "MESH":
            continue
        if missing and "swl_hidden_before" not in ob:
            ob["swl_hidden_before"] = [int(ob.hide_viewport), int(ob.hide_render)]
            ob.hide_viewport = ob.hide_render = True
        elif not missing and "swl_hidden_before" in ob:
            ob.hide_viewport, ob.hide_render = map(bool, ob["swl_hidden_before"])
            del ob["swl_hidden_before"]

def check(root):
    state = status(root)
    root["swl_status"] = state
    set_missing(root, state == "MISSING")
    return state

@persistent
def on_load(_):
    for ob in bpy.data.objects:
        if ob.get("swl_source"):
            check(ob)

class SWL_OT_open(bpy.types.Operator, ImportHelper):
    bl_idname = "swl.open"
    bl_label = "Open SolidWorks"
    filter_glob: StringProperty(default="*.sldprt;*.sldasm", options={"HIDDEN"})
    mode: EnumProperty(items=[("LINK","Link","External mesh library"),("IMPORT","Import","Local mesh")], default="LINK")
    segments: IntProperty(name="Curve Quality", default=48, min=8, max=256)
    allow_display: BoolProperty(name="Allow saved display fallback (assembly)", default=False)
    def execute(self, context):
        obs = []
        try:
            if self.mode == "LINK":
                cache_dir()
            path = Path(self.filepath).resolve()
            root, obs, deps, warnings = backend.import_tree(context, path, self.segments, self.allow_display)
            if self.mode == "LINK":
                externalize(obs)
                record(root, path, deps, self.segments, warnings)
                root["swl_allow_display"] = self.allow_display
            context.view_layer.objects.active = root
            if warnings:
                self.report({"WARNING"}, "; ".join(warnings)[:1000])
            return {"FINISHED"}
        except Exception as exc:
            cleanup(obs)
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

class SWL_OT_check(bpy.types.Operator):
    bl_idname = "swl.check"
    bl_label = "Check Source"
    def execute(self, context):
        root = source_root(context.object)
        if not root:
            return {"CANCELLED"}
        self.report({"INFO"}, check(root))
        return {"FINISHED"}

class SWL_OT_refresh(bpy.types.Operator):
    bl_idname = "swl.refresh"
    bl_label = "Refresh / Rebuild"
    segments: IntProperty(name="Curve Quality", default=48, min=8, max=256)
    selected_part_only: BoolProperty(name="Quality for selected part only", default=False)
    confirm_change: BoolProperty(name="Accept significant change or ambiguous identity", default=False)
    def invoke(self, context, event):
        root = source_root(context.object)
        if not root:
            return {"CANCELLED"}
        self.segments = root["swl_segments"]
        return context.window_manager.invoke_props_dialog(self)
    def execute(self, context):
        root = source_root(context.object)
        if not root:
            return {"CANCELLED"}
        staged = []
        try:
            path = source_path(root)
            overrides = json.loads(root.get("swl_quality_overrides", "{}"))
            global_quality = root["swl_segments"] if self.selected_part_only else self.segments
            if self.selected_part_only:
                part = context.object.get("swl_part")
                if not part:
                    raise RuntimeError("Select a part mesh")
                overrides[part] = self.segments
            else:
                overrides = {}
            incoming, staged, deps, warnings = backend.import_tree(
                context, path, global_quality, root.get("swl_allow_display", False), overrides)
            old = {o["swl_key"]: o for o in objects(root)}
            new = {o["swl_key"]: o for o in staged}
            if old.keys() != new.keys() or any(old[k].type != new[k].type for k in old):
                raise RuntimeError("Assembly structure changed; original kept. Structural reconciliation not implemented.")
            if any(old[k].get("swl_part") != new[k].get("swl_part") for k in old):
                raise RuntimeError("Component identity changed; original kept.")
            # Order-derived identity is not safe across revisions of assemblies.
            if path.suffix.lower() == ".sldasm" and status(root) == "CHANGED" and not self.confirm_change:
                raise RuntimeError("Assembly source changed. Inspect component order; explicit confirmation required.")
            if core.changed_significantly(json.loads(root["swl_signature"]), signature(staged)) and not self.confirm_change:
                raise RuntimeError("Significant geometry change. Original kept; enable confirmation to proceed.")
            externalize(staged)
            # Preserve objects, modifiers, animation and object-level material slots.
            # Local mesh overrides and UV edits are not certified.
            swaps = []
            try:
                for k, ob in old.items():
                    if ob.type != "MESH":
                        continue
                    slots = [(s.link, s.material) for s in ob.material_slots]
                    swaps.append((ob, ob.data, slots))
                    ob.data = new[k].data
                    for i, (link, mat) in enumerate(slots):
                        if i < len(ob.material_slots) and link == "OBJECT":
                            ob.material_slots[i].link = link
                            ob.material_slots[i].material = mat
            except Exception:
                for ob, me, slots in reversed(swaps):
                    ob.data = me
                    for i, (link, mat) in enumerate(slots):
                        if i < len(ob.material_slots) and link == "OBJECT":
                            ob.material_slots[i].link = link
                            ob.material_slots[i].material = mat
                raise
            record(root, path, deps, global_quality, warnings)
            root["swl_quality_overrides"] = json.dumps(overrides)
            set_missing(root, False)
            self.report({"INFO"}, "Mesh refreshed; verify materials, UVs and assembly placement")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        finally:
            cleanup(staged)

class SWL_OT_local(bpy.types.Operator):
    bl_idname = "swl.make_local"
    bl_label = "Make Local"
    def execute(self, context):
        root = source_root(context.object)
        if not root:
            return {"CANCELLED"}
        copies = {}
        for ob in objects(root):
            if ob.type == "MESH" and ob.data.library:
                if ob.data not in copies:
                    copies[ob.data] = ob.data.copy()
                ob.data = copies[ob.data]
        for key in list(root.keys()):
            if key.startswith("swl_"):
                del root[key]
        return {"FINISHED"}

class SWL_PT_panel(bpy.types.Panel):
    bl_label = "SolidWorks Link"
    bl_idname = "SWL_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "SW Link"
    def draw(self, context):
        layout = self.layout
        layout.operator("swl.open", text="Link CAD").mode = "LINK"
        layout.operator("swl.open", text="Import CAD").mode = "IMPORT"
        root = source_root(context.object)
        if root:
            layout.label(text=Path(root["swl_source"]).name)
            layout.label(text=root.get("swl_status", "UNKNOWN"))
            layout.label(text=f'Curve quality: {root["swl_segments"]}')
            layout.operator("swl.check")
            layout.operator("swl.refresh")
            layout.operator("swl.make_local")
            if root.get("swl_warnings"):
                layout.label(text="Reader warnings: see object custom properties", icon="ERROR")

classes = (SWL_OT_open, SWL_OT_check, SWL_OT_refresh, SWL_OT_local, SWL_PT_panel)
def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.app.handlers.load_post.append(on_load)
def unregister():
    if on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(on_load)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
