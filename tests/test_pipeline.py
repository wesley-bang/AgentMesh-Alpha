import json
import os
import struct
import tempfile
import unittest
from pathlib import Path

from agentmesh import build
from agentmesh.cli import execute


@unittest.skipUnless(
    os.getenv("AGENTMESH_INTEGRATION") == "1", "requires Blender and pinned source"
)
class Pipeline(unittest.TestCase):
    def test_two_presets(self):
        with tempfile.TemporaryDirectory() as temp:
            ratios = []
            for name in ("default", "custom"):
                cfg = json.loads(Path("examples", name + ".json").read_text())
                directory = Path(temp) / name
                status = build(cfg, directory, render=False)
                self.assertTrue(status["ok"], status)
                report = json.loads(Path(status["report"]).read_text())
                self.assertTrue(report["roundtrip"]["passed"])
                self.assertEqual(report["roundtrip"]["expressions"], 41)
                self.assertEqual(len(report["poses"]), 6)
                self.assertEqual(report["pose_diagnostics"]["policy"], "diagnostic")
                self.assertEqual(
                    report["pose_diagnostics"]["failed"],
                    [k for k, v in report["poses"].items() if not v["passed"]],
                )
                ratios.append(report["hip_fraction"])
                blob = Path(status["glb"]).read_bytes()
                self.assertEqual(
                    struct.unpack_from("<4sII", blob), (b"glTF", 2, len(blob))
                )
                gltf = json.loads(blob[20 : 20 + struct.unpack_from("<I", blob, 12)[0]])
                self.assertEqual(len(gltf["meshes"]), 2)
                self.assertEqual(len(gltf["skins"][0]["joints"]), 58)
                self.assertTrue(all("bufferView" in im for im in gltf["images"]))
                self.assertTrue(
                    execute("validate", directory, input=status["blend"])["ok"]
                )
            self.assertGreater(abs(ratios[0] - ratios[1]), 0.02)
            preview = execute("render", directory, input=status["blend"], views="front")
            self.assertEqual(
                Path(preview["views"][0]).read_bytes()[:8], b"\x89PNG\r\n\x1a\n"
            )

    def test_pose_failure_does_not_block_build_or_validate(self):
        # A parameter-only fixture; future motion improvements are allowed.
        config = json.loads(Path("tests/fixtures/pose_warning.json").read_text())
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            status = build(config, directory, render=False)
            self.assertTrue(status["ok"], status)
            self.assertTrue(Path(status["glb"]).is_file())
            report = json.loads(Path(status["report"]).read_text())
            self.assertEqual(report["errors"], [])
            self.assertTrue(report["roundtrip"]["passed"])
            failed = [k for k, v in report["poses"].items() if not v["passed"]]
            self.assertEqual(report["pose_diagnostics"]["failed"], failed)
            for name in failed:
                self.assertIn("Pose " + name, report["warnings"])
            checked = execute("validate", directory, input=status["blend"])
            self.assertTrue(checked["ok"], checked)
            validation = json.loads(Path(checked["report"]).read_text())
            self.assertEqual(validation["pose_diagnostics"]["failed"], failed)
            self.assertEqual(validation["errors"], [])
