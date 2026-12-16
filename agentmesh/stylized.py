"""Blender Studio v1.4.1. Adapted from the reviewed AM-102 append pipeline."""

import json
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

from .contacts import PIN, REGIONS, classify
from .source import STUDIO, entry, studio_member
from .studio_checks import (
    compare_editable,
    compare_exchange,
    inspect_mesh,
    require,
    source_checks,
)

PARTS = {
    "GEO-body_female_stylized": ("Body", 12502, 12500, 0),
    "GEO-body_female_stylized.eye.L": ("Eye_L", 802, 832, 0),
    "GEO-body_female_stylized.eye.R": ("Eye_R", 802, 832, 0),
}
SPEC = dict(entry(STUDIO), parts=PARTS)


def append_source(spec, path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with bpy.data.libraries.load(str(path), link=False) as (_, target):
        target.collections = [spec["collection"]]
    collection = target.collections[0]
    require(collection is not None, "Missing reviewed collection")
    meta = collection.asset_data
    require(
        meta and (meta.author, meta.license) == (spec["author"], "CC0"),
        "Unreviewed embedded author/license",
    )
    bpy.context.scene.collection.children.link(collection)
    # Blender retains an empty library record even on local append.
    for library in list(bpy.data.libraries):
        require(
            Path(library.filepath) == path and not library.users_id, "Linked dependency"
        )
        bpy.data.libraries.remove(library)
    bpy.context.view_layer.update()
    require(set(bpy.data.objects.keys()) == set(spec["parts"]), "Unexpected object set")
    require(
        not (bpy.data.libraries or bpy.data.texts),
        "Unexpected external data or scripts",
    )
    return collection


def measure(spec):
    source = {}
    for name, (role, *counts) in spec["parts"].items():
        obj = bpy.data.objects[name]
        source["AM_" + role] = source_checks(obj, tuple(counts))
    points = np.concatenate([p for _, p, _ in source.values()])
    low, high = points.min(0), points.max(0)
    height = float(high[2] - low[2])
    offset = np.array([-(low[0] + high[0]) / 2, 0, -low[2]])
    # Confirm -Y forward at the face and feet independently.
    forward = {}
    for part, band in (
        ("face", points[:, 2] > high[2] - 0.23),
        ("feet", points[:, 2] < low[2] + 0.1),
    ):
        y = points[band, 1]
        forward[part] = [float(y.min()), float(y.max())]
        require(-y.min() > y.max(), f"Unexpected {part} direction")
    return (
        source,
        offset,
        dict(
            height_m=height,
            translation_m=offset.tolist(),
            forward="-Y",
            up="+Z",
            front_back_y_m=forward,
        ),
    )


def neutralize(collection, spec, offset):
    # Local copies drop Blender's append provenance paths to temporary files.
    local = collection.copy()
    bpy.context.scene.collection.children.link(local)
    bpy.data.collections.remove(collection)
    collection = local
    collection.asset_clear()
    collection.name = "AM_Prototype"
    collection.instance_offset = (0, 0, 0)
    removed = {}
    for name, (role, *_) in spec["parts"].items():
        obj = bpy.data.objects[name]
        if obj.animation_data:
            paths = [d.data_path for d in obj.animation_data.drivers]
            require(
                not obj.animation_data.action
                and not obj.animation_data.nla_tracks
                and set(paths)
                == {
                    'modifiers["mask_arms"].show_viewport',
                    'modifiers["mask_legs"].show_viewport',
                },
                "Unexpected animation",
            )
            removed[name] = paths
            obj.animation_data_clear()
        if obj.parent is None:
            obj.location += Vector(offset)
        obj.data = obj.data.copy()
        obj.name = obj.data.name = "AM_" + role
        obj["source_part"] = name
        require(len(obj.data.materials) <= 1, "Review material regions")
        value = 0.58 if role == "Body" else 0.78
        material = bpy.data.materials.new("AM_Clay_" + role)
        material.diffuse_color = (value, value, value, 1)
        material.roughness = 0.75
        shader = material.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Base Color"].default_value = material.diffuse_color
        shader.inputs["Roughness"].default_value = material.roughness
        if obj.data.materials:
            obj.data.materials[0] = material
        else:
            obj.data.materials.append(material)
    bpy.data.orphans_purge(do_recursive=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.view_layer.update()
    bpy.context.view_layer.objects.active = bpy.data.objects["AM_Body"]
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                view = area.spaces.active
                view.overlay.show_overlays = False
                view.shading.color_type = "MATERIAL"
                view.region_3d.view_perspective = "ORTHO"
                view.region_3d.view_rotation = Vector((0, 1, 0)).to_track_quat(
                    "-Z", "Y"
                )
                view.region_3d.view_location = (0, 0, 1)
                view.region_3d.view_distance = 3.5
    return removed


def check_scene(parts):
    require(set(bpy.data.objects.keys()) == set(parts), "Missing or additional parts")
    require(
        not (
            bpy.data.texts
            or bpy.data.libraries
            or bpy.data.armatures
            or bpy.utils.blend_paths()
        ),
        "Unexpected data",
    )
    for obj in bpy.data.objects:
        require(
            not obj.animation_data and not obj.hide_render, "Animated or hidden part"
        )
        require(len(obj.data.materials) == 1, "Material slots")
        mat = obj.data.materials[0]
        r, g, b, a = mat.diffuse_color
        require(r == g == b and 0 < r < 1 and a == 1, "Expected neutral gray")
        require(
            not mat.node_tree
            or not any(n.type == "TEX_IMAGE" for n in mat.node_tree.nodes),
            "Unexpected texture",
        )


def check_part(key, sample, *, source=False):
    data, points, triangles = sample
    data.update(classify(key, data, points, triangles, source=source))
    return data["passed"] and not (
        data["degenerate_triangles"] or data["collapsed_uv_triangles"]
    )


def build(path):
    with tempfile.TemporaryDirectory() as tmp:
        blend = Path(tmp) / "bundle.blend"
        blend.write_bytes(studio_member(path.read_bytes()))
        collection = append_source(SPEC, blend)
        original, offset, basis = measure(SPEC)
        require(basis == PIN["basis"], "Source scale or alignment")
        for key, sample in original.items():
            require(check_part(key, sample, source=True), key + " unreviewed source")
        removed = neutralize(collection, SPEC, offset)
        for key, sample in original.items():
            compare_editable(sample, offset, bpy.data.objects[key])
    scene = bpy.context.scene
    scene["source_sha256"] = SPEC["sha256"]
    scene["source_inspection"] = json.dumps(
        dict(
            meshes={k: value[0] for k, value in original.items()},
            removed_drivers=removed,
            basis=basis,
        )
    )
    scene["agentmesh_parameters"] = "{}"


def metadata():
    return dict(
        model=STUDIO,
        source=entry(STUDIO),
        blender=bpy.app.version_string,
        source_inspection=json.loads(bpy.context.scene["source_inspection"]),
        parameters={},
        bones={},
        expressions=[],
        meshes={k: inspect_mesh(bpy.data.objects[k])[0] for k in PIN["parts"]},
    )


def validate():
    errors = []
    report = dict(
        errors=errors,
        meshes={},
        height_m=PIN["basis"]["height_m"],
        warnings=[PIN["approval"]],
        pose_diagnostics={"policy": "not_applicable", "failed": None},
        review_sha256=PIN["review_sha256"],
        source_sha256=PIN["source_sha256"],
        regions=PIN["regions"],
        approved_contacts=0,
        unexpected_contacts=0,
    )
    try:
        check_scene(PIN["parts"])
        scene = bpy.context.scene
        require(
            scene.get("source_sha256") == SPEC["sha256"]
            and scene.get("agentmesh_parameters") == "{}",
            "Studio provenance or parameters",
        )
        require(scene.unit_settings.scale_length == 1, "Invalid metre scale")
        for name, (role, *counts) in PARTS.items():
            key = "AM_" + role
            obj = scene.objects[key]
            require(
                obj.get("source_part") == name
                and obj.data.materials[0].name == "AM_Clay_" + role,
                "Studio part mapping",
            )
            require(
                obj.parent == (None if role == "Body" else scene.objects["AM_Body"]),
                "Studio hierarchy",
            )
            sample = source_checks(obj, tuple(counts))
            data = report["meshes"][key] = sample[0]
            if not check_part(key, sample):
                errors.append(key + " geometry, UV or unapproved contacts")
            for field in ("approved_contacts", "unexpected_contacts"):
                report[field] += len(data[field])
    except (ValueError, KeyError) as exc:
        errors.append(str(exc))
    return report


def exchange_reference():
    report = validate()
    require(not report["errors"], str(report["errors"]))
    return {key: inspect_mesh(bpy.data.objects[key]) for key in PIN["parts"]}


def roundtrip(path, reference):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path), merge_vertices=False)
    check_scene(reference)
    meshes = {
        key: compare_exchange(item, bpy.data.objects[key])
        for key, item in reference.items()
    }
    for key, data in meshes.items():
        expected = set(REGIONS) if key == "AM_Body" else set()
        actual = set(data["intersection_triangle_pairs"])
        data.update(
            approved_contacts=sorted(actual & expected),
            unexpected_contacts=sorted(actual - expected),
        )
        require(actual == expected, "Changed GLB contacts")
    return dict(passed=True, meshes=meshes, bones=0, expressions=0)
