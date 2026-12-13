# Analysis Methods

Status: draft for approval, 2026-12-09. Legend: [F] fact, [A] assumption, [M] missing, [R] recommendation.

None of these modules exist in the notebook [F]. Everything below is a proposed method [R]. All modules run on the **original** mesh, in scanner coordinates, millimetres, using the segmentation labels from DATA_PIPELINE.md. No result is presented as clinically validated.

## 0. Common rules

### Result status (used by every module and the report)

| Status | Meaning |
|---|---|
| `measured` | Computed directly from geometry with a defined method; inputs passed their quality checks |
| `estimated` | Computed, but the method relies on an approximation that cannot be checked on this scan (e.g. interproximal surfaces not captured) |
| `low_confidence` | Computed, but an input quality check failed (e.g. segmentation confidence below threshold, too few candidate points) |
| `unavailable` | Not computable (missing neighbour tooth, missing jaw, module not run, failure) with a reason string |

Every result JSON carries: `status`, `reason`, `inputs` (job ids, model version, label variant raw/clean), `parameters`, `values`, `units`, `computed_at`, `code_version`.

### Shared quality checks

- Tooth present with ≥ 500 faces (same threshold as the notebook's whole-tooth evaluation, cell 144).
- Mean tooth confidence ≥ 0.80 → otherwise `low_confidence` [A] threshold to tune on validation scans; the notebook's per-tooth means range 0.59–0.99.
- Tooth must be one connected component after clean-up.

### Shared libraries

`trimesh` (mesh ops, proximity), `numpy/scipy` (KD-trees, splines, optimisation), `open3d` (fast ray casting via `RaycastingScene`). No other geometry dependency.

## 1. Gum-line extraction (brief feature 6)

Goal: boundary between a tooth's faces and gingiva faces.

1. For tooth label c, take mesh edges shared by one face labelled c and one labelled 0 (`trimesh.face_adjacency` + `face_adjacency_edges`).
2. Chain edges into polylines (graph of vertices; walk degree-2 vertices). Keep loops; keep the longest loop as the gum line and report other fragments.
3. Optional smoothing: Laplacian smoothing of the polyline **in a copy**, snapped back to the surface; raw polyline is kept.
4. Outputs: polyline(s) (N×3), length (mm), closed yes/no, number of fragments, mean confidence of adjacent faces.
5. Status: `measured` if one closed loop; `low_confidence` if fragmented (> 1 loop over 2 mm) or confidence low; `unavailable` if tooth missing.
6. Caveat in report: the line follows the AI label boundary, so its accuracy is the segmentation accuracy at the boundary; it is not a clinical CEJ or gingival margin.

## 2. Margin (preparation margin): two stages

Applies to the target tooth. Requires a prepared tooth for a meaningful result [M] (C-20).

### Stage 1: curvature ridge detection

1. **Input region**: target tooth faces plus a band of gum faces within 1.5 mm (geodesic approximated by mesh-edge Dijkstra) of the tooth's gum line [A] band width to tune. The margin usually lies near the gingiva.
2. **Curvature**: per-vertex principal curvatures by local quadric fitting on the 2-ring neighbourhood (numpy least squares), giving k1 ≥ k2 and principal directions. Cross-check with `trimesh.curvature.discrete_mean_curvature_measure` at radius 0.5 mm. Smooth curvature values once over the 1-ring to reduce scan noise.
3. **Strong curvature change**: candidates are vertices where |k_max| is above the 90th percentile of the region [A] and is a **local maximum along the principal direction** (non-maximum suppression: compare with interpolated values at ± one edge length along that direction). This gives ridge/valley lines of a shoulder or chamfer.
4. **Filter noise**: drop candidates (a) in the occlusal third of the tooth along the provisional axis, (b) farther than 2 mm from the gum line, (c) in connected clusters shorter than 1 mm, (d) statistical outliers (distance to k nearest candidates > 3× median).
5. **Ordering**: project candidates onto the plane perpendicular to the provisional insertion axis (tooth PCA long axis or the result of §4 if already computed), sort by polar angle around the tooth centroid, and keep the candidate closest to the gum line per 5° sector.
6. **Coverage check**: if fewer than 70 % of 72 angular sectors have a candidate [A], the module fails with `margin not found` (this is the failure the dashboard prototype shows: "Failed – margin not found").

### Stage 2: spline fitting and editing

1. Fit a closed periodic cubic B-spline through ordered candidates: `scipy.interpolate.splprep(per=1, s=smoothing)`, smoothing chosen so the mean distance from candidates to the curve stays ≤ 0.05 mm [A].
2. Reduce to N control points (default 24) for editing; sample the curve at 0.1 mm steps.
3. Snap samples to the surface (`trimesh.proximity.closest_point`).
4. **Validation**: closed; no self-intersection in the axis-perpendicular projection; every sample within 0.05 mm of the surface; mean deviation from Stage 1 candidates reported. The prototype's "Mean deviation 0.18 mm (target ≤ 0.25 mm)" is read as this metric [A]; target is a parameter.
5. **User editing** (frontend): drag a control point; the browser raycasts onto the tooth mesh so points stay on the surface; Undo stack in the client. On save, the backend re-fits, re-validates, stores a new `design` version with `margin_key`, and writes an audit entry `Margin edited (n points)`.
6. **Output**: `{control_points[], samples[], closed, length_mm, mean_deviation_mm, max_deviation_mm, edited_by_user}` in scanner coordinates, ready for later crown-design steps.
7. Status: `measured` (auto, passed checks), `estimated` (user edited; deviation then measured against the edited curve), `low_confidence` (coverage 70–85 %, or tooth not prepared [A] detected by low curvature contrast), `unavailable` (failed).

## 3. Mesial and distal contact analysis (features 7, 8)

1. **Neighbour identification by FDI**: for tooth `q n` (quadrant q, position n):
   - mesial neighbour: `q (n−1)` if n > 1; if n = 1, the other central incisor of the same jaw (11↔21, 31↔41).
   - distal neighbour: `q (n+1)` if n < 8.
   - If the neighbour is absent from the segmentation → `unavailable` with reason "no neighbour tooth segmented". A gap is never "bridged" to the next present tooth automatically [R], because the notebook's evaluation shows mislabelling is concentrated in scans with missing teeth (cell 150).
2. **Surfaces**: sample the target tooth (all faces of label c) with area-weighted points (0.05 mm spacing, Poisson disk), same for the neighbour.
3. **Distance**: KD-tree nearest neighbour both ways, then exact point-to-mesh distance with `trimesh.proximity.closest_point` for the closest 1 % pairs. Report: minimum gap (mm), location (midpoint), area of target surface within the contact tolerance (default 0.05 mm, "sample value", see C-05), and a per-vertex distance field for the colour map.
4. **Overlap / penetration**: scans are open surfaces, so a signed distance is not reliable; if the nearest-surface normals face each other with negative dot product and distance < 0.01 mm, report `contact or overlap (cannot separate on open scan)`.
5. Status: `estimated` by default, because intraoral scans rarely capture the interproximal contact area and the label boundary there is uncertain; `low_confidence` when either tooth fails the quality checks.

## 4. Insertion direction (feature 9)

Goal: candidate path of insertion for the target tooth that minimises undercut.

1. **Region**: target tooth surface between the margin (if available) or gum line and the occlusal end.
2. **Initial axis**: occlusal direction of the arch: normal of a plane fitted to all tooth centroids, oriented toward the cusps (sign chosen so most tooth-face normals have a positive dot product). Also compute the tooth's PCA long axis.
3. **Objective** for unit direction d: `U(d) = undercut area(d)` (see §5, area of faces shadowed along d) + `λ · angle(d, initial axis)` with small λ to break ties [A] λ = 0.01 mm²/degree.
4. **Search**: Fibonacci sampling of directions within 30° of the initial axis (≈ 500 samples), take the best 5, refine each with Nelder–Mead on (θ, φ). Ray casting uses an Open3D `RaycastingScene`.
5. **Output**: unit vector (scanner coordinates), angle to initial axis, angle to tooth long axis, residual undercut area (mm²), and the search grid (for a heat map). The UI draws it as the arrow in step 2 ("Insertion direction: least undercut (arrow)").
6. Status: `estimated` (a geometric optimum, not a clinical decision); `low_confidence` if the margin was unavailable and the gum line was used.

## 5. Undercut analysis (feature 10)

For a chosen direction d (from §4, or user-adjusted in the viewer):

1. **Shadow test**: for each vertex in the region, cast a ray from the vertex (offset 0.01 mm along the normal) in direction +d. If it hits the same tooth, the vertex is in undercut.
2. **Depth**: project all region vertices onto the plane ⟂ d. For an undercut vertex, depth = horizontal distance from its projection to the outline (2D boundary) of the projected non-undercut surface above it, i.e. how far the surface retreats under the height of contour. The outline is the boundary of the projected non-undercut faces (rasterised on a 0.02 mm grid, then traced); the distance is a plain numpy point-to-polyline distance, so no extra library is needed. [A] The exact method is validated on synthetic shapes before it is used on scans.
3. **Outputs**: per-vertex depth array (mm, 0 for non-undercut), undercut area (mm²), max depth, survey line (height-of-contour polyline). Visualised with the workspace Color map.
4. Status: `measured` on synthetic tests with known answers; on scans `estimated`.

## 6. AI-assisted report (feature 11)

Decided 2026-12-09: the report uses a language model for the readable text (DECISIONS.md #7). Measurements still come only from stored results.

**Pipeline (ReportGenerator)**
1. **Facts sheet**: build one JSON from the stored results: case, scan metadata, model card (DilatedToothSegNet epoch 35 / step 21104, test baseline from notebook cell 149, limitations), segmentation summary (teeth, confidences, clean-up steps), every analysis module with `value`, `unit`, `status`, `reason`. Each fact gets an id (`F12`).
2. **LLM drafting**: the model receives only the facts sheet (no mesh, no patient identifiers) and a fixed instruction: write short sections (summary, segmentation, margin, contacts, insertion and undercut, limitations); use only facts given; cite the fact id after every number; keep each value's status word next to it; say "unavailable" with the reason when a value is missing; no diagnosis, no treatment advice, no clinical-validity claims. Output is structured JSON (section → paragraphs), not free HTML.
3. **Guardrail check (deterministic)**: every number in the text must match a cited fact (same value and unit, after rounding); every cited id must exist; every `low_confidence` or `unavailable` fact that the text mentions must carry its status word; a banned-phrase list (e.g. "clinically validated", "diagnos", "recommend treatment") must not appear. On failure: one retry with the error list; if it fails again, fall back to the deterministic template for that section and mark it "template text".
4. **Rendering**: HTML page with the LLM text, the full facts table (always shown, so every value is visible with its status badge), viewer snapshots, and the fixed disclaimer "Research prototype. Not a medical device. Results are not clinically validated. Text drafted with AI assistance from the measured values below." JSON export contains facts, text and guardrail log. PDF via the browser's print dialog.
5. **Audit and reproducibility**: store prompt version, model name, temperature (0), facts sheet hash, raw LLM output and guardrail result with the report job.

**Provider** [deferred by the user on 2026-12-09; build with the template writer and an empty LLM slot]: the stack names no LLM. Options: a hosted API (only the facts sheet leaves the server; needs an API key and internet access from the worker) or a local open model (no data leaves, but a much larger worker and weaker text). The provider sits behind one small interface (`ReportWriter.draft(facts) -> sections`) so it can be swapped; the deterministic template is always available as a fallback and for tests.

## 7. Validation of methods

- Synthetic meshes with known answers: cylinder with a known shoulder (margin), two boxes at a known gap (contacts), a sphere-capped cylinder tilted by a known angle (insertion), a cone with known undercut depth (undercut).
- Determinism: same input → identical result JSON (with fixed seeds).
- Sensitivity: report how results change with raw vs cleaned labels.
- On real scans: qualitative review by your team; no accuracy claims beyond what was measured.

## 8. Changes made while building and testing (2026-12-10)

Found on the first real scan (scan 1 lower, tooth 36) and on synthetic tests; each is recorded in DECISIONS.md.

- **Gum line (§1)**: in a full arch a tooth touches its neighbours, so tooth–gum edges alone form two open arcs and never one closed loop. The module now chains the tooth's whole outline (tooth vs any other label), flags each point as gum or interproximal, reports `length_mm` for the gum part and `outline_length_mm` for the loop, and is `measured` when the outline is one closed loop. On scan 1 lower, tooth 36: outline closed, gum part 49.3 mm, status measured.
- **Quality check "one connected component" (§0)**: label transfer to the full-resolution mesh leaves tiny islands; a piece now counts only if it holds ≥ 2 % of the tooth's faces [A].
- **Contacts (§3)**: an intraoral scan is one surface, so neighbouring teeth are usually joined along a label boundary and the gap reads 0. The module now reports `shared_boundary_mm` and sets `low_confidence` with the reason "the real interproximal gap cannot be measured on this scan" when the teeth are joined. On scan 1 lower, tooth 36 is joined to 35 (9.6 mm) and 37 (12.5 mm).
- **Margin ridges (§2 stage 1)**: only convex ridges are candidates (concave valleys like the gingival crease are excluded). On a natural (unprepared) tooth the module correctly returns "margin not found".
- **Ray casting**: Embree through trimesh; Open3D only as a fallback.
- **Margin on the prepared-tooth scan (2026-12-10)**: `Prepared tooth/restoration_lower.stl`, tooth 46 (the prepared stump; segmented as 46 with confidence 0.90). Changes after looking at its curvature map (`screenshots/margin_prepared_46_curvature.png`): curvature is fitted on a fixed 0.6 mm neighbourhood (the 2-ring is noise on 0.17 mm meshes), smoothed 3 times; the threshold is the 75th percentile *within the search zone* (≤ 2 mm from the gum line, below the occlusal third, ≥ 0.6 mm from the band's cut edge); strict non-maximum suppression is off and each 5° sector takes its strongest candidate. Result: candidate coverage 25 % → **"margin not found"**. The map shows why: on this scan the base of the preparation is a concave groove against the gum, and no continuous convex finish line stands out. The synthetic shoulder test still passes. Next steps (not done): tune on more prepared scans with a known margin, consider the groove (concave) as the margin cue for subgingival preparations, or let the user place the margin from the gum line as a starting curve.
- **Fallback when detection fails (2026-12-10, chosen by the user on the decision card)**: instead of only failing, the margin module proposes a starting margin on the gum line (one point per 5° sector, spline-fitted, 24 editable control points), status `low_confidence`, reason "margin not found by curvature detection …; starting curve placed on the gum line for the technician to edit", `values.source = "gum_line"`. Insertion then counts as "region bounded by the gum line" (low confidence). Switch off with `dental_ai.analysis.margin.FALLBACK = "none"` to get the prototype's "Failed – margin not found". On the prepared scan (tooth 46) this gives a closed 33.6 mm starting margin.
