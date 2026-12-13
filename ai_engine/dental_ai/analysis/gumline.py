"""GumLineExtractor (ANALYSIS_METHODS §1): boundary between a tooth's faces and gum faces.

In a full-arch scan a tooth touches its neighbours, so the tooth-gum edges alone form open arcs (buccal and
lingual). The tooth's whole outline (tooth vs any other label) is chained into a loop; each point is flagged as
gum boundary or interproximal (neighbour tooth). The gum line is the gum part of that loop."""
import numpy as np

from .common import Arch, chain_edges, polyline_length, quality, r3, result, unavailable

FRAGMENT_MIN_MM = 2.0


def boundary_edges(arch: Arch, fdi: int, other: int | None = 0):
    """Edges between `fdi` faces and faces of class `other` (None = any other class), with the other label."""
    m = arch.mesh
    c = arch.cls(fdi)
    a = m.face_adjacency
    la, lb = arch.labels[a[:, 0]], arch.labels[a[:, 1]]
    if other is None:
        sel = (la == c) ^ (lb == c)
    else:
        sel = ((la == c) & (lb == other)) | ((la == other) & (lb == c))
    other_lab = np.where(la[sel] == c, lb[sel], la[sel])
    return m.face_adjacency_edges[sel], other_lab


def extract(arch: Arch, fdi: int, inputs: dict | None = None) -> dict:
    params = {"fragment_min_mm": FRAGMENT_MIN_MM, "smoothing": "none (raw label boundary)"}
    if not arch.present(fdi):
        return unavailable(f"tooth {fdi} was not segmented", inputs=inputs, parameters=params)
    edges, other = boundary_edges(arch, fdi, None)
    if not (other == 0).any():
        return unavailable(f"tooth {fdi} has no boundary with the gum", inputs=inputs, parameters=params)
    gum_vertices = set(np.unique(edges[other == 0]).tolist())
    chains = chain_edges(edges)
    loops = []
    for ids, closed in chains:
        P = arch.V[ids]
        on_gum = np.array([v in gum_vertices for v in ids])
        seg_gum = on_gum & np.roll(on_gum, -1) if closed else on_gum[:-1] & on_gum[1:]
        seg_len = np.linalg.norm((np.roll(P, -1, 0) - P) if closed else np.diff(P, axis=0), axis=1)
        loops.append({"vertex_ids": ids[on_gum].tolist(), "points": r3(P[on_gum]),
                      "outline_points": r3(P), "on_gum": on_gum.tolist(), "closed": bool(closed),
                      "outline_length_mm": round(polyline_length(P, closed), 2),
                      "length_mm": round(float(seg_len[seg_gum].sum()), 2)})
    loops.sort(key=lambda l: -l["outline_length_mm"])
    fragments = [l for l in loops if l["outline_length_mm"] >= FRAGMENT_MIN_MM]
    main = loops[0]
    a = arch.mesh.face_adjacency
    c = arch.cls(fdi)
    la, lb = arch.labels[a[:, 0]], arch.labels[a[:, 1]]
    sel = ((la == c) & (lb == 0)) | ((la == 0) & (lb == c))
    adj_conf = float(arch.confidence[a[sel].ravel()].mean())
    neighbours = sorted({int(x) for x in other if x != 0})
    issues = quality(arch, fdi)
    if len(fragments) > 1:
        issues.append(f"tooth outline is split into {len(fragments)} pieces longer than {FRAGMENT_MIN_MM} mm")
    if not main["closed"]:
        issues.append("tooth outline is not a closed loop")
    status = "measured" if not issues else "low_confidence"
    from ..fdi import class_to_fdi
    values = {"fdi": fdi, "length_mm": main["length_mm"], "outline_length_mm": main["outline_length_mm"],
              "closed": main["closed"], "fragments": len(fragments),
              "interproximal_neighbours": [class_to_fdi(x, arch.jaw) for x in neighbours],
              "mean_adjacent_confidence": round(adj_conf, 3), "loops": fragments or [main],
              "note": "Follows the AI label boundary; not a clinical gingival margin or CEJ. "
                      "Interproximal parts (contact with a neighbour tooth) are excluded from the length."}
    return result(status, values, "; ".join(issues) or None, inputs=inputs, parameters=params)
