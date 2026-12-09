"""Small helpers of the test bench: paths, clock strings, stable JSON, seeds, a JSON Schema subset.

The test bench is the program around SUMO (02-scope/02-Experimental-setup.md, Section 7 of the paper
repository). Nothing here is shared with our system: the test double has its own copy of what it needs.
"""
import hashlib
import importlib.util
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VENDOR = os.path.join(HERE, "vendor", "prompt-dataset-v1")


def path(*p):
    """A path relative to the engine folder."""
    return os.path.join(ROOT, *p)


def sha256(file):
    h = hashlib.sha256()
    with open(file, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def clock(t):
    t = int(t)
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def dumps(obj):
    """The one serialisation of every message and record: compact, UTF-8, key order as built."""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def bits(obj):
    """Size of a message as sent: bytes of its serialised line (without the newline) times 8."""
    return len(dumps(obj).encode("utf-8")) * 8


def seed_of(*parts):
    """An independent seed per purpose, from the run's seeds and a name (as pair_seed in build_dataset.py)."""
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return int.from_bytes(digest[:8], "big")


def load_build_dataset():
    """The dataset builder of the paper repository (copied unchanged, see vendor/.../SOURCE.txt): its naming
    rules (D34) and trip rules are used as they are, not rewritten."""
    spec = importlib.util.spec_from_file_location("build_dataset", os.path.join(VENDOR, "build_dataset.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_jsonl(file):
    with open(file, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


# ---------------------------------------------------------------- JSON Schema, the subset the dataset uses

def validate(obj, schema, root=None, where="$"):
    """Errors of obj against a JSON Schema (type, enum, pattern, properties, required, additionalProperties,
    items, minimum, maximum, $ref to #/$defs). Returns a list of strings; empty when valid."""
    root = root or schema
    if "$ref" in schema:
        ref = schema["$ref"]
        assert ref.startswith("#/$defs/"), ref
        return validate(obj, root["$defs"][ref.split("/")[-1]], root, where)
    errs = []
    types = schema.get("type")
    if types is not None:
        types = types if isinstance(types, list) else [types]
        ok = False
        for ty in types:
            ok |= {"object": isinstance(obj, dict), "array": isinstance(obj, list), "string": isinstance(obj, str),
                   "integer": isinstance(obj, int) and not isinstance(obj, bool),
                   "number": isinstance(obj, (int, float)) and not isinstance(obj, bool),
                   "boolean": isinstance(obj, bool), "null": obj is None}[ty]
        if not ok:
            return [f"{where}: type {type(obj).__name__} not in {types}"]
    if "enum" in schema and obj not in schema["enum"]:
        errs.append(f"{where}: {obj!r} not in {schema['enum']}")
    if isinstance(obj, str) and "pattern" in schema and not re.search(schema["pattern"], obj):
        errs.append(f"{where}: {obj!r} does not match {schema['pattern']}")
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        if "minimum" in schema and obj < schema["minimum"]:
            errs.append(f"{where}: {obj} < {schema['minimum']}")
        if "maximum" in schema and obj > schema["maximum"]:
            errs.append(f"{where}: {obj} > {schema['maximum']}")
    if isinstance(obj, dict):
        props = schema.get("properties", {})
        for k in schema.get("required", []):
            if k not in obj:
                errs.append(f"{where}: missing {k}")
        for k, v in obj.items():
            if k in props:
                errs += validate(v, props[k], root, f"{where}.{k}")
            elif schema.get("additionalProperties") is False:
                errs.append(f"{where}: field {k} not allowed")
    if isinstance(obj, list) and "items" in schema:
        for i, v in enumerate(obj):
            errs += validate(v, schema["items"], root, f"{where}[{i}]")
    return errs
