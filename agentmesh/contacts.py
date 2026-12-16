"""Review applies only to the three exact Studio v1.4.1 meshes and this rest pose."""

import json
from pathlib import Path

from .source import STUDIO, entry

PIN = json.loads((Path(__file__).parent / "data/studio_contacts.json").read_text())
REGIONS = {
    tuple(pair): region for region, pairs in PIN["regions"].items() for pair in pairs
}


def classify(part, measured, points, triangles, *, source=False):
    ref = PIN["parts"][part]
    valid = PIN["source_sha256"] == entry(STUDIO)["blend_sha256"]
    valid &= all(
        measured[key] == ref[key]
        for key in (
            "topology_sha256",
            "triangles_sha256",
            "uv_sha256",
            "uv_layer",
            "editing_sha256",
        )
    )
    valid &= (
        measured["positions_sha256"]
        == ref["source_positions" if source else "review_positions"]
    )
    allowed = REGIONS if part == "AM_Body" else {}
    approved, unexpected = [], []
    for pair in measured["intersection_triangle_pairs"]:
        region = allowed.get(tuple(pair))
        p = points[triangles[list(pair)]].reshape(-1, 3)
        if source:
            p = p + PIN["basis"]["translation_m"]
        # Check all six corners, in metres, after mapping to the reviewed frame.
        if region == "lips":
            inside = (
                (abs(p[:, 0]) < 0.031)
                & (p[:, 1] > -0.149)
                & (p[:, 1] < -0.123)
                & (p[:, 2] > 1.377)
                & (p[:, 2] < 1.388)
            )
        else:
            x = p[:, 0] * (1 if region == "left_toes" else -1)
            inside = (
                (x > 0.085)
                & (x < 0.136)
                & (p[:, 1] > -0.176)
                & (p[:, 1] < -0.110)
                & (p[:, 2] >= 0)
                & (p[:, 2] < 0.029)
            )
        if valid and region and inside.all():
            approved.append(pair)
        else:
            unexpected.append(pair)
    missing = sorted(set(allowed) - set(map(tuple, approved)))
    return dict(
        fingerprint_match=bool(valid),
        approved_contacts=approved,
        unexpected_contacts=unexpected,
        missing_contacts=missing,
        passed=bool(valid and not unexpected and not missing),
    )
