# AgentMesh Alpha agent instructions

These instructions apply throughout the public Alpha repository. Use AgentMesh to build real, editable character meshes; do not change the framework merely to satisfy a modeling request.

## Working in the repository

- Before starting, read [README.md](README.md), [QUICKSTART.md](QUICKSTART.md), [CHANGES.md](CHANGES.md), [RIGHTS.md](RIGHTS.md) and, for code changes, [CONTRIBUTING.md](CONTRIBUTING.md). Check `git status --short --branch` and preserve existing user changes. Never reset or clean someone else's worktree or rewrite its history.
- Use the supported Windows x64 stack (Python 3.13.5 and Blender 5.3.1). WSL, Linux and macOS are unsupported for this Alpha. Run from the repository root; the verified source cache is relative to the working directory. For framework changes, use a focused branch or separate worktree and isolated output directories. In Codex Desktop, respect the host's worktree paths and linking rules. Ordinary model builds do not require changing branches.
- The implementation is in `agentmesh/`. `catalog.json` and `schemas/` are the machine-readable contracts. Use `python -m agentmesh`, preferably with the Python executable from the quickstart virtual environment. Import `bpy` only inside Blender. Follow the existing snake_case, path handling, explicit units, JSON output and Ruff conventions. Use the existing AM_ data-block naming and VRM bone/group semantics. Do not rewrite validated modules without a reproducible problem, demonstrated benefit and regression evidence.
- Keep code and asset reviews separate. New sources need author, original URL, date, version, SHA-256, modifications, commercial-use and redistribution evidence. Do not incorporate extracted game assets, sources with unclear terms or models licensed only for rendered images. Treat sources as read-only; verify before importing and never conceal damage by automatically repairing or replacing a source. See [LICENSES/ASSETS.md](LICENSES/ASSETS.md) and [RIGHTS.md](RIGHTS.md).
- Never text-merge BLEND files or allow concurrent writers to the same binary. Preserve conflicting copies and rebuild from shared source and merged parameter/code changes. Keep downloaded assets, generated models, output, screenshots, credentials and raw logs out of Git; review any new binary distribution separately.
- Keep changes focused and atomically committed. Review the staged diff, licenses and confidentiality before submitting a pull request. Document commands, tool versions, hashes, outputs, actual versus expected results, skipped checks, risks and next steps. Do not include private paths or credentials.

## Build and validation rules

- For a character request, use `list` and `inspect`, read the model-specific schema, and resolve the user's description to supported parameters. Save the requested JSON, use a fresh output directory, and build through the CLI with `--offline` when the verified source is already cached. Fetch a missing source only with permission; never bypass hash verification.
- Keep the existing static, UV, rig/weight, expression and GLB readback checks intact. Respect source-specific reviewed exceptions and preserve raw findings. Never delete facial layers, relax hard quality gates, regenerate frozen expected values, or alter an approved resting silhouette just to clear an error or improve pose metrics. Pose diagnostics are non-blocking, not evidence of arbitrary animation or game-engine compatibility.
- For framework modifications run the Ruff, unit and relevant Blender integration checks in QUICKSTART.md. Changes to meshes, weights or controls also require `tests/blender_limits.py` in Blender, two complete builds, and verification of BLEND, GLB, UVs, expressions, fingers, bone hierarchy, weights and proportions as applicable. Preserve existing regression fixtures and reports. Do not claim tests were run if they were not.
- For appearance, material, topology or proportion changes to the framework, deliver actual BLEND/GLB files and fixed orthographic front, back, left, right and 45-degree comparisons, face/hand/foot close-ups and wireframes. Show before/after at the same scale and five levels of changed controls (0.80/0.90/1.00/1.10/1.20 or their declared units), applicable 1.30/2.00 m height endpoints and representative combinations, including real failing cases. Obtain explicit human approval of the exact version and artifacts before integrating appearance changes.
- Keep the neutral body mesh separate from hair, clothes, texture libraries and animation features. Do not add unsupported controls or widen schema ranges before validation. New models must declare their actual capabilities. The Alpha exposes five prototypes, only one with body Morph; do not promise planned features as available.

## Agent example: build only what the model supports

**Example request** · Create a neutral 172 cm anime mesh with shoulder width 1.02 and editable expressions. Deliver a BLEND, GLB and diagnostic summary.

Use the [quickstart](QUICKSTART.md) environment. Confirm the source download is allowed and run `python -m agentmesh fetch anime_female_01` once. Save the following as a local `build_sample.py` and run `python build_sample.py` (using the quickstart Python environment). For visual review, omit `--no-render` to generate the standard previews. Choose a new output name for each build. The script prints only a small summary. It preserves the exact requested JSON and rejects stale output.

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
