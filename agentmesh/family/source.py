"""Read only the reviewed VRoid beta family. Skin joint slots are not node IDs."""

import math
import struct
from collections import Counter


def accessor(data, doc, index):
    item = doc["accessors"][index]
    view = doc["bufferViews"][item["bufferView"]]
    if item.get("sparse") or item.get("normalized") or view["buffer"] != 0:
        raise ValueError("Unsupported accessor")
    count = {"VEC4": 4, "VEC3": 3, "VEC2": 2, "SCALAR": 1}[item["type"]]
    fmt = struct.Struct(
        f"<{count}"
        + {5123: "H", 5126: "f", 5121: "B", 5125: "I"}[item["componentType"]]
    )
    start = 28 + struct.unpack_from("<I", data, 12)[0] + view.get("byteOffset", 0)
    offset = item.get("byteOffset", 0)
    stride = view.get("byteStride", fmt.size)
    if (
        min(offset, item["count"] - 1, stride - fmt.size) < 0
        or offset + (item["count"] - 1) * stride + fmt.size > view["byteLength"]
    ):
        raise ValueError("Accessor bounds")
    return [
        fmt.unpack_from(data, start + offset + i * stride) for i in range(item["count"])
    ]


def aggregate(slots, values, joints, mapping):
    if len(values) != 4 or not math.isclose(sum(values), 1, abs_tol=1e-5):
        raise ValueError("Invalid source sum")
    merged = Counter()
    for slot, w in zip(slots, values, strict=True):
        if not 0 <= slot < len(joints) or not math.isfinite(w) or not 0 <= w <= 1:
            raise ValueError("Invalid influence")
        if w:
            name = joints[slot]
            if name not in mapping:
                raise ValueError("Unmapped source joint " + name)
            merged[mapping[name]] += w
    return dict(merged)


def compare_weights(actual, expected):
    if (
        not actual
        or len(actual) > 4
        or actual.keys() != expected.keys()
        or abs(sum(actual.values()) - 1) > 1e-5
    ):
        raise ValueError("Wrong bones or weight sum")
    if any(
        not 0 < w <= 1 or abs(w - expected[name]) > 1e-6 for name, w in actual.items()
    ):
        raise ValueError("Wrong weight")


def primitives(doc, name):
    (index,) = [i for i, m in enumerate(doc["meshes"]) if m["name"] == name + ".baked"]
    (node,) = [n for n in doc["nodes"] if n.get("mesh") == index]
    skin = doc["skins"][node["skin"]]
    joints = [doc["nodes"][j]["name"] for j in skin["joints"]]
    parts = {
        i: p
        for i, p in enumerate(doc["meshes"][index]["primitives"])
        if name == "Face" or doc["materials"][p["material"]]["name"].endswith("_SKIN")
    }
    if len(set(joints)) != len(joints):
        raise ValueError("Ambiguous joint name")
    return index, parts, list(zip(skin["joints"], joints, strict=True))


def expressions(doc):
    index, parts, _ = primitives(doc, "Face")
    names = parts[0]["extras"]["targetNames"]
    groups = doc["extensions"]["VRM"]["blendShapeMaster"]["blendShapeGroups"]
    if (
        len(names) != 41
        or len(set(names)) != 41
        or len(groups) != 15
        or any(
            p["extras"]["targetNames"] != names
            or p["targets"] != parts[0]["targets"]
            or len(p["targets"]) != 41
            for p in parts.values()
        )
    ):
        raise ValueError("Inconsistent expression targets")
    for group in groups:
        for bind in group["binds"]:
            if (
                bind["mesh"] != index
                or not 0 <= bind["index"] < len(names)
                or not 0 <= bind["weight"] <= 100
            ):
                raise ValueError("Invalid VRM bind")
    return names, groups
