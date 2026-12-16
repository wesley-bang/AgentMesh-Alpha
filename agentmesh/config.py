import json
import math
from pathlib import Path

from .source import CATALOG, MODEL, ROOT, entry


def schema_for(model):
    return entry(model)["schema_document"]


# The loopback viewer serializes CATALOG; include each validated contract inline.
for model_id, spec in CATALOG.items():
    path = Path(spec["schema"])
    if path.parts[0] == "agentmesh":
        path = Path(__file__).parent.joinpath(*path.parts[1:])
    schema = json.loads((ROOT / path).read_text(encoding="utf-8"))
    if schema["properties"]["model"]["const"] != model_id:
        raise ValueError("Schema/model mismatch")
    spec["schema_document"] = schema

SCHEMA = schema_for(MODEL)
PARAMETERS = SCHEMA["properties"]["parameters"]["properties"]


def parameters_for(model):
    # Keep the v1 parameter table as the public extension point for existing callers.
    if model == MODEL:
        return PARAMETERS
    return schema_for(model)["properties"]["parameters"]["properties"]


V1_SCHEMA = json.loads((ROOT / CATALOG[MODEL]["schema_v1"]).read_bytes())


def resolve(config, *, version=None):
    if (
        not isinstance(config, dict)
        or "model" not in config
        or config.keys() - {"model", "parameters"}
    ):
        raise ValueError("Expected model and optional parameters")
    parameters = parameters_for(config["model"])
    if version is not None:
        if (
            config["model"] != MODEL
            or type(version) is not int
            or version not in (1, 2)
        ):
            raise ValueError("Unsupported parameter contract")
        if version == 1:
            parameters = V1_SCHEMA["properties"]["parameters"]["properties"]
    supplied = config.get("parameters", {})
    if not isinstance(supplied, dict) or supplied.keys() - parameters.keys():
        raise ValueError("Unknown parameters or invalid object")
    values = {}
    for name, prop in parameters.items():
        v = supplied.get(name, prop["default"])
        if (
            type(v) not in (int, float)
            or not prop["minimum"] <= v <= prop["maximum"]
            or not math.isfinite(v)
        ):
            raise ValueError(
                f"{name} must be a number in [{prop['minimum']}, {prop['maximum']}]"
            )
        values[name] = v
    return values
