"""AM-111 gray values with source-exact 8-bit alpha, including Vivi's soft lashes."""

import hashlib
import json

import bpy
import numpy as np

from agentmesh import materials
from agentmesh.normalize import BODY, FACE, clay


def fingerprint(rgba):
    if not np.isfinite(rgba).all():
        raise ValueError("Non-finite color")
    alpha = np.rint(rgba[:, 3] * 255).astype("u1")
    return dict(
        sha256=hashlib.sha256(alpha.tobytes()).hexdigest(),
        min=int(alpha.min()),
        max=int(alpha.max()),
    )


def apply(identity):
    masks = {}
    for name in (BODY, FACE):
        slots = bpy.data.objects[name].data.materials
        for i, old in enumerate(slots):
            label = old.name
            old.name = "Source_" + label
            mat = clay(label.removeprefix("AM_"), (materials.GRAY[label],) * 3)
            slots[i] = mat
            if label not in materials.CARDS:
                continue
            (source,) = [n.image for n in old.node_tree.nodes if n.type == "TEX_IMAGE"]
            rgba = materials.pixels(source)
            pin = fingerprint(rgba)
            maximum = 251 if (identity, label) == ("vivi", "AM_Lash") else 255
            if (pin["min"], pin["max"]) != (0, maximum):
                raise ValueError("Unrecognized alpha range")
            masks[label] = pin
            rgba[:, :3] = 1
            mask = bpy.data.images.new(label + "_Coverage", *source.size, alpha=True)
            mask.pixels.foreach_set(rgba.ravel())
            mask.pack()
            tree = mat.node_tree
            tex = tree.nodes.new("ShaderNodeTexImage")
            tex.image = mask
            tex.location = (-560, 0)
            tree.links.new(
                tex.outputs["Alpha"], tree.nodes["Principled BSDF"].inputs["Alpha"]
            )
            mat.surface_render_method = "DITHERED" if label == "AM_Iris" else "BLENDED"
    bpy.data.orphans_purge(do_recursive=True)
    bpy.context.scene["coverage"] = json.dumps(masks)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.shading.type = "MATERIAL"
                space.overlay.show_overlays = False
                space.region_3d.view_perspective = "ORTHO"
                space.region_3d.view_rotation = (2**-0.5, 2**-0.5, 0, 0)
                space.region_3d.view_location = (0, 0, 0.83)
                space.region_3d.view_distance = 3.5


def validate(masks, imported):
    expected = {n for n in materials.GRAY if not n.startswith("AM_Clay_")}
    if set(masks) != materials.CARDS or set(bpy.data.materials.keys()) != expected:
        raise ValueError("Wrong materials")
    images = set()
    for mat in bpy.data.materials:
        (shader,) = [n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"]
        if not imported and (
            shader.inputs["Roughness"].default_value != np.float32(0.68)
            or shader.inputs["Metallic"].default_value != 0
            or mat.animation_data
            or mat.node_tree.animation_data
            or mat.use_backface_culling
        ):
            raise ValueError("Changed white material")
        base = shader.inputs["Base Color"]
        alpha = shader.inputs["Alpha"]
        card = mat.name in masks
        if not (imported and card) and (
            base.is_linked
            or not np.allclose(
                base.default_value,
                (materials.GRAY[mat.name],) * 3 + (1,),
                atol=1e-6,
                rtol=0,
            )
        ):
            raise ValueError("Unexpected base color")
        if not imported and (
            not np.allclose(mat.diffuse_color, base.default_value)
            or any(
                n.type not in {"BSDF_PRINCIPLED", "TEX_IMAGE", "OUTPUT_MATERIAL"}
                for n in mat.node_tree.nodes
            )
            or any(i.is_linked and i.name != "Alpha" for i in shader.inputs)
            or shader.inputs["Emission Strength"].default_value
        ):
            raise ValueError("Unexpected surface")
        textures = [n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"]
        if not card:
            if textures or alpha.is_linked or alpha.default_value != 1:
                raise ValueError("Expected opaque gray")
            continue
        (tex,) = textures
        (link,) = alpha.links
        rgba = materials.pixels(tex.image)
        if (
            (not imported and not tex.image.packed_file)
            or link.from_node != tex
            or link.from_socket.name != "Alpha"
            or fingerprint(rgba) != masks[mat.name]
            or not np.all(rgba[:, 0:1] == rgba[:, 1:3])
            or not np.allclose(rgba[rgba[:, 3] > 0, :3], 1)
        ):
            raise ValueError("Changed mask " + mat.name)
        images.add(tex.image)
    if any(i.type == "IMAGE" and i not in images for i in bpy.data.images):
        raise ValueError("Source image retained")
    if all(p["max"] == 255 for p in masks.values()):
        materials.validate_white(
            {k: v["sha256"] for k, v in masks.items()}, imported=imported
        )
