"""In-memory negative controls. Run using Blender with --python-exit-code 1."""

import sys
from pathlib import Path
from unittest.mock import patch

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from agentmesh import geometry, normalize, quality  # noqa: E402
from agentmesh.config import resolve  # noqa: E402
from agentmesh.source import MODEL, ROOT, SOURCE  # noqa: E402


def fresh():
    return normalize.build(ROOT / SOURCE["file"], resolve({"model": MODEL}))


def expect(errors):
    report = quality.validate()
    if report["errors"] != errors:
        raise AssertionError((errors, report["errors"]))
    print("PASS", errors or "clean control")
    return report


fresh()
expect([])

_, body, _ = fresh()
while body.data.uv_layers:
    body.data.uv_layers.remove(body.data.uv_layers[0])
expect(["AM_Body UV"])

rig, _, _ = fresh()
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
bones = rig.data.edit_bones
bones["rightHand"].parent = bones["rightUpperArm"]
bpy.ops.object.mode_set(mode="OBJECT")
expect(["Bone hierarchy"])

_, body, _ = fresh()
_, seam = geometry.topology(body, True)
vertex = max((body.data.vertices[i] for i in seam), key=lambda v: v.co.z)
vertex.co.z += 0.0001
body.data.update()
report = expect(["Scalp gap"])
print("gap (m)", report["seam_gap_m"])

# A synthetic pose failure checks policy without requiring any real defect to remain.
fresh()
with patch.object(quality, "check", return_value={"raise": {"passed": False}}):
    report = expect([])
    assert report["pose_diagnostics"]["failed"] == ["raise"]
    assert "Pose raise" in report["warnings"]
    strict = quality.validate(strict_poses=True)
    assert strict["errors"] == ["Pose raise"]
with patch.object(quality, "check", side_effect=AssertionError("Unexpected pose check")):
    report = quality.validate(measure_poses=False)
    assert not report["errors"]
    assert report["pose_diagnostics"] == {"policy": "not_measured", "failed": None}
    # Rest-only validation must still reject damaged geometry/binding.
    bpy.data.objects[normalize.BODY].vertex_groups.clear()
    assert "AM_Body unbound" in quality.validate(measure_poses=False)["errors"]
print("PASS diagnostic policy and rest-only negative control", flush=True)
