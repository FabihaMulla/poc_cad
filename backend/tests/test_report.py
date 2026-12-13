"""Report: facts sheet, template passes its own guardrails, LLM slot with guardrails, retry and fallback."""
import json

from app.report import facts as facts_mod
from app.report import generate, guardrails, writer

CASE = {"case_number": 1042, "target_fdi": 36, "material": "zirconia", "shade": "A1", "restoration": "single_crown",
        "scans": [{"jaw": "lower", "metadata": {"faces": 170000, "units_check": "ok"}}]}
SEG = {"teeth": [{"fdi": 36, "confidence": 0.91, "status": "measured", "face_count": 9000}],
       "orientation": {"confidence": 0.964}, "steps_applied": ["connected_component_cleanup", "min_faces<100"]}
MODS = {"gumline": {"status": "measured", "values": {"length_mm": 31.2, "closed": True}},
        "margin": {"status": "unavailable", "reason": "margin not found (candidate coverage 41%, need 70%)"},
        "contacts": {"status": "estimated", "values": {
            "mesial": {"status": "estimated", "neighbour_fdi": 35, "min_gap_mm": 0.04, "tolerance_mm": 0.05,
                       "area_within_tolerance_mm2": 1.2, "reason": "open scan"},
            "distal": {"status": "unavailable", "reason": "no neighbour tooth segmented (37)"}}},
        "insertion": {"status": "low_confidence", "reason": "margin unavailable", "values": {
            "angle_to_occlusal_axis_deg": 6.2, "angle_to_long_axis_deg": 4.1, "residual_undercut_area_mm2": 0.8}},
        "undercut": None}


def sheet():
    return facts_mod.build(CASE, SEG, MODS).items


def test_template_passes_guardrails_and_marks_statuses():
    f = sheet()
    by_id = {x["id"]: x for x in f}
    secs = writer.TemplateWriter().draft(f)
    assert guardrails.check_sections(secs, by_id) == {}
    text = " ".join(" ".join(p) for p in secs.values())
    assert "unavailable" in text and "low confidence" in text and "estimated" in text


def test_guardrails_catch_unbacked_numbers_missing_status_and_banned_phrases():
    f = {x["id"]: x for x in sheet()}
    gid = next(k for k, x in f.items() if x["key"] == "gum.length")
    iid = next(k for k, x in f.items() if x["key"] == "ins.angle")
    assert guardrails.check_text(f"The gum line is 31.2 mm long [{gid}].", f) == []
    assert guardrails.check_text(f"The gum line is 33.0 mm long [{gid}].", f)
    assert guardrails.check_text(f"The insertion angle is 6.2 degrees [{iid}].", f)          # no 'low confidence'
    assert guardrails.check_text(f"The insertion angle is 6.2 degrees, low confidence [{iid}].", f) == []
    assert guardrails.check_text("This crown is clinically validated.", f)
    assert guardrails.check_text("The gum line is fine [F999].", f)


def _fake_llm(responses):
    calls = []

    def complete(system, user):
        calls.append(user)
        return responses[min(len(calls) - 1, len(responses) - 1)]
    return complete, calls


def test_llm_slot_retry_then_per_section_fallback(monkeypatch):
    f = sheet()
    gid = next(x["id"] for x in f if x["key"] == "gum.length")
    good = {s: [f"Gum line length 31.2 mm [{gid}]."] for s in writer.SECTIONS}
    bad = dict(good, margin=["The margin is 0.18 mm from the target."])
    complete, calls = _fake_llm([json.dumps({"sections": bad})])
    monkeypatch.setitem(writer.PROVIDERS, "fake", complete)
    sections, log = generate.write_sections(f, "fake")
    assert len(calls) == 2 and "failed these checks" in calls[1]      # one retry with the error list
    assert log["fallback_sections"] == ["margin"]                     # only the failing section falls back
    assert sections["summary"] == good["summary"]
    assert sections["margin"] == writer.TemplateWriter().draft(f)["margin"]


def test_llm_good_output_is_used_and_only_facts_are_sent(monkeypatch):
    f = sheet()
    gid = next(x["id"] for x in f if x["key"] == "gum.length")
    good = {s: [f"Gum line length 31.2 mm [{gid}]."] for s in writer.SECTIONS}
    complete, calls = _fake_llm([json.dumps({"sections": good})])
    monkeypatch.setitem(writer.PROVIDERS, "fake", complete)
    sections, log = generate.write_sections(f, "fake")
    assert log["fallback_sections"] == [] and log["writer"] == "llm:fake" and len(calls) == 1
    assert "170000" in calls[0] and "patient" not in calls[0].lower()
    html = generate.render_html(CASE, f, sections, log, "DilatedToothSegNet poc14 e35")
    assert "AI assistance" in html and "Not a medical device" in html
