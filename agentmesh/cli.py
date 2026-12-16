"""One JSON document on stdout. Blender output is isolated in a subprocess."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import parameters_for, resolve
from .source import CATALOG, MODEL, fetch


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def executable():
    override = os.getenv("BLENDER")
    if override:
        return override
    cmd = shutil.which("blender")
    if cmd:
        return cmd
    path = Path("C:/Program Files/Blender Foundation/Blender 5.3/blender.exe")
    if path.exists():
        return str(path)
    raise RuntimeError("Set BLENDER to the Blender executable")


def execute(action, output, **args):
    dest = Path(output).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        job = Path(tmp) / "job.json"
        job.write_text(json.dumps(dict(action=action, output=str(dest), **args)))
        command = [
            executable(),
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "12",
            "--python-exit-code",
            "1",
            "-P",
            str(Path(__file__).with_name("worker.py")),
            "--",
            str(job),
        ]
        proc = subprocess.run(
            command, capture_output=True, encoding="utf-8", errors="replace"
        )
        result = job.with_name("result.json")
        if proc.returncode or not result.exists():
            raise RuntimeError((proc.stdout + "\n" + proc.stderr)[-2200:])
        return json.loads(result.read_text())


def build(
    config, output="output/default", *, render=True, materials="white", offline=False
):
    parameters = resolve(config)
    model = config["model"]
    if materials not in CATALOG[model]["capabilities"]["materials"]:
        raise ValueError(f"Unsupported materials for {model}")
    # Keep new sources opt-in. The viewer can rebuild from cache without network access.
    source = fetch(model, download=model == MODEL and not offline)
    return execute(
        "build",
        output,
        model=model,
        materials=materials,
        parameters=parameters,
        source=str(source),
        render=render,
    )


def run():
    parser = Parser(prog="agentmesh")
    subs = parser.add_subparsers(dest="action", required=True)
    subs.add_parser("list")
    subs.add_parser("inspect").add_argument("model", choices=list(CATALOG))
    subs.add_parser("fetch").add_argument(
        "model", nargs="?", default=MODEL, choices=list(CATALOG)
    )
    b = subs.add_parser("build")
    b.add_argument("config", type=Path)
    b.add_argument("--out", type=Path)
    b.add_argument("--materials", choices=["white", "legacy"], default="white")
    b.add_argument(
        "--offline", action="store_true", help="Use verified local sources only"
    )
    b.add_argument("--no-render", action="store_true")
    for name in ("render", "validate", "export"):
        p = subs.add_parser(name)
        p.add_argument(
            "--input", default=Path("output/default/character.blend"), type=Path
        )
        p.add_argument("--out", type=Path)
        if name == "render":
            p.add_argument("--views", default="all")
        if name == "export":
            p.add_argument("--format", choices=["glb"], default="glb")
    args = parser.parse_args()
    if args.action == "list":
        return {"ok": True, "models": list(CATALOG)}
    if args.action == "inspect":
        return {
            "ok": True,
            "model": CATALOG[args.model],
            "parameters": parameters_for(args.model),
        }
    if args.action == "fetch":
        return {
            "ok": True,
            "source": str(fetch(args.model)),
            "sha256": CATALOG[args.model]["sha256"],
        }
    if args.action == "build":
        return build(
            json.loads(args.config.read_text(encoding="utf-8-sig")),
            args.out or Path("output") / args.config.stem,
            render=not args.no_render,
            materials=args.materials,
            offline=args.offline,
        )
    src = args.input.resolve(strict=True)
    if src.suffix.lower() != ".blend":
        raise ValueError("Input must be an AgentMesh .blend")
    return execute(
        args.action,
        args.out or src.parent,
        input=str(src),
        views=getattr(args, "views", "all"),
    )


def main():
    try:
        result = run()
    except Exception as exc:
        result = {"ok": False, "error": type(exc).__name__, "message": str(exc)}
    print(json.dumps(result, allow_nan=False))
    return 0 if result["ok"] else 1
