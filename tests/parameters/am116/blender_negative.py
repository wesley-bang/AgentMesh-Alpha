"""The two approved outliers are rejected after any change of scope."""

import json
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from agentmesh import quality, worker  # noqa: E402


def check(path):
    for case in ("version", "source", "expression", "parameters", "mode", "pose"):
        worker.load(path)
        scene = bpy.context.scene
        if case == "version":
            scene["parameter_version"] = 1
        elif case == "source":
            scene["source_sha256"] = "0" * 64
        elif case == "expression":
            bpy.data.objects["AM_Face"].data.shape_keys.key_blocks[1].data[
                0
            ].co.x += 0.0001
        elif case == "parameters":
            p = json.loads(scene["agentmesh_parameters"])
            scene["agentmesh_parameters"] = json.dumps(p | {"waist_width": 1.001})
        elif case == "mode":
            scene["agentmesh_materials"] = "legacy"
        else:
            bpy.data.objects["AM_Humanoid"].pose.bones["hips"].location.x += 0.01
        bpy.context.view_layer.update()
        result = quality.validate(measure_poses=False)
        if not result["errors"] or result.get("reviewed_exceptions"):
            raise AssertionError(case)
        print(path.parent.name, case, result["errors"])


if __name__ == "__main__":
    for name in ("short", "long"):
        check(Path(sys.argv[-1]).resolve() / name / "character.blend")
