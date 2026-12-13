"""MarginSplineFitter: margin stage 2, closed spline, control points, validation (ANALYSIS_METHODS §2, stage 2)."""
import numpy as np
import trimesh
from scipy.interpolate import splev, splprep
from scipy.spatial import cKDTree

FIT_TOLERANCE_MM = 0.05     # mean distance candidates -> curve [A]
N_CONTROL = 24
SAMPLE_STEP_MM = 0.1
SURFACE_TOLERANCE_MM = 0.05
TARGET_MEAN_DEVIATION_MM = 0.25   # prototype "Mean deviation 0.18 mm (target <= 0.25 mm)"


def _dense(tck, n=2000) -> np.ndarray:
    return np.array(splev(np.linspace(0, 1, n, endpoint=False), tck)).T


def _distance_to_curve(P: np.ndarray, curve: np.ndarray) -> np.ndarray:
    """Distance from points to a closed polyline (segment-exact)."""
    A, B = curve, np.roll(curve, -1, axis=0)
    AB = B - A
    L2 = (AB ** 2).sum(1) + 1e-12
    # only test the 8 nearest segments per point (curve is dense)
    _, near = cKDTree(A).query(P, k=min(8, len(A)))
    near = np.atleast_2d(near)
    a, ab, l2 = A[near], AB[near], L2[near]
    t = np.clip(((P[:, None, :] - a) * ab).sum(2) / l2, 0, 1)
    proj = a + t[..., None] * ab
    return np.linalg.norm(P[:, None, :] - proj, axis=2).min(1)


def fit_closed(points: np.ndarray, tolerance: float = FIT_TOLERANCE_MM):
    """Smoothest periodic cubic spline whose mean distance to the points is <= tolerance."""
    P = np.asarray(points, float)
    m = len(P)
    if m < 4:
        raise ValueError("need at least 4 points")
    closed_input = np.r_[P, P[:1]]
    best = None
    for f in (4.0, 2.0, 1.0, 0.5, 0.25, 0.1, 0.0):
        s = m * tolerance ** 2 * f
        try:
            tck, _ = splprep(closed_input.T, s=s, per=1, k=3, quiet=2)
        except Exception:
            continue
        dev = _distance_to_curve(P, _dense(tck))
        if dev.mean() <= tolerance:
            return tck, s, dev
        best = (tck, s, dev)
    if best is None:
        raise ValueError("spline fit failed")
    return best


def arc_samples(tck, step: float = SAMPLE_STEP_MM) -> np.ndarray:
    D = _dense(tck, 4000)
    seg = np.linalg.norm(np.diff(np.r_[D, D[:1]], axis=0), axis=1)
    s = np.r_[0, np.cumsum(seg)]
    total = s[-1]
    n = max(int(total / step), 8)
    targets = np.linspace(0, total, n, endpoint=False)
    u = np.interp(targets, s, np.linspace(0, 1, len(s)))
    return np.array(splev(u, tck)).T, float(total)


def control_points(tck, n: int = N_CONTROL) -> np.ndarray:
    D = _dense(tck, 4000)
    seg = np.linalg.norm(np.diff(np.r_[D, D[:1]], axis=0), axis=1)
    s = np.r_[0, np.cumsum(seg)]
    u = np.interp(np.linspace(0, s[-1], n, endpoint=False), s, np.linspace(0, 1, len(s)))
    return np.array(splev(u, tck)).T


def self_intersects(P2: np.ndarray) -> bool:
    """Closed 2D polyline self-intersection test (non-adjacent segments)."""
    A, B = P2, np.roll(P2, -1, axis=0)
    n = len(A)
    def orient(p, q, r):
        return np.sign((q[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) - (q[..., 1] - p[..., 1]) * (r[..., 0] - p[..., 0]))
    for i in range(n):
        j = np.arange(i + 2, n if i > 0 else n - 1)
        if len(j) == 0:
            continue
        o1 = orient(A[i], B[i], A[j]); o2 = orient(A[i], B[i], B[j])
        o3 = orient(A[j], B[j], A[i]); o4 = orient(A[j], B[j], B[i])
        if np.any((o1 * o2 < 0) & (o3 * o4 < 0)):
            return True
    return False


def build_margin(fit_points: np.ndarray, surface: trimesh.Trimesh, axis: np.ndarray, *, reference: np.ndarray,
                 interpolate: bool = False, n_control: int = N_CONTROL) -> dict:
    """Fit (or interpolate, for user edits) a closed spline, sample, snap to the surface and validate.

    reference: stage-1 candidates; mean/max deviation are distances from them to the final curve.
    """
    if interpolate:
        P = np.asarray(fit_points, float)
        tck, _ = splprep(np.r_[P, P[:1]].T, s=0, per=1, k=3, quiet=2)
        s_used = 0.0
    else:
        tck, s_used, _ = fit_closed(fit_points)
    samples, length = arc_samples(tck)
    snapped, dist, _ = trimesh.proximity.closest_point(surface, samples)
    ctrl = np.asarray(fit_points, float) if interpolate else control_points(tck, n_control)
    u = np.cross(axis, [1.0, 0, 0] if abs(axis[0]) < 0.9 else [0, 1.0, 0])
    u /= np.linalg.norm(u)
    w = np.cross(axis, u)
    P2 = np.c_[samples @ u, samples @ w]
    step = max(1, len(P2) // 400)
    dev = _distance_to_curve(np.asarray(reference, float), snapped)
    checks = {"closed": True, "self_intersection": bool(self_intersects(P2[::step])),
              "max_distance_to_surface_mm": round(float(dist.max()), 3),
              "within_surface_tolerance": bool(dist.max() <= SURFACE_TOLERANCE_MM),
              "mean_deviation_within_target": bool(dev.mean() <= TARGET_MEAN_DEVIATION_MM)}
    return {"control_points": np.round(ctrl, 3).tolist(), "samples": np.round(snapped, 3).tolist(),
            "closed": True, "length_mm": round(length, 2), "mean_deviation_mm": round(float(dev.mean()), 3),
            "max_deviation_mm": round(float(dev.max()), 3), "smoothing": s_used, "checks": checks}
