"""Exercise AM-116 rejection paths against all three actual reopened white models."""

import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from agentmesh import family, worker  # noqa: E402
from agentmesh.source import FAMILY, entry  # noqa: E402


def check(path, model):
    def reset():
        worker.load(path)
        bpy.context.view_layer.update()
        return bpy.data.objects["AM_Body"], bpy.data.objects["AM_Face"]

    def reject(label):
        try:
            errors = family.validate()["errors"]
        except ValueError as exc:
            errors = [str(exc)]
        if not errors:
            raise AssertionError(label)
        print(model, label, errors[0][:100])

    reset()
    pin = family.reference(model)
    _, evidence = family.rest.audit(pin)
    assert not family.differences(pin, evidence)
    # Reproducible 1 mm motion of one hand vertex swaps a single pair.
    body = bpy.data.objects["AM_Body"]
    body.data.vertices[3160].co.y += 0.001
    changed = family.validate()
    before = set(map(tuple, pin["pairs"]["Body"]))
    after = {tuple(p["faces"]) for p in changed["pairs"]["Body"]}
    assert changed["contacts"]["Body"]["main_nonadjacent"] == 14
    assert before - after == {(5547, 5739)} and after - before == {(5546, 5740)}
    assert not changed["reviewed_exceptions"]
    assert any("Body contacts added" in msg for msg in changed["unexpected_errors"])
    print(model, "equal-count substitution rejected")
    body, face = reset()
    body.data.vertices[pin["seam"][0]["body"][0]].co.x += 0.00005
    reject("seam")
    for swap in (True, False):
        body, face = reset()
        v = next(
            v
            for v in body.data.vertices
            if len(v.groups) == 2 and min(g.weight for g in v.groups) > 0.1
        )
        a, b = v.groups
        if swap:
            group = next(
                g for g in body.vertex_groups if g.index not in {a.group, b.group}
            )
            w = a.weight
            body.vertex_groups[a.group].remove([v.index])
            group.add([v.index], w, "REPLACE")
        else:
            a.weight += 0.05
            b.weight -= 0.05
        assert abs(sum(g.weight for g in v.groups) - 1) < 1e-5
        reject("wrong bone" if swap else "same sum")
    body, face = reset()
    face.data.uv_layers.active.data[0].uv.x += 0.001
    reject("UV")
    body, face = reset()
    face.data.shape_keys.key_blocks[2].data[1].co.z += 0.0001
    reject("shape key")
    reset()
    mask = next(
        n.image
        for n in bpy.data.materials["AM_Lash"].node_tree.nodes
        if n.type == "TEX_IMAGE"
    )
    mask.pixels[3] = 0.5
    reject("alpha")
    reset()
    bpy.context.scene["AM_source_sha256"] = "0" * 64
    reject("source")
    reset()
    bpy.data.objects["AM_Humanoid"].pose.bones["hips"].location.x += 0.01
    reject("pose")


if __name__ == "__main__":
    root = Path(sys.argv[-1]).resolve()
    for model in sorted(FAMILY):
        check(root / entry(model)["id"] / "character.blend", model)
    print("PASS family negatives")
