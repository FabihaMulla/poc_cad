"""ReportWriter: draft(facts) -> {section: [paragraphs]}.

TemplateWriter is deterministic and always available. LLMReportWriter is the slot for the language model
(provider deferred on 2026-12-09): register a provider function `complete(system, user) -> str` in PROVIDERS
and set REPORT_LLM_PROVIDER. Only the facts sheet is sent; no mesh, no patient identifiers."""
import json
from collections.abc import Callable
from typing import Protocol

SECTIONS = ("summary", "segmentation", "margin", "contacts", "insertion_undercut", "limitations")
PROMPT_VERSION = "report-prompt-1"
SYSTEM_PROMPT = """You write short sections of a research report about a dental scan analysis.
Use ONLY the facts provided. After every number, cite its fact id in square brackets, e.g. "0.18 mm [F12]".
Write each value's status word next to it when the status is estimated, low confidence or unavailable.
When a value is unavailable, say "unavailable" and give the reason from the facts.
Do not diagnose, do not give treatment advice, and do not claim clinical validity.
Return JSON only: {"sections": {"summary": [..], "segmentation": [..], "margin": [..], "contacts": [..],
"insertion_undercut": [..], "limitations": [..]}} where each list holds 1 to 3 plain-text paragraphs."""


class ReportWriter(Protocol):
    name: str

    def draft(self, facts: list[dict], feedback: list[str] | None = None) -> dict[str, list[str]]: ...


def _fmt(f: dict) -> str:
    v = f["value"]
    unit = f.get("unit")
    if isinstance(v, float):
        v = f"{v:g}"
    s = f"{v}{' ' + unit if unit and unit not in ('%', '°') else (unit or '')}"
    word = {"estimated": " (estimated)", "low_confidence": " (low confidence)", "unavailable": ""}.get(f["status"], "")
    return f"{s}{word} [{f['id']}]"


class TemplateWriter:
    name = "template"

    def draft(self, facts: list[dict], feedback=None) -> dict[str, list[str]]:
        k = {f["key"]: f for f in facts if f.get("key")}

        def say(key, label=None):
            f = k.get(key)
            if f is None:
                return None
            if f["status"] == "unavailable":
                return f"{label or f['label']} is unavailable ({f['reason'] or 'no reason given'}) [{f['id']}]"
            return f"{label or f['label']}: {_fmt(f)}"

        def para(*keys):
            parts = [p for p in (say(x) for x in keys) if p]
            return ". ".join(parts) + "." if parts else None

        out = {
            "summary": [p for p in [
                f"Analysis of tooth {k['case.target_fdi']['value']} [{k['case.target_fdi']['id']}] "
                f"for case {k['case.number']['value']} [{k['case.number']['id']}].",
                para("seg.target_conf", "margin.length", "ins.angle", "uc.area")] if p],
            "segmentation": [p for p in [para("seg.teeth_count", "seg.target_conf", "seg.target_faces",
                                              "seg.orientation_conf"), para("seg.steps")] if p],
            "margin": [p for p in [para("gum.length", "gum.closed"),
                                   para("margin.length", "margin.mean_dev", "margin.max_dev", "margin.coverage",
                                        "margin.edited")] if p],
            "contacts": [p for p in [para("contact.mesial.fdi", "contact.mesial.gap", "contact.mesial.area"),
                                     para("contact.distal.fdi", "contact.distal.gap", "contact.distal.area")] if p],
            "insertion_undercut": [p for p in [para("ins.angle", "ins.long", "ins.residual"),
                                               para("uc.area", "uc.depth")] if p],
            "limitations": [
                "The segmentation model was trained on natural dentitions; prepared teeth were not in its training "
                "data. Margin, contact, insertion and undercut values are geometric estimates on an open scan "
                "surface and depend on the AI label boundaries.",
                para("model.Test Dice (mean per scan)", "model.Test scans with a wrongly numbered tooth") or "",
            ],
        }
        return {s: [p for p in out[s] if p] for s in SECTIONS}


PROVIDERS: dict[str, Callable[[str, str], str]] = {}  # name -> complete(system, user) -> text


class LLMReportWriter:
    def __init__(self, provider: str, complete: Callable[[str, str], str], model: str = ""):
        self.provider, self.complete, self.model = provider, complete, model
        self.name = f"llm:{provider}"
        self.raw_outputs: list[str] = []

    def user_prompt(self, facts: list[dict], feedback: list[str] | None) -> str:
        sheet = [{k: f[k] for k in ("id", "group", "label", "value", "unit", "status", "reason")} for f in facts]
        msg = "Facts:\n" + json.dumps(sheet, ensure_ascii=False, default=str)
        if feedback:
            msg += "\n\nYour previous draft failed these checks; fix them:\n- " + "\n- ".join(feedback[:30])
        return msg

    def draft(self, facts: list[dict], feedback=None) -> dict[str, list[str]]:
        text = self.complete(SYSTEM_PROMPT, self.user_prompt(facts, feedback))
        self.raw_outputs.append(text)
        start, end = text.find("{"), text.rfind("}")
        data = json.loads(text[start:end + 1])
        secs = data.get("sections", data)
        return {s: [str(p) for p in secs.get(s, [])] for s in SECTIONS}


def get_writer(provider: str) -> ReportWriter:
    if provider and provider in PROVIDERS:
        return LLMReportWriter(provider, PROVIDERS[provider])
    return TemplateWriter()
