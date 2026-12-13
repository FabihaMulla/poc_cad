"""SEGMENTATION_MODE=fast: CPU speed-ups for one DilatedToothSegNet forward pass (decided 2026-12-10).

Reference mode (the default) does not import or call anything here. Fast mode changes only how the
same epoch 35 network is computed, never its inputs, the 16,000-face mesh or the orientation search:

1. Denormal weights flushed to zero. The epoch 35 checkpoint holds about 1.1 million float32 weights
   below 1.2e-38 (denormals: training pushed them towards zero). x86 CPUs compute with denormals
   roughly 100x slower, which made four 1x1 convolutions take ~20 s of a ~43 s pass. A GPU already
   treats them as zero. Their contribution to any output is below 1e-35, so labels do not change.
   Denormal activations are flushed too (torch.set_flush_denormal), only while a fast pass runs.
2. Furthest point sampling (the vendored pure-PyTorch fallback, ~13 s of a pass after step 1) rewritten
   to stream through memory: coordinates in three contiguous planes, reused buffers, torch.minimum
   instead of a masked write. Same arithmetic in the same order and the same seeded torch.randint start
   point, so the sampled points are identical.

Both are applied to one model instance (its own copy of the weights); the vendored code is unchanged.
"""
import os
import types

import torch

from . import _vendor  # noqa: F401
from models.layer import DilatedEdgeGraphConvBlock, batched_index_select, get_graph_feature  # vendored

MODES = ("reference", "fast")


def flush_denormal_weights(net: torch.nn.Module) -> int:
    """Sets every float parameter/buffer with 0 < |w| < float32 tiny to 0. Returns how many were changed."""
    tiny = torch.finfo(torch.float32).tiny
    n = 0
    with torch.no_grad():
        for t in list(net.parameters()) + list(net.buffers()):
            if t.is_floating_point():
                m = (t != 0) & (t.abs() < tiny)
                n += int(m.sum())
                t[m] = 0
    return n


def fps_fast(xyz: torch.Tensor, npoint: int) -> torch.Tensor:
    """Same result as the vendored fallback fps() for the same RNG state (bit for bit, checked on real scans).

    Differences are memory layout only: x, y, z are stored as three contiguous planes, the squared distance
    is summed in the same order ((dx*dx + dy*dy) + dz*dz) into reused buffers, and the running minimum uses
    torch.minimum instead of a masked write. The random start point is the same torch.randint call.
    """
    device = xyz.device
    B, N, _ = xyz.shape
    p = xyz.permute(2, 0, 1).contiguous()                               # (3, B, N)
    centroids = torch.empty(B, npoint, dtype=torch.long, device=device)
    distance = torch.full((B, N), 1e10, device=device)
    farthest = torch.randint(0, N, (B,), dtype=torch.long).to(device)   # same draw as the reference
    batch_indices = torch.arange(B, dtype=torch.long, device=device)
    dist = torch.empty(B, N, device=device)
    tmp = torch.empty(B, N, device=device)
    for i in range(npoint):
        centroids[:, i] = farthest
        c = p[:, batch_indices, farthest].unsqueeze(-1)                 # (3, B, 1)
        torch.sub(p[0], c[0], out=tmp); torch.mul(tmp, tmp, out=dist)
        torch.sub(p[1], c[1], out=tmp); tmp.mul_(tmp); dist.add_(tmp)
        torch.sub(p[2], c[2], out=tmp); tmp.mul_(tmp); dist.add_(tmp)
        torch.minimum(distance, dist, out=distance)
        farthest = torch.max(distance, -1)[1]
    return centroids


def _dilated_forward(self, x, pos, cd=None):
    """DilatedEdgeGraphConvBlock.forward with fps_fast (otherwise the vendored code line for line)."""
    x_t = x.transpose(2, 1)
    B, N, C = x.shape
    if cd is None:
        cd = torch.cdist(pos, pos, p=2)
    dilation_k = min(self.dilation_k, N)
    idx_l = torch.topk(cd, dilation_k, largest=False)[1].reshape(B * N, -1)
    idx_fps = fps_fast(pos.reshape(B * N, -1)[idx_l], self.k).long()
    idx_fps = batched_index_select(idx_l, 1, idx_fps).reshape(B, N, -1)
    out, idx = get_graph_feature(x_t, edge_function=self.edge_function, k=self.k, idx=idx_fps)
    out = self.conv(out)
    out = out.max(dim=-1, keepdim=False)[0]
    out = out.transpose(2, 1)
    return out, idx


def use_all_cores() -> int:
    """Fast mode uses every logical CPU the container sees (PyTorch's default is the physical cores).
    TORCH_NUM_THREADS overrides it. A different thread count can change float rounding in the last bit,
    so re-check parity (scripts/parity_check.py) on a new machine."""
    n = int(os.environ.get("TORCH_NUM_THREADS") or os.cpu_count() or 1)
    torch.set_num_threads(n)
    return n


def apply_fast_mode(net: torch.nn.Module) -> dict:
    """Mutates this network instance only. Returns what was changed, for the run summary."""
    threads = use_all_cores()
    flushed = flush_denormal_weights(net)
    patched = 0
    for m in net.modules():
        if isinstance(m, DilatedEdgeGraphConvBlock):
            m.forward = types.MethodType(_dilated_forward, m)
            patched += 1
    return {"denormal_weights_zeroed": flushed, "fps_blocks_patched": patched, "torch_threads": threads}


class flush_denormals:
    """Context manager: flush denormal activations to zero during a fast pass, then restore."""

    def __enter__(self):
        self.prev = torch.set_flush_denormal(True)
        return self

    def __exit__(self, *exc):
        torch.set_flush_denormal(False)
        return False
