"""PipelineWorker-facing segmentation pipeline: notebook cell 141 as one function, epoch 35 only.

Steps and defaults follow DATA_PIPELINE.md section 4 (approved 2026-12-09): base removal automatic,
connected-component clean-up on, MIN_FACES = 100 on; LOW / SMOOTH / SPLIT_INCISORS / SWAP off.
Raw labels are kept next to the cleaned ones and every applied step is recorded.
"""
import time
from dataclasses import dataclass, field

import numpy as np
import trimesh
from scipy.spatial import cKDTree

from . import orientation
from .extraction import tooth_table
from .fdi import NUM_CLASSES, class_to_fdi, fdi_to_class
from .io import Scan, faces_hash
from .postprocess import postprocess, smooth_labels, smooth_probs, split_pair
from .preprocess import remove_base, simplify16k
from .segmentation import DilatedToothSegNet


@dataclass
class Options:
    remove_base: bool | None = None   # None = automatic (notebook default)
    force_orientation: int | None = None
    orientation_search: str = "full"   # "full" (notebook, 61 passes) or "early_stop" (DECISIONS 2026-12-10)
    postprocess: bool = True
    min_faces: int = 100
    low: float = 0.0
    smooth: bool = False
    split_incisors: bool = False
    swap: tuple | None = None


@dataclass
class SegResult:
    labels: np.ndarray        # uint8 per ORIGINAL face, after the recorded clean-up
    labels_raw: np.ndarray    # uint8 per ORIGINAL face, argmax transferred, no clean-up
    confidence: np.ndarray    # float32 per ORIGINAL face (max softmax on the 16k mesh, transferred)
    excluded: np.ndarray      # bool per ORIGINAL face: removed by base removal before inference
    teeth: list
    summary: dict = field(default_factory=dict)
    lab16_raw: np.ndarray = None
    lab16: np.ndarray = None
    conf16: np.ndarray = None


def run_segmentation(scan: Scan, jaw: str, model: DilatedToothSegNet, opts: Options = Options()) -> SegResult:
    t0 = time.time()
    passes0 = model.forward_passes
    V, F = scan.V, scan.F
    steps = []
    # base removal (input geometry only; the original mesh is kept for transfer and export)
    Vi, Fi, base = remove_base(V, F, force=opts.remove_base) if opts.remove_base is not False else (V, F, {"applied": False, "forced": False})
    if base["applied"]:
        steps.append("base_removal")
    V16, F16 = simplify16k(Vi, Fi)
    C16 = V16 - V16.mean(0)
    P = None
    if opts.orientation_search == "early_stop" and opts.force_orientation is None:
        M, orient, P = orientation.search_early_stop(model.segment, C16, F16)
    elif opts.orientation_search in ("full", "early_stop"):
        M, orient = orientation.search(model.segment, C16, F16, force=opts.force_orientation)
    else:
        raise ValueError(f"ORIENTATION_SEARCH must be full or early_stop, got {opts.orientation_search!r}")

    adj = trimesh.Trimesh(V16, F16, process=False).face_adjacency
    if P is None:
        P = model.segment(C16 @ M, F16)
    if opts.smooth:
        P = smooth_probs(P, adj); steps.append("smooth_probs")
    lab16, conf16 = P.argmax(1), P.max(1)
    if opts.low > 0:
        lab16 = np.where(conf16 < opts.low, 0, lab16); steps.append(f"low<{opts.low}")
    raw16 = lab16.copy()
    if opts.split_incisors:
        lab16 = split_pair(lab16, V16[F16].mean(1), 8, 9, 7, 10); steps.append("split_incisors")
    if opts.postprocess:
        lab16 = postprocess(lab16, adj); steps.append("connected_component_cleanup")

    # transfer to every face of the ORIGINAL scan (nearest face centroid)
    _, nn = cKDTree(V16[F16].mean(1)).query(V[F].mean(1))
    fl, conf, fl_raw = lab16[nn].copy(), conf16[nn], raw16[nn]
    if opts.smooth:
        fl = smooth_labels(fl, trimesh.Trimesh(V, F, process=False).face_adjacency); steps.append("smooth_labels")
    if opts.min_faces:
        small = [c for c in range(1, NUM_CLASSES) if 0 < (fl == c).sum() < opts.min_faces]
        for c in small: fl[fl == c] = 0
        steps.append(f"min_faces<{opts.min_faces}")
    if opts.swap:
        x, y = fdi_to_class(opts.swap[0], jaw), fdi_to_class(opts.swap[1], jaw)
        fl = np.where(fl == x, y, np.where(fl == y, x, fl)); steps.append(f"swap{tuple(opts.swap)}")

    excluded = np.zeros(len(F), bool)
    if base["applied"]:
        # faces of the original mesh that were not part of the inference input (matched by centroid)
        d, _ = cKDTree(Vi[Fi].mean(1)).query(V[F].mean(1))
        excluded = d > 1e-6

    teeth = tooth_table(V, F, fl, conf, jaw)
    summary = {
        "model_version": model.version, "seed": model.seed,
        "segmentation_mode": getattr(model, "mode", "reference"), "jaw": jaw,
        "original_faces": int(len(F)), "faces_sha256": faces_hash(F),
        "simplified_faces": int(len(F16)), "base_removal": base, "orientation": orient,
        "options": {k: getattr(opts, k) for k in Options.__dataclass_fields__},
        "steps_applied": steps,
        "teeth_raw_16k": {class_to_fdi(c, jaw): int((raw16 == c).sum()) for c in range(1, NUM_CLASSES) if (raw16 == c).any()},
        "forward_passes": model.forward_passes - passes0, "seconds": round(time.time() - t0, 1),
    }
    return SegResult(labels=fl.astype(np.uint8), labels_raw=fl_raw.astype(np.uint8), confidence=conf.astype(np.float32),
                     excluded=excluded, teeth=teeth, summary=summary, lab16_raw=raw16, lab16=lab16, conf16=conf16)
