"""Launched by Blender -P. Each invocation owns its scene and output directory."""

import json
import sys
import tempfile
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentmesh import family, materials, normalize, quality, studio, stylized  # noqa: E402
from agentmesh.source import FAMILY, MODEL, STUDIO, entry  # noqa: E402


def model_id():
    return bpy.context.scene.get("agentmesh_model", MODEL)


def adapter_for(model):
    # Only registered implementations can run. The Studio exception is bound
    # to one model ID even if a future source uses a similar mesh.
    adapters = {(MODEL, "vroid_beta"): quality, (STUDIO, "studio_stylized"): stylized}
    adapters.update({(m, "vroid_family"): family for m in FAMILY})
    key = (model, entry(model)["adapter"])
    if key not in adapters:
        raise ValueError("Unreviewed model/adapter pair")
    return adapters[key]


def metadata():
    model = model_id()
    meta = adapter_for(model).metadata()
    meta.update(
        capabilities=entry(model)["capabilities"],
        style=entry(model)["style"],
        materials=bpy.context.scene.get("agentmesh_materials", "legacy"),
    )
    return meta


def white_check():
    scene = bpy.context.scene
    mode = scene.get("agentmesh_materials", "legacy")
    if mode not in entry(model_id())["capabilities"]["materials"]:
        raise ValueError("Material mode mismatch")
    if model_id() in FAMILY:
        return family.white_check()
    if mode == "white":
        masks = json.loads(scene["coverage"]) if model_id() == MODEL else {}
        return materials.validate_white(masks)
    return {"mode": "legacy"}


def write(path, value):
    path.write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )


def load(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)


def exchange(path):
    adapter = adapter_for(model_id())
    check = white_check()
    before = (
        adapter.exchange_reference()
        if adapter in (stylized, family)
        else adapter.metadata()
    )
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        export_animations=False,
        export_yup=True,
        export_vertex_color="NONE",
        export_skins=entry(model_id())["capabilities"]["weights"],
        export_morph=True,
    )
    white = check["mode"] == "white" and adapter is not family
    if white:
        materials.check_glb(materials.glb_document(path), check["coverage_sha256"])
    result = adapter.roundtrip(path, before)
    if white:
        result["materials"] = materials.validate_white(
            check["coverage_sha256"], imported=True
        )
    return result


def process(request):
    action = request["action"]
    out = Path(request["output"])
    blend = out / "character.blend"
    glb = out / "character.glb"
    result = {"action": action, "ok": True, "output": str(out)}
    if action == "build":
        model = request.get("model", MODEL)
        mode = request.get("materials", "white")
        if adapter_for(model) is family:
            if request["parameters"] or mode != "white":
                raise ValueError("Fixed white family model")
            family.build(Path(request["source"]), model)
        elif adapter_for(model) is stylized:
            if request["parameters"]:
                raise ValueError("Studio has no parameters")
            stylized.build(Path(request["source"]))
        else:
            normalize.build(Path(request["source"]), request["parameters"])
            bpy.context.scene["parameter_version"] = entry(model)["parameter_version"]
            if mode == "white":
                materials.white_vroid()
        bpy.context.scene["agentmesh_model"] = model
        bpy.context.scene["agentmesh_materials"] = mode
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)
        result["blend"] = str(blend)
    else:
        blend = Path(request["input"])
    load(blend)
    adapter = adapter_for(model_id())
    if adapter is family and action in ("render", "export"):
        audit = adapter.validate()
        if audit["errors"]:
            raise ValueError(audit["errors"])
    if action == "render":
        views = request["views"]
        if views != "all":
            views = views.split(",")
            if set(views) - studio.VIEWS.keys():
                raise ValueError("Unknown view. Choose from " + ",".join(studio.VIEWS))
        result["views"] = studio.render(out / "views", views)
        return result
    if action == "export":
        result.update(glb=str(glb), roundtrip=exchange(glb))
        result["ok"] = result["roundtrip"]["passed"]
        return result
    render = request.get("render", False)
    report = (
        adapter.validate()
        if adapter is stylized
        else adapter.validate(out / "poses" if render else None)
    )
    report["materials"] = white_check()
    if not report["errors"]:
        load(blend)
        if action == "build":
            write(out / "metadata.json", metadata())
            result.update(metadata=str(out / "metadata.json"), glb=str(glb))
            report["roundtrip"] = exchange(glb)
        else:
            with tempfile.TemporaryDirectory() as tmp:
                report["roundtrip"] = exchange(Path(tmp) / "check.glb")
        if not report["roundtrip"]["passed"]:
            report["errors"].append("GLB roundtrip")
    report["passed"] = not report["errors"]
    dest = out / ("quality.json" if action == "build" else "validation.json")
    write(dest, report)
    result.update(ok=report["passed"], errors=report["errors"], report=str(dest))
    if render and (report["passed"] or "poses" in report):
        load(blend)
        result["views"] = studio.render(out / "views")
        if "poses" in report:
            result["poses"] = str(out / "poses")
    return result


if __name__ == "__main__":
    job = Path(sys.argv[-1])
    write(job.with_name("result.json"), process(json.loads(job.read_text())))
