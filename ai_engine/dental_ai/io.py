"""Scan loading and metadata (notebook cell 141 '---- load (units must be mm) ----')."""
import hashlib
import os
from dataclasses import dataclass, field

import numpy as np
import trimesh

FORMATS = ("stl", "ply", "obj")
PLAUSIBLE_EXTENT_MM = (20.0, 120.0)  # largest extent of a dental arch scan in mm [assumption]


@dataclass
class Scan:
    V: np.ndarray            # (n_vertices, 3) float64, original coordinates (mm)
    F: np.ndarray            # (n_faces, 3) int64, original face order
    metadata: dict = field(default_factory=dict)


def faces_hash(F: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(F, dtype=np.int64).tobytes()).hexdigest()


def guess_jaw(filename: str):
    """Notebook rule: 'lower'/'mandib' -> lower, 'upper'/'maxill' -> upper, else None (user must choose)."""
    n = os.path.basename(filename).lower()
    if any(k in n for k in ("lower", "mandib")):
        return "lower"
    if any(k in n for k in ("upper", "maxill")):
        return "upper"
    return None


def load_scan(path: str) -> Scan:
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    if ext not in FORMATS:
        raise ValueError(f"unsupported format '{ext}', expected STL, PLY or OBJ")
    m = trimesh.load(path, force="mesh")
    m.merge_vertices()
    V, F = np.asarray(m.vertices, float), np.asarray(m.faces)
    if len(F) == 0:
        raise ValueError("the file contains no triangles")
    ext_mm = m.extents
    lo, hi = PLAUSIBLE_EXTENT_MM
    largest = float(np.max(ext_mm))
    units_check = "ok" if lo <= largest <= hi else ("too_small_maybe_metres" if largest < lo else "too_large_maybe_microns")
    meta = {
        "original_name": os.path.basename(path),
        "format": ext,
        "size_bytes": os.path.getsize(path),
        "vertices": int(len(V)),
        "faces": int(len(F)),
        "extents_mm": [round(float(x), 2) for x in ext_mm],
        "bounds_mm": np.round(m.bounds, 3).tolist(),
        "surface_area_mm2": round(float(m.area), 1),
        "watertight": bool(m.is_watertight),
        "units_check": units_check,
        "faces_sha256": faces_hash(F),
        "jaw_guess_from_name": guess_jaw(path),
    }
    return Scan(V=V, F=F, metadata=meta)
