"""Run with Blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/blender_limits.py."""

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentmesh.config import PARAMETERS, resolve  # noqa: E402
from agentmesh.normalize import build  # noqa: E402
from agentmesh.quality import validate  # noqa: E402
from agentmesh.source import MODEL, fetch  # noqa: E402

path = fetch()
cases = []
for key, spec in PARAMETERS.items():
    samples = []
    for end in ("minimum", "maximum"):
        v = spec[end]
        rig, body, face = build(path, resolve({"model": MODEL, "parameters": {key: v}}))
        samples.append(
            np.array([tuple(v.co) for obj in (body, face) for v in obj.data.vertices])
        )
        report = validate()
        cases.append(
            dict(
                parameter=key,
                value=v,
                errors=report["errors"],
                poses=len(report.get("poses", {})),
                pose_diagnostics=report.get("pose_diagnostics"),
            )
        )
    if np.max(abs(samples[0] - samples[1])) < 0.0001:
        raise ValueError("No measurable effect from " + key)
# Verify that deliberately broken data is rejected in memory.
body.vertex_groups.clear()
if "AM_Body unbound" not in validate()["errors"]:
    raise RuntimeError("Unbound vertices were accepted")
target = Path("output/limits.json")
target.parent.mkdir(exist_ok=True)
target.write_text(json.dumps(cases, indent=2) + "\n")
if any(c["errors"] for c in cases):
    raise RuntimeError("See output/limits.json")
print("PASS", len(cases), "limits, 16 measurable changes and negative skin test")
