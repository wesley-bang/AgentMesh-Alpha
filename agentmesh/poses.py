import math

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

from .normalize import BODY, FACE, RIG
from .studio import aim, setup

CASES = ["finger", "elbow", "raise", "knee", "squat", "head"]


def apply(rig, case):
    def rotate(name, axis, degrees):
        pb = rig.pose.bones[name]
        q = pb.bone.matrix_local.to_quaternion()
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (
            q.inverted() @ Quaternion(axis, math.radians(degrees)) @ q
        )

    if case == "finger":
        for digit in ["Index", "Middle", "Ring", "Little"]:
            for part, angle in zip(
                ["Proximal", "Intermediate", "Distal"], [26, 42, 18]
            ):
                rotate("left" + digit + part, (0, 1, 0), angle)
    if case == "elbow":
        rotate("leftLowerArm", (-0.616, 0, -0.788), 78)
    if case == "raise":
        rotate("leftShoulder", (0, -1, 0), 18)
        rotate("leftUpperArm", (0, -1, 0), 68)
    if case == "knee":
        rotate("leftLowerLeg", (1, 0, 0), 64)
    if case == "squat":
        for side in ("left", "right"):
            rotate(side + "UpperLeg", (1, 0, 0), -42)
            rotate(side + "LowerLeg", (1, 0, 0), 69)
            rotate(side + "Foot", (1, 0, 0), -27)
        rotate("spine", (1, 0, 0), 16)
        bpy.context.view_layer.update()
        foot = rig.pose.bones["leftFoot"]
        hips = rig.pose.bones["hips"]
        hips.matrix = Matrix.Translation(foot.bone.head_local - foot.head) @ hips.matrix
    if case == "head":
        rotate("head", (0, 0, 1), 36)
    bpy.context.view_layer.update()


def snapshot(obj):
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    return np.array([tuple(v.co) for v in mesh.vertices])


def check(directory, collisions):
    scene = setup() if directory else None
    rig = bpy.data.objects[RIG]
    body = bpy.data.objects[BODY]
    face = bpy.data.objects[FACE]
    edges = np.array([tuple(e.vertices) for e in body.data.edges])

    def lengths(points):
        return np.linalg.norm(points[edges[:, 0]] - points[edges[:, 1]], axis=1)

    rest = snapshot(body)
    initial = lengths(rest)
    results = {}
    h = body.dimensions.z
    for case in CASES:
        apply(rig, case)
        points = snapshot(body)
        stretch = lengths(points) / np.maximum(initial, 1.0e-9)
        displacement = float(np.max(np.linalg.norm(points - rest, axis=1)))
        contact = collisions(body, points)
        result = {
            "peak_displacement_m": displacement,
            "max_edge_ratio": float(stretch.max()),
            "p99_edge_ratio": float(np.percentile(stretch, 99)),
            "skin_intersections": contact,
            "passed": bool(
                displacement > 0.01
                and np.isfinite(snapshot(face)).all()
                and stretch.max() < 3
                and not contact
            ),
        }
        if scene:
            center = Vector((0, 0, h * 0.5))
            direction = Vector((0.72, -1, 0.09))
            size = 1.25 * h
            if case == "finger":
                center = rig.pose.bones["leftMiddleProximal"].head
                direction = Vector((0.2, -1, 0.52))
                size = 0.17 * h
            if case == "elbow":
                center = rig.pose.bones["leftLowerArm"].head
                direction = Vector((1, -0.4, 0.34))
                size = 0.48 * h
            if case in ("squat", "knee"):
                direction = Vector((1, -0.38, 0.05))
                size = 1.09 * h
            if case == "head":
                center = rig.pose.bones["head"].head + Vector((0, 0, 0.028 * h))
                direction = Vector((0, -1, 0))
                size = 0.29 * h
            scene.camera.location = center + direction.normalized() * 4
            scene.camera.data.ortho_scale = size
            aim(scene.camera, center)
            scene.render.resolution_x = scene.render.resolution_y = 640
            scene.render.filepath = str(directory / (case + ".png"))
            bpy.ops.render.render(write_still=True)
        results[case] = result
        for bone in rig.pose.bones:
            bone.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()
    return results
