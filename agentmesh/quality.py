"""Validation contract for anime_female_01. All lengths are in metres."""

import json
import math

import bpy
import numpy as np

from .config import resolve
from .geometry import lookup, skin_contacts, topology
from .normalize import BODY, FACE, RIG
from .poses import check
from .review import reviewed_proportions
from .source import MODEL, SOURCE


def skin(obj, rig):
    invalid = unbound = maximum = 0
    names = {g.index for g in obj.vertex_groups if g.name in rig.data.bones}
    for v in obj.data.vertices:
        values = [g.weight for g in v.groups if g.group in names and g.weight > 0]
        maximum = max(maximum, len(values))
        unbound += not values
        invalid += not math.isclose(sum(values), 1.0, abs_tol=1.0e-4) or any(
            not math.isfinite(g.weight) or g.weight < 0 or g.group not in names
            for g in v.groups
        )
    return {
        "unbound": unbound,
        "invalid_weights": invalid,
        "max_influences": maximum,
        "bound": any(
            m.type == "ARMATURE"
            and m.object == rig
            and m.show_viewport
            and m.show_render
            for m in obj.modifiers
        ),
    }


def metadata():
    objects = bpy.data.objects
    bones = objects[RIG].data.bones
    return {
        "model": MODEL,
        "source": SOURCE,
        "source_inspection": json.loads(
            bpy.context.scene.get("source_inspection", "{}")
        ),
        "blender": bpy.app.version_string,
        "parameters": json.loads(bpy.context.scene["agentmesh_parameters"]),
        "bones": {
            b.name: {
                "parent": b.parent.name if b.parent else None,
                "head": list(b.head_local),
                "tail": list(b.tail_local),
            }
            for b in bones
        },
        "meshes": {
            name: {
                "vertices": len(objects[name].data.vertices),
                "triangles": len(objects[name].data.polygons),
                "materials": [m.name for m in objects[name].data.materials],
                "uv": objects[name].data.uv_layers.keys(),
                "groups": objects[name].vertex_groups.keys(),
            }
            for name in [BODY, FACE]
        },
        "expressions": objects[FACE].data.shape_keys.key_blocks.keys()[1:],
    }


def expected_parents():
    chain = {
        "hips": None,
        "spine": "hips",
        "chest": "spine",
        "upperChest": "chest",
        "neck": "upperChest",
        "head": "neck",
    }
    for side in ("left", "right"):
        for parent, parts in [
            ("upperChest", ["Shoulder", "UpperArm", "LowerArm", "Hand"]),
            ("hips", ["UpperLeg", "LowerLeg", "Foot", "Toes"]),
            ("head", ["Eye"]),
            ("upperChest", ["ChestSoft1", "ChestSoft2"]),
        ]:
            for part in parts:
                chain[side + part] = parent
                parent = side + part
        for digit in ("Thumb", "Index", "Middle", "Ring", "Little"):
            parent = side + "Hand"
            for segment in ("Proximal", "Intermediate", "Distal"):
                key = side + digit + segment
                chain[key] = parent
                parent = key
    return chain


