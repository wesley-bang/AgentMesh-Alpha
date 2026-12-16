"""Neutral PBR surfaces. Only coverage survives from the VRoid face cards."""

import hashlib
import json
import struct

import bpy
import numpy as np

from .normalize import BODY, FACE, clay

GRAY = {
    "AM_Porcelain": 0.67,
    "AM_Complexion": 0.67,
    "AM_Mouth": 0.16,
    "AM_Sclera": 0.9,
    "AM_Liner": 0.085,
    "AM_Lash": 0.06,
    "AM_Brow": 0.16,
    "AM_Iris": 0.19,
    "AM_Catchlight": 1.0,
    "AM_Expression": 0.28,
    "AM_Clay_Body": 0.58,
    "AM_Clay_Eye_L": 0.78,
    "AM_Clay_Eye_R": 0.78,
}
CARDS = {"AM_Liner", "AM_Lash", "AM_Brow", "AM_Iris", "AM_Catchlight", "AM_Expression"}


def pixels(image):
    rgba = np.empty(len(image.pixels), dtype=np.float32)
    image.pixels.foreach_get(rgba)
    return rgba.reshape(-1, 4)


def coverage(image):
    rgba = pixels(image)
    if not np.isfinite(rgba).all() or not np.all(rgba[:, 0:1] == rgba[:, 1:3]):
        raise ValueError("Non-neutral mask")
    alpha = np.rint(rgba[:, 3] * 255).astype("u1")
    if alpha.min() != 0 or alpha.max() != 255:
        raise ValueError("Missing alpha silhouette")
    return hashlib.sha256(alpha.tobytes()).hexdigest()


def white_vroid():
    masks = {}
    for name in (BODY, FACE):
        slots = bpy.data.objects[name].data.materials
        for i, old in enumerate(slots):
            label = old.name
            old.name = "Source_" + label
            mat = clay(label.removeprefix("AM_"), (GRAY[label],) * 3)
            slots[i] = mat
            if label not in CARDS:
                continue
            (source,) = [n.image for n in old.node_tree.nodes if n.type == "TEX_IMAGE"]
            rgba = pixels(source)
            rgba[:, :3] = 1
            mask = bpy.data.images.new(label + "_Coverage", *source.size, alpha=True)
            mask.pixels.foreach_set(rgba.ravel())
            mask.pack()
            masks[label] = coverage(mask)
            nodes = mat.node_tree.nodes
            node = nodes.new("ShaderNodeTexImage")
            node.image = mask
            node.location = (-560, 0)
            mat.node_tree.links.new(
                node.outputs["Alpha"], nodes.get("Principled BSDF").inputs["Alpha"]
            )
            mat.surface_render_method = "DITHERED" if label == "AM_Iris" else "BLENDED"
    bpy.data.orphans_purge(do_recursive=True)
    bpy.context.scene["coverage"] = json.dumps(masks)
    # Solid shading treats the transparent eye cards as rectangular surfaces.
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.shading.type = "MATERIAL"
                space.overlay.show_overlays = False
                space.region_3d.view_perspective = "ORTHO"
                space.region_3d.view_rotation = (2**-0.5, 2**-0.5, 0, 0)
                space.region_3d.view_location = (0, 0, 0.85)
                space.region_3d.view_distance = 3.5


def validate_white(masks, *, imported=False):
    expected = set(GRAY) - {name for name in GRAY if name.startswith("AM_Clay_")}
    if not masks:
        expected = set(GRAY) - expected
    elif set(masks) != CARDS:
        raise ValueError("Missing facial masks")
    if set(bpy.data.materials.keys()) != expected:
        raise ValueError("Material set mismatch")
    images = set()
    for mat in bpy.data.materials:
        (shader,) = [n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"]
        base = shader.inputs["Base Color"]
        if not (imported and mat.name in masks) and (
            base.is_linked
            or not np.allclose(
                base.default_value, (GRAY[mat.name],) * 3 + (1,), atol=1e-6, rtol=0
            )
        ):
            raise ValueError("Unexpected base color " + mat.name)
        if not imported and not np.allclose(mat.diffuse_color, base.default_value):
            raise ValueError("Viewport material mismatch")
        if not imported:
            if any(
                n.type not in {"BSDF_PRINCIPLED", "TEX_IMAGE", "OUTPUT_MATERIAL"}
                for n in mat.node_tree.nodes
            ):
                raise ValueError("Unexpected shader nodes")
            if (
                any(i.is_linked and i.name != "Alpha" for i in shader.inputs)
                or shader.inputs["Emission Strength"].default_value
            ):
                raise ValueError("Changed white shader")
            if mat.name not in masks and shader.inputs["Alpha"].default_value != 1:
                raise ValueError("Expected opaque material")
        textures = [n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"]
        if mat.name in masks:
            (tex,) = textures
            (link,) = shader.inputs["Alpha"].links
            if (
                (not imported and not tex.image.packed_file)
                or link.from_node != tex
                or link.from_socket.name != "Alpha"
                or coverage(tex.image) != masks[mat.name]
            ):
                raise ValueError("Changed coverage " + mat.name)
            images.add(tex.image)
        elif textures or shader.inputs["Alpha"].is_linked:
            raise ValueError("Unexpected image")
    if any(im.type == "IMAGE" and im not in images for im in bpy.data.images):
        raise ValueError("Unused source images")
    return {"mode": "white", "coverage_sha256": masks, "colored_images": 0}


def glb_document(path):
    blob = path.read_bytes()
    if struct.unpack_from("<4sII", blob) != (b"glTF", 2, len(blob)):
        raise ValueError("Invalid GLB header")
    n = struct.unpack_from("<I", blob, 12)[0]
    return json.loads(blob[20 : 20 + n])


def check_glb(doc, masks):
    if not masks and (
        doc.get("skins")
        or any(p.get("targets") for mesh in doc["meshes"] for p in mesh["primitives"])
    ):
        raise ValueError("Unexpected Studio rig or shapes")
    if doc.get("animations") or any(
        "uri" in i for i in doc["buffers"] + doc.get("images", [])
    ):
        raise ValueError("External dependencies or animation")
    if len(doc.get("images", [])) != len(masks) or len(doc.get("textures", [])) != len(
        masks
    ):
        raise ValueError("Unexpected GLB textures")
    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            attrs = prim["attributes"]
            if "TEXCOORD_0" not in attrs or "COLOR_0" in attrs:
                raise ValueError("GLB UV/color")
    for mat in doc["materials"]:
        pbr = mat["pbrMetallicRoughness"]
        name = mat["name"]
        if (
            mat.get("emissiveTexture")
            or any(mat.get("emissiveFactor", []))
            or mat.get("extensions")
            or pbr.get("metallicFactor", 1) != 0
        ):
            raise ValueError("Unexpected GLB shading " + name)
        gray = GRAY[name]
        if not np.allclose(
            pbr.get("baseColorFactor", [1] * 4), [gray] * 3 + [1], atol=1e-6, rtol=0
        ):
            raise ValueError("GLB color " + name)
        if (
            abs(
                pbr.get("roughnessFactor", 1)
                - (0.75 if name.startswith("AM_Clay_") else 0.68)
            )
            > 1e-6
        ):
            raise ValueError("GLB roughness " + name)
        if ("baseColorTexture" in pbr) != (name in masks) or (
            mat.get("alphaMode", "OPAQUE") != "OPAQUE"
        ) != (name in masks):
            raise ValueError("GLB alpha " + name)
