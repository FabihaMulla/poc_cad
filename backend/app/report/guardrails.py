"""Deterministic guardrail check for report text (ANALYSIS_METHODS §6 step 3)."""
import re

BANNED = ("clinically validated", "clinically proven", "diagnos", "recommend treatment", "treatment plan",
          "we recommend", "you should", "guarantee", "fda", "ce mark", "safe for the patient")
STATUS_WORDS = {"estimated": "estimated", "low_confidence": "low confidence", "unavailable": "unavailable"}
_CITE = re.compile(r"\[(F\d+)\]")
_NUM = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w])")


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z(])", text.strip()) if s]


def _numbers_of(value) -> list[float]:
    vals = value if isinstance(value, (list, tuple)) else [value]
    out = []
    for v in vals:
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            out.append(float(v))
        elif isinstance(v, str):  # e.g. "min_faces<100" in a text fact
            out += [float(x) for x in re.findall(r"\d+(?:\.\d+)?", v)]
    return out


def _matches(token: str, candidates: list[float]) -> bool:
    n = float(token)
    dec = len(token.split(".")[1]) if "." in token else 0
    tol = 0.5 * 10 ** -dec + 1e-9
    return any(abs(n - c) <= tol for c in candidates)


def check_text(text: str, facts: dict[str, dict]) -> list[str]:
    """facts: id -> fact. Returns a list of problems (empty = passed)."""
    errors = []
    low = text.lower()
    for b in BANNED:
        if b in low:
            errors.append(f"banned phrase: '{b}'")
    for s in sentences(text):
        cited = _CITE.findall(s)
        for c in cited:
            if c not in facts:
                errors.append(f"cites unknown fact {c}: '{s}'")
        cited_facts = [facts[c] for c in cited if c in facts]
        allowed = []
        for f in cited_facts:
            allowed += _numbers_of(f["value"])
            allowed += [float(x) for x in _NUM.findall(" ".join(str(f.get(k) or "") for k in ("label", "unit", "reason")))]
        body = _CITE.sub(" ", s)
        for tok in _NUM.findall(body):
            if not _matches(tok, allowed):
                errors.append(f"number {tok} is not backed by a cited fact: '{s}'")
        sl = body.lower()
        for f in cited_facts:
            word = STATUS_WORDS.get(f["status"])
            if word and word not in sl:
                errors.append(f"{f['id']} is {f['status']} but the sentence does not say '{word}': '{s}'")
    return errors


def check_sections(sections: dict[str, list[str]], facts: dict[str, dict]) -> dict[str, list[str]]:
    return {name: errs for name, paras in sections.items() if (errs := check_text(" ".join(paras), facts))}
