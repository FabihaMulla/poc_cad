"""Label clean-up functions from notebook cell 141 (logic unchanged). All of them change predictions;
callers must record which ones ran."""
from collections import Counter

import numpy as np
from scipy.sparse import coo_matrix, csr_matrix, identity
from scipy.sparse.csgraph import connected_components

NC = 17


def postprocess(lab, adj):
    """Keep the largest connected piece of each tooth label; relabel smaller tooth pieces by neighbour vote."""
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


def smooth_probs(P, adj, iters=2, w=0.5):
    n = len(P); a, b = adj[:, 0], adj[:, 1]
    A = csr_matrix((np.ones(2 * len(a)), (np.r_[a, b], np.r_[b, a])), shape=(n, n))
    deg = np.maximum(np.asarray(A.sum(1)).ravel(), 1)
    for _ in range(iters): P = (1 - w) * P + w * (A @ P) / deg[:, None]
    return P


def smooth_labels(fl, adjF, iters=2):
    n = len(fl); a, b = adjF[:, 0], adjF[:, 1]
    S = csr_matrix((np.ones(2 * len(a)), (np.r_[a, b], np.r_[b, a])), shape=(n, n)) + identity(n, format='csr')
    for _ in range(iters):
        Y = np.zeros((n, NC), np.float32); Y[np.arange(n), fl] = 1
        fl = np.asarray(S @ Y).argmax(1)
    return fl


def split_pair(lab, cen, ca, cb, na, nb):
    from sklearn.cluster import KMeans  # only needed for this off-by-default option
    ia, ib = np.where(lab == ca)[0], np.where(lab == cb)[0]; u = np.r_[ia, ib]
    if len(u) < 50 or min(len(ia), len(ib)) > 0.3 * len(u): return lab
    ja, jb = np.where(lab == na)[0], np.where(lab == nb)[0]
    if len(ja) == 0 or len(jb) == 0: return lab
    pa, pb = cen[ja].mean(0), cen[jb].mean(0)
    km = KMeans(2, n_init=5, random_state=0).fit(cen[u]); g = km.labels_; k0, k1 = km.cluster_centers_
    swap = np.linalg.norm(k0 - pa) + np.linalg.norm(k1 - pb) > np.linalg.norm(k1 - pa) + np.linalg.norm(k0 - pb)
    out = lab.copy(); out[u] = np.where((g == 0) != swap, ca, cb)
    return out
