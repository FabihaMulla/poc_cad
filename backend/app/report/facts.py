"""Facts sheet: every value the report may mention, each with an id (F1, F2, ...), unit and status.
Built only from stored results; no mesh and no patient identifiers."""
import hashlib
import json

MODEL_CARD = {
    "name": "DilatedToothSegNet (epoch 35, global step 21104)",
    "baseline": [  # notebook cell 149: raw predictions, 16,000-face meshes, 240 Teeth3DS test scans
        ("Test accuracy (240 test scans)", 0.9422, None),
        ("Test mIoU", 0.7924, None),
        ("Test Dice (pooled)", 0.8639, None),
        ("Test Dice (mean per scan)", 0.9160, None),
        ("Test scans with a wrongly numbered tooth", 30, "of 240"),
    ],
    "limitations": [
        "Trained and tested on Teeth3DS natural dentitions; prepared teeth were not in the training data.",
        "All 30 test scans with a wrongly numbered tooth had missing teeth; check numbering when teeth are missing.",
        "Research prototype; results are not clinically validated.",
    ],
}


class Facts:
    def __init__(self):
        self.items: list[dict] = []

    def add(self, group: str, label: str, value, unit: str | None = None, status: str = "measured",
            reason: str | None = None, key: str | None = None) -> str:
        fid = f"F{len(self.items) + 1}"
        self.items.append({"id": fid, "group": group, "label": label, "value": value, "unit": unit,
                           "status": status, "reason": reason, "key": key})
        return fid

    def by_key(self, key: str) -> dict | None:
        return next((f for f in self.items if f["key"] == key), None)

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(self.items, sort_keys=True, default=str).encode()).hexdigest()


def build(case: dict, segmentation: dict | None, modules: dict[str, dict | None]) -> Facts:
    """case: {case_number, target_fdi, material, shade, restoration, scans:[{jaw, metadata}]};
    segmentation: summary.json of the target jaw; modules: result.json per module (or None)."""
    f = Facts()
    f.add("case", "Case number", case["case_number"], key="case.number")
    f.add("case", "Target tooth (FDI)", case["target_fdi"], key="case.target_fdi")
    f.add("case", "Material", case["material"], key="case.material")
    f.add("case", "Shade", case["shade"], key="case.shade")
    for s in case.get("scans", []):
        m = s.get("metadata") or {}
        if m:
            f.add("scan", f"{s['jaw'].capitalize()} scan triangles", m.get("faces"), key=f"scan.{s['jaw']}.faces")
            f.add("scan", f"{s['jaw'].capitalize()} scan units check", m.get("units_check"),
                  key=f"scan.{s['jaw']}.units")
    f.add("model", "Segmentation model", MODEL_CARD["name"], key="model.name")
    for label, value, unit in MODEL_CARD["baseline"]:
        f.add("model", label, value, unit, key=f"model.{label}")
    if segmentation:
        teeth = segmentation.get("teeth", [])
        f.add("segmentation", "Teeth segmented in the target jaw", len(teeth), key="seg.teeth_count")
        f.add("segmentation", "Orientation confidence", segmentation.get("orientation", {}).get("confidence"),
              key="seg.orientation_conf")
        f.add("segmentation", "Clean-up steps applied", ", ".join(segmentation.get("steps_applied", [])) or "none",
              key="seg.steps")
        t = next((t for t in teeth if t["fdi"] == case["target_fdi"]), None)
        if t:
            f.add("segmentation", f"Tooth {t['fdi']} mean confidence", t["confidence"], None, t["status"],
                  None if t["status"] == "measured" else "below the 0.80 confidence threshold",
                  key="seg.target_conf")
            f.add("segmentation", f"Tooth {t['fdi']} faces", t["face_count"], key="seg.target_faces")
        else:
            f.add("segmentation", f"Tooth {case['target_fdi']}", "not found", None, "unavailable",
                  "the model did not label this tooth", key="seg.target_conf")
    _modules(f, modules)
    return f


def _st(r):
    return (r or {}).get("status", "unavailable"), (r or {}).get("reason") or (None if r else "module not run")


def _modules(f: Facts, mods: dict):
    g = mods.get("gumline")
    s, why = _st(g)
    if s == "unavailable":
        f.add("gumline", "Gum line", "unavailable", None, s, why, key="gum.length")
    else:
        v = g["values"]
        f.add("gumline", "Gum line length", v["length_mm"], "mm", s, why, key="gum.length")
        f.add("gumline", "Gum line closed", "yes" if v["closed"] else "no", None, s, key="gum.closed")
    m = mods.get("margin")
    s, why = _st(m)
    if s == "unavailable":
        f.add("margin", "Margin", "unavailable", None, s, why, key="margin.length")
    else:
        v = m["values"]
        f.add("margin", "Margin length", v["length_mm"], "mm", s, why, key="margin.length")
        f.add("margin", "Margin mean deviation", v["mean_deviation_mm"], "mm", s, why, key="margin.mean_dev")
        f.add("margin", "Margin max deviation", v["max_deviation_mm"], "mm", s, why, key="margin.max_dev")
        if "coverage" in v:
            f.add("margin", "Margin candidate coverage", round(v["coverage"] * 100), "%", s, why,
                  key="margin.coverage")
        f.add("margin", "Margin edited by the user", "yes" if v.get("edited_by_user") else "no", None, s,
              key="margin.edited")
    c = mods.get("contacts")
    for side in ("mesial", "distal"):
        sv = ((c or {}).get("values") or {}).get(side)
        if not sv:
            s, why = _st(c)
            f.add("contacts", f"{side.capitalize()} contact", "unavailable", None, "unavailable",
                  why or "module not run", key=f"contact.{side}.gap")
        elif sv["status"] == "unavailable":
            f.add("contacts", f"{side.capitalize()} contact", "unavailable", None, "unavailable", sv["reason"],
                  key=f"contact.{side}.gap")
        else:
            f.add("contacts", f"{side.capitalize()} neighbour (FDI)", sv["neighbour_fdi"], None, sv["status"],
                  key=f"contact.{side}.fdi")
            f.add("contacts", f"{side.capitalize()} minimum gap", sv["min_gap_mm"], "mm", sv["status"], sv["reason"],
                  key=f"contact.{side}.gap")
            f.add("contacts", f"{side.capitalize()} area within {sv['tolerance_mm']} mm",
                  sv["area_within_tolerance_mm2"], "mm²", sv["status"], key=f"contact.{side}.area")
    i = mods.get("insertion")
    s, why = _st(i)
    if s == "unavailable":
        f.add("insertion", "Insertion direction", "unavailable", None, s, why, key="ins.angle")
    else:
        v = i["values"]
        f.add("insertion", "Insertion direction angle to occlusal axis", v["angle_to_occlusal_axis_deg"], "°", s,
              why, key="ins.angle")
        f.add("insertion", "Insertion direction angle to tooth long axis", v["angle_to_long_axis_deg"], "°", s,
              key="ins.long")
        f.add("insertion", "Residual undercut area along that direction", v["residual_undercut_area_mm2"], "mm²",
              s, key="ins.residual")
    u = mods.get("undercut")
    s, why = _st(u)
    if s == "unavailable":
        f.add("undercut", "Undercut", "unavailable", None, s, why, key="uc.area")
    else:
        v = u["values"]
        f.add("undercut", "Undercut area", v["area_mm2"], "mm²", s, why, key="uc.area")
        f.add("undercut", "Undercut maximum depth", v["max_depth_mm"], "mm", s, key="uc.depth")
