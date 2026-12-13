"""Epoch 35 checkpoint loading and verification (DATA_PIPELINE.md section 2)."""
import hashlib
from dataclasses import dataclass

import torch

from . import _vendor  # noqa: F401
from models.dilated_tooth_seg_network import DilatedToothSegmentationNetwork  # vendored

EXPECTED_EPOCH = 35
EXPECTED_GLOBAL_STEP = 21104
EXPECTED_SHA256 = "b3f4d155b2d018a230345bf72dda191eca99ff1a70f414ecb65ec5f7c5e576de"


class CheckpointError(RuntimeError):
    pass


@dataclass
class LoadedModel:
    net: DilatedToothSegmentationNetwork
    device: str
    epoch: int
    global_step: int
    sha256: str

    @property
    def version(self) -> str:
        return f"DilatedToothSegNet poc14 e{self.epoch} s{self.global_step} sha256:{self.sha256[:12]}"


def sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_checkpoint(path: str, device: str | None = None, expected_sha256: str | None = EXPECTED_SHA256) -> LoadedModel:
    """Loads the bare network from the Lightning checkpoint (state_dict, 'model.' prefix stripped).

    Refuses any checkpoint that is not epoch 35 / global step 21104, and (by default) any file
    whose SHA-256 differs from the one received on 2026-12-09.
    """
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    digest = sha256_of(path)
    if expected_sha256 and digest != expected_sha256:
        raise CheckpointError(f"checkpoint SHA-256 {digest} does not match the approved epoch 35 file")
    ck = torch.load(path, map_location="cpu", weights_only=False)
    if ck.get("epoch") != EXPECTED_EPOCH or ck.get("global_step") != EXPECTED_GLOBAL_STEP:
        raise CheckpointError(
            f"wrong checkpoint: epoch {ck.get('epoch')} step {ck.get('global_step')}, "
            f"expected epoch {EXPECTED_EPOCH} step {EXPECTED_GLOBAL_STEP}")
    sd = {k[len("model."):]: v for k, v in ck["state_dict"].items() if k.startswith("model.")}
    net = DilatedToothSegmentationNetwork(num_classes=17, feature_dim=24)
    net.load_state_dict(sd, strict=True)
    net.to(device).eval()
    return LoadedModel(net=net, device=device, epoch=ck["epoch"], global_step=ck["global_step"], sha256=digest)
