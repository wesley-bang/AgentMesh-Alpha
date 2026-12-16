"""AM-105 v1, with fixed parameter order and ranges."""

import random

MODEL = "anime_female_01"
SAMPLING_VERSION = 1
SEED = 105
SIZE = 32

# Insertion order is part of the sampling contract. Other Schema inputs use defaults.
RANGES = {
    "height": (1.5, 1.84),
    "head_ratio": (0.9, 1.1),
    "shoulder_width": (0.9, 1.12),
    "torso_length": (0.9, 1.1),
    "waist_width": (0.88, 1.15),
    "hip_width": (0.9, 1.13),
    "arm_length": (0.9, 1.12),
    "leg_length": (0.89, 1.12),
    "hand_size": (0.88, 1.14),
    "foot_size": (0.9, 1.12),
    "face_width": (0.92, 1.08),
    "eye_size": (0.94, 1.06),
    "eye_spacing": (0.94, 1.06),
    "chin_length": (0.9, 1.1),
    "chin_width": (0.9, 1.1),
    "cheek_fullness": (-1, 1),
}


def generate(seed=SEED):
    if len(RANGES) > SIZE - 1:
        raise ValueError(f"Sampling v1 supports at most {SIZE - 1} endpoint masks")
    rng = random.Random(seed)
    # Distinct nonzero binary masks are pairwise independent over GF(2).
    masks = rng.sample(range(1, SIZE), len(RANGES))
    rows = list(range(SIZE))
    rng.shuffle(rows)
    for i, row in enumerate(rows):
        values = {}
        for (key, bounds), mask in zip(RANGES.items(), masks, strict=True):
            high = (row & mask).bit_count() % 2
            values[key] = bounds[high]
        yield f"E{i:02}", {"model": MODEL, "parameters": values}

    # Latin hypercube with one midpoint in every stratum of each parameter.
    columns = {key: rng.sample(range(SIZE), SIZE) for key in RANGES}
    for i in range(SIZE):
        values = {}
        for key, (lower, upper) in RANGES.items():
            fraction = (columns[key][i] + 0.5) / SIZE
            values[key] = round(lower + fraction * (upper - lower), 9)
        yield f"I{i:02}", {"model": MODEL, "parameters": values}
