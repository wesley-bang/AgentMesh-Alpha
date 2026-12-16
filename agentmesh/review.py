"""Exact static signatures shared by the two explicitly reviewed contracts."""

import hashlib
import json
from pathlib import Path

import bpy
import numpy as np

from .normalize import BODY, FACE, RIG


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, allow_nan=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def coordinates(vertices):
    data = np.empty(len(vertices) * 3, dtype="<f4")
    vertices.foreach_get("co", data)
    return hashlib.sha256(data.tobytes()).hexdigest()


def signature():
    """Bind local geometry, transforms, ordered corners, key blocks and named influences."""
    objects = bpy.context.scene.objects
    rig = objects[RIG]
    if set(objects.keys()) != {RIG, BODY, FACE}:
        raise ValueError("Unexpected review objects")
    result = {
        "bones": digest(
            [
                (
                    b.name,
                    b.parent.name if b.parent else None,
                    list(b.head_local),
                    list(b.tail_local),
                    [list(row) for row in b.matrix_local],
                )
                for b in rig.data.bones
            ]
        )
    }
    for name in (BODY, FACE, RIG):
        obj = objects[name]
        if (
            obj.animation_data
            or obj.constraints
            or obj.hide_render
            or obj.data.animation_data
        ):
            raise ValueError("Animated or hidden review object")
        result[name + "_transform"] = digest([list(row) for row in obj.matrix_world])
        if obj == rig:
            result["pose"] = digest(
                [
                    (b.name, [list(row) for row in b.matrix_basis])
                    for b in rig.pose.bones
                ]
            )
            if any(b.constraints for b in rig.pose.bones):
                raise ValueError("Expected neutral bones")
            continue
        mesh = obj.data
        if any(m.type != "ARMATURE" for m in obj.modifiers):
            raise ValueError("Unexpected modifier")
        groups = obj.vertex_groups.keys()
        keys = mesh.shape_keys
        if keys and keys.animation_data:
            raise ValueError("Expected neutral shape keys")
        result[name] = dict(
            xyz=coordinates(mesh.vertices),
            faces=digest(
                [
                    (tuple(f.vertices), f.material_index, f.use_smooth)
                    for f in mesh.polygons
                ]
            ),
            uv=digest([[list(v.uv) for v in layer.data] for layer in mesh.uv_layers]),
            keys=digest(
                [
                    (k.name, k.value, k.mute, coordinates(k.data), k.relative_key.name)
                    for k in keys.key_blocks
                ]
                if keys
                else []
            ),
            weights=digest(
                [{groups[g.group]: g.weight for g in v.groups} for v in mesh.vertices]
            ),
            slots=mesh.materials.keys(),
            modifiers=[
                [
                    m.type,
                    m.show_render,
                    m.show_viewport,
                    m.use_deform_preserve_volume,
                    m.use_vertex_groups,
                    m.use_bone_envelopes,
                    m.vertex_group,
                    m.object == rig,
                ]
                for m in obj.modifiers
                if m.type == "ARMATURE"
            ],
            normals=digest([list(n.vector) for n in mesh.corner_normals])
            if mesh.has_custom_normals
            else None,
        )
    return result


def reviewed_proportions(parameters, report):
    """Only the two exact approved white builds may retain an outlying head count."""
    from .source import MODEL

    scene = bpy.context.scene
    if (
        scene.get("agentmesh_model") != MODEL
        or scene.get("agentmesh_materials") != "white"
    ):
        return None
    evidence = json.loads(
        (Path(__file__).parent / "data/proportions.json").read_bytes()
    )
    for name, pin in evidence["presets"].items():
        if (
            pin["source"] == scene["source_sha256"]
            and parameters == pin["parameters"]
            and all(report[k] == value for k, value in pin["measurements"].items())
            and json.loads(scene["coverage"]) == pin["coverage"]
            and signature() == pin["signature"]
        ):
            return dict(
                error="Proportions",
                preset=name,
                approved_blend_sha256=pin["blend_sha256"],
                manifest=evidence["manifest"],
            )
    return None
