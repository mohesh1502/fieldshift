"""Compare observed JSON response shapes without embedding scalar payloads."""
import argparse
import base64
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
import hashlib
import html
import json
import math
import os
from pathlib import Path
import stat
import sys

MAX_BYTES = 2_000_000
MAX_PATHS = 4000
MAX_DEPTH = 48
MAX_NODES = 80000

def reject(_):
    raise ValueError("Invalid JSON constant")

def unique(items):
    if len(dict(items)) != len(items):
        raise ValueError("Duplicate key")
    return dict(items)

def load(path):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        stream = os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise
    with stream:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("Expected regular file")
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Size limit")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                      parse_int=Decimal, parse_float=Decimal, parse_constant=reject)

def describe(value):
    """Array positions share one path. Count keys only against object parents."""
    types = defaultdict(Counter)
    parents = {}
    nodes = 0
    def walk(x, path, depth):
        nonlocal nodes
        nodes += 1
        if depth > MAX_DEPTH or nodes > MAX_NODES or len(path) > 1024:
            raise ValueError("Structure limit")
        if type(x) is float and not math.isfinite(x):
            raise ValueError("Nonfinite number")
        if type(x) is Decimal and not x.is_finite():
            raise ValueError("Nonfinite number")
        kind = {dict:"object", list:"array", str:"string", bool:"boolean",
                type(None):"null", Decimal:"number", int:"number", float:"number"}.get(type(x))
        if not kind:
            raise ValueError("Unsupported type")
        types[path][kind] += 1
        if len(types) > MAX_PATHS:
            raise ValueError("Path limit")
        if isinstance(x, dict):
            for key, child in x.items():
                if type(key) is not str:
                    raise ValueError("Object keys must be strings")
                key.encode("utf-8")
                member = path + "[" + json.dumps(key, ensure_ascii=True) + "]"
                parents[member] = path
                walk(child, member, depth+1)
        elif isinstance(x, list):
            for child in x:
                walk(child, path+"[*]", depth+1)
        elif isinstance(x, str):
            x.encode("utf-8")
    walk(value, "$", 0)
    result = {}
    for path, counts in types.items():
        present = sum(counts.values())
        parent = parents.get(path)
        total = types[parent]["object"] if parent else present
        result[path] = {"kinds":sorted(counts), "present":present, "total":total}
    return result

def compare(before, after):
    old, new = describe(before), describe(after)
    rows = []
    for path in sorted(old.keys() | new.keys()):
        a, b = old.get(path), new.get(path)
        flags = []
        if not a:
            flags.append("added")
        elif not b:
            flags.append("absent")
        else:
            if a["kinds"] != b["kinds"]:
                flags.append("types")
            was = a["present"] == a["total"]
            now = b["present"] == b["total"]
            if was != now:
                flags.append("partial" if was else "consistent")
        if flags:
            rows.append(dict(path=path, before=a, after=b, changes=flags))
    return rows

def fingerprint(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()

def render(rows):
    template = Path(__file__).with_name("viewer.html").read_text(encoding="utf8")
    for tag in ("style","script"):
        block = template.split("<"+tag+">")[1].split("</"+tag+">")[0]
        template = template.replace("@"+tag, fingerprint(block))
    return template.replace("@rows", html.escape(json.dumps(rows, ensure_ascii=True)))

def write_report(dest, rows):
    dest = Path(dest)
    if dest.suffix.lower() != ".html":
        raise ValueError("Expected .html")
    document = render(rows)
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd,"w",encoding="utf8") as out:
        out.write(document)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("--html", type=Path, metavar="NEW_REPORT")
    p.add_argument("--fail-on", choices=["change","review","never"], default="review")
    args = p.parse_args()
    try:
        rows = compare(load(args.before),load(args.after))
        if args.html:
            write_report(args.html, rows)
        print(json.dumps(rows, ensure_ascii=True))
        review = any(set(row["changes"]) & {"absent","types","partial"} for row in rows)
        return int((args.fail_on=="change" and bool(rows)) or (args.fail_on=="review" and review))
    except (ValueError, OSError, InvalidOperation, RecursionError):
        p.error("Invalid input, size limit, or unavailable destination. Use two regular UTF-8 JSON files and a new .html path.")

if __name__ == "__main__":
    sys.exit(main())