def validate(pose_dir=None, *, strict_poses=False, measure_poses=True):
    """Require rest integrity; optionally measure non-blocking pose diagnostics."""
    if not measure_poses and (strict_poses or pose_dir is not None):
        raise ValueError("Pose rendering or strict validation requires measurement")
    errors = []
    report = {
        "errors": errors,
        "meshes": {},
        "warnings": [
            "Separate nail inserts, oral geometry, eye cards and UV splits retained. See all_intersections and coincident_vertices."
        ],
    }

    def require(condition, msg):
        if not condition:
            errors.append(msg)

    for name, kind in [(RIG, "ARMATURE"), (BODY, "MESH"), (FACE, "MESH")]:
        require(
            name in bpy.context.scene.objects and bpy.data.objects[name].type == kind,
            "Missing " + name,
        )
    if errors:
        return report
    rig, body, face = (bpy.data.objects[n] for n in (RIG, BODY, FACE))
    require(
        bpy.context.scene.get("source_sha256") == SOURCE["sha256"],
        "Provenance mismatch",
    )
    for obj, expected in [
        (body, (4382, 8644, 0, 38, 1)),
        (face, (1956, 3158, 118, 714, 9)),
    ]:
        mesh = obj.data
        name = obj.name
        require(
            all(len(f.vertices) == 3 for f in mesh.polygons), name + " triangulation"
        )
        if errors:
            return report
        stats, boundary = topology(obj, obj == body)
        stats.update(skin(obj, rig))
        report["meshes"][name] = stats
        if obj == body:
            seam = boundary
            require(
                stats["island_sizes"] == [4022] + [18] * 20, "Unexpected body islands"
            )
        require(
            (
                stats["vertices"],
                stats["triangles"],
                stats["coincident_vertices"],
                stats["boundary_edges"],
                len(mesh.materials),
            )
            == expected,
            name + " topology or slot count",
        )
        for key in (
            "degenerate",
            "nonmanifold_excluding_boundaries",
            "loose_vertices",
            "skin_intersections",
            "invalid_weights",
            "unbound",
        ):
            require(not stats[key], name + " " + key)
        require(stats["bound"] and stats["max_influences"] <= 4, name + " skin binding")
        require(
            all(m and m.name.startswith("AM_") for m in mesh.materials)
            and all(f.material_index < len(mesh.materials) for f in mesh.polygons),
            name + " material",
        )
        uv = mesh.uv_layers.active
        require(
            uv
            and len(uv.data) == len(mesh.loops)
            and all(math.isfinite(c) for item in uv.data for c in item.uv)
            and np.ptp([item.uv.x for item in uv.data]) > 0.1,
            name + " UV",
        )
    require(
        face.data.shape_keys and len(face.data.shape_keys.key_blocks) == 42,
        "Missing expression keys",
    )
    tree = lookup([v.co for v in face.data.vertices])
    gap = max((tree.find(body.data.vertices[i].co)[2] for i in seam), default=1.0)
    report["seam_gap_m"] = gap
    require(gap < 0.00001, "Scalp gap")
    pts = [v.co for v in body.data.vertices]
    tree = lookup(pts)
    asym = [tree.find((-v.x, v.y, v.z))[2] for v in pts]
    report["mirror_max_m"] = max(asym)
    report["mirror_p95_m"] = float(np.percentile(asym, 95))
    require(max(asym) < 0.012 and report["mirror_p95_m"] < 0.003, "Bilateral asymmetry")
    bones = rig.data.bones
    parents = {b.name: b.parent.name if b.parent else None for b in bones}
    require(parents == expected_parents(), "Bone hierarchy")
    if errors:
        return report
    scene = bpy.context.scene
    params = json.loads(scene["agentmesh_parameters"])
    version = scene.get("parameter_version")
    try:
        require(
            resolve({"model": MODEL, "parameters": params}, version=version) == params,
            "Parameter contract",
        )
    except ValueError:
        require(False, "Parameter contract")
    h = body.dimensions.z
    hip = bones["hips"].head_local.z / h
    heads = h / (h - min(v.co.z for v in face.data.vertices))
    report.update(
        height_m=h, hip_fraction=hip, approx_heads=heads, bone_count=len(bones)
    )
    require(
        0.49 < hip < 0.65
        and 5.3 < heads < 8.7
        and isinstance(params, dict)
        and type(params.get("height")) in (float, int)
        and abs(h - params["height"]) < 0.0001,
        "Proportions",
    )
    for b in bones:
        require(
            0.006 < b.length < 0.6 and tree.find(b.head_local)[2] < 0.175,
            b.name + " placement",
        )
        if b.name.startswith("left"):
            a = b.head_local
            r = bones["right" + b.name[4:]].head_local
            require(
                a.x > 0 and math.dist(a, (-r.x, r.y, r.z)) < 0.003, b.name + " mirror"
            )
    for side in ["left", "right"]:
        for start, end in [
            ("UpperArm", "LowerArm"),
            ("LowerArm", "Hand"),
            ("UpperLeg", "LowerLeg"),
            ("LowerLeg", "Foot"),
            ("Foot", "Toes"),
        ]:
            require(
                (bones[side + start].tail_local - bones[side + end].head_local).length
                < 0.001,
                side + start + " joint",
            )
    report.update(
        raw_errors=errors.copy(),
        reviewed_exceptions=[],
        unexpected_errors=errors,
        parameter_version=version,
    )
    if errors == ["Proportions"] and version == 2:
        review = reviewed_proportions(params, report)
        if review:
            report["reviewed_exceptions"].append(review)
            errors.remove("Proportions")
    if not measure_poses:
        report["pose_diagnostics"] = {"policy": "not_measured", "failed": None}
        return report
    report["poses"] = check(pose_dir, skin_contacts)
    failed = [
        name for name, metrics in report["poses"].items() if not metrics["passed"]
    ]
    report["pose_diagnostics"] = {
        "policy": "historical_strict" if strict_poses else "diagnostic",
        "failed": failed,
    }
    if strict_poses:
        for name in failed:
            require(False, "Pose " + name)
    elif failed:
        report["warnings"].extend("Pose " + name for name in failed)
    return report


def roundtrip(path, before):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(
        filepath=str(path), merge_vertices=True, disable_bone_shape=True
    )
    objects = list(bpy.context.scene.objects)
    rig = next(o for o in objects if o.type == "ARMATURE")
    meshes = [o for o in objects if o.type == "MESH"]
    joints = rig.data.bones
    names = {o.name for o in meshes}
    passed = names == set(before["meshes"]) and set(joints.keys()) == set(
        before["bones"]
    )
    passed &= all(
        (b.parent.name if b.parent else None)
        == before["bones"].get(b.name, {}).get("parent")
        for b in joints
    )
    stats = {}
    for o in meshes:
        metrics = skin(o, rig)
        stats[o.name] = metrics
        metrics.update(
            triangles=len(o.data.polygons),
            uv=len(o.data.uv_layers),
            materials=len(o.data.materials),
        )
        original = before["meshes"].get(o.name, {})
        passed &= bool(
            metrics["bound"]
            and not metrics["unbound"]
            and not metrics["invalid_weights"]
            and metrics["max_influences"] <= 4
            and metrics["triangles"] == original.get("triangles")
            and metrics["uv"]
            and [m.name for m in o.data.materials] == original.get("materials")
            and all(m for m in o.data.materials)
        )
    keys = [
        name
        for o in meshes
        if o.data.shape_keys
        for name in o.data.shape_keys.key_blocks.keys()[1:]
    ]
    passed &= keys == before["expressions"]
    delta = max(
        (
            math.dist(rig.matrix_world @ b.head_local, before["bones"][b.name]["head"])
            for b in joints
            if b.name in before["bones"]
        ),
        default=1,
    )
    return {
        "passed": passed and delta < 0.0001,
        "meshes": stats,
        "joint_delta_m": delta,
        "bones": len(joints),
        "expressions": len(keys),
    }
