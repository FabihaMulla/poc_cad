"""RidgeDetector: margin stage 1, curvature ridge detection (ANALYSIS_METHODS §2, stage 1)."""
from dataclasses import dataclass

import numpy as np
import trimesh
from scipy import sparse
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

BAND_MM = 1.5            # gum band around the gum line included in the search region [A]
MAX_FROM_GUMLINE_MM = 2.0
PERCENTILE = 75.0        # |k_max| threshold within the search zone [A]
BORDER_MM = 0.6          # ignore vertices this close to the region's cut edge
MIN_CLUSTER_MM = 1.0
SECTORS = 72             # 5 degree sectors
CURVATURE_RADIUS_MM = 0.6  # quadric-fit neighbourhood [A]
SMOOTH_ITERS = 3         # 1-ring averaging of |k| (scan noise) [A]
RIDGE_SIGN = "convex"  # "convex" or "any"
USE_NMS = False  # scan noise makes strict local maxima sparse; the per-sector pick thins instead [A]
NMS_RADIUS_MM = 0.3      # non-maximum suppression compares |k| at +-this distance along the principal direction
LINK_MM = 0.5            # candidates closer than this belong to the same cluster
MIN_COVERAGE = 0.70      # below: "margin not found"
LOW_COVERAGE = 0.85      # below: low confidence
MIN_CONTRAST = 1.5       # candidate |k| / region median |k|; below: tooth looks unprepared [A]


@dataclass
class Ridge:
    points: np.ndarray        # ordered candidates (one per filled sector), scanner coordinates
    all_candidates: np.ndarray
    coverage: float
    contrast: float
    axis: np.ndarray
    centre: np.ndarray
    region: trimesh.Trimesh   # tooth + gum band (used for snapping and edits)
    stats: dict


