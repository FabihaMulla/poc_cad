"""Geometry analysis modules (docs/ANALYSIS_METHODS.md). None of these exist in the notebook.

All modules work on the ORIGINAL scan mesh (scanner coordinates, millimetres) and per-face labels from the
segmentation. They never import torch, so the API image can run margin refits without the model.
Every module returns a result dict: {status, reason, inputs, parameters, values, units, computed_at, code_version}.
"""
