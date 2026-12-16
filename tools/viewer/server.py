"""Loopback viewer and narrowly scoped adapter for the existing AgentMesh CLI."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from agentmesh.config import SCHEMA, resolve
from agentmesh.source import CATALOG, entry

ROOT = Path(__file__).resolve().parents[2]
WEB = Path(__file__).with_name("web")
WORKSPACE = Path.cwd().resolve()
OUTPUT = WORKSPACE / "output" / "AM-110"
EXAMPLES = {"default": "預設", "custom": "自訂"}
MAX_CONFIG = 16_384
MAX_DISCARD = 65_536
BUILD_LOCK = threading.Lock()
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    **{
        f"/{name}": (name, "text/javascript; charset=utf-8")
        for name in ("app.mjs", "model.mjs", "viewport.mjs", "vendor/three.bundle.mjs")
    },
}
ARTIFACT = re.compile(r"/models/([0-9a-f]{32})/(record\.json|metadata\.json|character\.glb)")
CONTENT_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; "
    "img-src 'self' blob: data:; connect-src 'self' blob: data:; "
    "base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
)


def bounded_output(*parts):
    path = OUTPUT.joinpath(*parts)
    if path.resolve() != path:
        raise ValueError("輸出目錄包含重新導向的路徑")
    return path


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def core_revision():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    return {
        "commit": git("rev-parse", "HEAD"),
        "core_clean": not git("status", "--porcelain", "--", "agentmesh", "catalog.json", "schemas"),
    }


def build(config, label, *, render=False):
    parameters = resolve(config)
    model = config["model"]
    path = WORKSPACE / entry(model)["file"]
    if path.resolve() != path or not path.is_file():
        raise ValueError(f"缺少本機來源或路徑已重新導向。請在啟動目錄執行 python -m agentmesh fetch {model}")
    revision = core_revision()
    identifier = uuid.uuid4().hex
    folder = bounded_output("runs", identifier)
    folder.mkdir(parents=True, exist_ok=False)
    config_file = folder / "config.json"
    write_json(config_file, {"model": config["model"], "parameters": parameters})
    command = [sys.executable, "-m", "agentmesh", "build", str(config_file), "--offline", "--out", str(folder)]
    if not render:
        command.append("--no-render")
    proc = subprocess.run(command, cwd=WORKSPACE, capture_output=True, encoding="utf-8", errors="replace")
    (folder / "cli.stdout.log").write_text(proc.stdout, encoding="utf-8")
    (folder / "cli.stderr.log").write_text(proc.stderr, encoding="utf-8")
    if proc.returncode:
        try:
            message = json.loads(proc.stdout).get("message", "建置或品質檢查失敗")
        except (ValueError, AttributeError):
            message = "CLI 未回傳 JSON"
        raise RuntimeError(f"CLI 退出碼 {proc.returncode}。{message}。詳見 runs/{identifier}。")
    if core_revision() != revision:
        raise RuntimeError(f"建置期間核心版本改變。詳見 runs/{identifier}。")
    files = {}
    for name in ("character.blend", "character.glb", "metadata.json", "quality.json"):
        with bounded_output("runs", identifier, name).open("rb") as stream:
            files[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    record = {"id": identifier, "label": label, **revision, "sha256": files, "exit_code": 0}
    write_json(folder / "record.tmp", record)
    (folder / "record.tmp").replace(folder / "record.json")
    return record


def prepare(render):
    records = []
    for name, label in EXAMPLES.items():
        config = read_json(ROOT / "examples" / f"{name}.json")
        record = build(config, label, render=render)
        records.append(record)
        print(json.dumps(record, ensure_ascii=False), flush=True)
    pointer = bounded_output(f"presets-{uuid.uuid4().hex}.tmp")
    write_json(pointer, records)
    pointer.replace(bounded_output("presets.json"))


class Handler(BaseHTTPRequestHandler):
    @property
    def origin(self):
        return f"http://127.0.0.1:{self.server.server_port}"

    def allowed_host(self):
        return self.headers.get_all("Host") == [self.origin.removeprefix("http://")]

    def send(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CONTENT_POLICY)
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def json(self, status, value):
        self.send(status, "application/json; charset=utf-8", json.dumps(value).encode("utf-8"))

    def content_length(self):
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) == 1 and re.fullmatch(r"[0-9]{1,5}", lengths[0]):
            return int(lengths[0])
        return None

    def reject_post(self, status, error):
        # Discard a bounded body before closing so Windows can deliver early errors.
        length = self.content_length()
        if "Transfer-Encoding" not in self.headers and length is not None and length <= MAX_DISCARD:
            self.connection.settimeout(1)
            try:
                self.rfile.read(length)
            except OSError:
                pass
        self.json(status, {"error": error})

    def do_GET(self):
        if not self.allowed_host():
            self.json(403, {"error": "只接受此 127.0.0.1 網址"})
            return
        path = urlsplit(self.path).path
        if path == "/api/contract":
            presets = bounded_output("presets.json")
            self.json(200, {
                "catalog": CATALOG, "schema": SCHEMA,
                "presets": read_json(presets) if presets.is_file() else [],
            })
            return
        if path in STATIC:
            name, content_type = STATIC[path]
            self.send(200, content_type, (WEB / name).read_bytes())
            return
        artifact = ARTIFACT.fullmatch(path)
        if artifact:
            identifier, name = artifact.groups()
            try:
                if bounded_output("runs", identifier, "record.json").is_file():
                    content = bounded_output("runs", identifier, name).read_bytes()
                    content_type = "model/gltf-binary" if name.endswith(".glb") else "application/json"
                    self.send(200, content_type, content)
                    return
            except (FileNotFoundError, ValueError):
                pass
        self.json(404, {"error": "找不到此資源"})

    def do_POST(self):
        if not self.allowed_host() or self.headers.get_all("Origin") != [self.origin]:
            self.reject_post(403, "只接受同源的本機請求")
            return
        if self.path != "/api/build":
            self.reject_post(404, "找不到此資源")
            return
        if self.headers.get_content_type() != "application/json" or "Transfer-Encoding" in self.headers:
            self.reject_post(415, "需要 JSON 請求")
            return
        length = self.content_length()
        if length is None:
            self.json(400, {"error": "請求長度無效"})
            return
        if not 0 < length <= MAX_CONFIG:
            self.reject_post(413, "設定檔超出大小限制")
            return
        try:
            self.connection.settimeout(5)
            config = json.loads(self.rfile.read(length))
            resolve(config)
        except (ValueError, OverflowError, RecursionError, TimeoutError) as exc:
            self.json(400, {"error": str(exc)})
            return
        if not BUILD_LOCK.acquire(blocking=False):
            self.json(409, {"error": "本機目前已有一項重建"})
            return
        try:
            payload = build(config, "重建候選")
            status = 201
        except (OSError, subprocess.SubprocessError, ValueError, RuntimeError) as exc:
            status, payload = 422, {"error": str(exc)}
        finally:
            # Publication is complete. A client may retry as soon as it reads the response.
            BUILD_LOCK.release()
        self.json(status, payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    preset = sub.add_parser("prepare", help="Build the two checked-in examples for the viewer")
    preset.add_argument("--render", action="store_true", help="Also render the standard Blender PNGs")
    serve = sub.add_parser("serve", help="Serve the viewer on 127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.render)
        return
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
