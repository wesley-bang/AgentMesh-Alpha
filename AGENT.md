# Agent example · build only what the model supports

**Example request** · Create a neutral 172 cm anime mesh with shoulder width 1.02 and editable expressions. Deliver a BLEND, GLB and diagnostic summary.

Use the [quickstart](QUICKSTART.md) environment. Confirm the source download is allowed and run `python -m agentmesh fetch anime_female_01` once. Save the following as `build_sample.py` and run `python build_sample.py`. The script prints only a small summary. It preserves the exact requested JSON and rejects stale output.

```python
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def cli(*args):
    proc = subprocess.run(
        [sys.executable, "-m", "agentmesh", *args],
        capture_output=True, text=True, encoding="utf-8", timeout=900,
    )
    result = json.loads(proc.stdout)
    if proc.returncode or result.get("ok") is not True:
        raise RuntimeError(result.get("error", "Check the local report"))
    return result


model = "anime_female_01"
if model not in cli("list")["models"]:
    raise ValueError("Unsupported model")
info = cli("inspect", model)
caps = info["model"]["capabilities"]
if not (caps["expressions"] and caps["morph"] and "white" in caps["materials"]):
    raise ValueError("Required features unavailable")
params = {"height": 1.72, "shoulder_width": 1.02}
for key, value in params.items():
    spec = info["parameters"][key]
    if not spec["minimum"] <= value <= spec["maximum"]:
        raise ValueError(key)

out = Path("output/agent-01")
out.mkdir(parents=True, exist_ok=False)
config = out / "input.json"
config.write_text(json.dumps({"model": model, "parameters": params}), encoding="utf-8")
cli("build", config, "--offline", "--out", out, "--no-render")
cli("validate", "--input", out / "character.blend")
for name in ("validation.json", "quality.json"):
    report = json.loads((out / name).read_text(encoding="utf-8"))
    if report["errors"] or not report["passed"] or not report["roundtrip"]["passed"]:
        raise RuntimeError(name)
print(json.dumps({
    "model": model,
    "source_sha256": info["model"]["sha256"],
    "glb_sha256": hashlib.sha256((out / "character.glb").read_bytes()).hexdigest(),
    "pose_diagnostics": report["pose_diagnostics"],
}))
```

Return the generated files together with `metadata.json`, both reports, the input, build commit, Blender version and source notice. Report diagnostic failures separately. If a request needs a rigged Studio mesh, body Morph on Vita, Vivi or Victoria or an unregistered control, stop and explain the missing capability. Only a human can approve the appearance or authorize distribution.

Read the model-specific schema on every request. Only anime_female_01 has v2 controls. Reject out-of-range input without clipping. The four fixed models accept only empty parameters. Check [source-specific exceptions](CHANGES.md) before interpreting raw errors. Never infer approval for a nearby configuration.
