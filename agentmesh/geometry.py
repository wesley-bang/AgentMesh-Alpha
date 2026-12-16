"""Topology checks operate on copies. Keep nail inserts and facial cards separate."""

import bmesh
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


def components(mesh):
    adjacency = [set() for v in mesh.vertices]
    for e in mesh.edges:
        a, b = e.vertices
        adjacency[a].add(b)
        adjacency[b].add(a)
    pool = set(range(len(adjacency)))
    parts = []
    while pool:
        stack = [pool.pop()]
        seen = set(stack)
        while stack:
            adjacent = adjacency[stack.pop()] & pool
            pool -= adjacent
            seen.update(adjacent)
            stack.extend(adjacent)
        parts.append(seen)
    return sorted(parts, key=len, reverse=True)


def crossings(points, faces):
    tree = BVHTree.FromPolygons(points, faces, all_triangles=True)
    return sum(
        1 for a, b in tree.overlap(tree) if a < b and set(faces[a]).isdisjoint(faces[b])
    )


def skin_contacts(obj, points):
    main = components(obj.data)[0]
    return crossings(
        points, [tuple(f.vertices) for f in obj.data.polygons if f.vertices[0] in main]
    )


def lookup(points):
    tree = KDTree(len(points))
    for i, co in enumerate(points):
        tree.insert(co, i)
    tree.balance()
    return tree


def topology(obj, is_body):
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    dups = bmesh.ops.find_doubles(bm, verts=list(bm.verts), dist=1.0e-6)["targetmap"]
    boundary = {v.index for e in bm.edges if e.is_boundary for v in e.verts}
    points = [tuple(v.co) for v in mesh.vertices]
    triangles = [tuple(f.vertices) for f in mesh.polygons]
    skin = (
        skin_contacts(obj, points)
        if is_body
        else crossings(
            points,
            [t for t, f in zip(triangles, mesh.polygons) if f.material_index == 7],
        )
    )
    report = {
        "vertices": len(points),
        "triangles": len(triangles),
        "degenerate": sum(f.calc_area() < 1.0e-11 for f in bm.faces),
        "coincident_vertices": len(dups),
        "boundary_edges": sum(e.is_boundary for e in bm.edges),
        "nonmanifold_excluding_boundaries": sum(
            not e.is_manifold and not e.is_boundary for e in bm.edges
        ),
        "loose_vertices": sum(not v.link_faces for v in bm.verts),
        "skin_intersections": skin,
        "all_intersections": crossings(points, triangles),
        "island_sizes": list(map(len, components(mesh))),
    }
    bm.free()
    return report, boundary
