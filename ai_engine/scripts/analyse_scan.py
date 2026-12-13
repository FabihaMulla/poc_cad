"""Run the analysis modules on one segmented scan (no database), e.g. on the parity run's labels.
Usage: python analyse_scan.py SCAN JAW LABELS.npz FDI OUT.json   (npz from segment_scan.py: fl, conf)"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np

from dental_ai.analysis import contacts, gumline, insertion, undercut
from dental_ai.analysis import margin as margin_mod
from dental_ai.analysis.common import Arch, long_axis, occlusal_axis
from dental_ai.io import load_scan

scan_path, jaw, npz, fdi, out = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
scan = load_scan(scan_path)
d = np.load(npz)
arch = Arch(scan.V, scan.F, d["fl"].astype(np.uint8), d["conf"].astype(np.float32), jaw)
res, t = {}, {}


def timed(name, fn):
    t0 = time.time()
    r = fn()
    t[name] = round(time.time() - t0, 1)
    return r


res["gumline"] = timed("gumline", lambda: gumline.extract(arch, fdi))
ids = (np.concatenate([l["vertex_ids"] for l in res["gumline"]["values"]["loops"]])
       if res["gumline"]["status"] != "unavailable" else None)
res["margin"], rg = timed("margin", lambda: margin_mod.detect(arch, fdi, ids))
res["contacts"] = timed("contacts", lambda: contacts.analyse(arch, fdi))
faces = arch.faces_of(fdi)
sub, vid = arch.submesh(faces)
occ = occlusal_axis(arch)
res["insertion"] = timed("insertion", lambda: insertion.find(sub, occ, long_axis(sub, occ),
                                                            used_gumline=res["margin"]["status"] == "unavailable"))
res["undercut"] = timed("undercut", lambda: undercut.analyse(sub, vid, res["insertion"]["values"]["direction"]))


def brief(r):
    v = r.get("values", {})
    keep = {k: v[k] for k in v if not isinstance(v[k], (list, dict)) or k in ("direction",)}
    for s in ("mesial", "distal"):
        if s in v:
            keep[s] = {k: v[s][k] for k in v[s] if k not in ("distance_field",)}
    return {"status": r["status"], "reason": r["reason"], **keep}


summary = {k: brief(v) for k, v in res.items()} | {"seconds": t}
json.dump(res, open(out, "w"), default=str)
print(json.dumps(summary, indent=1, default=str))
