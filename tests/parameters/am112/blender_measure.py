"""Read the actual BLENDs. Match landmarks by topology to the CLI reference."""

import hashlib
import json
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]), str(HERE)]

from cases_v2 import samples  # noqa: E402

from agentmesh import worker  # noqa: E402
from agentmesh.normalize import BODY, FACE  # noqa: E402


def points(vertices):
    coords = np.empty(3 * len(vertices), dtype=np.float32)
    vertices.foreach_get("co", coords)
    return coords.reshape(-1, 3).astype(float)


def snapshot(path):
    worker.load(path)
    meta = worker.metadata()
    layout = hashlib.sha256()
    geometry = hashlib.sha256()
    geometry.update(json.dumps(meta["bones"], sort_keys=True).encode())
    surfaces = {}
    for name in (BODY, FACE):
        obj = bpy.data.objects[name]
        mesh = obj.data
        xyz = points(mesh.vertices)
        geometry.update(xyz.tobytes())
        if mesh.shape_keys:
            for block in mesh.shape_keys.key_blocks:
                geometry.update(block.name.encode())
                keys = points(block.data)
                if not np.isfinite(keys).all():
                    raise ValueError("Nonfinite expression")
                geometry.update(keys.tobytes())
        layout.update(json.dumps(obj.vertex_groups.keys()).encode())
        for v in mesh.vertices:
            layout.update(str([(g.group, g.weight) for g in v.groups]).encode())
        triangles = np.array([f.vertices[:] for f in mesh.polygons])
        slots = np.array([f.material_index for f in mesh.polygons])
        uv = np.empty(2 * len(mesh.loops), dtype=np.float32)
        mesh.uv_layers.active.data.foreach_get("uv", uv)
        for values in (triangles, slots, uv):
            layout.update(values.tobytes())
        # Face cards and mouth inserts are not complexion triangles.
        skin = triangles[slots == (7 if name == FACE else 0)]
        a, b, c = xyz[skin].transpose(1, 0, 2)
        surfaces[name] = (xyz, np.cross(b - a, c - a), triangles, slots)
    joints = {name: np.array(b["head"]) for name, b in meta["bones"].items()}
    return dict(
        geometry=geometry.hexdigest(),
        layout=layout.hexdigest(),
        surfaces=surfaces,
        joints=joints,
        parameters=meta["parameters"],
    )


def measure(ref, sample):
    if sample["layout"] != ref["layout"]:
        raise ValueError("Topology, material assignments, UV or weights drifted")
    base = ref["surfaces"]
    meshes = sample["surfaces"]
    body, face = meshes[BODY][0], meshes[FACE][0]
    joints = sample["joints"]

    def chain(*names):
        return sum(
            np.linalg.norm(joints[a] - joints[b]) for a, b in zip(names, names[1:])
        )

    # Locate the nearest surface points ONCE in the reference coordinate system.
    def landmark(mesh, x, y, z):
        xyz, _, triangles, slots = base[mesh]
        ids = np.unique(triangles[slots == (7 if mesh == FACE else 0)])
        i = ids[np.argmin(np.linalg.norm(xyz[ids] - [x, y, z], axis=1))]
        return meshes[mesh][0][i]

    def span(mesh, x, y, z):
        return landmark(mesh, x, y, z)[0] - landmark(mesh, -x, y, z)[0]

    iris = face[np.unique(base[FACE][2][base[FACE][3] == 5])]
    left = iris[iris[:, 0] > 0]
    height = np.ptp(body[:, 2])
    chin = face[:, 2].min()
    metrics = dict(
        height=height,
        head_ratio=height - chin,
        shoulder_width=chain("leftUpperArm", "rightUpperArm"),
        torso_length=chain("hips", "spine", "chest", "upperChest", "neck"),
        waist_width=span(BODY, 0.1, 0, 1.07),
        hip_width=span(BODY, 0.155, 0, 0.90),
        arm_length=chain("leftUpperArm", "leftLowerArm", "leftHand"),
        leg_length=chain("leftUpperLeg", "leftLowerLeg", "leftFoot"),
        hand_size=chain(
            "leftHand",
            "leftMiddleProximal",
            "leftMiddleIntermediate",
            "leftMiddleDistal",
        ),
        foot_size=chain("leftFoot", "leftToes"),
        face_width=span(FACE, 0.076, -0.063, 1.46),
        eye_size=np.ptp(left[:, 2]),
        eye_spacing=left[:, 0].mean() - iris[iris[:, 0] < 0, 0].mean(),
        chin_length=landmark(FACE, 0, -0.11, 1.48)[2] - chin,
        chin_width=span(FACE, 0.028, -0.073, 1.417),
        cheek_fullness=-landmark(FACE, 0.055, -0.083, 1.46)[1],
    )
    surface = {}
    for name, (_, normals, _, _) in meshes.items():
        old = base[name][1]
        ratio = (
            np.linalg.norm(normals, axis=1)
            / np.linalg.norm(old, axis=1)
            * (ref["parameters"]["height"] / height) ** 2
        )
        surface[name] = dict(
            min_relative_area=float(ratio.min()),
            max_relative_area=float(ratio.max()),
            normals_over_90=int((np.sum(normals * old, axis=1) <= 0).sum()),
        )
    return dict(
        mm={k: float(v * 1000) for k, v in metrics.items()},
        surface=surface,
        layout_sha256=sample["layout"],
        geometry_sha256=sample["geometry"],
    )


def main(root, baseline):
    ref = snapshot(baseline)
    rows = {}
    for name, parameters in samples():
        folder = root / name
        model = snapshot(folder / "character.blend")
        if parameters != model["parameters"]:
            raise ValueError(name + " parameters")
        if name == "default" and model["geometry"] != ref["geometry"]:
            raise ValueError("Default vertices, expressions or bones drifted")
        rows[name] = measure(ref, model)
        print("MEASURE", name, rows[name]["surface"], flush=True)
    worker.write(root / "measurements.json", rows)


if __name__ == "__main__":
    main(*[Path(p).resolve() for p in sys.argv[sys.argv.index("--") + 1 :]])
