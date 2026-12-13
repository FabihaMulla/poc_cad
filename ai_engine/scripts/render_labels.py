"""Render a segmentation (per-face labels) as a PNG, occlusal view, FDI numbers at tooth centres.
Usage: python render_labels.py SCAN JAW LABELS.npz OUT.png [--key fl] [--title T]"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import PolyCollection

from dental_ai.analysis.common import Arch, occlusal_axis
from dental_ai.fdi import class_to_fdi
from dental_ai.io import load_scan

ap = argparse.ArgumentParser()
ap.add_argument("scan"); ap.add_argument("jaw"); ap.add_argument("npz"); ap.add_argument("out")
ap.add_argument("--key", default="fl"); ap.add_argument("--title", default="")
a = ap.parse_args()
s = load_scan(a.scan)
lab = np.load(a.npz)[a.key].astype(int)
arch = Arch(s.V, s.F, lab.astype(np.uint8), np.ones(len(lab), np.float32), a.jaw)
n = occlusal_axis(arch)
u = np.cross(n, [1.0, 0, 0]); u /= np.linalg.norm(u); w = np.cross(n, u)
T = s.V[s.F]
P = np.stack([T @ u, T @ w], -1)
depth = (T @ n).mean(1)
fn = arch.mesh.face_normals
shade = np.clip(0.35 + 0.65 * (fn @ n), 0.2, 1)
cmap = matplotlib.colormaps["turbo"]
base = np.array([[0.93, 0.84, 0.82]] + [cmap(i / 15)[:3] for i in range(16)])
col = base[lab] * shade[:, None]
keep = (fn @ n) > -0.2
order = np.argsort(depth[keep])
fig, ax = plt.subplots(figsize=(8, 7), dpi=130)
ax.add_collection(PolyCollection(P[keep][order], facecolors=col[keep][order], edgecolors="none"))
for c in range(1, 17):
    m = lab == c
    if m.sum() > 50:
        cx, cy = P[m].reshape(-1, 2).mean(0)
        ax.text(cx, cy, str(class_to_fdi(c, a.jaw)), ha="center", va="center", fontsize=10, weight="bold",
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.8))
ax.autoscale(); ax.set_aspect("equal"); ax.axis("off")
ax.set_title(a.title or os.path.basename(a.scan))
fig.tight_layout(); fig.savefig(a.out)
print(a.out)
