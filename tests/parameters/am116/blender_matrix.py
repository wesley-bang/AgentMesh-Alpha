"""Rebuild AM-112 via the production worker; never generate approval data here."""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]), str(HERE.parent / "am112")]
from cases_v2 import samples  # noqa: E402

from agentmesh import resolve, worker  # noqa: E402
from agentmesh.source import MODEL, fetch  # noqa: E402


def run(root):
    root.mkdir(parents=True)
    source = fetch(download=False)
    cases = dict(samples())
    for name in ("short", "long"):
        cases[name + "_neighbor"] = cases[name] | {"height": 1.651}
    for name, values in cases.items():
        dest = root / name
        dest.mkdir()
        cfg = dict(model=MODEL, parameters=values)
        worker.write(dest / "request.json", cfg)
        result = worker.process(
            dict(
                action="build",
                output=str(dest),
                source=str(source),
                model=MODEL,
                materials="white",
                parameters=resolve(cfg),
                render=False,
            )
        )
        report = json.loads((dest / "quality.json").read_bytes())
        approved = name in {"short", "long"}
        neighbor = name.endswith("_neighbor")
        if report["raw_errors"] != (["Proportions"] if approved or neighbor else []):
            raise ValueError((name, report["raw_errors"]))
        if result["ok"] == neighbor or bool(report["reviewed_exceptions"]) != approved:
            raise ValueError((name, result))
        if neighbor:
            if report["errors"] != ["Proportions"] or (dest / "character.glb").exists():
                raise ValueError("Unreviewed neighbor")
        elif not report["roundtrip"]["passed"]:
            raise ValueError(name)
        worker.write(dest / "result.json", result)
        print("CHECKED", name, result["errors"], flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[-1]).resolve())
