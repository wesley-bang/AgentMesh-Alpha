"""Read-only virtual adjacency and complete non-index-sharing BVH evidence."""

import math
from collections import Counter, defaultdict

import bpy
import numpy as np

from agentmesh.geometry import lookup
from agentmesh.normalize import RIG

from .probe import inspect, points


def edges(tri):
    a, b, c = tri
    for i, j in ((a, b), (b, c), (c, a)):
        yield min(i, j), max(i, j)


def regions(xyz, faces, slots):
    # Keep split indices intact in the model. Join only matching skin corners
    # in the measurement graph, never nearby cards, teeth or other materials.
    skin = {
        i
        for f, s in zip(faces, slots, strict=True)
        if s in ("AM_Porcelain", "AM_Complexion")
        for i in f
    }
    tree = lookup(xyz)
    vertex = {
        i: min(j for _, j, _ in tree.find_range(xyz[i], 1e-6) if j in skin)
        for i in skin
    }
    graph = defaultdict(set)
    counts = Counter()
    for f, s in zip(faces, slots, strict=True):
        if s in ("AM_Porcelain", "AM_Complexion"):
            tri = [vertex[i] for i in f]
            if len(set(tri)) != 3:
                raise ValueError("Collapsed measurement triangle")
            for a, b in edges(tri):
                graph[a].add(b)
                graph[b].add(a)
                counts[a, b] += 1
    pool = set(graph)
    parts = []
    while pool:
        stack = [pool.pop()]
        group = set(stack)
        while stack:
            added = graph[stack.pop()] & pool
            pool -= added
            group.update(added)
            stack.extend(added)
        parts.append(group)
    parts.sort(key=len, reverse=True)
    labels = [
        ("body" if vertex[f[0]] in parts[0] else "insert")
        if s == "AM_Porcelain"
        else s.removeprefix("AM_")
        for f, s in zip(faces, slots, strict=True)
    ]
    boundary = [e for e, n in counts.items() if n == 1 and e[0] in parts[0]]
    return (
        labels,
        boundary,
        dict(
            islands=list(map(len, parts)),
            virtual_nonmanifold=sum(n > 2 for n in counts.values()),
            skin_boundary=len(boundary),
            split_map={i: j for i, j in vertex.items() if i != j and j in graph},
        ),
    )


def seam(body, face):
    # Require an actual corresponding edge, not just a nearby point.
    matches = []
    fpoints = face["positions_m"]
    for i, j in body["boundary"]:
        a, b = body["positions_m"][[i, j]]
        gap, u, v = min(
            (max(math.dist(a, fpoints[u]), math.dist(b, fpoints[v])), u, v)
            for edge in face["boundary"]
            for u, v in (edge, edge[::-1])
        )
        matches.append(dict(body=[i, j], face=[u, v], gap_m=gap))
    return matches


def review_pair(left, right, i, j):
    a, b = left["faces"][i], right["faces"][j]
    x = left["positions_m"][list(a)]
    y = right["positions_m"][list(b)]
    region = left["regions"][i] + " / " + right["regions"][j]
    near = bool(np.min(np.linalg.norm(x[:, None] - y, axis=2)) <= 1e-6)
    return dict(
        faces=[i, j],
        region=region,
        near_corner=near,
        center_m=np.vstack((x, y)).mean(axis=0).tolist(),
    )


def audit(ref):
    errors = []
    stats = {}
    geo = {}
    trees = {}
    hits = {}
    for name in ("Body", "Face"):
        obj = bpy.data.objects["AM_" + name]
        info, trees[name], hits[name] = inspect(obj)
        base = ref["parts"][name]
        for k in (
            "topology_sha256",
            "uv_sha256",
            "vertices",
            "triangles",
            "boundary_edges",
            "components",
        ):
            if info[k] != base[k]:
                raise ValueError("Changed " + k)
        for k in (
            "degenerate",
            "collapsed_uv",
            "nonmanifold_excluding_boundaries",
            "loose_vertices",
            "weight_errors",
        ):
            if info[k]:
                errors.append(name + " " + k)
        xyz = points(obj)
        faces = [tuple(f.vertices) for f in obj.data.polygons]
        labels = [obj.data.materials[f.material_index].name for f in obj.data.polygons]
        zones, border, details = regions(xyz, faces, labels)
        geo[name] = dict(
            positions_m=xyz,
            faces=faces,
            regions=zones,
            boundary=border,
            split_map=details.pop("split_map"),
        )
        islands, boundary = ([3726] + [18] * 10, 38) if name == "Body" else ([728], 118)
        if details["islands"] != islands or details["skin_boundary"] != boundary:
            errors.append(name + " unexpected skin split topology")
        if details["virtual_nonmanifold"]:
            errors.append(name + " virtual nonmanifold")
        stats[name] = dict(info, **details)
    hits["Body_Face"] = sorted(trees["Body"].overlap(trees["Face"]))
    matches = seam(geo["Body"], geo["Face"])
    gap = max((r["gap_m"] for r in matches), default=1)
    if gap >= 1e-5 or len({tuple(sorted(r["face"])) for r in matches}) != len(matches):
        errors.append("Scalp seam")
    raw = {}
    summary = {}
    for name, pairs in hits.items():
        left, right = name.split("_") if "_" in name else (name, name)
        current = set(pairs)
        raw[name] = []
        counts = Counter()
        for a, b in sorted(current):
            record = review_pair(geo[left], geo[right], a, b)
            raw[name].append(record)
            counts[
                record["region"] + (" · near" if record["near_corner"] else " · other")
            ] += 1
        main = sum(
            not p["near_corner"]
            and p["region"]
            in ("body / body", "Complexion / Complexion", "body / Complexion")
            for p in raw[name]
        )
        summary[name] = dict(
            current=len(current),
            main_nonadjacent=main,
            regions=dict(counts),
        )
        if main:
            errors.append(name + " primary skin intersection")
        if any(not p["near_corner"] for p in raw[name]):
            errors.append(name + " contacts require review")
    xyz = geo["Body"]["positions_m"]
    tree = lookup(xyz)
    mirrors = [tree.find((-x, y, z))[2] for x, y, z in xyz]
    bones = bpy.data.objects[RIG].data.bones
    height = float(np.ptp(xyz[:, 2]))
    hip = bones["hips"].head_local.z / height
    heads = height / (height - float(min(geo["Face"]["positions_m"][:, 2])))
    if max(mirrors) >= 0.012 or np.percentile(mirrors, 95) >= 0.003:
        errors.append("Bilateral asymmetry")
    if abs(height - ref["height_m"]) >= 1e-4 or not (
        0.49 < hip < 0.65 and 5.3 < heads < 8.7
    ):
        errors.append("Proportions")
    for b in bones:
        if b.name.startswith("left"):
            v = b.head_local
            r = bones["right" + b.name[4:]].head_local
            if v.x <= 0 or math.dist(v, (-r.x, r.y, r.z)) >= 0.003:
                errors.append(b.name + " joint mirror")
    for part in geo.values():
        part["positions_m"] = part["positions_m"].tolist()
    return dict(
        errors=errors,
        seam_edges_over_limit=sum(r["gap_m"] >= 1e-5 for r in matches),
        meshes=stats,
        height_m=height,
        hip_fraction=hip,
        approx_heads=heads,
        mirror_max_m=max(mirrors),
        mirror_p95_m=float(np.percentile(mirrors, 95)),
        seam_gap_m=gap,
        contacts=summary,
    ), dict(geometry=geo, seam=matches, pairs=raw)
