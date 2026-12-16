"""Adapter for the pinned beta VRM. glTF handles skin, corner UVs and morph data."""

import json

import bmesh
import bpy
import numpy as np

from .morph import warp
from .source import SOURCE, verify

BODY = "AM_Body"
FACE = "AM_Face"
RIG = "AM_Humanoid"


def activate(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def clay(name, color):
    mat = bpy.data.materials.new("AM_" + name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    node = mat.node_tree.nodes.get("Principled BSDF")
    node.inputs["Base Color"].default_value = mat.diffuse_color
    node.inputs["Roughness"].default_value = 0.68
    return mat


def isolate(body, face):
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bmesh.ops.delete(
        bm,
        geom=[
            f
            for f in bm.faces
            if not body.data.materials[f.material_index].name.endswith("_SKIN")
        ],
        context="FACES",
    )
    # Only the skin has a reviewed weld map. UVs are stored per loop.
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-6)
    bm.to_mesh(body.data)
    bm.free()
    body.data.materials.clear()
    body.data.materials.append(clay("Porcelain", (0.69, 0.73, 0.8)))
    face.data.materials[7] = clay("Complexion", (0.69, 0.73, 0.8))
    face.data.materials[1] = clay("Sclera", (0.9, 0.93, 0.97))
    for mat, label in zip(
        face.data.materials,
        [
            "Mouth",
            "Sclera",
            "Liner",
            "Lash",
            "Brow",
            "Iris",
            "Catchlight",
            "Complexion",
            "Expression",
        ],
    ):
        mat.name = "AM_" + label
    for obj, name in [(body, BODY), (face, FACE)]:
        obj.name = obj.data.name = name
        activate(obj)
        if obj.data.has_custom_normals:
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
        bpy.ops.object.shade_smooth()
        obj.data.uv_layers.active.name = "UVMap"


def skeleton(doc, rig):
    mapping = {
        doc["nodes"][h["node"]]["name"]: h["bone"]
        for h in doc["extensions"]["VRM"]["humanoid"]["humanBones"]
    }
    for side, label in [("L", "left"), ("R", "right")]:
        for i in [1, 2]:
            mapping[f"J_Sec_{side}_Bust{i}"] = label + "ChestSoft" + str(i)
    bones = rig.data.bones
    # glTF joints encode origins, not Blender bone tails.
    rest = {}
    for key, name in mapping.items():
        b = bones[key]
        kids = list(b.children)
        child = next(
            (c for c in kids if c.name in mapping or c.name.endswith("_end")), None
        )
        if name.endswith("Hand"):
            child = bones[key.replace("Hand", "Middle1")]
        if name in ("hips", "upperChest"):
            child = bones["J_Bip_C_" + ("Spine" if name == "hips" else "Neck")]
        tail = (
            child.head_local
            if child
            else b.head_local + (b.head_local - b.parent.head_local) * 0.5
        )
        if name == "head":
            tail = b.head_local.copy()
            tail.z += 0.155
        if name.endswith("Eye"):
            tail = b.head_local.copy()
            tail.y += 0.035
        rest[name] = (
            b.head_local.copy(),
            tail.copy(),
            mapping.get(b.parent.name) if b.parent else None,
        )
    return mapping, rest


def is_arm(name):
    return name.startswith(("left", "right")) and not any(
        s in name for s in ("Shoulder", "Chest", "Leg", "Foot", "Toes", "Eye")
    )


def bind(obj, mapping):
    groups = obj.vertex_groups
    for g in list(groups):
        if g.name not in mapping:
            groups.remove(g)
        else:
            g.name = mapping[g.name]
    arms = {g.index for g in groups if is_arm(g.name)}
    influence = []
    for v in obj.data.vertices:
        w = [(g.group, g.weight) for g in v.groups if g.weight > 1e-7]
        total = sum(t for _, t in w)
        if total < 0.999:
            raise ValueError(f"Unmapped weights on {obj.name} {v.index}")
        influence.append(sum(t for i, t in w if i in arms) / total)
        for i, t in w:
            groups[i].add([v.index], t / total, "REPLACE")
    return influence


def splay(name):
    # Spread the crowded outer fingers, including the inserted nail islands.
    return next(
        (
            v
            for k, v in [("Little", 0.008), ("Ring", 0.001), ("Index", -0.003)]
            if k in name
        ),
        0.0,
    )


def edit_rig(rig, rest, transform):
    activate(rig)
    bpy.ops.object.mode_set(mode="EDIT")
    bones = rig.data.edit_bones
    for b in list(bones):
        bones.remove(b)
    for name, (head, tail, parent) in rest.items():
        b = bones.new(name)
        b.head, b.tail = transform(
            [head, tail],
            [float(is_arm(name)), float(is_arm(name) or name.endswith("Shoulder"))],
        )
        for point in (b.head, b.tail):
            point.y += splay(name)
    for name, (_, _, parent) in rest.items():
        if parent:
            bones[name].parent = bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.name = rig.data.name = RIG
    rig.data.display_type = "STICK"
    rig.show_in_front = False


def refine(body, reference):
    """Diffuse skin weights on the surface, never across adjacent digits."""
    from collections import Counter

    from .geometry import components

    bm = bmesh.new()
    bm.from_mesh(body.data)
    bm.verts.ensure_lookup_table()
    layer = bm.verts.layers.deform.active
    regions = {}
    pit = []
    for index in components(body.data)[0]:
        v = bm.verts[index]
        x, _, z = reference[index]
        x = abs(x)
        if x > 0.19:
            regions[v] = 3
        elif 0.39 < z < 0.69:
            regions[v] = 14
        elif 0.71 < z < 1.02:
            regions[v] = 8
        elif 0.06 < x and 1.19 < z < 1.38:
            regions[v] = 4
            if 0.08 < x < 0.152 and 1.21 < z < 1.305:
                pit.append(v)
    for _ in range(3):
        bmesh.ops.smooth_vert(
            bm,
            verts=pit,
            factor=0.43,
            use_axis_x=True,
            use_axis_y=True,
            use_axis_z=True,
        )
    for step in range(max(regions.values())):
        updates = {}
        for v, count in regions.items():
            if step >= count:
                continue
            weights = Counter(dict(v[layer].items()))
            for edge in v.link_edges:
                for i, w in edge.other_vert(v)[layer].items():
                    weights[i] += w / len(v.link_edges)
            best = [(i, w) for i, w in weights.most_common(4) if w > 1.0e-6]
            total = sum(w for _, w in best)
            updates[v] = {i: w / total for i, w in best}
        for v, values in updates.items():
            v[layer].clear()
            for i, w in values.items():
                v[layer][i] = w
    bm.to_mesh(body.data)
    bm.free()
    body.data.update()


def blend_seam(body, face):
    # Preserve separate facial morphs while smoothing the split scalp in rest.
    from mathutils.kdtree import KDTree

    tree = KDTree(len(face.data.vertices))
    for v in face.data.vertices:
        tree.insert(v.co, v.index)
    tree.balance()
    normals = [[v.normal.copy() for v in obj.data.vertices] for obj in (body, face)]
    for v in body.data.vertices:
        _, i, d = tree.find(v.co)
        if d < 0.00001:
            normals[0][v.index] = normals[1][i] = (
                v.normal + normals[1][i]
            ).normalized()
    for obj, values in zip((body, face), normals):
        obj.data.normals_split_custom_set_from_vertices(values)


def build(path, p):
    doc = verify(path.read_bytes())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene["agentmesh_parameters"] = json.dumps(p)
    scene["source_sha256"] = SOURCE["sha256"]
    bpy.ops.import_scene.gltf(
        filepath=str(path), merge_vertices=True, disable_bone_shape=True
    )
    objects = bpy.data.objects
    rig, body, face = objects["Armature"], objects["Body"], objects["Face"]
    raw = {}
    for obj in (body, face):
        mesh = obj.data
        if (
            not mesh.uv_layers
            or not obj.find_armature()
            or any(len(f.vertices) != 3 for f in mesh.polygons)
        ):
            raise ValueError(f"Unsupported source mesh {obj.name}")
        raw[obj.name] = dict(
            vertices=len(mesh.vertices),
            triangles=len(mesh.polygons),
            materials=mesh.materials.keys(),
            uv_layers=len(mesh.uv_layers),
            shape_keys=len(mesh.shape_keys.key_blocks) if mesh.shape_keys else 0,
            zero_area=sum(f.area < 1.0e-11 for f in mesh.polygons),
        )
    if (
        not face.data.shape_keys
        or len(doc["extensions"]["VRM"]["humanoid"]["humanBones"]) != 54
    ):
        raise ValueError("Missing source expressions or humanoid bones")
    scene["source_inspection"] = json.dumps(raw)
    for obj in list(objects):
        if obj not in (rig, body, face):
            bpy.data.objects.remove(obj, do_unlink=True)
    isolate(body, face)
    mapping, rest = skeleton(doc, rig)
    weights = {o: bind(o, mapping) for o in (body, face)}
    center = rest["hips"][0].x

    def apply(points, a):
        return warp(points, p, a, center)

    coords = apply([v.co for v in body.data.vertices], weights[body])
    # Define regions on an invariant template, independent of requested proportions.
    from .config import resolve
    from .source import MODEL

    reference = warp(
        [v.co for v in body.data.vertices],
        resolve({"model": MODEL}),
        weights[body],
        center,
    )
    reference[:, 2] -= reference[:, 2].min()
    reference *= 1.65 / reference[:, 2].max()
    base = coords[:, 2].min()
    scale = p["height"] / np.ptp(coords[:, 2])

    def transform(points, a):
        return (apply(points, a) - [0, 0, base]) * scale

    for obj in (body, face):
        keys = obj.data.shape_keys
        blocks = keys.key_blocks if keys else []
        for block in [*blocks, obj.data]:
            vertices = block.data if block != obj.data else obj.data.vertices
            co = transform([v.co for v in vertices], weights[obj])
            vertices.foreach_set("co", co.astype("f").ravel())
        obj.data.update()
    for v in body.data.vertices:
        v.co.y += sum(
            g.weight * splay(body.vertex_groups[g.group].name) for g in v.groups
        )
    body.data.update()
    refine(body, reference)
    blend_seam(body, face)
    names = doc["meshes"][0]["primitives"][0]["extras"]["targetNames"]
    for k, name in zip(list(face.data.shape_keys.key_blocks)[1:], names, strict=True):
        k.name = name.split("Fcl_")[-1]
    edit_rig(rig, rest, transform)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.outliner.orphans_purge(do_recursive=True)
    bpy.context.view_layer.update()
    return rig, body, face
