"""Compare editable topology and oriented, UV-bearing exchange triangles separately."""

import hashlib
import struct
from collections import Counter

import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


def require(condition, message):
    if not condition:
        raise ValueError(message)


def positions(obj):
    return np.array([obj.matrix_world @ v.co for v in obj.data.vertices], dtype=float)


def editing_data(mesh):
    result = {}
    for attr in mesh.attributes:
        if attr.name not in {
            ".sculpt_face_set",
            ".sculpt_mask",
            "crease_edge",
            "custom_normal",
            "Attribute",
            "sharp_edge",
        }:
            continue
        field = "color" if attr.data_type == "BYTE_COLOR" else "value"
        values = np.array([getattr(item, field) for item in attr.data], dtype="<f8")
        result[attr.name] = hashlib.sha256(values.tobytes()).hexdigest()
    return result


def inspect_mesh(obj):
    mesh = obj.data
    require(obj.type == "MESH" and len(mesh.uv_layers) == 1, f"{obj.name}: mesh/UV")
    require(not (obj.modifiers or obj.vertex_groups or mesh.shape_keys), obj.name)
    points = positions(obj)
    uv = np.array([d.uv for d in mesh.uv_layers[0].data], dtype=float)
    require(
        np.isfinite(points).all() and np.isfinite(uv).all(), f"{obj.name}: nonfinite"
    )
    uses = Counter(loop.edge_index for loop in mesh.loops)
    require(len(uses) == len(mesh.edges) and max(uses.values()) <= 2, "Edge incidence")
    require(
        len({loop.vertex_index for loop in mesh.loops}) == len(points), "Loose vertices"
    )
    topology = hashlib.sha256()
    for edge in mesh.edges:
        topology.update(struct.pack("<II?", *edge.vertices, edge.use_seam))
    for face in mesh.polygons:
        topology.update(
            struct.pack("<IB?", face.loop_total, face.material_index, face.use_smooth)
        )
        topology.update(np.asarray(face.vertices, dtype="<u4").tobytes())
    triangles = [tuple(t.vertices) for t in mesh.loop_triangles]
    loop_indices = np.array([tuple(t.loops) for t in mesh.loop_triangles])
    a, b, c = uv[loop_indices].transpose(1, 0, 2)
    uv_area2 = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (
        c[:, 0] - a[:, 0]
    )
    data = dict(
        vertices=len(points),
        edges=len(uses),
        faces=len(mesh.polygons),
        quads=sum(p.loop_total == 4 for p in mesh.polygons),
        triangles=len(triangles),
        boundary_edges=sum(n == 1 for n in uses.values()),
        degenerate_triangles=sum(t.area < 1e-11 for t in mesh.loop_triangles),
        uv_layer=mesh.uv_layers[0].name,
        uv_corners=len(uv),
        uv_min=uv.min(0).tolist(),
        uv_max=uv.max(0).tolist(),
        collapsed_uv_triangles=int(np.count_nonzero(abs(uv_area2) < 1e-12)),
        topology_sha256=topology.hexdigest(),
        uv_sha256=hashlib.sha256(uv.astype("<f4").tobytes()).hexdigest(),
        bounds_m=[points.min(0).tolist(), points.max(0).tolist()],
        materials=list(mesh.materials.keys()),
    )
    return data, points, np.array(triangles), uv[loop_indices]


def contacts(points, triangles):
    tree = BVHTree.FromPolygons(points, triangles, all_triangles=True)
    return sorted(
        (i, j)
        for i, j in tree.overlap(tree)
        if i < j and set(triangles[i]).isdisjoint(triangles[j])
    )


def source_checks(obj, expected):
    data, points, triangles, _ = inspect_mesh(obj)
    require(
        tuple(data[k] for k in ("vertices", "faces", "boundary_edges")) == expected,
        f"{obj.name}: unexpected source topology",
    )
    pairs = contacts(points, triangles)
    data["positions_sha256"] = hashlib.sha256(
        points.astype("<f4").tobytes()
    ).hexdigest()
    data["triangles_sha256"] = hashlib.sha256(
        triangles.astype("<u4").tobytes()
    ).hexdigest()
    data["intersections"] = len(pairs)
    data["intersection_triangle_pairs"] = sorted(pairs)
    data["editing_sha256"] = editing_data(obj.data)
    return data, points, triangles


def compare_editable(source, offset, obj):
    data, points, triangles, uv = inspect_mesh(obj)
    original, raw, _ = source
    data["editing_sha256"] = editing_data(obj.data)
    for key in (
        "topology_sha256",
        "uv_sha256",
        "uv_layer",
        "vertices",
        "boundary_edges",
        "editing_sha256",
    ):
        require(data[key] == original[key], f"{obj.name}: changed {key}")
    error = float(np.max(np.linalg.norm(points - (raw + offset), axis=1)))
    require(error <= 1e-6, f"{obj.name}: geometry drift {error} m")
    data["max_error_m"] = error
    return data, points, triangles, uv


def oriented_faces(indices, uv):
    # Start each triangle at its least corner, preserving winding and UV seams.
    result = []
    for tri, coords in zip(indices, uv, strict=True):
        row = tuple(
            (int(index), float(u), float(v)) for index, (u, v) in zip(tri, coords)
        )
        result.append(min(row, row[1:] + row[:1], row[2:] + row[:2]))
    return np.array(sorted(result))


def compare_exchange(reference, obj):
    data, points, triangles, uv = inspect_mesh(obj)
    original, vertices, faces, source_uv = reference
    require(
        data["faces"] == data["triangles"] == original["triangles"], "Triangle count"
    )
    require(data["materials"] == original["materials"], "GLB material mapping")
    # UV seams and split normals duplicate glTF vertices. Map to source positions,
    # then compare the multiset of full oriented triangles, including corner UVs.
    tree = KDTree(len(vertices))
    for i, point in enumerate(vertices):
        tree.insert(point, i)
    tree.balance()
    ids = np.array([tree.find(point)[1] for point in points])
    error = float(np.max(np.linalg.norm(vertices[ids] - points, axis=1)))
    require(error <= 1e-6, f"{obj.name}: GLB position drift {error} m")
    expected = oriented_faces(faces, source_uv)
    actual = oriented_faces(ids[triangles], uv)
    require(
        np.array_equal(expected[:, :, 0], actual[:, :, 0]),
        f"{obj.name}: GLB triangle drift",
    )
    uv_error = float(np.max(abs(expected[:, :, 1:] - actual[:, :, 1:])))
    require(uv_error <= 1e-6, f"{obj.name}: GLB UV drift {uv_error}")
    require(
        not data["degenerate_triangles"] and not data["collapsed_uv_triangles"],
        "GLB degeneracy",
    )
    # Every split copy must retain its exact reviewed world position. Reconstruct
    # the indexed mesh in BLEND triangle order before testing for new contacts.
    require(
        len(set(ids)) == len(vertices) and np.array_equal(vertices[ids], points),
        "GLB changed reviewed coordinates",
    )
    mapped = np.empty_like(vertices)
    mapped[ids] = points
    pairs = contacts(mapped, faces)
    data.update(
        max_error_m=error,
        max_uv_error=uv_error,
        intersection_triangle_pairs=pairs,
        intersections=len(pairs),
    )
    return data
