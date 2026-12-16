"""Pinned, fail-closed source retrieval. No Blender dependency."""

import hashlib
import json
import struct
import tempfile
import urllib.request
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "catalog.json").exists():
    ROOT = Path(__file__).resolve().parent / "data"
CATALOG = json.loads((ROOT / "catalog.json").read_text())
MODEL = "anime_female_01"
SOURCE = CATALOG[MODEL]
STUDIO = "stylized_female_western_01"


FAMILY = frozenset("anime_female_" + key for key in ("vita", "vivi", "victoria"))


def entry(model):
    if not isinstance(model, str) or model not in CATALOG:
        raise ValueError("Unknown model")
    return CATALOG[model]


def studio_member(data):
    spec = entry(STUDIO)
    if hashlib.sha256(data).hexdigest() != spec["sha256"]:
        raise ValueError("Studio ZIP SHA-256 mismatch")
    with ZipFile(BytesIO(data)) as bundle:
        blend = bundle.read(spec["member"])
    if hashlib.sha256(blend).hexdigest() != spec["blend_sha256"]:
        raise ValueError("Studio BLEND SHA-256 mismatch")
    if spec["license"] != "CC0-1.0":
        raise ValueError("Unreviewed Studio license")
    return blend


def verify(data, model=MODEL):
    if model == STUDIO and entry(model)["adapter"] == "studio_stylized":
        studio_member(data)
        return entry(model)
    spec = entry(model)
    adapter = "vroid_family" if model in FAMILY else "vroid_beta"
    if model not in FAMILY | {MODEL} or spec["adapter"] != adapter:
        raise ValueError("Unsupported adapter")
    if hashlib.sha256(data).hexdigest() != spec["sha256"]:
        raise ValueError("Source SHA-256 mismatch")
    doc = json.loads(data[20 : 20 + struct.unpack_from("<I", data, 12)[0]])
    meta = doc["extensions"]["VRM"]["meta"]
    if (
        meta["title"],
        meta["licenseName"],
        meta["commercialUssageName"],
        spec["license"],
    ) != (spec["title"], "CC0", "Allow", "CC0-1.0") or (
        model in FAMILY and meta.get("otherLicenseUrl") != ""
    ):
        raise ValueError("Unreviewed title or license")
    return doc


def fetch(model=MODEL, *, download=True):
    spec = entry(model)
    path = Path.cwd() / spec["file"]
    if path.exists():
        verify(path.read_bytes(), model)
        return path
    if not download:
        raise ValueError(f"Missing local source. Run python -m agentmesh fetch {model}")
    with urllib.request.urlopen(spec["url"], timeout=90) as response:
        data = response.read()
    verify(data, model)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    Path(tmp.name).replace(path)
    return path
