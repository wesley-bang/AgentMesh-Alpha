"""Blender-only adapter. Preserve every reviewed split and expression surface."""

import json
from collections import Counter

import bmesh
import bpy
import numpy as np
from mathutils import Matrix

from agentmesh import normalize, quality

from . import white
from .probe import inspect, points
from .source import accessor, aggregate, compare_weights, expressions, primitives

SLOTS = (
    "Mouth",
    "Sclera",
    "Liner",
    "Lash",
    "Brow",
    "Iris",
    "Catchlight",
    "Complexion",
    "Expression",
)


def bone_map(doc, rig):
    mapping, _ = normalize.skeleton(doc, rig)
    parents = quality.expected_parents()
    for letter, side in (("L", "left"), ("R", "right")):
        mapping[f"J_Adj_{letter}_FaceEyeSet"] = side + "EyeSet"
        parents[side + "EyeSet"] = "head"
        parents[side + "Eye"] = side + "EyeSet"
    if (
        len(doc["extensions"]["VRM"]["humanoid"]["humanBones"]) != 54
        or len(mapping) != 60
        or set(mapping.values()) != set(parents)
    ):
        raise ValueError("Incomplete humanoid")
    for raw, name in mapping.items():
        bone = rig.data.bones[raw]
        if (mapping.get(bone.parent.name) if bone.parent else None) != parents[name]:
            raise ValueError("Unexpected source hierarchy " + name)
    return mapping, parents


def trim():
    objects = bpy.data.objects
    for o in list(objects):
        if o.type == "EMPTY" or o.name == "Hair001":
            bpy.data.objects.remove(o, do_unlink=True)
    mesh = objects["Body"].data
    (skin,) = [m for m in mesh.materials if m.name.endswith("_SKIN")]
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.delete(
        bm,
        geom=[f for f in bm.faces if mesh.materials[f.material_index] != skin],
        context="FACES",
    )
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.clear()
    mesh.materials.append(skin)
    bpy.context.view_layer.update()


def weights(obj):
    names = obj.vertex_groups.keys()
    return [
        {names[g.group]: g.weight for g in v.groups if g.weight != 0}
        for v in obj.data.vertices
    ]


