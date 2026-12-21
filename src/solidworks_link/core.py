# SPDX-License-Identifier: GPL-3.0-or-later
"""File identity, quality mapping and conservative revision checks; no bpy."""
from pathlib import Path
import hashlib
import math
import json

SCHEMA = 1

def fingerprint(path):
    p = Path(path)
    h = hashlib.sha256()
    with p.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def tolerance(segments, radius):
    """Visual target for a circle, not a guaranteed polygon count on freeform faces."""
    if not 8 <= segments <= 256:
        raise ValueError("Segments must be in 8..256")
    if not math.isfinite(radius) or radius <= 0:
        raise ValueError("Invalid reference radius")
    return max(1e-8, radius * (1 - math.cos(math.pi / segments)))

def resolve_part(stored, folder):
    """Prefer exact paths; never silently pick between duplicate filenames."""
    folder = Path(folder)
    p = Path(stored.replace("\\", "/"))
    if p.is_absolute() and p.is_file():
        return p.resolve()
    direct = folder / p
    if direct.is_file():
        return direct.resolve()
    candidates = sorted({x.resolve() for x in folder.rglob("*")
                         if x.is_file() and x.name.casefold() == p.name.casefold()})
    if len(candidates) != 1:
        raise ValueError(f"Missing or ambiguous component: {stored}")
    return candidates[0]

def manifest_key(source, revision, component, segments):
    data = json.dumps([str(source), revision, component, segments, SCHEMA],
                      ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()

def changed_significantly(old, new):
    """Heuristic only. Both signatures must use the same quality and units."""
    if old.keys() != new.keys():
        return True
    for key, (lo, hi, faces) in old.items():
        nlo, nhi, nfaces = new[key]
        size = max(math.dist(lo, hi), 1e-9)
        if max(math.dist(lo, nlo), math.dist(hi, nhi)) > 0.15 * size:
            return True
        if abs(nfaces - faces) > max(4, 0.3 * faces):
            return True
    return False
