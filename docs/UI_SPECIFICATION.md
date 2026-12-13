# UI Specification

Status: draft for approval, 2026-12-09. Legend: [F] fact, [A] assumption, [M] missing, [R] recommendation.

Reference: the 12 prototype images in `interface-screenshots-fullscreen/`. Goal: reproduce them closely in React + TypeScript + Three.js. The whole frontend is built; features outside the POC call stub endpoints (see API_SPECIFICATION.md §9).

## 1. Screen inventory

| # | Screen | File | Role | Route [R] | Boundary class |
|---|---|---|---|---|---|
| S1 | Dashboard & usage | lab tech 1, lab admin 1 | Technician, Admin | `/dashboard` | DashboardPage |
| S2 | New case | lab tech 2 | Technician (Admin via "+ New case") | `/cases/new` | CaseFormPage |
| S3 | Crown workspace, step 1 Segment | lab tech 3 | Technician | `/cases/:id/workspace?step=segment` | ViewerPage + CaseDetailPage |
| S4 | Workspace, step 2 Margin & insertion | lab tech 3.1 | Technician | `…?step=margin` | ViewerPage |
| S5 | Workspace, step 3 Edit crown | lab tech 3.2 | Technician | `…?step=crown` | ViewerPage (stub backend) |
| S6 | Workspace, step 4 Export | lab tech 3.3 | Technician | `…?step=export` | ExportPanel |
| S7 | Users & roles | lab admin 2 | Admin | `/admin/users` | DashboardPage.manageUsers |
| S8 | Subscription plan (test mode) | lab admin 3 | Admin | `/admin/plan` | DashboardPage.changePlan (stub) |
| S9 | Audit log | lab admin 4 | Admin | `/admin/audit` | DashboardPage.showAuditLog |
| S10 | Templates & material rules | platform admin | Platform admin | `/platform/rules` | PlatformAdminPage (stub) |
| S11 | Dentist review | Dentist link | Dentist (link) | `/review/:token` | ViewerPage (read-only, stub backend) |
| S12 | Login | none [M] | all | `/login` | LoginPage (designed in prototype style) |
| S13 | Analysis report | none [M] | Technician | `/cases/:id/report` | new view inside ExportPanel flow (C-01) |

"Crown workspace" in the sidebar with no case selected [A]: opens the most recent case, or an empty state "Open a case from the dashboard".

## 2. Navigation

```
Header: [Dental CAD] [● ROLE BADGE]                         [role switcher ▾] [avatar]
Sidebar (MENU):
  Lab Technician : Dashboard & usage | Create case | Crown workspace
  Lab Admin      : Dashboard & usage | Lab users & roles | Subscription plan | Audit log
  Platform Admin : Templates & rules
  Dentist (link) : Crown workspace
```

- Dashboard "Open" → S3 for that case; "Retry" → re-enqueue failed job (stays on S1); "+ New case" → S2; "Submit case" → creates case, starts segmentation, goes to S1 with the new row "Queued".
- Workspace step bar switches S3–S6 in place; step availability follows case status (step 2 enabled when segmentation succeeded and target confirmed).
- Role switcher [F] exists in all screens; [R] dev/demo flag only (`VITE_DEMO_ROLE_SWITCHER=true`); in normal mode it is replaced by the logged-in role and a Logout item under the avatar.

## 3. Layout and components

### App shell [F]
- Header: white, ~64 px high, bottom border light grey. Left: "Dental CAD" wordmark (bold, dark navy) + role badge pill (light teal bg `#eefafb`, teal border, small caps text with an amber dot). Right: select (white, grey border, radius ~6 px) + circular avatar (light blue bg, initials "MS" in navy).
- Sidebar: 220 px, dark navy vertical gradient (`#102a41` → `#0d2136`), "MENU" overline in muted grey, items 14 px white-ish; active item: lighter navy fill (`#1b4860`), radius ~8 px, 3 px teal left border (`#67d2d0`), bold.
- Content: background `#eef3f7`; page title ~28 px bold navy, 32 px teal underline bar (`#0a9099`) below.

