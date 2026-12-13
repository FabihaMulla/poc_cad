"""Notebook cell 141, kept as close to verbatim as possible, corrected for the epoch 35 checkpoint.

Differences from the notebook (only these):
  * CKPT points to poc/14 epoch=35-step=21104; assert epoch == 35 and global_step == 21104 (was 39).
  * STL / JAW / CKPT / OUT come from the command line; no input() prompt.
  * torch.manual_seed(SEED) before every forward pass (the FPS fallback is random; notebook had no seed).
  * Plotly figure and export_tooth demo removed; results saved to an .npz for parity checks.
Usage: python notebook_reference_epoch35.py SCAN JAW CKPT OUT.npz
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'dental_ai', 'vendor', 'dilated_tooth_seg_net'))
import itertools, numpy as np, pandas as pd, torch, trimesh, pyfqmr
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix, csr_matrix, identity
from scipy.sparse.csgraph import connected_components
from collections import Counter
from dataset.mesh_dataset import process_mesh
from dataset.preprocessing import PreTransform
from models.dilated_tooth_seg_network import LitDilatedToothSegmentationNetwork

STL, JAW, CKPT, OUT = sys.argv[1:5]
FORCE = None; REMOVE_BASE = None; MIN_FACES = 100; LOW = 0.0; SMOOTH = False; SPLIT_INCISORS = False; SWAP = None
NC = 17; SEED = 0
dev = 'cuda' if torch.cuda.is_available() else 'cpu'
assert JAW in ('upper', 'lower')

def fdi(c):
    q = (1 if c <= 8 else 2) if JAW == 'upper' else (3 if c <= 8 else 4)
    return q * 10 + ((9 - c) if c <= 8 else (c - 8))

lit = LitDilatedToothSegmentationNetwork.load_from_checkpoint(CKPT, map_location=dev).to(dev).eval()
net = lit.model; pre = PreTransform(classes=NC)
_c = torch.load(CKPT, map_location='cpu', weights_only=False); print('using epoch', _c['epoch'], '| step', _c['global_step'])
assert _c['epoch'] == 35 and _c['global_step'] == 21104, 'wrong checkpoint, not epoch 35 / step 21104'; del _c

@torch.no_grad()
def probs(V, F):
    mesh = trimesh.Trimesh(V - V.mean(0), F, process=False)
    pos, x, _ = pre(process_mesh(mesh, torch.zeros(len(F)).long()))
    torch.manual_seed(SEED)
    with torch.autocast(device_type='cuda', enabled=(dev == 'cuda')):
        out = net(x[None].float().to(dev), pos[None].float().to(dev))
    return torch.softmax(out.float(), -1)[0].cpu().numpy()

def remove_base(V, F, force=None):
    mm = trimesh.Trimesh(V, F, process=False)
    _, ev = np.linalg.eigh(np.cov(V.T)); ax = ev[:, 0]
    h = V @ ax; n = mm.face_normals @ ax; fc = h[F].mean(1); best = None
    for end in (h.min(), h.max()):
        mask = (np.abs(n) > 0.95) & (np.abs(fc - end) < 1.0)
        area = mm.area_faces[mask].sum()
        if best is None or area > best[0]: best = (area, mask)
    ratio = best[0] / mm.area_faces.sum()
    print(f'flat base area: {ratio:.0%} of the surface')
    if force is None and ratio < 0.10:
        print('no big flat base found -> base removal skipped'); return V, F
    mm.update_faces(~best[1]); mm.remove_unreferenced_vertices()
    parts = mm.split(only_watertight=False); mm = max(parts, key=lambda p: len(p.faces))
    print(f'base removal: removed {int(best[1].sum())} faces, kept {len(mm.faces)} faces in the largest part')
    return np.asarray(mm.vertices, float), np.asarray(mm.faces)

m = trimesh.load(STL, force='mesh'); m.merge_vertices()
V, F = np.asarray(m.vertices, float), np.asarray(m.faces)
print('extents (mm):', m.extents.round(1), '| vertices:', len(V), '| faces:', len(F))
V0, F0 = V, F
if REMOVE_BASE is not False: V, F = remove_base(V, F, force=REMOVE_BASE)
m = trimesh.Trimesh(V, F, process=False)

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
V16, F16 = simplify16k(V, F)
print('simplified faces:', len(F16))
C16 = V16 - V16.mean(0)

def rot24():
    out = []
    for perm in itertools.permutations(range(3)):
        for sg in itertools.product([1, -1], repeat=3):
            M = np.zeros((3, 3))
            for i, p in enumerate(perm): M[p, i] = sg[i]
            if np.linalg.det(M) > 0: out.append(M)
    return out
_, R0 = np.linalg.eigh(np.cov(C16.T))
if np.linalg.det(R0) < 0: R0[:, 0] *= -1
cands = [(f'{kind}-{k}', base @ Rk) for kind, base in (('raw', np.eye(3)), ('pca', R0)) for k, Rk in enumerate(rot24())]
def score(M):
    p = probs(C16 @ M, F16)
    return float(p.max(1).mean()), float((p.argmax(1) > 0).mean())
sc = [score(M) for _, M in cands]
C = pd.DataFrame([dict(name=n, conf=round(s[0], 3), tooth_frac=round(s[1], 2)) for (n, _), s in zip(cands, sc)])
ok = C[C.tooth_frac > 0.05]
best = FORCE if FORCE is not None else (ok if len(ok) else C).conf.idxmax()
print(C.sort_values('conf', ascending=False).head(8).to_string())
print('chosen candidate:', best, cands[best][0])
M = cands[best][1]; bc = C.conf[best]
def rax(ax, deg):
    a = np.deg2rad(deg); c, s = np.cos(a), np.sin(a); R = np.eye(3); i, j = [(1, 2), (0, 2), (0, 1)][ax]
    R[i, i], R[i, j], R[j, i], R[j, j] = c, -s, s, c
    return R
if FORCE is None:
    for ax in range(3):
        for d in (-20, -10, 10, 20):
            M2 = M @ rax(ax, d); conf, tf = score(M2)
            if conf > bc and tf > 0.05: bc, M = conf, M2
    print('orientation confidence after fine tuning:', round(bc, 3))

adj = trimesh.Trimesh(V16, F16, process=False).face_adjacency
P = probs(C16 @ M, F16)
lab16, conf16 = P.argmax(1), P.max(1)
raw16 = lab16.copy()

def postprocess(lab, adj):
    a, b = adj[:, 0], adj[:, 1]; same = lab[a] == lab[b]; n = len(lab)
    nc, comp = connected_components(coo_matrix((np.ones(same.sum()), (a[same], b[same])), shape=(n, n)), directed=False)
    size = np.bincount(comp, minlength=nc); clab = np.zeros(nc, dtype=int); clab[comp] = lab
    keep = set()
    for c in range(1, NC):
        ids = np.where(clab == c)[0]
        if len(ids): keep.add(ids[np.argmax(size[ids])])
    votes = {}
    for x, y in zip(a[~same], b[~same]):
        votes.setdefault(comp[x], Counter())[lab[y]] += 1; votes.setdefault(comp[y], Counter())[lab[x]] += 1
    out = lab.copy()
    for k in range(nc):
        if clab[k] != 0 and k not in keep and k in votes: out[comp == k] = votes[k].most_common(1)[0][0]
    return out
lab16 = postprocess(lab16, adj)

# label every face of the ORIGINAL scan. NOTE: the notebook transfers to the base-removed mesh here
# (its V, F were overwritten). We keep the notebook's behaviour in this reference script.
_, nn = cKDTree(V16[F16].mean(1)).query(V[F].mean(1))
fl, conf = lab16[nn], conf16[nn]
for c in range(1, NC):
    if 0 < (fl == c).sum() < MIN_FACES: fl[fl == c] = 0

rows = []
for c in range(1, NC):
    if (fl == c).any():
        rows.append(dict(FDI=fdi(c), faces=int((fl == c).sum()), mean_conf=round(float(conf[fl == c].mean()), 2)))
print(pd.DataFrame(rows).sort_values('FDI').to_string(index=False))
np.savez_compressed(OUT, M=M, lab16=lab16, raw16=raw16, conf16=conf16, fl=fl, conf=conf, V=V, F=F,
                    best=best, bc=bc, faces_after_base=len(F), faces_original=len(F0))
print('saved', OUT)
