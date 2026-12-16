"""Verify the complete frozen family records without private review transcripts."""

import hashlib
import json
import unittest
from pathlib import Path

from agentmesh import build, resolve
from agentmesh.source import FAMILY, entry, verify

PINS = {
    "victoria": "d232ce9ab2564913ee376ed1162af2ddfb5c158488c0872c7775dc9d50269556",
    "vita": "3d91850bda5eeee1240f7ddf47137a31dbf8d49d220af88c5b994d48a86a74e9",
    "vivi": "25b4f5395097302ed1c176c7bacaab6d66627cde25e1c932e02604b9d0f0697f",
}


class PublicPins(unittest.TestCase):
    def test_family(self):
        self.assertEqual({entry(model)["id"] for model in FAMILY}, set(PINS))
        for model in FAMILY:
            spec = entry(model)
            key = spec["id"]
            path = Path("agentmesh/data/family") / (key + ".json")
            data = path.read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), PINS[key])
            record = json.loads(data)
            self.assertEqual(record["approval"]["source_sha256"], spec["sha256"])
            self.assertEqual(len(record["seam"]), 38)
            self.assertEqual(len(record["groups"]), 15)
            self.assertEqual(
                record["masks"]["AM_Lash"]["max"], 251 if key == "vivi" else 255
            )
            self.assertEqual(resolve({"model": model}), {})
            with self.assertRaises(ValueError):
                resolve({"model": model, "parameters": {"height": 1.65}})
            with self.assertRaises(ValueError):
                build({"model": model}, materials="legacy")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                verify(b"unapproved", model)
