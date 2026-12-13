"""Report job: facts sheet -> writer -> guardrails (one retry, then per-section template fallback) -> HTML + JSON."""
import html
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from ..config import get_settings
from ..domain.models import Case, Job
from ..gateways.storage import get_storage, job_result_key, scan_metadata_key, seg_key
from ..services import case_service
from . import facts as facts_mod
from . import guardrails, writer

DISCLAIMER = ("Research prototype. Not a medical device. Results are not clinically validated. "
              "Text drafted with AI assistance from the measured values below.")
DISCLAIMER_TEMPLATE = ("Research prototype. Not a medical device. Results are not clinically validated. "
                       "Text generated from a fixed template from the measured values below.")
TITLES = {"summary": "Summary", "segmentation": "Segmentation", "margin": "Gum line and margin",
          "contacts": "Mesial and distal contacts", "insertion_undercut": "Insertion direction and undercuts",
          "limitations": "Limitations"}
BADGE = {"measured": "measured", "estimated": "estimated", "low_confidence": "low confidence",
         "unavailable": "unavailable"}


def collect(db: Session, case: Case) -> tuple[dict, dict | None, dict, dict]:
    st = get_storage()
    latest = case_service.latest_by_key(list(case.jobs))
    case_d = {"case_number": case.case_number, "target_fdi": case.target_fdi, "material": case.material,
              "shade": case.shade, "restoration": case.restoration,
              "scans": [{"jaw": s.jaw, "metadata": st.get_json_or_none(scan_metadata_key(case.case_id, s.scan_id))}
                        for s in case.scans]}
    jaw = case_service.jaw_of_fdi(case.target_fdi)
    scan = next((s for s in case.scans if s.jaw == jaw), None)
    seg_job = latest.get(("segmentation", str(scan.scan_id))) if scan else None
    seg = (st.get_json_or_none(seg_key(seg_job.job_id, "summary.json"))
           if seg_job and seg_job.status == "succeeded" else None)
    mods, job_ids = {}, {}
    for m in ("gumline", "margin", "contacts", "insertion", "undercut"):
        j = latest.get((m, None))
        mods[m] = st.get_json_or_none(job_result_key(j.job_id)) if j and j.status in ("succeeded", "failed") else None
        job_ids[m] = str(j.job_id) if j else None
    if case.designs:  # an edited margin (latest design) wins over the detected one
        d = max(case.designs, key=lambda d: d.version)
        if d.margin_key:
            mods["margin"] = st.get_json_or_none(d.margin_key) or mods["margin"]
    return case_d, seg, mods, job_ids


def write_sections(facts: list[dict], provider: str) -> tuple[dict, dict]:
    by_id = {f["id"]: f for f in facts}
    template = writer.TemplateWriter().draft(facts)
    w = writer.get_writer(provider)
    log = {"writer": w.name, "prompt_version": writer.PROMPT_VERSION, "attempts": [], "fallback_sections": []}
    if isinstance(w, writer.TemplateWriter):
        log["attempts"].append({"errors": guardrails.check_sections(template, by_id)})
        return template, log
    sections, errors = None, {}
    feedback = None
    for _ in range(2):  # one retry with the error list
        try:
            sections = w.draft(facts, feedback)
            errors = guardrails.check_sections(sections, by_id)
        except Exception as e:  # provider error or unparsable output
            sections, errors = None, {"all": [f"writer error: {type(e).__name__}: {e}"]}
        log["attempts"].append({"errors": errors})
        if sections is not None and not errors:
            break
        feedback = [e for es in errors.values() for e in es]
    out = {}
    for s in writer.SECTIONS:
        if sections is None or s in errors or not sections.get(s):
            out[s] = template[s]
            log["fallback_sections"].append(s)
        else:
            out[s] = sections[s]
    log["raw_outputs"] = getattr(w, "raw_outputs", [])
    log["temperature"] = 0
    return out, log


