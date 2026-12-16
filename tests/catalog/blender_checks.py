"""Run with -- <studio.blend> <white.blend> <legacy.blend>. In-memory mutations only."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from agentmesh import materials, stylized  # noqa: E402
from agentmesh.contacts import classify  # noqa: E402
from agentmesh.studio_checks import require, source_checks  # noqa: E402


def load(path):
    bpy.ops.wm.open_mainfile(
        filepath=str(path.resolve()), load_ui=False, use_scripts=False
    )


studio, white, legacy = map(Path, sys.argv[-3:])
load(studio)
body = bpy.data.objects["AM_Body"]
data, xyz, tri = source_checks(body, (12502, 12500, 0))
pairs = data["intersection_triangle_pairs"]
require(len(pairs) == 370 and classify(body.name, data, xyz, tri)["passed"], "Baseline")
# Use two genuine indices in the same toe region, but an unreviewed pairing.
approved = stylized.PIN["regions"]["left_toes"]
new = next(
    (i, j) for i, _ in approved for _, j in approved if i < j and (i, j) not in pairs
)
changed = {**data, "intersection_triangle_pairs": [new, *pairs[1:]]}
result = classify(body.name, changed, xyz, tri)
require(
    len(changed["intersection_triangle_pairs"]) == 370
    and not result["passed"]
    and result["unexpected_contacts"] == [new],
    "Accepted changed pair",
)
print("PASS 370 -> 370", pairs[0], new)
# A real BVH counterexample on this exact topology. Two left toe pairs are
# replaced by two different pairs. This edit is discarded on reload.
body.data.vertices[5806].co.x -= 0.001
body.data.update()
changed_report = stylized.validate()
observed = changed_report["meshes"]["AM_Body"]
actual = set(observed["intersection_triangle_pairs"])
require(
    len(actual) == 370
    and actual - set(pairs) == {(11339, 11429), (11340, 11429)}
    and changed_report["errors"]
    and not observed["fingerprint_match"],
    "BVH accepted changed left toe contacts",
)
print("PASS measured 370 -> 370", set(pairs) - actual, actual - set(pairs))
load(studio)
body = bpy.data.objects["AM_Body"]
for field in ("topology_sha256", "triangles_sha256", "positions_sha256", "uv_sha256"):
    require(
        not classify(body.name, {**data, field: "wrong"}, xyz, tri)["passed"], field
    )
idx = tri[pairs[0][0], 0]
body.data.vertices[idx].co.z += 0.00001
body.data.update()
require(stylized.validate()["errors"], "Moved contact accepted")
load(studio)
layers = bpy.data.objects["AM_Body"].data.uv_layers
layers.remove(layers.active)
require(stylized.validate()["errors"], "Missing UV accepted")


def fingerprint(path):
    import hashlib

    load(path)
    h = hashlib.sha256()
    for key in ("AM_Face", "AM_Body"):
        obj = bpy.data.objects[key]
        m = obj.data
        for arr in (
            [v.co for v in m.vertices],
            [f.vertices[:] for f in m.polygons],
            [f.material_index for f in m.polygons],
            [uv.uv for uv in m.uv_layers.active.data],
        ):
            h.update(np.asarray(arr).tobytes())
        if m.shape_keys:
            for block in m.shape_keys.key_blocks:
                h.update(block.name.encode())
                h.update(np.array([pt.co for pt in block.data]).tobytes())
        for v in m.vertices:
            h.update(str([(g.group, g.weight) for g in v.groups]).encode())
    return h.hexdigest()


before = fingerprint(legacy)
require(
    before == fingerprint(white), "White changed VRoid geometry, weights, keys or UV"
)
print("PASS geometry", before)
masks = json.loads(bpy.context.scene["coverage"])
materials.validate_white(masks)
bpy.data.materials["AM_Brow"].node_tree.nodes["Principled BSDF"].inputs[
    "Base Color"
].default_value[0] = 0.7
try:
    materials.validate_white(masks)
except ValueError:
    print("PASS color rejected")
else:
    raise ValueError("Colored material accepted")
