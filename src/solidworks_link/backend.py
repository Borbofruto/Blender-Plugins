# SPDX-License-Identifier: GPL-3.0-or-later
"""Adapt pinned upstream readers without registering their UI."""
from pathlib import Path
import math
import bpy
from mathutils import Matrix
from .core import tolerance, resolve_part, fingerprint
from .vendor import exact
from .vendor.assembly import builder, swreader

class StageContext:
    def __init__(self, context, collection):
        self._context = context
        self.collection = collection
        self.selected_objects = []
    def __getattr__(self, name):
        return getattr(self._context, name)

def exact_part(context, path, segments):
    # Use the saved preview only to estimate a visual reference scale.
    # Exact geometry still comes from Parasolid, never from subdividing STL.
    try:
        verts, _, _ = exact.reader.read(str(path))
        lo = [min(v[i] for v in verts) for i in range(3)]
        hi = [max(v[i] for v in verts) for i in range(3)]
        radius = max(math.dist(lo, hi) / 2, 1e-6)
    except (exact.reader.FormatError, ValueError, OSError):
        radius = 0.05
    root, stats = exact.load_exact(context, str(path), tolerance(segments, radius),
                                   face_ids=True, hidden_bodies="FULL")
    root.location = (0, 0, 0)
    if stats["fallback"]:
        root["swl_warning"] = f'{stats["fallback"]} unsupported faces meshed flat'
    return root

def import_tree(context, path, segments, allow_display=False, overrides=None):
    """Return root, all staged objects, dependency fingerprints, warnings.
    Never use a cached assembly display mesh silently for linked CAD."""
    path = Path(path).resolve()
    before = set(bpy.data.objects)
    meshes_before = set(bpy.data.meshes)
    collections_before = set(bpy.data.collections)
    deps = {str(path): fingerprint(path)}
    warnings = []
    stage = bpy.data.collections.new("SWL staging")
    context.scene.collection.children.link(stage)
    ctx = StageContext(context, stage)
    overrides = overrides or {}
    try:
        if path.suffix.lower() == ".sldprt":
            root = exact_part(ctx, path, overrides.get(str(path), segments))
            if root.get("swl_warning"):
                warnings.append(root["swl_warning"])
            for ob in root.children:
                ob["swl_part"] = str(path)
            scale = context.scene.unit_settings.scale_length or 1.0
            root.matrix_local = Matrix.Scale(1 / scale, 4)
        elif path.suffix.lower() == ".sldasm":
            model = swreader.read_file(path)
            if model.missing or model.config_fallback:
                warnings.append("Assembly reader reports missing meshes or configuration fallback")
            root = builder.build(model, context)
            # Upstream assembly placement is Y-up; exact part meshes are Z-up.
            # Convert exact meshes back to the assembly's local Y-up frame.
            to_y = Matrix.Rotation(-math.pi / 2, 4, "X")
            exact_cache = {}
            def visit(node, ob):
                if node.part is not None:
                    key = node.part
                    # Upstream key is file|config|section or file:basename.
                    # Do not pretend that the saved configuration was verified.
                    if key.startswith("file:"):
                        stored = key[5:]
                    else:
                        stored = key.split("|", 1)[0]
                    try:
                        part = resolve_part(stored, path.parent)
                        deps[str(part)] = fingerprint(part)
                        if str(part) not in exact_cache:
                            pr = exact_part(ctx, part, overrides.get(str(part), segments))
                            if pr.get("swl_warning"):
                                warnings.append(pr["swl_warning"])
                            bodies = list(pr.children)
                            if not bodies:
                                raise RuntimeError(f"No exact bodies: {part}")
                            result = []
                            for body in bodies:
                                me = body.data
                                me.transform(to_y)
                                result.append((body.name, me, body.hide_render))
                                bpy.data.objects.remove(body, do_unlink=True)
                            bpy.data.objects.remove(pr, do_unlink=True)
                            exact_cache[str(part)] = result
                        # Keep the upstream component object as a stable empty.
                        # Object identity and per-body meshes are separate.
                        ob.data = None if ob.type == "EMPTY" else ob.data
                        # A mesh object cannot be turned into an Empty reliably.
                        # First body replaces its mesh; other bodies are children.
                        result = exact_cache[str(part)]
                        ob.data = result[0][1]
                        ob["swl_part"] = str(part)
                        for index, (name, me, hidden) in enumerate(result[1:], 1):
                            child = bpy.data.objects.new(f"Body {index}", me)
                            stage.objects.link(child)
                            child.parent = ob
                            child.hide_render = hidden
                            child.hide_viewport = hidden
                            child["swl_part"] = str(part)
                        warnings.append(f"Saved part configuration not verified: {part.name}")
                    except Exception as exc:
                        if not allow_display:
                            raise RuntimeError(f"Exact component failed: {stored}: {exc}") from exc
                        warnings.append(f"Display mesh fallback: {stored}: {exc}")
                # Match upstream builder children by order before extra bodies.
                children = [c for c in ob.children if not c.get("swl_part")]
                if len(children) != len(node.children):
                    raise RuntimeError("Assembly hierarchy mismatch")
                for cn, co in zip(node.children, children):
                    visit(cn, co)
            # Import uses the upstream hierarchy. Missing nodes must not be hidden.
            visit(model.root, root)
            if model.missing and not allow_display:
                raise RuntimeError("Assembly contains unresolved components")
        else:
            raise ValueError("Expected SLDPRT or SLDASM")
        for file, revision in deps.items():
            if fingerprint(file) != revision:
                raise RuntimeError(f"Source changed during read: {file}")
        objects = [root, *root.children_recursive]
        # Stable-ish hierarchy keys, no dependence on Blender's global .001 suffix.
        # Upstream node order/body order is NOT guaranteed across CAD revisions.
        def mark(ob, key):
            ob["swl_key"] = key
            for i, child in enumerate(ob.children):
                mark(child, f"{key}/{i}")
        mark(root, "root")
        for ob in list(set(bpy.data.objects) - before):
            if ob not in objects:
                bpy.data.objects.remove(ob, do_unlink=True)
        # Remove only unused meshes created by this operation.
        for me in set(bpy.data.meshes) - meshes_before:
            if not me.users:
                bpy.data.meshes.remove(me)
        return root, objects, deps, warnings
    except Exception:
        for ob in set(bpy.data.objects) - before:
            bpy.data.objects.remove(ob, do_unlink=True)
        for me in set(bpy.data.meshes) - meshes_before:
            if not me.users:
                bpy.data.meshes.remove(me)
        for col in set(bpy.data.collections) - collections_before:
            if not col.objects:
                bpy.data.collections.remove(col)
        raise