def check_source(obj, data, doc, ref, mapping):
    name = obj.name
    info, _, _ = inspect(obj)
    expected = ref["parts"][name]
    for k in (
        "positions_sha256",
        "uv_sha256",
        "topology_sha256",
        "vertices",
        "triangles",
        "boundary_edges",
        "components",
    ):
        if info[k] != expected[k]:
            raise ValueError("AM-114 mismatch " + name + " " + k)
    mesh = obj.data
    if mesh.materials.keys() != ref["original_slots"][name]:
        raise ValueError("Changed material order")
    index, parts, skin = primitives(doc, name)
    joints = [n for _, n in skin]
    attrs = parts[0]["attributes"]

    def read(field):
        return accessor(data, doc, attrs[field])

    count = len(mesh.vertices)
    position = np.array(read("POSITION")[:count])[:, [0, 2, 1]] * [1, -1, 1]
    xyz = points(obj)
    delta = float(np.abs(xyz - position).max())
    if not np.isfinite(delta) or delta > 1e-6:
        raise ValueError("Source position mismatch")
    uv = np.array(read("TEXCOORD_0"))
    uv[:, 1] = 1 - uv[:, 1]
    rows = [None] * count
    slots, values = read("JOINTS_0"), read("WEIGHTS_0")
    imported = weights(obj)
    summary = {}
    loop = 0
    for ip, p in parts.items():
        if p["attributes"] != attrs:
            raise ValueError("Unexpected source vertex layout")
        indices = [i for (i,) in accessor(data, doc, p["indices"])]
        original = doc["materials"][p["material"]]["name"]
        for i in indices:
            corner = mesh.loops[loop]
            face = mesh.polygons[loop // 3]
            if (
                corner.vertex_index != i
                or mesh.materials[face.material_index].name != original
            ):
                raise ValueError("Source triangle mismatch")
            loop += 1
        seen = Counter()
        for i in sorted(set(indices)):
            if rows[i] is not None:
                raise ValueError("Unexpected shared primitive vertex")
            merged = aggregate(slots[i], values[i], joints, mapping)
            raw = [
                (joints[j], w) for j, w in zip(slots[i], values[i], strict=True) if w
            ]
            repeated = len(merged) != len(raw)
            lost = abs(sum(imported[i].values()) - 1) > 1e-5
            if repeated != lost or dict(raw) != imported[i]:
                raise ValueError(
                    ("Unexpected importer behavior", name, i, raw, imported[i])
                )
            seen["vertices"] += 1
            seen["duplicate_joint"] += repeated
            seen["import_loss"] += lost
            seen["naive_normalization_wrong"] += any(
                abs(imported[i][n] / sum(imported[i].values()) - merged[mapping[n]])
                > 1e-6
                for n, _ in raw
            )
            rows[i] = dict(
                primitive=ip,
                vertex=i,
                joints=slots[i],
                weights=values[i],
                imported=imported[i],
                merged=merged,
            )
        summary[ip] = dict(seen)
    if (
        loop != len(mesh.loops)
        or None in rows
        or sum(s["duplicate_joint"] for s in summary.values())
        != ref["raw_weights"][name]["repeated_joints"]
    ):
        raise ValueError("Unexpected coverage")
    actual_uv = np.array([item.uv[:] for item in mesh.uv_layers.active.data])
    np.testing.assert_allclose(
        actual_uv, uv[[loop.vertex_index for loop in mesh.loops]], rtol=0, atol=1e-7
    )
    shape_error = 0
    if name == "Face":
        names, _ = expressions(doc)
        for label, key, t in zip(
            names,
            list(mesh.shape_keys.key_blocks)[1:],
            parts[0]["targets"],
            strict=True,
        ):
            key.name = label
            offsets = np.array(accessor(data, doc, t["POSITION"]))[:, [0, 2, 1]] * [
                1,
                -1,
                1,
            ]
            actual = np.array([v.co[:] for v in key.data])
            np.testing.assert_allclose(actual, position + offsets, atol=1e-6, rtol=0)
            shape_error = max(
                shape_error, float(np.abs(actual - position - offsets).max())
            )
    return dict(mesh=index, skin=skin, rows=rows), dict(
        primitives=summary,
        source_max_axis_m=delta,
        shape_max_axis_m=shape_error,
        approved_fingerprints=True,
    )


def bind(obj, rows):
    obj.vertex_groups.clear()
    groups = {
        name: obj.vertex_groups.new(name=name)
        for name in sorted({k for r in rows for k in r["merged"]})
    }
    for r in rows:
        for n, w in r["merged"].items():
            groups[n].add([r["vertex"]], w, "REPLACE")
    for r, actual in zip(rows, weights(obj), strict=True):
        compare_weights(actual, r["merged"])
        r["rebuilt"] = actual


def build(path, data, doc, spec, ref):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(
        filepath=str(path), merge_vertices=False, disable_bone_shape=True
    )
    trim()
    rig = bpy.data.objects["Armature"]
    mapping, parents = bone_map(doc, rig)
    transform = Matrix.Diagonal((-1, -1, 1, 1))
    transform.translation.z = -ref["extent_z_m"][0]
    proof = {"mapping": mapping}
    checks = {}
    for name, labels in (("Body", ["Porcelain"]), ("Face", SLOTS)):
        obj = bpy.data.objects[name]
        proof[name], checks[name] = check_source(obj, data, doc, ref, mapping)
        obj.vertex_groups.clear()
        for mat, label in zip(obj.data.materials, labels, strict=True):
            mat.name = "AM_" + label
        obj.name = obj.data.name = "AM_" + name
        original = points(obj)
        obj.data.transform(transform, shape_keys=True)
        expected = original.astype(float) * [-1, -1, 1]
        expected[:, 2] -= ref["extent_z_m"][0]
        err = float(np.abs(expected - points(obj)).max())
        if not np.isfinite(err) or err > 1e-6:
            raise ValueError("Changed approved outline")
        checks[name]["approved_max_axis_m"] = err
        obj.data.update()
    normalize.activate(rig)
    bpy.ops.object.mode_set(mode="EDIT")
    bones = rig.data.edit_bones
    for b in list(bones):
        if b.name not in mapping:
            bones.remove(b)
    for b in bones:
        b.name = mapping[b.name]
    bpy.ops.object.mode_set(mode="OBJECT")
    for name in ("Body", "Face"):
        bind(bpy.data.objects["AM_" + name], proof[name]["rows"])
    source_heads = {b.name: transform @ b.head_local for b in rig.data.bones}
    rig.data.transform(transform)
    if any(
        (b.head_local - source_heads[b.name]).length >= 1e-4 for b in rig.data.bones
    ):
        raise ValueError("Source joint displacement")
    rig.name = rig.data.name = normalize.RIG
    rig.data.display_type = "STICK"
    rig.show_in_front = False
    rig.hide_set(True)
    bpy.context.view_layer.update()
    white.apply(spec["id"])
    scene = bpy.context.scene
    scene["AM_source_sha256"] = spec["sha256"]
    scene["AM_vrm_groups"] = json.dumps(expressions(doc)[1])
    scene.unit_settings.system = "METRIC"
    return proof, checks, parents
