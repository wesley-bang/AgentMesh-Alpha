import json
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import jsonschema

from agentmesh import build, resolve
from agentmesh.cli import execute
from agentmesh.config import schema_for
from agentmesh.source import CATALOG, MODEL, STUDIO, fetch, verify


class Registry(unittest.TestCase):
    def test_contracts(self):
        self.assertEqual(len(resolve({"model": MODEL})), 16)
        self.assertEqual(resolve({"model": STUDIO}), {})
        for model, spec in CATALOG.items():
            schema = schema_for(model)
            jsonschema.Draft202012Validator.check_schema(schema)
            jsonschema.validate(
                {"model": model, "parameters": resolve({"model": model})}, schema
            )
            self.assertEqual(
                spec["capabilities"]["morph"], bool(resolve({"model": model}))
            )
            self.assertTrue(spec["capabilities"]["uv"])
        self.assertNotEqual(CATALOG[MODEL]["style"], CATALOG[STUDIO]["style"])
        self.assertFalse(CATALOG[STUDIO]["capabilities"]["armature"])

    def test_unsupported(self):
        for cfg in (
            {"model": STUDIO, "parameters": {"height": 1.65}},
            {"model": STUDIO, "parameters": {"eye_size": 1}},
            {"model": STUDIO, "source": "elsewhere"},
            {"model": "daemon"},
            {"model": []},
        ):
            with self.subTest(cfg=cfg), self.assertRaises(ValueError):
                resolve(cfg)
        with self.assertRaisesRegex(ValueError, "Unsupported materials"):
            build({"model": STUDIO}, materials="legacy")

    def test_cache_no_download_or_repair(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("pathlib.Path.cwd", return_value=Path(tmp)),
            patch("urllib.request.urlopen") as download,
        ):
            with self.assertRaisesRegex(ValueError, "Missing local"):
                build({"model": STUDIO})
            for model in (MODEL, STUDIO):
                path = Path(tmp) / CATALOG[model]["file"]
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(b"wrong")
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    fetch(model)
                self.assertEqual(path.read_bytes(), b"wrong")
            download.assert_not_called()

    def test_member_hash(self):
        import hashlib
        import io
        import zipfile

        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as bundle:
            bundle.writestr(CATALOG[STUDIO]["member"], b"wrong")
        with patch.dict(
            CATALOG[STUDIO], sha256=hashlib.sha256(raw.getvalue()).hexdigest()
        ):
            with self.assertRaisesRegex(ValueError, "BLEND SHA-256"):
                verify(raw.getvalue(), STUDIO)


@unittest.skipUnless(
    os.getenv("AGENTMESH_CATALOG_INTEGRATION") == "1",
    "requires cached Studio and VRoid",
)
class CatalogBuild(unittest.TestCase):
    def test_exchange(self):
        with tempfile.TemporaryDirectory() as tmp:
            for model, mode, images in (
                (STUDIO, "white", 0),
                (MODEL, "white", 6),
                (MODEL, "legacy", 7),
            ):
                with self.subTest(model=model, mode=mode):
                    out = Path(tmp) / model / mode
                    result = build({"model": model}, out, render=False, materials=mode)
                    self.assertTrue(result["ok"], result)
                    report = json.loads((out / "quality.json").read_text())
                    meta = json.loads((out / "metadata.json").read_text())
                    self.assertEqual(meta["model"], model)
                    self.assertEqual(meta["materials"], mode)
                    self.assertTrue(report["roundtrip"]["passed"])
                    blob = Path(result["glb"]).read_bytes()
                    doc = json.loads(
                        blob[20 : 20 + struct.unpack_from("<I", blob, 12)[0]]
                    )
                    self.assertEqual(len(doc.get("images", [])), images)
                    if model == STUDIO:
                        self.assertEqual(
                            (
                                report["approved_contacts"],
                                report["unexpected_contacts"],
                            ),
                            (370, 0),
                        )
                        self.assertNotIn("skins", doc)
                        self.assertFalse(meta["bones"] or meta["expressions"])
                        self.assertTrue(
                            execute("validate", out, input=result["blend"])["ok"]
                        )
                    elif mode == "white":
                        self.assertEqual(
                            report["materials"], report["roundtrip"]["materials"]
                        )
                    else:
                        self.assertEqual(report["materials"]["mode"], "legacy")
