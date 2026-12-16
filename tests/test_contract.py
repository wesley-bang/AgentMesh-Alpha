import json
import subprocess
import sys
import unittest
from pathlib import Path

from agentmesh import resolve
from agentmesh.config import PARAMETERS, SCHEMA
from agentmesh.source import MODEL, verify


class Contract(unittest.TestCase):
    def test_examples(self):
        for name in ("default", "custom"):
            config = json.loads(Path("examples", name + ".json").read_text())
            self.assertEqual(len(resolve(config)), 16)

    def test_limits(self):
        for key, spec in PARAMETERS.items():
            self.assertEqual([MODEL], spec["x-models"])
            for edge in ("minimum", "maximum"):
                value = spec[edge]
                self.assertEqual(
                    value, resolve({"model": MODEL, "parameters": {key: value}})[key]
                )
            for v in (
                True,
                None,
                "1",
                float("nan"),
                float("inf"),
                spec["minimum"] - 0.01,
                spec["maximum"] + 0.01,
            ):
                with self.subTest(name=key, value=v), self.assertRaises(ValueError):
                    resolve({"model": MODEL, "parameters": {key: v}})

    def test_unrecognized(self):
        for cfg in (
            {},
            [],
            {"model": "unknown"},
            {"model": MODEL, "parameters": {"waist": 1}},
            {"model": MODEL, "path": "other"},
        ):
            with self.assertRaises(ValueError):
                resolve(cfg)

    def test_corrupt_asset(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            verify(b"not the reviewed file")

    def test_cli(self):
        for command, code in [
            (["list"], 0),
            (["inspect", MODEL], 0),
            (["inspect", "missing"], 1),
            (["build", "missing.json"], 1),
        ]:
            proc = subprocess.run(
                [sys.executable, "-m", "agentmesh", *command],
                capture_output=True,
                text=True,
            )
            self.assertEqual(code, proc.returncode)
            self.assertEqual(not code, json.loads(proc.stdout)["ok"])

    def test_schema(self):
        import jsonschema

        jsonschema.Draft202012Validator.check_schema(SCHEMA)
        for cfg in Path("examples").glob("*.json"):
            jsonschema.validate(json.loads(cfg.read_text()), SCHEMA)
