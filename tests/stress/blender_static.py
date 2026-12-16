"""Validate the 64 frozen v1 parameter combinations in rest pose only."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from agentmesh import normalize, quality  # noqa: E402
from agentmesh.config import resolve  # noqa: E402
from agentmesh.source import SOURCE  # noqa: E402
from stress.cases import SAMPLING_VERSION, SEED, generate  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    args.out.mkdir(parents=True, exist_ok=True)
    if any(args.out.iterdir()):
        parser.error("--out must be empty")
    rows = []
    for case, config in generate(SEED):
        normalize.build(ROOT / SOURCE["file"], resolve(config))
        report = quality.validate(measure_poses=False)
        rows.append({"case": case, "config": config, "report": report})
        print(case, report["errors"], flush=True)
    failed = [row["case"] for row in rows if row["report"]["errors"]]
    summary = {
        "seed": SEED,
        "sampling_version": SAMPLING_VERSION,
        "tested": len(rows),
        "failed": failed,
        "source_sha256": SOURCE["sha256"],
        "pose_measurement": "not_measured",
    }
    for name, data in (("cases.json", rows), ("summary.json", summary)):
        (args.out / name).write_text(
            json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
    if len(rows) != 64 or failed:
        raise RuntimeError(f"Static validation failed: {summary}")
    print("PASS 64 v1 rest-only parameter combinations", flush=True)


if __name__ == "__main__":
    main()
