"""Compare ordered triangle corners so GLB vertex splits don't hide data loss."""

import bpy
import numpy as np

from agentmesh import quality
from agentmesh.normalize import BODY, FACE, RIG

from . import white
from .adapter import weights
from .probe import points
from .source import compare_weights


def snapshot(parents, masks, imported=False):
    bpy.context.view_layer.update()
    white.validate(masks, imported)
    objects = bpy.context.scene.objects
    rig = objects[RIG]
    if {o.name for o in objects if o.type == "MESH"} != {BODY, FACE} or {
        b.name: b.parent.name if b.parent else None for b in rig.data.bones
    } != parents:
        raise ValueError("Unexpected scene or bone hierarchy")
    joints = {b.name: list(rig.matrix_world @ b.head_local) for b in rig.data.bones}
    result = {}
    for name in (BODY, FACE):
        o = objects[name]
        mesh = o.data
        stats = quality.skin(o, rig)
        if (
            not stats["bound"]
            or stats["invalid_weights"]
            or stats["unbound"]
            or stats["max_influences"] > 4
        ):
            raise ValueError(("Binding", name, stats))
        if len(mesh.uv_layers) != 1 or any(len(f.vertices) != 3 for f in mesh.polygons):
            raise ValueError("Invalid triangles or UV layers")
        idx = np.array([loop.vertex_index for loop in mesh.loops])
        if len(set(idx)) != len(mesh.vertices):
            raise ValueError("Loose vertices")
        keys = {}
        if mesh.shape_keys:
            for k in list(mesh.shape_keys.key_blocks)[1:]:
                keys[k.name] = np.array(
                    [o.matrix_world @ v.co for v in k.data], dtype="f"
                )[idx]
        w = weights(o)
        result[name] = dict(
            vertex=idx,
            xyz=points(o)[idx],
            uv=np.array([v.uv[:] for v in mesh.uv_layers.active.data]),
            weights=[w[i] for i in idx],
            keys=keys,
            slots=mesh.materials.keys(),
            material=[f.material_index for f in mesh.polygons],
        )
    return joints, result


def difference(a, b, tol):
    d = np.abs(np.asarray(a) - np.asarray(b))
    worst = float(d.max())
    if d.size == 0 or not np.isfinite(worst) or worst > tol:
        raise ValueError(("Deviation", worst, tol))
    return worst


def compare(reference, actual, blend=False):
    joints, before = reference
    after_joints, after = actual
    joint_delta = max(
        float(np.linalg.norm(np.subtract(v, after_joints[k])))
        for k, v in joints.items()
    )
    if not np.isfinite(joint_delta) or joint_delta >= 1e-4:
        raise ValueError("Joint displacement")
    stats = dict(joint_delta_m=joint_delta, bones=len(joints))
    for name, x in before.items():
        y = after[name]
        if (
            x["slots"] != y["slots"]
            or x["material"] != y["material"]
            or list(x["keys"]) != list(y["keys"])
        ):
            raise ValueError("Material or key mismatch " + name)
        if blend and not np.array_equal(x["vertex"], y["vertex"]):
            raise ValueError("Changed BLEND topology")
        for u, v in zip(x["weights"], y["weights"], strict=True):
            compare_weights(v, u)
        stats[name] = dict(
            triangles=len(x["material"]),
            corners=len(y["weights"]),
            vertices=len(set(y["vertex"])),
            shape_keys=len(x["keys"]),
            max_axis_m=difference(x["xyz"], y["xyz"], 1e-6),
            max_uv=difference(x["uv"], y["uv"], 1e-6),
            max_weight=max(
                abs(u[k] - v[k])
                for u, v in zip(x["weights"], y["weights"], strict=True)
                for k in u
            ),
            max_shape_axis_m=max(
                (difference(v, y["keys"][k], 1e-6) for k, v in x["keys"].items()),
                default=0,
            ),
        )
    return stats