### Shared UI components [R]
`Button` (primary teal `#0a8792` filled with soft shadow; secondary white with grey border, teal text), `Card` (white, radius ~14 px, 1 px border `#e3e8ee`, subtle shadow), `StatusChip` (pill; Queued grey `#e5e7eb`/dark text, Processing light teal/teal text, Ready for review light green/green text, Failed light red `#ffebeb`/red text, Dentist approval grey, Exported grey), `Select`, `Table` (header row `#f4f8fa`, uppercase 11 px letter-spaced grey labels, 1 px row dividers), `ProgressBar` (teal gradient on `#edf0f5` track), `Alert` (amber: bg `#fff7e6`, border `#f5d48a`, text `#895c12`), `Slider` (teal track + round thumb), `Textarea`, `Checkbox` (blue checked), `Badge` ("test mode" amber pill, "Pending" amber pill), `Toast`.

Colours are sampled from the PNGs [A]; final values to be checked with an eyedropper in Phase 5. Typography [M]: a geometric grotesque for headings and a humanist sans for body; proposed web fonts "Space Grotesk" (headings) and "Inter" (body) until you confirm.

### S1 Dashboard [F]
- Row of two cards: "Cases processed this month" (big "41" + "/ 50 allowance", progress bar, amber alert "Usage has reached 80% of your plan allowance.") and "Pipeline status" (chips with counts: Queued 2, Processing 1, Ready for review 4, Failed 1; caption "Notifications appear when a design is ready.").
- "Cases" heading + "+ New case" primary button.
- Table columns: CASE (#1042), TOOTH (FDI), MATERIAL, STATUS chip (Failed shows reason "Failed – margin not found"), UPDATED (relative time), action button (Open for ready, Retry for failed, none otherwise).
- Data: usage card = stub; pipeline counts and table = real.

### S2 New case [F]
- Dashed drop zone card: upload icon tile, "Upload a scan file", "Drag and drop your intraoral or model scan, or browse files", "STL · PLY · OBJ · Up to 100 MB", "Browse files" button, "No file selected".
- 2×2 selects: Tooth number (FDI), Restoration type, Material, Shade. Caption "Submitting a valid case starts crown design automatically. All four fields are required." Primary "Submit case".
- [R] (C-03) Accept up to 2 files; for each, show a file row with name, size, format and a Jaw select (pre-filled from file name, required). Client checks extension and size; server validates mesh. Error states: CaseFormPage.showFileError / showQuotaError.
- [R] (feature 2) After upload, the workspace left panel shows a "Scan details" block: file name, format, size, vertices, faces, extents (mm), units check, jaw.

### S3–S6 Crown workspace [F]
Three columns: left step panel (~250 px, white), centre viewer (fills, `#f1f5f9`), right tool panel (~215 px, white, scrolls).

Centre overlays:
- Top: Measure bar card ("Measure", "Distance: — mm", "Done" link) and below it the status tracker chips (Queued, Processing, Ready for review, Dentist approval (optional), Exported); completed steps tinted green/teal, current highlighted.
- Bottom centre: step bar card with 4 buttons; active step teal outline and light teal fill.
- Bottom left: chip "Selected tooth: FDI 36".

Right panel sections (top to bottom): Color map (checkbox + rainbow legend −0.10 · 0.00 · 0.10), Views (Front, Top, Left, Right, Bottom, Reset 3×2 grid), Note (textarea "Click to add notes" + "Save note"), Model list (Upper, Lower, Crown checkboxes), Dentist feedback (optional) with "Pending" pill (cut off in PNGs [M]: assumed caption as in S11).

Left panel per step, with POC content [R] for C-01 marked ➕:

| Step | Prototype content [F] | ➕ POC analysis content [R] |
|---|---|---|
| 1 Segment | "32 teeth segmented and numbered (FDI).", "✓ Ordered tooth 36 matched automatically", Target tooth select, "Click a tooth in the 3D view to select or correct it. Overrides are logged." | Scan details; tooth list (FDI, confidence, faces; low-confidence badge); toggle raw / cleaned labels; clean-up steps applied; Gum line toggle with length and status |
| 2 Margin | "✓ Margin line: closed, smooth curve", "✓ Mean deviation 0.18 mm (target ≤ 0.25 mm)", "✓ Insertion direction: least undercut (arrow)", "Edit margin points", "Undo" | Undercut toggle (Color map shows depth; area, max depth); Contacts block: mesial and distal neighbour FDI, min gap, status; Re-run analysis |
| 3 Crown | Sliders: Cement gap 0.06, Min. thickness (zirconia ≥ 0.50) 0.60, Contact tolerance 0.05, Occlusal height 0.0 mm; buttons Margin point, Contacts, Occlusal height, Undo; checks; "Each edit is saved to the audit log." | Unchanged UI; banner "Crown design is not part of the POC" ; actions call stubs |
| 4 Export | "✓ Watertight", "✓ Millimetre scale", "✓ Non-manifold edges repaired", "Repair crown mesh", "Export STL + metadata", metadata caption | Export selected tooth STL / all teeth (zip) / labelled PLY / analysis JSON; "Open analysis report" button → S13. Crown repair = stub |

Note: with no crown, the "Crown" model-list toggle is disabled in the POC.

### S7 Users & roles [F]
Table NAME, ROLE (select Technician / Lab Admin), Remove button; "+ Add user". [R] Remove disabled on the signed-in user (C-11). Backend: minimal real (create user, change role, deactivate).

### S8 Subscription plan [F]
Title + "test mode" badge; 3 cards Starter (50 cases/month, "Current plan" disabled), Professional (200, Select), Enterprise (Custom allowance, Select); caption "Allowances are sample values. No real payment is taken." Backend stub.

### S9 Audit log [F]
Filters: All cases, All users, date (mm/dd/yyyy), Clear filters. Table TIME, CASE, ACTOR, ACTION. Caption "Entries cannot be edited or deleted by lab users." Backend real (needs DB addition A2).

### S10 Templates & material rules [F]
Table MATERIAL, MIN. THICKNESS, CEMENT GAP, CONTACT TOL. (inputs), SOURCE; caption "Sample values only – replace with sourced values. A change applies to new cases only."; card "Tooth template library: Incisor · Canine · Premolar · Molar templates", "Update library", "Save material rules". Backend stub (reads seed).

### S11 Dentist review [F]
Same shell, badge "DENTIST · AUTHORIZED CASE LINK", menu Crown workspace; left card "Dentist review", "Authorized link – this case only.", "Approve design", Comment textarea, "Send comment"; centre viewer with tracker; right "Dentist feedback (optional)", "Pending", "Approval and comments from the dentist link appear here." Backend stub.

### S12 Login [M → R]
Centred white card on the `#eef3f7` background with the wordmark, email, password, primary "Sign in", error line (LoginPage.showError). No sign-up.

### S13 Analysis report [M → R]
Document-style page inside the shell: header with case, tooth, date, model version; sections as in ANALYSIS_METHODS §6, each value with a status badge (measured = green, estimated = teal, low confidence = amber, unavailable = grey); "Print / save as PDF" and "Download JSON".

## 4. 3D viewer specification

- Plain Three.js in a React wrapper component (`ViewerCanvas`) with an imperative `ViewerEngine` class [R]; no extra React-3D framework unless you prefer react-three-fiber.
- Loading: binary mesh from a signed URL (original STL/PLY/OBJ via Three loaders, or a server-made GLB for speed), plus `labels.u8` and `confidence.f16` as typed arrays; colours applied per face (non-indexed geometry, or indexed + face-colour attribute).
- Colours: prototype style by default (gum `#a85a55`-ish, teeth ivory `#d9d2c1`, selected target tooth tan `#b5a37b`) [A from PNG]; "Segmentation colours" toggle uses 17 distinct colours (notebook used gum `#ecd5d0` + Turbo).
- Interaction: orbit/pan/zoom (OrbitControls); preset views Front/Top/Left/Right/Bottom/Reset computed from the orientation matrix `M` and occlusal axis; click to pick a face → tooth → "Selected tooth: FDI n"; Measure: two clicks on the surface → distance in mm.
- Overlays: gum line (thin line), margin (red tube, matches prototype `#e03131`), margin control points (draggable spheres constrained to the surface by raycast), insertion arrow, undercut / contact colour map (vertex colours from a distance array, legend range adapts).
- Performance target: 700k-face scan interactive at ≥ 30 fps on a laptop GPU [A]; otherwise use the decimated preview for display and the full mesh for picking only.

## 5. Responsiveness

- ≥ 1280 px: layout as prototypes.
- 1024–1279: workspace right panel collapses to an icon rail; tables scroll horizontally.
- < 1024: sidebar becomes a drawer; workspace panels become bottom sheets. Mobile is not a design target of the prototypes [A].

## 6. Ambiguities documented, not guessed

U-1 Colour map meaning and units (C-07). U-2 What "32 teeth segmented" means when two scans are uploaded (count across both jaws [A]). U-3 What "Contacts" and "Margin point" buttons in step 3 do (crown tools; stub). U-4 Model list "Crown" without a crown. U-5 Dentist feedback panel content below the fold. U-6 Notifications UI (C-15). U-7 Fonts. U-8 Sidebar "Crown workspace" with no case selected.
