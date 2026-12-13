"""Orientation search (notebook cell 141, logic unchanged)."""
import itertools

import numpy as np


def rot24():
    out = []
    for perm in itertools.permutations(range(3)):
        for sg in itertools.product([1, -1], repeat=3):
            M = np.zeros((3, 3))
            for i, p in enumerate(perm): M[p, i] = sg[i]
            if np.linalg.det(M) > 0: out.append(M)
    return out


def rax(ax, deg):
    a = np.deg2rad(deg); c, s = np.cos(a), np.sin(a); R = np.eye(3); i, j = [(1, 2), (0, 2), (0, 1)][ax]
    R[i, i], R[i, j], R[j, i], R[j, j] = c, -s, s, c
    return R


def candidates(C16):
    _, R0 = np.linalg.eigh(np.cov(C16.T))
    if np.linalg.det(R0) < 0: R0[:, 0] *= -1
    return [(f'{kind}-{k}', base @ Rk) for kind, base in (('raw', np.eye(3)), ('pca', R0)) for k, Rk in enumerate(rot24())]


def search(probs, C16, F16, force=None):
    """probs(V, F) -> (n, 17). Returns (M, info). force = candidate row index (notebook FORCE)."""
    def score(M):
        p = probs(C16 @ M, F16)
        return float(p.max(1).mean()), float((p.argmax(1) > 0).mean())
    cands = candidates(C16)
    sc = [score(M) for _, M in cands]
    conf = np.array([round(s[0], 3) for s in sc]); tf = np.array([round(s[1], 2) for s in sc])
    ok = np.where(tf > 0.05)[0]
    pool = ok if len(ok) else np.arange(len(cands))
    best = force if force is not None else int(pool[np.argmax(conf[pool])])   # first max, like pandas idxmax
    M = cands[best][1]; bc = conf[best]
    tuned = []
    if force is None:
        for ax in range(3):
            for d in (-20, -10, 10, 20):
                M2 = M @ rax(ax, d); c2, t2 = score(M2)
                if c2 > bc and t2 > 0.05:
                    bc, M = c2, M2; tuned.append([ax, d])
    order = np.argsort(-conf, kind="stable")[:8]
    info = {"candidate": cands[best][0], "candidate_index": int(best), "forced": force is not None,
            "confidence": round(float(bc), 4), "fine_tuning_steps": tuned,
            "top_candidates": [{"name": cands[i][0], "conf": float(conf[i]), "tooth_frac": float(tf[i])} for i in order],
            "matrix": M.tolist()}
    return M, info


# ---- ORIENTATION_SEARCH=early_stop (docs/DECISIONS.md 2026-12-10). search() above is unchanged. ----

# Candidate rows tried first, most likely first (chosen from the full-search scores of the 10 sample scans).
EARLY_ORDER: list[int] = []
EARLY_MIN_CONF = 1.0      # stop at the first tried candidate whose mean confidence reaches this
EARLY_MIN_TOOTH = 0.05    # same tooth-fraction rule as the full search


def search_early_stop(probs, C16, F16, order=None, min_conf=None):
    """Tries the likely candidates first and stops at the first confident one (no fine-tuning).

    Returns (M, info, P): P is the probability array of the chosen orientation, so the pipeline does not
    run the same pass again. If no tried candidate is confident, falls back to the full search() (scores
    already computed are not recomputed; same seed, so they are identical).
    """
    order = EARLY_ORDER if order is None else order
    min_conf = EARLY_MIN_CONF if min_conf is None else min_conf
    cands = candidates(C16)
    cache = {}
    tried = []
    for i in order:
        P = probs(C16 @ cands[i][1], F16)
        conf, tf = round(float(P.max(1).mean()), 3), round(float((P.argmax(1) > 0).mean()), 2)
        cache[i] = P
        tried.append({"name": cands[i][0], "conf": conf, "tooth_frac": tf})
        if tf > EARLY_MIN_TOOTH and conf >= min_conf:
            info = {"candidate": cands[i][0], "candidate_index": int(i), "forced": False, "confidence": conf,
                    "fine_tuning_steps": [], "top_candidates": tried, "matrix": cands[i][1].tolist(),
                    "search": "early_stop", "passes": len(tried)}
            return cands[i][1], info, P

    def cached_probs(V, F):
        # the full search calls probs(C16 @ M, F16); reuse the passes already run for these candidates
        for i, P in cache.items():
            if np.array_equal(V, C16 @ cands[i][1]):
                return P
        return probs(V, F)

    M, info = search(cached_probs, C16, F16)
    info.update(search="early_stop_fell_back_to_full", early_tried=tried)
    return M, info, None
