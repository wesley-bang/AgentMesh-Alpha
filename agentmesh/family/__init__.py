"""AM-115 static white models. No candidate is ever used as its own reference."""

import json
from functools import lru_cache
from pathlib import Path

import bpy

from agentmesh import materials, quality
from agentmesh.review import signature
from agentmesh.source import FAMILY, entry, verify

from . import adapter, exchange, rest, white
from .diagnostics import diagnose


@lru_cache
def reference(model):
    if model not in FAMILY:
        raise ValueError("Unreviewed family model")
    spec = entry(model)
    path = Path(__file__).parents[1] / "data" / "family" / (spec["id"] + ".json")
    pin = json.loads(path.read_bytes())
    if (
        spec["sha256"] != pin["approval"]["source_sha256"]
        or model != "anime_female_" + spec["id"]
    ):
        raise ValueError("Review identity mismatch")
    return pin


def build(path, model):
    data = path.read_bytes()
    doc = verify(data, model)
    pin = reference(model)
    _, checks, _ = adapter.build(path, data, doc, entry(model), pin)
    scene = bpy.context.scene
    scene["agentmesh_parameters"] = "{}"
    scene["source_inspection"] = json.dumps(checks)


def metadata():
    scene = bpy.context.scene
    model = scene["agentmesh_model"]
    info = quality.metadata()
    info.update(
        model=model,
        source=entry(model),
        vrm_groups=json.loads(scene["AM_vrm_groups"]),
        height_m=reference(model)["height_m"],
    )
    return info


def white_check():
    scene = bpy.context.scene
    masks = reference(scene["agentmesh_model"])["masks"]
    if (
        json.loads(scene["coverage"]) != masks
        or scene["agentmesh_materials"] != "white"
    ):
        raise ValueError("Unreviewed family material")
    white.validate(masks, False)
    return dict(mode="white", coverage=masks, colored_images=0)


def differences(pin, evidence):
    errors = []
    for name, expected in pin["pairs"].items():
        current = [r["faces"] for r in evidence["pairs"][name]]
        if current != expected:
            a, b = set(map(tuple, current)), set(map(tuple, expected))
            errors.append(
                f"{name} contacts added {sorted(a - b)}, missing {sorted(b - a)}"
            )
    if evidence["seam"] != pin["seam"]:
        errors.append("Scalp correspondence or gap changed")
    return errors


def validate(pose_dir=None):
    scene = bpy.context.scene
    model = scene["agentmesh_model"]
    pin = reference(model)
    bpy.context.view_layer.update()
    report, evidence = rest.audit(pin)
    raw = report.pop("errors")
    errors = differences(pin, evidence)
    if (
        scene.get("AM_source_sha256") != pin["approval"]["source_sha256"]
        or json.loads(scene["agentmesh_parameters"]) != {}
        or json.loads(scene["AM_vrm_groups"]) != pin["groups"]
    ):
        errors.append("Source, parameters or VRM semantics changed")
    current = signature()
    for name, value in pin["signature"].items():
        if value != current[name]:
            errors.append("Changed reviewed " + name)
    if raw != pin["raw_errors"]:
        errors.append("Unexpected static findings")
    white_check()
    report.update(
        raw_errors=raw,
        errors=errors,
        unexpected_errors=errors,
        reviewed_exceptions=[] if errors else raw,
        reviewed_commit=pin["reviewed_commit"],
        approval=pin["approval"],
        signature=current,
        seam=evidence["seam"],
        pairs=evidence["pairs"],
        coverage=pin["masks"],
    )
    if not errors:
        report["pose_diagnostics"] = diagnose(evidence["geometry"])
    return report


def roundtrip(path, before):
    masks = reference(before["model"])["masks"]
    parents = {name: bone["parent"] for name, bone in before["bones"].items()}
    materials.check_glb(materials.glb_document(path), masks)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(
        filepath=str(path), merge_vertices=False, disable_bone_shape=True
    )
    stats = exchange.compare(
        before["snapshot"], exchange.snapshot(parents, masks, True)
    )
    return dict(
        stats,
        passed=True,
        materials=dict(mode="white", coverage=masks, colored_images=0),
    )


def exchange_reference():
    info = metadata()
    parents = {name: bone["parent"] for name, bone in info["bones"].items()}
    info["snapshot"] = exchange.snapshot(parents, reference(info["model"])["masks"])
    return info
