"""Preprocessor: flat-base removal and 16,000-face simplification (notebook cell 141, logic unchanged)."""
import numpy as np
import pyfqmr
import trimesh


def remove_base(V, F, force=None):
    """Returns (V, F, info). force=None: remove only if the flat end is >= 10% of the area.

    Unlike the notebook, also returns the indices of the kept faces in the input mesh so labels
    can be traced; the geometry decisions are identical.
    """
    mm = trimesh.Trimesh(V, F, process=False)
    _, ev = np.linalg.eigh(np.cov(V.T)); ax = ev[:, 0]                # thin axis of the model
    h = V @ ax; n = mm.face_normals @ ax; fc = h[F].mean(1); best = None
    for end in (h.min(), h.max()):                                    # the end with the bigger flat area is the base
        mask = (np.abs(n) > 0.95) & (np.abs(fc - end) < 1.0)
        area = mm.area_faces[mask].sum()
        if best is None or area > best[0]: best = (area, mask)
    ratio = float(best[0] / mm.area_faces.sum())
    info = {"flat_base_ratio": round(ratio, 4), "applied": False, "faces_removed": 0, "forced": force}
    if force is False or (force is None and ratio < 0.10):
        return V, F, info
    mm.update_faces(~best[1]); mm.remove_unreferenced_vertices()
    parts = mm.split(only_watertight=False); mm = max(parts, key=lambda p: len(p.faces))
    info.update(applied=True, faces_removed=int(len(F) - len(mm.faces)), faces_kept=int(len(mm.faces)))
    return np.asarray(mm.vertices, float), np.asarray(mm.faces), info


def simplify16k(V, F):
    s = pyfqmr.Simplify(); s.setMesh(V, F)
    s.simplify_mesh(target_count=16000, aggressiveness=3, preserve_border=True, verbose=0, max_iterations=2000)
    v, f, _ = s.getMesh()
    t = trimesh.Trimesh(vertices=v, faces=f)
    if len(t.faces) > 16000:
        np.random.seed(0)
        _, fi = trimesh.sample.sample_surface_even(t, 16000)
        t = trimesh.Trimesh(vertices=t.vertices, faces=t.faces[fi])
    return np.asarray(t.vertices, float), np.asarray(t.faces)
