"""Verify measured geometry and exported bytes against the approved AM-112 manifest."""

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]), str(HERE.parent / "am112")]
from cases_v2 import STEPS, samples, series  # noqa: E402


def read(path):
    return json.loads(path.read_bytes())


def verify(root):
    expected = read(HERE / "approved.json")
    measured = read(root / "measurements.json")
    cases = dict(samples())
    if cases.keys() != expected.keys() or measured.keys() != cases.keys():
        raise ValueError("Incomplete review set")
    failed = []
    for name, params in cases.items():
        folder = root / name
        meta = read(folder / "metadata.json")
        report = read(folder / "quality.json")
        exchange = report["roundtrip"]
        if (
            report["errors"]
            or not report["passed"]
            or not exchange["passed"]
            or exchange["bones"] != 58
            or exchange["expressions"] != 41
            or report["materials"] != exchange["materials"]
            or meta["parameters"] != params
            or meta["materials"] != "white"
        ):
            raise ValueError(name + " failed exchange or static checks")
        if report["pose_diagnostics"]["failed"]:
            failed.append(name)
        actual = dict(
            glb=hashlib.sha256((folder / "character.glb").read_bytes()).hexdigest(),
            geometry=measured[name]["geometry_sha256"],
            layout=measured[name]["layout_sha256"],
        )
        if actual != expected[name]:
            raise ValueError((name, actual, expected[name]))
    for key in STEPS:
        readings = [measured[n]["mm"][key] for n in series(key)]
        if any(b - a <= 0.1 for a, b in zip(readings, readings[1:])):
            raise ValueError((key, readings))
    print(
        "PASS",
        len(cases),
        "geometry/layout/GLB comparisons,",
        len(STEPS),
        "monotonic controls. Pose diagnostics:",
        failed,
    )


if __name__ == "__main__":
    verify(Path(sys.argv[-1]))