def render_html(case_d: dict, facts: list[dict], sections: dict, log: dict, model_version: str | None) -> str:
    e = html.escape
    llm = log["writer"] != "template"
    rows = "".join(
        f"<tr><td>{e(f['id'])}</td><td>{e(f['label'])}</td><td>{e(str(f['value']))}"
        f"{(' ' + e(f['unit'])) if f.get('unit') else ''}</td>"
        f"<td><span class='b {e(f['status'])}'>{e(BADGE[f['status']])}</span></td>"
        f"<td>{e(f.get('reason') or '')}</td></tr>" for f in facts)
    body = ""
    for s in writer.SECTIONS:
        tag = " <small>(template text)</small>" if s in log.get("fallback_sections", []) else ""
        body += f"<h2>{e(TITLES[s])}{tag}</h2>" + "".join(f"<p>{e(p)}</p>" for p in sections.get(s, []))
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Analysis report, case #{case_d['case_number']}</title>
<style>body{{font-family:Inter,system-ui,sans-serif;color:#0f172a;max-width:860px;margin:32px auto;padding:0 16px}}
h1{{font-size:22px}}h2{{font-size:16px;margin-top:24px}}table{{border-collapse:collapse;width:100%;font-size:13px}}
td,th{{border-bottom:1px solid #e3e8ee;padding:6px;text-align:left;vertical-align:top}}th{{background:#f4f8fa}}
.b{{border-radius:999px;padding:2px 8px;font-size:11px}}.measured{{background:#e6f6ea;color:#1b7a3a}}
.estimated{{background:#e0f4f5;color:#0a8792}}.low_confidence{{background:#fff7e6;color:#895c12}}
.unavailable{{background:#eef0f3;color:#556}}.disc{{background:#fff7e6;border:1px solid #f5d48a;color:#895c12;
padding:10px;border-radius:8px}}small{{color:#667}}</style></head><body>
<h1>Analysis report: case #{case_d['case_number']}, tooth {case_d['target_fdi']}</h1>
<p><small>{e(now)} · model {e(model_version or 'n/a')} · writer {e(log['writer'])}</small></p>
<p class="disc">{e(DISCLAIMER if llm else DISCLAIMER_TEMPLATE)}</p>
{body}
<h2>All values</h2><table><tr><th>ID</th><th>Value</th><th></th><th>Status</th><th>Reason</th></tr>{rows}</table>
</body></html>"""


def build_and_store(db: Session, case: Case, job: Job) -> dict:
    from datetime import UTC as _UTC
    st = get_storage()
    case_d, seg, mods, job_ids = collect(db, case)
    f = facts_mod.build(case_d, seg, mods)
    sections, log = write_sections(f.items, get_settings().report_llm_provider)
    model_version = (seg or {}).get("model_version")
    llm = log["writer"] != "template"
    doc = {"case_number": case.case_number, "target_fdi": case.target_fdi,
           "created_at": datetime.now(_UTC).isoformat(timespec="seconds"), "model_version": model_version,
           "writer": log["writer"],
           "sections": [{"key": k, "title": TITLES[k], "paragraphs": sections.get(k, []),
                         "source": "llm" if llm and k not in log["fallback_sections"] else "template"}
                        for k in writer.SECTIONS],
           "facts": [{k: x[k] for k in ("id", "group", "label", "value", "unit", "status", "reason")} for x in f.items],
           "disclaimer": DISCLAIMER if llm else DISCLAIMER_TEMPLATE,
           "case": {k: v for k, v in case_d.items() if k != "scans"}, "facts_sha256": f.digest(),
           "guardrails": log, "inputs": job_ids}
    html_key, json_key = f"jobs/{job.job_id}/report.html", f"jobs/{job.job_id}/report.json"
    st.put(html_key, render_html(case_d, f.items, sections, log, model_version).encode(), "text/html; charset=utf-8")
    st.put_json(json_key, doc)
    from dental_ai.analysis.common import result  # same envelope as the other modules
    return result("measured", {"files": {"html": html_key, "json": json_key}, "writer": log["writer"],
                               "fallback_sections": log["fallback_sections"], "facts": len(f.items)},
                  None, inputs=job_ids, parameters={"prompt_version": writer.PROMPT_VERSION})
