"""Isolated VRoid review domain. Nothing here registers production parameters."""

import random

from agentmesh.config import PARAMETERS, resolve
from agentmesh.source import MODEL

DEFAULT = resolve({"model": MODEL})
FACTORS = tuple(k for k, spec in PARAMETERS.items() if spec["x-unit"] == "factor")
STEPS = {
    "height": (1.3, 1.475, 1.65, 1.825, 2.0),
    **{k: (0.8, 0.9, 1, 1.1, 1.2) for k in FACTORS},
    "cheek_fullness": (-1, -0.5, 0, 0.5, 1),
}


def candidate(overrides):
    if not isinstance(overrides, dict) or overrides.keys() - STEPS.keys():
        raise ValueError("Unknown v2 controls")
    for name, value in overrides.items():
        grid = STEPS[name]
        if type(value) not in (int, float) or not grid[0] <= value <= grid[-1]:
            raise ValueError(f"Invalid v2 value for {name}")
    return DEFAULT | overrides


def resolve_review(config):
    if (
        not isinstance(config, dict)
        or config.get("model") != MODEL
        or config.keys() - {"model", "parameters"}
    ):
        raise ValueError("Expected anime_female_01 and optional parameters")
    return candidate(config.get("parameters", {}))


def series(name):
    return [f"{name}_{i}" if i != 2 else "default" for i in range(5)]


def samples():
    yield "default", candidate({})
    for name, grid in STEPS.items():
        for case, value in zip(series(name), grid, strict=True):
            if case != "default":
                yield case, candidate({name: value})
    for label, height, factor in (("compact", 1.3, 0.8), ("tall", 2.0, 1.2)):
        yield label, candidate({"height": height, **dict.fromkeys(FACTORS, factor)})
    yield (
        "contrast",
        candidate(dict(shoulder_width=1.2, hip_width=1.2, waist_width=0.8)),
    )
    yield "orbit", candidate(dict(face_width=0.8, eye_size=1.2, eye_spacing=1.2))
    yield "reach", candidate(dict(arm_length=1.2, hand_size=1.2, torso_length=0.8))
    # Deliberately stress the original head-count contract.
    yield "long", candidate(dict(leg_length=1.2, torso_length=1.2, head_ratio=0.8))
    yield "short", candidate(dict(leg_length=0.8, torso_length=0.8, head_ratio=1.2))
    # Back off the rejected combinations along the same two directions.
    yield (
        "long_moderate",
        candidate(dict(leg_length=1.1, torso_length=1.1, head_ratio=0.9)),
    )
    yield (
        "short_moderate",
        candidate(dict(leg_length=0.9, torso_length=0.9, head_ratio=1.1)),
    )
    rng = random.Random(112)
    for i in range(6):
        yield (
            f"holdout_{i}",
            candidate(
                {
                    name: round(rng.uniform(grid[0], grid[-1]), 6)
                    for name, grid in STEPS.items()
                }
            ),
        )
