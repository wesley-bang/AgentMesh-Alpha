import json
import math
import unittest
from pathlib import Path
from unittest.mock import patch

import jsonschema

from agentmesh import build, resolve
from agentmesh.config import PARAMETERS, SCHEMA, V1_SCHEMA
from agentmesh.source import MODEL


class VersionedParameters(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(SCHEMA["x-version"], 2)
        self.assertEqual(
            resolve({"model": MODEL}, version=1), resolve({"model": MODEL})
        )
        self.assertEqual(len(PARAMETERS), 16)
        for name, spec in PARAMETERS.items():
            old = V1_SCHEMA["properties"]["parameters"]["properties"][name]
            self.assertEqual(
                spec, old | {"minimum": spec["minimum"], "maximum": spec["maximum"]}
            )
            bounds = {"height": (1.3, 2), "cheek_fullness": (-1, 1)}.get(
                name, (0.8, 1.2)
            )
            self.assertEqual((spec["minimum"], spec["maximum"]), bounds)
            for v in bounds:
                cfg = {"model": MODEL, "parameters": {name: v}}
                jsonschema.validate(cfg, SCHEMA)
                self.assertEqual(resolve(cfg, version=2)[name], v)
            for bad in (
                bounds[0] - 0.001,
                bounds[1] + 0.001,
                math.nan,
                math.inf,
                -math.inf,
                True,
                "1",
                10**500,
            ):
                with self.assertRaises(ValueError):
                    resolve({"model": MODEL, "parameters": {name: bad}})
        for version in (0, 3, "v1", True):
            with self.assertRaises(ValueError):
                resolve({"model": MODEL}, version=version)
        with self.assertRaises(ValueError):
            resolve({"model": MODEL, "parameters": {"unknown": 1}})

    def test_offline_missing_source(self):
        with (
            patch("pathlib.Path.exists", return_value=False),
            patch("urllib.request.urlopen") as request,
        ):
            with self.assertRaisesRegex(ValueError, "fetch " + MODEL):
                build({"model": MODEL}, offline=True)
            request.assert_not_called()

    def test_preset_evidence(self):
        root = Path(__file__).resolve().parents[3]
        pins = json.loads((root / "agentmesh/data/proportions.json").read_bytes())
        approved = json.loads(Path(__file__).with_name("approved.json").read_bytes())
        self.assertEqual(len(approved), 80)
        self.assertEqual(set(pins["presets"]), {"short", "long"})
        for name, pin in pins["presets"].items():
            cfg = json.loads(
                (root / "examples/catalog" / (name + ".json")).read_bytes()
            )
            self.assertEqual(resolve(cfg), pin["parameters"])
            self.assertEqual(pin["glb_sha256"], approved[name]["glb"])
            self.assertFalse(5.3 < pin["measurements"]["approx_heads"] < 8.7)
