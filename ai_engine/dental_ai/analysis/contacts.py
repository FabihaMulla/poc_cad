"""ContactAnalyzer (ANALYSIS_METHODS §3): mesial and distal proximity to the neighbour teeth by FDI."""
import numpy as np
import trimesh
from scipy.spatial import cKDTree

from ..fdi import neighbours
from .common import Arch, quality, r3, result, unavailable

SPACING_MM = 0.05
MAX_SAMPLES = 120_000
TOLERANCE_MM = 0.05           # "sample value" (C-05)
OVERLAP_MM = 0.01
FIELD_MAX_MM = 0.5            # distance field kept for vertices closer than this
SEED = 0


def _samples(m: trimesh.Trimesh) -> np.ndarray:
    n = int(min(MAX_SAMPLES, max(2000, m.area / SPACING_MM ** 2)))
    pts, _ = trimesh.sample.sample_surface_even(m, n, seed=SEED)
    return np.asarray(pts)


def side(arch: Arch, fdi: int, nb: int | None, tooth: trimesh.Trimesh, tooth_vid: np.ndarray, label: str) -> dict:
    if nb is None:
        return {"neighbour_fdi": None, "status": "unavailable", "reason": f"tooth {fdi} has no {label} neighbour"}
    if not arch.present(nb):
        return {"neighbour_fdi": nb, "status": "unavailable", "reason": f"no neighbour tooth segmented ({nb})"}
    other, _ = arch.submesh(arch.faces_of(nb))
    A, B = _samples(tooth), _samples(other)
    dA, _ = cKDTree(B).query(A)
    dB, _ = cKDTree(A).query(B)
    # exact point-to-mesh distance for the closest 1 % pairs (both ways)
    kA = np.argsort(dA)[:max(20, len(A) // 100)]
    kB = np.argsort(dB)[:max(20, len(B) // 100)]
    cpA, exA, triA = trimesh.proximity.closest_point(other, A[kA])
    cpB, exB, triB = trimesh.proximity.closest_point(tooth, B[kB])
    if exA.min() <= exB.min():
        i = int(np.argmin(exA)); p, q, gap = A[kA][i], cpA[i], float(exA[i])
        n_t = tooth.face_normals[tooth.nearest.on_surface([p])[2][0]]; n_o = other.face_normals[triA[i]]
    else:
        i = int(np.argmin(exB)); p, q, gap = cpB[i], B[kB][i], float(exB[i])
        n_t = tooth.face_normals[triB[i]]; n_o = other.face_normals[other.nearest.on_surface([q])[2][0]]
    area_within = float((dA <= TOLERANCE_MM).mean() * tooth.area)
    out = {"neighbour_fdi": nb, "min_gap_mm": round(gap, 3), "location": r3((p + q) / 2),
           "target_point": r3(p), "neighbour_point": r3(q),
           "area_within_tolerance_mm2": round(area_within, 2), "tolerance_mm": TOLERANCE_MM,
           "status": "estimated",
           "reason": "intraoral scans rarely capture the interproximal surfaces; label boundaries there are uncertain"}
    if gap < OVERLAP_MM and float(n_t @ n_o) < 0:
        out["overlap"] = "contact or overlap (cannot separate on open scan)"
    # intraoral scans are one surface: neighbouring teeth are often joined along a label boundary
    from .gumline import boundary_edges
    e, _ = boundary_edges(arch, fdi, arch.cls(nb))
    shared = float(np.linalg.norm(arch.V[e[:, 0]] - arch.V[e[:, 1]], axis=1).sum()) if len(e) else 0.0
    out["shared_boundary_mm"] = round(shared, 2)
    issues = quality(arch, fdi) + quality(arch, nb)
    if shared > 0:
        issues.append(f"the teeth are joined in the scan surface along {shared:.1f} mm, so the gap reads "
                      f"{gap:.2f} mm; the real interproximal gap cannot be measured on this scan")
    if issues:
        out["status"], out["reason"] = "low_confidence", "; ".join(issues)
    # distance field on the target tooth's vertices (original vertex ids), only near the contact
    dv, _ = cKDTree(B).query(tooth.vertices, distance_upper_bound=FIELD_MAX_MM)
    near = np.isfinite(dv)
    out["distance_field"] = {"vertex_ids": tooth_vid[near].tolist(), "distance_mm": np.round(dv[near], 3).tolist()}
    return out


def analyse(arch: Arch, fdi: int, inputs: dict | None = None) -> dict:
    params = {"sample_spacing_mm": SPACING_MM, "tolerance_mm": TOLERANCE_MM, "overlap_mm": OVERLAP_MM,
              "neighbours": "FDI adjacency, no gap bridging", "seed": SEED}
    if not arch.present(fdi):
        return unavailable(f"tooth {fdi} was not segmented", inputs=inputs, parameters=params)
    tooth, vid = arch.submesh(arch.faces_of(fdi))
    nbs = neighbours(fdi)
    values = {"fdi": fdi,
              "mesial": side(arch, fdi, nbs["mesial"], tooth, vid, "mesial"),
              "distal": side(arch, fdi, nbs["distal"], tooth, vid, "distal")}
    sts = [values[s]["status"] for s in ("mesial", "distal")]
    if all(s == "unavailable" for s in sts):
        status = "unavailable"
    elif "low_confidence" in sts:
        status = "low_confidence"
    else:
        status = "estimated"
    reasons = [f"{s}: {values[s]['reason']}" for s in ("mesial", "distal") if values[s]["status"] != "estimated"]
    return result(status, values, "; ".join(reasons) or None, inputs=inputs, parameters=params)