def _vertex_graph(m: trimesh.Trimesh) -> sparse.csr_matrix:
    e = m.edges_unique
    w = m.edges_unique_length
    n = len(m.vertices)
    return sparse.coo_matrix((np.r_[w, w], (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(n, n)).tocsr()


def principal_curvatures(m: trimesh.Trimesh, radius: float | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Per vertex (k1, k2) with |k1| >= |k2| and the principal direction of k1, by local quadric fitting.

    Neighbourhood = vertices within `radius` mm (default CURVATURE_RADIUS_MM): on 0.1-0.2 mm scan meshes a
    2-ring is mostly noise, so the fit uses a fixed physical scale [A]."""
    radius = radius or CURVATURE_RADIUS_MM
    n = len(m.vertices)
    V, N = m.vertices, m.vertex_normals
    tree = cKDTree(V)
    K = np.zeros((n, 2))
    D = np.zeros((n, 3))
    for i, nb in enumerate(tree.query_ball_point(V, radius)):
        nb = np.asarray(nb)
        nb = nb[nb != i]
        if len(nb) < 6:
            continue
        nz = N[i]
        t = np.cross(nz, [1.0, 0, 0] if abs(nz[0]) < 0.9 else [0, 1.0, 0])
        t /= np.linalg.norm(t)
        b = np.cross(nz, t)
        d = V[nb] - V[i]
        x, y, z = d @ t, d @ b, d @ nz
        M = np.c_[x * x, x * y, y * y, x, y]
        coef, *_ = np.linalg.lstsq(M, z, rcond=None)
        a, bb, c = coef[:3]
        S = np.array([[2 * a, bb], [bb, 2 * c]])
        w, ev = np.linalg.eigh(S)
        j = int(np.argmax(np.abs(w)))
        K[i] = (w[j], w[1 - j])
        D[i] = ev[0, j] * t + ev[1, j] * b
    return K, D


def _empty(region, axis, stats) -> "Ridge":
    return Ridge(points=np.zeros((0, 3)), all_candidates=np.zeros((0, 3)), coverage=0.0, contrast=0.0, axis=axis,
                 centre=region.vertices.mean(0), region=region, stats=stats)


def detect(tooth_faces: np.ndarray, V: np.ndarray, F: np.ndarray, labels: np.ndarray, gum_vertex_ids: np.ndarray,
           axis: np.ndarray) -> Ridge | None:
    """tooth_faces: face ids of the target tooth on the original mesh; gum_vertex_ids: gum-line vertices;
    axis: provisional insertion axis (unit, toward occlusal). Returns None when no candidate survives."""
    full = trimesh.Trimesh(V, F, process=False)
    # region = tooth faces + gum faces whose vertices are within BAND_MM (edge Dijkstra) of the gum line
    G = _vertex_graph(full)
    dist_gl = dijkstra(G, indices=np.unique(gum_vertex_ids), min_only=True, limit=MAX_FROM_GUMLINE_MM + BAND_MM)
    gum_faces = np.flatnonzero((labels == 0) & (dist_gl[F].max(1) <= BAND_MM))
    region_faces = np.r_[tooth_faces, gum_faces]
    used, inv = np.unique(F[region_faces].ravel(), return_inverse=True)
    region = trimesh.Trimesh(V[used], inv.reshape(-1, 3), process=False)
    d_gl = dist_gl[used]

    K, D = principal_curvatures(region)
    kmax = np.abs(K[:, 0])
    # smooth |k| once over the 1-ring
    e = region.edges_unique
    nb_cnt = np.bincount(e.ravel(), minlength=len(kmax))
    ks = kmax
    for _ in range(SMOOTH_ITERS):
        nb_sum = np.bincount(e[:, 0], ks[e[:, 1]], len(ks)) + np.bincount(e[:, 1], ks[e[:, 0]], len(ks))
        ks = (ks + nb_sum) / (1 + nb_cnt)

    Vr = region.vertices
    centre = Vr.mean(0)
    h = (Vr - centre) @ axis
    tooth_used = np.isin(used, np.unique(F[tooth_faces]))
    hmin, hmax = h[tooth_used].min(), h[tooth_used].max()
    # search zone: near the gum line (b), not in the occlusal third (a), away from the region's open border
    # (the band's cut edge produces false curvature) [A]
    border = np.unique(region.edges[trimesh.grouping.group_rows(region.edges_sorted, require_count=1)])
    d_border = np.full(len(Vr), np.inf)
    if len(border):
        d_border, _ = cKDTree(Vr[border]).query(Vr)
    zone = (d_gl <= MAX_FROM_GUMLINE_MM) & (h < hmin + (hmax - hmin) * 2 / 3) & (d_border > BORDER_MM)
    # a finish line (outer edge of a shoulder or chamfer) is a convex edge; concave valleys such as the
    # gingival crease or the inner corner of a shoulder are excluded. Convex = negative k with outward normals.
    convex = (K[:, 0] < 0) if RIDGE_SIGN == "convex" else np.ones(len(K), bool)
    # the threshold is relative to the search zone, so a weak chamfer still stands out from its surroundings
    thr = np.percentile(ks[zone & convex], PERCENTILE) if (zone & convex).any() else np.inf
    cand = zone & convex & (ks >= thr)
    # non-maximum suppression: |k| must be >= its value at +-NMS_RADIUS_MM along the principal direction
    tree = cKDTree(Vr)
    ci = np.flatnonzero(cand)
    _, fwd = tree.query(Vr[ci] + D[ci] * NMS_RADIUS_MM)
    _, bwd = tree.query(Vr[ci] - D[ci] * NMS_RADIUS_MM)
    keep = np.zeros(len(Vr), bool)
    keep[ci] = (ks[ci] >= ks[fwd]) & (ks[ci] >= ks[bwd]) if USE_NMS else True
    stats = {"region_vertices": int(len(Vr)), "zone_vertices": int(zone.sum()),
             "threshold_abs_k": round(float(thr), 4), "ridge_vertices": int(keep.sum())}
    stats["after_height_and_gumline_filter"] = int(keep.sum())
    # (c) drop clusters shorter than MIN_CLUSTER_MM
    idx = np.flatnonzero(keep)
    if len(idx) == 0:
        return _empty(region, axis, stats)
    pairs = cKDTree(Vr[idx]).query_pairs(LINK_MM, output_type="ndarray")
    g = sparse.coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(idx),) * 2)
    ncomp, comp = connected_components(g, directed=False)
    ok = np.zeros(len(idx), bool)
    for c in range(ncomp):
        members = np.flatnonzero(comp == c)
        P = Vr[idx[members]]
        if np.linalg.norm(P.max(0) - P.min(0)) >= MIN_CLUSTER_MM:
            ok[members] = True
    idx = idx[ok]
    stats["after_cluster_filter"] = int(len(idx))
    if len(idx) < 8:
        return _empty(region, axis, stats)
    # (d) statistical outliers
    P = Vr[idx]
    dk, _ = cKDTree(P).query(P, k=min(6, len(P)))
    md = dk[:, 1:].mean(1)
    inl = md <= 3 * np.median(md)
    idx, P = idx[inl], P[inl]
    stats["after_outlier_filter"] = int(len(idx))
    # ordering: polar angle around the tooth centre in the plane perpendicular to the axis
    tc = Vr[tooth_used].mean(0)
    u = np.cross(axis, [1.0, 0, 0] if abs(axis[0]) < 0.9 else [0, 1.0, 0])
    u /= np.linalg.norm(u)
    w = np.cross(axis, u)
    q = P - tc
    ang = np.arctan2(q @ w, q @ u) % (2 * np.pi)
    sector = np.minimum((ang / (2 * np.pi) * SECTORS).astype(int), SECTORS - 1)
    picks = []
    for s in range(SECTORS):
        m = np.flatnonzero(sector == s)
        if len(m):
            picks.append(m[np.argmax(ks[idx[m]])])   # strongest ridge in the sector
    coverage = len(picks) / SECTORS
    picks = np.asarray(picks)
    order = np.argsort(ang[picks], kind="stable")
    contrast = float(np.median(ks[idx]) / (np.median(ks) + 1e-12))
    return Ridge(points=P[picks[order]], all_candidates=P, coverage=coverage, contrast=contrast, axis=axis,
                 centre=tc, region=region, stats=stats)
