"""Shared helpers: result envelope, tooth context, quality checks, occlusal axis, polyline chaining, rays."""
from dataclasses import dataclass, field
from datetime import UTC, datetime

import numpy as np
import trimesh
from scipy import sparse
from scipy.sparse.csgraph import connected_components

from ..fdi import NUM_CLASSES, fdi_to_class

CODE_VERSION = "dental_ai.analysis 0.1.0"
STATUSES = ("measured", "estimated", "low_confidence", "unavailable")
MIN_TOOTH_FACES = 500          # notebook cell 144 whole-tooth threshold
MIN_MEAN_CONFIDENCE = 0.80     # [A] to tune on validation scans
MIN_PIECE_FRACTION = 0.02


def result(status: str, values: dict | None = None, reason: str | None = None, *, inputs: dict | None = None,
           parameters: dict | None = None) -> dict:
    assert status in STATUSES, status
    return {"status": status, "reason": reason, "inputs": inputs or {}, "parameters": parameters or {},
            "values": values or {}, "units": "mm", "computed_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "code_version": CODE_VERSION}


def unavailable(reason: str, **kw) -> dict:
    return result("unavailable", {}, reason, **kw)


def r3(a) -> list:
    """Round coordinates to micrometres for JSON."""
    return np.round(np.asarray(a, float), 3).tolist()


@dataclass
class Arch:
    """One segmented jaw scan: original mesh + per-face labels (cleaned or raw) and confidence."""
    V: np.ndarray
    F: np.ndarray
    labels: np.ndarray
    confidence: np.ndarray
    jaw: str
    _mesh: trimesh.Trimesh | None = field(default=None, repr=False)

    @property
    def mesh(self) -> trimesh.Trimesh:
        if self._mesh is None:
            self._mesh = trimesh.Trimesh(self.V, self.F, process=False)
        return self._mesh

    def cls(self, fdi: int) -> int:
        return fdi_to_class(fdi, self.jaw)

    def faces_of(self, fdi: int) -> np.ndarray:
        return np.flatnonzero(self.labels == self.cls(fdi))

    def present(self, fdi: int, min_faces: int = 1) -> bool:
        try:
            return len(self.faces_of(fdi)) >= min_faces
        except ValueError:
            return False

    def submesh(self, face_idx: np.ndarray) -> tuple[trimesh.Trimesh, np.ndarray]:
        """Submesh of the given faces and the original vertex index of each submesh vertex."""
        used, inv = np.unique(self.F[face_idx].ravel(), return_inverse=True)
        return trimesh.Trimesh(self.V[used], inv.reshape(-1, 3), process=False), used


def quality(arch: Arch, fdi: int) -> list[str]:
    """Shared quality checks (ANALYSIS_METHODS §0). Returns the list of failed checks (empty = passed)."""
    issues = []
    idx = arch.faces_of(fdi)
    if len(idx) < MIN_TOOTH_FACES:
        issues.append(f"tooth {fdi} has {len(idx)} faces (< {MIN_TOOTH_FACES})")
        return issues
    mc = float(arch.confidence[idx].mean())
    if mc < MIN_MEAN_CONFIDENCE:
        issues.append(f"tooth {fdi} mean segmentation confidence {mc:.2f} (< {MIN_MEAN_CONFIDENCE:.2f})")
    sub, _ = arch.submesh(idx)
    n, comp = connected_components(face_graph(sub), directed=False)
    # small islands left by the nearest-centroid label transfer are ignored; a piece counts when it holds
    # at least MIN_PIECE_FRACTION of the tooth's faces [A]
    big = int((np.bincount(comp) >= MIN_PIECE_FRACTION * len(idx)).sum())
    if big > 1:
        issues.append(f"tooth {fdi} is split into {big} pieces")
    return issues


def face_graph(m: trimesh.Trimesh) -> sparse.csr_matrix:
    a = m.face_adjacency
    n = len(m.faces)
    return sparse.coo_matrix((np.ones(len(a)), (a[:, 0], a[:, 1])), shape=(n, n)).tocsr()


def occlusal_axis(arch: Arch) -> np.ndarray:
    """Normal of a plane fitted to all tooth centroids, pointing toward the cusps (ANALYSIS_METHODS §4.2)."""
    cents, normals = [], np.zeros(3)
    fn, fa = arch.mesh.face_normals, arch.mesh.area_faces
    for c in range(1, NUM_CLASSES):
        idx = np.flatnonzero(arch.labels == c)
        if len(idx) >= 100:
            w = fa[idx]
            cents.append((arch.mesh.triangles_center[idx] * w[:, None]).sum(0) / w.sum())
            normals += (fn[idx] * w[:, None]).sum(0)
    if len(cents) < 3:  # fall back to the thin axis of the whole scan
        _, ev = np.linalg.eigh(np.cov(arch.V.T))
        n = ev[:, 0]
    else:
        P = np.asarray(cents)
        _, _, vt = np.linalg.svd(P - P.mean(0))
        n = vt[2]
    if n @ normals < 0:
        n = -n
    return n / np.linalg.norm(n)


def long_axis(m: trimesh.Trimesh, toward: np.ndarray) -> np.ndarray:
    """Tooth PCA long axis, signed to agree with `toward` (the occlusal axis)."""
    w = m.area_faces
    C = m.triangles_center
    mu = (C * w[:, None]).sum(0) / w.sum()
    cov = ((C - mu) * w[:, None]).T @ (C - mu) / w.sum()
    _, ev = np.linalg.eigh(cov)
    # the long axis of a crown is the PCA axis closest to the occlusal axis among the two largest
    cand = ev[:, 1:] if abs(ev[:, 2] @ toward) > 0.3 or abs(ev[:, 1] @ toward) > 0.3 else ev
    a = max(cand.T, key=lambda v: abs(v @ toward))
    return a if a @ toward >= 0 else -a


def chain_edges(edges: np.ndarray) -> list[tuple[np.ndarray, bool]]:
    """Chain undirected vertex edges into polylines. Returns [(vertex ids in order, closed)], longest first."""
    if len(edges) == 0:
        return []
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    adj: dict[int, list[int]] = {}
    for a, b in edges:
        adj.setdefault(int(a), []).append(int(b))
        adj.setdefault(int(b), []).append(int(a))
    unused = {(int(a), int(b)) for a, b in edges}

    def take(a, b):
        unused.discard((min(a, b), max(a, b)))

    def has(a, b):
        return (min(a, b), max(a, b)) in unused

    chains = []
    # start from endpoints / junctions first so open chains are walked end to end
    starts = sorted(adj, key=lambda v: (len(adj[v]) == 2, v))
    for s in starts:
        for nb in adj[s]:
            if not has(s, nb):
                continue
            path = [s, nb]
            take(s, nb)
            cur, prev = nb, s
            while True:
                nxt = [w for w in adj[cur] if has(cur, w)]
                if not nxt:
                    break
                # prefer continuing straight through degree-2 vertices
                w = nxt[0]
                take(cur, w)
                path.append(w)
                prev, cur = cur, w
                if cur == s:
                    break
            closed = path[0] == path[-1] and len(path) > 3
            chains.append((np.asarray(path[:-1] if closed else path), closed))
    return chains


def polyline_length(P: np.ndarray, closed: bool) -> float:
    if len(P) < 2:
        return 0.0
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1).sum()
    if closed:
        seg += np.linalg.norm(P[-1] - P[0])
    return float(seg)


class RayCaster:
    """First-hit ray casting on a mesh: Embree through trimesh when available, else Open3D, else trimesh."""

    def __init__(self, m: trimesh.Trimesh):
        self.m = m
        self._o3d = None
        if not trimesh.ray.has_embree:
            try:
                import open3d as o3d
                scene = o3d.t.geometry.RaycastingScene()
                scene.add_triangles(o3d.core.Tensor(m.vertices.astype(np.float32)),
                                    o3d.core.Tensor(m.faces.astype(np.uint32)))
                self._o3d = (o3d, scene)
            except Exception:
                self._o3d = None

    @property
    def backend(self) -> str:
        return "embree" if trimesh.ray.has_embree else ("open3d" if self._o3d else "trimesh")

    def hits(self, origins: np.ndarray, dirs: np.ndarray) -> np.ndarray:
        """Boolean per ray: does it hit the mesh?"""
        if self._o3d:
            o3d, scene = self._o3d
            rays = o3d.core.Tensor(np.hstack([origins, dirs]).astype(np.float32))
            return np.isfinite(scene.cast_rays(rays)["t_hit"].numpy())
        return self.m.ray.intersects_first(origins, dirs) >= 0
