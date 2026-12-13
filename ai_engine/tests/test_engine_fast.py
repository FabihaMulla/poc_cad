"""Fast AI-engine tests (no full forward pass). Run: pytest ai_engine/tests"""
import os
import sys

import numpy as np
import pytest
import torch
import trimesh

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dental_ai import fdi  # noqa: E402
from dental_ai.checkpoint import CheckpointError, load_checkpoint  # noqa: E402
from dental_ai.postprocess import postprocess  # noqa: E402

CKPT = os.environ.get("DENTAL_CKPT", "/mnt/project-files/epoch=35-step=21104.ckpt")

UPPER = [18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28]
LOWER = [38, 37, 36, 35, 34, 33, 32, 31, 41, 42, 43, 44, 45, 46, 47, 48]


def test_fdi_mapping_matches_notebook_table():
    assert [fdi.class_to_fdi(c, "upper") for c in range(1, 17)] == UPPER
    assert [fdi.class_to_fdi(c, "lower") for c in range(1, 17)] == LOWER
    for jaw, table in (("upper", UPPER), ("lower", LOWER)):
        for c, f in enumerate(table, start=1):
            assert fdi.fdi_to_class(f, jaw) == c


def test_fdi_mapping_matches_upstream_training_tables():
    from dental_ai import _vendor  # noqa: F401
    from utils.teeth_numbering import fdi_to_label
    codes = np.array(UPPER + LOWER)
    labels = fdi_to_label(codes)
    for f, c in zip(codes, labels):
        assert fdi.class_to_fdi(int(c), fdi.jaw_of_fdi(int(f))) == f


def test_neighbours():
    assert fdi.neighbours(36) == {"mesial": 35, "distal": 37}
    assert fdi.neighbours(11) == {"mesial": 21, "distal": 12}
    assert fdi.neighbours(41) == {"mesial": 31, "distal": 42}
    assert fdi.neighbours(48)["distal"] is None


def test_feature_tensor_and_pos_are_separate_and_consistent():
    from dental_ai import _vendor  # noqa: F401
    from dataset.mesh_dataset import process_mesh
    from dataset.preprocessing import PreTransform
    mesh = trimesh.creation.icosphere(subdivisions=3, radius=10.0)
    pos, x, _ = PreTransform(classes=17)(process_mesh(mesh, torch.zeros(len(mesh.faces)).long()))
    assert x.shape == (len(mesh.faces), 24)
    assert pos.shape == (len(mesh.faces), 3)
    assert torch.equal(pos, x[:, 9:12])      # pos is the normalised centroid, already inside x
    assert float(pos.min()) >= 0 and float(pos.max()) <= 1


@pytest.mark.skipif(not os.path.exists(CKPT), reason="checkpoint not available")
def test_checkpoint_is_epoch35_and_loads_strictly():
    m = load_checkpoint(CKPT, device="cpu")
    assert (m.epoch, m.global_step) == (35, 21104)
    assert sum(v.numel() for v in m.net.state_dict().values()) == 3942037  # params + buffers, as in the file


@pytest.mark.skipif(not os.path.exists(CKPT), reason="checkpoint not available")
def test_checkpoint_with_other_hash_is_refused():
    with pytest.raises(CheckpointError):
        load_checkpoint(CKPT, device="cpu", expected_sha256="0" * 64)


def test_postprocess_relabels_small_island():
    # Two separate boxes (12 faces each). Box A is all class 5. Box B is class 3 with one face of class 5.
    # The single face is a smaller piece of class 5, so it takes its neighbours' label (3).
    a = trimesh.creation.box()
    b = trimesh.creation.box(); b.apply_translation([5, 0, 0])
    mesh = trimesh.util.concatenate([a, b])
    lab = np.r_[np.full(12, 5), np.full(12, 3)]
    lab[12] = 5
    out = postprocess(lab, mesh.face_adjacency)
    assert (out[:12] == 5).all() and (out[12:] == 3).all()


# ---- SEGMENTATION_MODE=fast (docs/DECISIONS.md 2026-12-10) ----

def test_fast_fps_matches_vendored_fps_bit_for_bit():
    from dental_ai import _vendor  # noqa: F401
    import models.layer as layer
    from dental_ai.fast_cpu import fps_fast
    g = torch.Generator().manual_seed(1)
    for n in (200, 900):
        xyz = torch.rand(500, n, 3, generator=g)
        torch.manual_seed(0); a = layer.fps(xyz, 32)
        torch.manual_seed(0); b = fps_fast(xyz, 32)
        assert torch.equal(a, b)


def test_flush_denormal_weights_only_touches_denormals():
    from dental_ai.fast_cpu import flush_denormal_weights
    lin = torch.nn.Linear(4, 1, bias=False)
    with torch.no_grad():
        lin.weight.copy_(torch.tensor([[1e-40, -1e-39, 0.5, 1e-30]]))
    assert flush_denormal_weights(lin) == 2
    assert lin.weight.tolist() == [[0.0, 0.0, 0.5, pytest.approx(1e-30)]]


def test_unknown_segmentation_mode_is_refused():
    from dental_ai.segmentation import DilatedToothSegNet
    with pytest.raises(ValueError):
        DilatedToothSegNet(model=None, mode="turbo")
