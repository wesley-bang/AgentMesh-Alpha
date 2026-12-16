import csv
import random
import unittest
from collections import Counter
from itertools import combinations
from unittest.mock import patch

from agentmesh.config import PARAMETERS, resolve
from agentmesh.source import ROOT

from . import cases as sampling
from .cases import RANGES, SEED, SIZE, generate


class Sampling(unittest.TestCase):
    def assert_recorded_inputs(self):
        with (ROOT / "tests/fixtures/v1_parameters.csv").open(
            encoding="utf-8", newline=""
        ) as file:
            rows = csv.DictReader(file)
            self.assertEqual(rows.fieldnames, ["case", *RANGES])
            for row, (name, config) in zip(rows, generate(), strict=True):
                self.assertEqual(row["case"], name)
                expected = {k: float(row[k]) for k in RANGES}
                self.assertEqual(list(config["parameters"]), list(RANGES))
                self.assertEqual(config["parameters"], expected)
                resolved = resolve(config)
                self.assertEqual({k: resolved[k] for k in RANGES}, expected)

    def test_recorded_inputs(self):
        self.assert_recorded_inputs()

    def test_schema_extension_uses_defaults(self):
        # Include more fields than the endpoint mask capacity and reorder the old fields.
        new = {
            f"new_{i}": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.5}
            for i in range(SIZE)
        }
        reordered = dict(reversed(PARAMETERS.items()))
        with patch("agentmesh.config.PARAMETERS", {**new, **reordered}):
            self.assert_recorded_inputs()
            for _, config in generate():
                resolved = resolve(config)
                self.assertEqual(
                    {key: resolved[key] for key in new}, dict.fromkeys(new, 0.5)
                )

    def test_mask_capacity(self):
        with patch.object(sampling, "RANGES", dict.fromkeys(range(SIZE), (0, 1))):
            with self.assertRaisesRegex(ValueError, "at most 31 endpoint masks"):
                list(generate())

    def test_order(self):
        cases = list(generate(SEED))
        state = random.getstate()
        self.assertEqual(cases, list(generate(SEED)))
        self.assertNotEqual(cases, list(generate(SEED + 1)))
        self.assertEqual(state, random.getstate())
        self.assertEqual(len(cases), 64)
        self.assertEqual(len(dict(cases)), 64)
        self.assertEqual(len({tuple(resolve(c).values()) for _, c in cases}), 64)

    def test_coverage(self):
        cases = [resolve(c) for _, c in generate()]
        for a, b in combinations(RANGES, 2):
            pairs = Counter((p[a], p[b]) for p in cases[:32])
            for x in RANGES[a]:
                for y in RANGES[b]:
                    self.assertEqual(pairs[x, y], 8)
        for k, (lower, upper) in RANGES.items():
            bins = {int((p[k] - lower) * SIZE / (upper - lower)) for p in cases[SIZE:]}
            self.assertEqual(bins, set(range(32)))
