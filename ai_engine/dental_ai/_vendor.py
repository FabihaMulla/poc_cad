"""Makes the vendored upstream package importable with its own absolute imports
(`models.`, `dataset.`, `utils.`), so the upstream files stay unmodified."""
import os
import sys

VENDOR_DIR = os.path.join(os.path.dirname(__file__), "vendor", "dilated_tooth_seg_net")
if VENDOR_DIR not in sys.path:
    sys.path.insert(0, VENDOR_DIR)
