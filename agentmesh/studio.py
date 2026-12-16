"""Temporary Cycles inspection studio. Never saved in the exchange scene."""

import math
from pathlib import Path

import bpy
from mathutils import Vector

from .normalize import BODY, FACE, RIG, clay
from .source import FAMILY

VIEWS = {
    "front": 0,
    "back": 180,
    "left": 90,
    "right": -90,
    "front45": 45,
    "back45": 135,
    "front_minus45": -45,
    "back_minus45": -135,
    "face": 10,
    "hand": 0,
    "feet": 32,
    "wireframe": 18,
}


def aim(obj, at):
    obj.rotation_euler = (Vector(at) - obj.location).to_track_quat("-Z", "Y").to_euler()


def setup():
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.samples = 8
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 3
    s.cycles.transparent_max_bounces = 12
    s.render.resolution_percentage = 100
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.world = bpy.data.worlds.new("Slate")
    s.world.use_nodes = True
    s.world.node_tree.nodes.get("Background").inputs["Color"].default_value = (
        0.045,
        0.07,
        0.12,
        1,
    )
    s.view_settings.look = "AgX - Medium High Contrast"
    for i, (pos, power, size) in enumerate(
        [((-2, -3, 3.9), 265, 2.1), ((2, -1.2, 2), 61, 2), ((0.6, 2.3, 3), 240, 2)]
    ):
        light = bpy.data.lights.new(str(i), "AREA")
        light.energy = power
        light.shape = "DISK"
        light.size = size
        ob = bpy.data.objects.new(str(i), light)
        s.collection.objects.link(ob)
        ob.location = pos
        aim(ob, (0, 0, 1))
    cam = bpy.data.objects.new("Review", bpy.data.cameras.new("Review"))
    s.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    s.camera = cam
    return s


def wire():
    mat = clay("Wire", (0.57, 0.71, 0.8))
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    lines = nodes.new("ShaderNodeWireframe")
    lines.use_pixel_size = True
    lines.inputs[0].default_value = 0.85
    mix = nodes.new("ShaderNodeMixRGB")
    mix.inputs[1].default_value = (0.54, 0.7, 0.8, 1)
    mix.inputs[2].default_value = (0.01, 0.025, 0.06, 1)
    links.new(lines.outputs[0], mix.inputs[0])
    links.new(mix.outputs[0], nodes.get("Principled BSDF").inputs["Base Color"])
    bpy.data.objects[BODY].data.materials[0] = mat
    if FACE in bpy.data.objects:
        bpy.data.objects[FACE].data.materials[7] = mat


def render(out, views="all"):
    s = setup()
    body = bpy.data.objects[BODY]
    h = body.dimensions.z
    rig = bpy.data.objects.get(RIG)
    bones = rig.data.bones if rig else None
    paths = []
    for view, deg in VIEWS.items():
        if views != "all" and view not in views:
            continue
        theta = math.radians(deg)
        direction = Vector((math.sin(theta), -math.cos(theta), 0))
        target = Vector((0, 0, h * 0.5))
        size = h * 1.115
        w, height = 760, 1024
        if view == "face":
            target = (
                bones["head"].head_local + Vector((0, 0, 0.047 * h))
                if bones
                else Vector((0, -0.04, 1.465))
            )
            size = 0.213 * h
            w = height = 800
        if view == "hand":
            target = (
                bones["leftMiddleProximal"].head_local
                if bones
                else Vector((0.31, -0.025, 0.8))
            )
            direction = Vector((0.58, -0.45, 0.75))
            size = 0.168 * h
            w = height = 800
        if view == "feet":
            target = Vector((0, -0.04, 0.058 * h))
            direction.z = 0.36
            size = 0.235 * h
            w = height = 800
        if view == "wireframe":
            wire()
            w, height = 1216, 1638
        if s.get("agentmesh_model") in FAMILY and view not in {"face", "hand", "feet"}:
            size = 2.16
            target.z = 1
            w, height = (1440, 1620) if view == "wireframe" else (960, 1080)
        if not rig:
            if view == "hand":
                direction = Vector((1, -0.55, 0.18))
            size = {"hand": 0.34, "feet": 0.74, "face": 0.39}.get(view, 2.20)
            if view == "feet":
                direction = Vector((0.42, -1, 0.42))
            if size == 2.20:
                target.z = 1.01
        s.camera.location = target + direction.normalized() * 4
        s.camera.data.ortho_scale = size
        aim(s.camera, target)
        s.render.resolution_x = w
        s.render.resolution_y = height
        s.render.filepath = str(Path(out) / (view + ".png"))
        bpy.ops.render.render(write_still=True)
        paths.append(s.render.filepath)
    return paths
