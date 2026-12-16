import hashlib
from collections import Counter

import numpy as np
from mathutils.bvhtree import BVHTree

from agentmesh.geometry import components


def fingerprint(data):
    return hashlib.sha256(data.tobytes()).hexdigest()


def points(obj):
    return np.array([obj.matrix_world @ v.co for v in obj.data.vertices], dtype="<f4")


def contacts(xyz, faces):
    tree = BVHTree.FromPolygons(xyz.tolist(), faces, all_triangles=True)
    pairs = sorted(
        (i, j)
        for i, j in tree.overlap(tree)
        if i < j and set(faces[i]).isdisjoint(faces[j])
    )
    return tree, pairs


def inspect(obj):
    mesh = obj.data
    xyz = points(obj)
    faces = [tuple(p.vertices) for p in mesh.polygons]
    if not all(len(f) == 3 for f in faces) or len(mesh.uv_layers) != 1:
        raise ValueError("Expected triangles with a single UV map")
    uv = np.array([item.uv[:] for item in mesh.uv_layers.active.data], dtype="<f4")
    if not np.isfinite(xyz).all() or not np.isfinite(uv).all():
        raise ValueError("Non-finite geometry")
    a, b, c = uv.astype(float).reshape(-1, 3, 2).transpose(1, 0, 2)
    ab, ac = b - a, c - a
    use = Counter(loop.edge_index for loop in mesh.loops)
    parts = components(mesh)
    keys = mesh.shape_keys
    rig = obj.find_armature()
    weights = [[g.weight for g in v.groups if g.weight > 0] for v in mesh.vertices]
    tree, pairs = contacts(xyz, faces)
    # Report coordinate splits without welding or suppressing raw BVH hits.
    boundary = [tuple(e.vertices) for e in mesh.edges if use[e.index] == 1]
    sizes = sorted((len(p) for p in parts), reverse=True)
    result = dict(
        vertices=len(xyz),
        faces=len(faces),
        triangles=len(faces),
        quads=0,
        edges=len(mesh.edges),
        boundary_edges=len(boundary),
        nonmanifold_excluding_boundaries=sum(
            use[e.index] not in (1, 2) for e in mesh.edges
        ),
        loose_vertices=len(xyz) - len({v for f in faces for v in f}),
        components=len(parts),
        largest=sizes[:8],
        degenerate=sum(t.area < 1e-11 for t in mesh.loop_triangles),
        intersections=len(pairs),
        uv_layers=len(mesh.uv_layers),
        uv_corners=len(uv),
        collapsed_uv=int(
            np.count_nonzero(abs(ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]) < 1e-12)
        ),
        materials=list(mesh.materials.keys()),
        shape_keys=len(keys.key_blocks) - 1 if keys else 0,
        armature=rig.name if rig else None,
        weighted_vertices=sum(bool(w) for w in weights),
        max_influences=max(map(len, weights)),
        weight_errors=sum(abs(sum(w) - 1) > 1e-5 for w in weights) if rig else None,
        active_groups=len(
            {g.group for v in mesh.vertices for g in v.groups if g.weight > 0}
        ),
        topology_sha256=fingerprint(np.asarray(faces, dtype="<u4")),
        positions_sha256=fingerprint(xyz),
        uv_sha256=fingerprint(uv),
        bounds_m=[xyz.min(0).tolist(), xyz.max(0).tolist()],
    )
    return result, tree, pairs
