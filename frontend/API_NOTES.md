# Frontend → backend notes (2026-12-09)

What the frontend needs from the API beyond `docs/API_SPECIFICATION.md` §1–§11. The frontend already reads the as-built shapes of §11; these are open points, not changes made to the backend.

| # | Endpoint | What the frontend expects | Why |
|---|---|---|---|
| N1 | `GET /cases/{id}/segmentation` `urls.mesh` | The original uploaded file (STL/PLY/OBJ) or any mesh with **the same face order** as `labels.u8` | Labels are applied per face index; a decimated or re-ordered GLB would mis-colour |
| N2 | `GET /cases/{id}` `scans[].download_url` | A presigned link to the original file, also while segmentation runs | The viewer shows the plain scan before labels exist |
| N3 | Target confirmation | Step 2 opens when `Case.target_confirmed` is true, or (fallback used now) when any analysis job exists for the case | §11 has no explicit flag; if analysis is auto-run after a matched target, steps open without a click (acceptable) |
| N4 | `undercut.values` | `depth_field_url` = float32 per original face of the target scan (NaN off the tooth), plus `scan_id` | Colour map on step 2 |
| N5 | `insertion.values.origin` | `[x,y,z]` anchor for the arrow (e.g. above the tooth centroid along the direction) | Arrow placement |
| N6 | `margin.values.control_points`, `gumline.values.loops[].points` | Points inline as `[[x,y,z], …]` (spec shows `*_url`) | Small arrays; avoids extra requests. If only URLs are provided, the frontend needs a JSON `[[x,y,z]…]` body there |
| N7 | `contacts.values.{mesial,distal}.location` | `[x,y,z]` of the closest pair | Contact markers in the viewer |
| N8 | Report | `report.values.json_url` → JSON `{case_number, target_fdi, created_at, model_version, writer, sections:[{title, paragraphs[], source:"llm"|"template"}], facts:[{id,label,value,unit,status,reason}], disclaimer}` | S13 renders that JSON; print = browser print |
| N9 | `PUT /platform/material-rules` | Body `{rules: MaterialRule[]}` (stub 501 is fine) | |
| N10 | `GET /review/{token}` | `{case_id, case_number, target_fdi, status:"pending"|"approved", comments:[{text,at}]}` (seeded read) | S11 loads the case through it |
| N11 | Exports | Items `tooth_stl:<fdi>`, `all_teeth_stl`, `labelled_ply`, `analysis_json`, `report_html`; `crown_stl` → 501 | As in §8 |

Status 2026-12-10: the backend thread reports N1–N11 handled (target_confirmed added, label-compatible seg/mesh.stl, inline points, report JSON shape). Margin save returns {design_id, version, parent_id, margin, jobs}; http.ts reads `.margin`.
