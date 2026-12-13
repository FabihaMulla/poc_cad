# Reference Analysis

Status: draft for approval, 2026-12-09. Planning only; no application code exists yet.

Legend used in every doc of this set:

- **[F] Confirmed fact**: read directly from a supplied file (or the upstream model code the notebook clones).
- **[A] Assumption**: my reading where the source is silent or ambiguous.
- **[M] Missing**: information or material that is not in the supplied set.
- **[R] Recommendation**: a proposal that needs approval before it is built.

## 1. What was inspected

| Reference | File | Inspected? | Notes |
|---|---|---|---|
| Interface prototypes | `interface-screenshots-fullscreen/` (12 PNGs) | Yes, all 12 | Lab tech 1, 2, 3, 3.1, 3.2, 3.3; Lab admin 1 to 4; Platform admin; Dentist link. Right panel in the workspace screens is cut off below "Dentist feedback". |
| Class diagram | `ALL_class_layers.png` (2352x1494) | Yes | Text is small; read by cropping. Dashed dependency arrows between boundary and control classes are dense, so the boundary-to-controller mapping below is partly inferred from names [A]. |
| ERD | `ALL_erd.png` (6312x6282) | Yes | 16 tables, all readable. |
| Architecture | `ARCH.png` (2913x4509) | Yes | Layered boundary / control / entity diagram. |
| AI notebook | `FYPMODEL (2).ipynb` (65.6 MB, 155 cells) | Yes, every code and markdown cell plus the outputs that were saved | Size comes from embedded Plotly 3D outputs. Most early cells have no saved output. |
| Upstream model code | `github.com/LucasKre/dilated_tooth_seg_net` @ `3c3f7c6` (2024-06-10) | Yes, the files the notebook imports | Not supplied by you, but the notebook `git clone`s it unpinned and imports the model, `PreTransform`, `process_mesh` and FDI tables from it. Without it the 24-feature input cannot be verified. |
| Epoch 35 checkpoint | `/mnt/project-files/epoch=35-step=21104.ckpt` (received 2026-12-09) | Yes | Verified: epoch 35, global_step 21104, 97 tensors / 3,942,037 parameters, saved by Lightning 2.6.6, SHA-256 `b3f4d155…e576de`. |
| Sample scans | `1/` to `4/` (upper.stl + lower.stl each), `Prepared tooth/restoration_{upper,lower}.stl` (received 2026-12-09) | Yes | All STL, in mm (extents 63–70 mm), 170k–380k faces, not watertight. No label JSON, so no ground-truth evaluation on them. |

## 2. Interface prototypes: summary

Full breakdown in `UI_SPECIFICATION.md`.

- [F] One app, "Dental CAD", with a fixed white header (logo, role badge, a role-switcher dropdown, avatar "MS") and a dark navy sidebar whose menu depends on role.
- [F] Roles shown: Lab Technician, Lab Admin, Platform Admin, Dentist (case link).
- [F] Lab Technician menu: Dashboard & usage, Create case, Crown workspace.
- [F] Lab Admin menu: Dashboard & usage, Lab users & roles, Subscription plan, Audit log.
- [F] Platform Admin menu: Templates & rules.
- [F] Dentist (case link) menu: Crown workspace only, read-only review with Approve design / Comment.
- [F] Crown workspace = left step panel + central 3D viewer + right tool panel, with a bottom step bar `1 · Segment`, `2 · Margin`, `3 · Crown`, `4 · Export` and a top status tracker `Queued → Processing → Ready for review → Dentist approval (optional) → Exported`.
- [F] The workspace shows a full upper + lower dentition with pink-red gum and ivory teeth, a highlighted target tooth (FDI 36), a red margin line (step 2) and a glossy crown (steps 3 and 4).
- [F] The prototypes are a **crown-design** workflow. They do not show screens for gum-line extraction, mesial/distal contact analysis, undercut maps, or an analysis report, which the brief requires. See conflict C-01.

## 3. Class diagram: summary

Three layers, as in the architecture.

**Boundary (9)** [F]

| Class | Attributes | Methods |
|---|---|---|
| CaseFormPage | scanFile, targetFdi, restoration, material, shade | selectScan, submitOrder, showFileError, showQuotaError |
| CaseDetailPage | caseId, jobStatus | openCase, pollStatus, showStatus, showTeethForConfirmation, confirmTarget, retryProcessing, showNotifications |
| ExportPanel | exportId | requestExport, showProgress, downloadFiles |
| LoginPage | email, password | submitCredentials, storeSession, showError |
| DashboardPage | labId | openUsage, showUsage, openAuditLog, showAuditLog, manageUsers, assignRole, changePlan |
| ViewerPage | designId, selectedFdi | openDesign, showDesign, editMargin, approveDesign, showWarnings |
| PlatformAdminPage | | createLab, uploadTemplate, saveMaterialRule |
| StorageGateway | bucket | put, get, signedUrl |
| BillingGateway | mode | syncSubscription, currentPlan |

**Entity (15)** [F]

| Class | Attributes | Associations |
|---|---|---|
| Lab | labId, name, status, createdAt | owns * Case; is billed by * UsageRecord; subscribes 0..1 Subscription; logs * AuditEntry; has 1..* User |
| User | userId, email, passwordHash, role, active; `checkPassword()` | creates * Case; acts in * AuditEntry; receives * Notification |
| Plan | planId, name, monthlyLimit, priceUsd | * Subscription on 1 Plan |
| Subscription | subscriptionId, status, renewsOn | |
| UsageRecord | usageId, recordedAt | * counts 1 Case |
| Case | caseId, targetFdi, restoration, material, shade, status, createdAt | has 1..* Scan (composition); is processed by * Job (composition); has versions * Design (composition) |
| Scan | scanId, fileKey, format, jaw, sizeBytes | |
| Job | jobId, type, status, modelVersion, startedAt, finishedAt, error | finds * ToothRegion (composition) |
| ToothRegion | regionId, fdi, faceCount, confidence | |
| Design | designId, version, meshKey, marginKey, status, createdAt | exports to * ExportFile (composition) |
| ExportFile | exportId, stlKey, metadataKey, createdAt | |
| AuditEntry | auditId, action, entityType, at | |
| Notification | notificationId, text, readAt | |
| ToothTemplate | templateId, fdi, meshKey | none |
| MaterialRule | ruleId, material, minThickness | none |

**Control (29)** [F]

- Controllers: CaseController (createCase, getCase, listCases), JobController (getJob, confirmTarget, retryJob, listNotifications), ExportController (requestExport, getDownloadLinks), DesignController (getDesign, saveEdit, approve), AuthController (login, logout), UsageController (getUsage, changePlan), AdminController (listAudit, createUser, assignRole), PlatformController (createLab, saveTemplate, saveMaterialRule).
- Services: CaseService (validateFile, create, setTarget), QuotaService (check), JobQueue (enqueue, resume, retry, find, setStatus), AuthService (verify, issueToken, createUser, setRole), AuditService (record, list), MeteringService (recordUsage, summary), NotificationService (notify, listFor).
- Pipeline: PipelineWorker (modelVersion; run, resume, runExport, fail), Preprocessor (targetFaces; clean, align), «interface» SegmentationModel (segment), DilatedToothSegNet (checkpointPath, device; loadCheckpoint, segment) realises SegmentationModel, FdiNumbering (toRegions, matches), MarginDetector (detect), InsertionDirectionFinder (find), CrownGenerator (generate), ConstraintChecker (check), MeshRepairer (repair, isWatertight), StlExporter (writeStl, writeMetadata).
- Note on the diagram [F]: "Not drawn: every controller and the PipelineWorker use AuditService; services and the pipeline read and write the entity classes."

## 4. ERD: summary

16 tables, all with `uuid` primary keys [F]. Full mapping in `DATABASE_DESIGN.md`.

`plan`, `lab`, `subscription(lab_id, plan_id)`, `app_user(lab_id)`, `audit_entry(lab_id, user_id)`, `notification(user_id)`, `dental_case(lab_id, created_by)`, `usage_record(lab_id, case_id)`, `scan(case_id)`, `job(case_id)`, `tooth_region(job_id)`, `design(case_id, parent_id → design)`, `export_file(design_id)`, `tooth_template`, `material_rule`.

- [F] `design.parent_id` is a self-reference for design versions.
- [A] A connector labelled `lab_id` is drawn from `lab` behind `tooth_template` to `dental_case`. `tooth_template` has no `lab_id` column, so I read it as `lab 1 → 0..* dental_case`, not as a tooth_template relation.

## 5. Architecture diagram: summary

- [F] Actors: Lab Technician, Lab Admin, Platform Admin (no Dentist).
- [F] Presentation layer, React + TypeScript: LoginPage, CaseFormPage, CaseDetailPage, ViewerPage, ExportPanel, DashboardPage, PlatformAdminPage. HTTP/JSON to:
- [F] API layer, FastAPI routers: the 8 controllers. Controllers call the application layer and also call the gateways directly.
- [F] Application layer: AuthService, CaseService, QuotaService, JobQueue, AuditService, MeteringService, NotificationService. Reads/writes the domain layer; **enqueues jobs** to:
- [F] AI pipeline, Celery worker: the 11 pipeline classes. Reads/writes the domain layer and the gateways.
- [F] Domain layer: the 15 entity classes, via ORM to PostgreSQL.
- [F] Gateways: StorageGateway (MinIO / S3), BillingGateway (billing service, test mode).
- [A] Redis is not drawn; it is implied as the Celery broker by the selected stack.
- [F] No websocket or push channel is drawn; the UI polls (`CaseDetailPage.pollStatus`).

## 6. Notebook: summary

Detailed in `DATA_PIPELINE.md`. Key facts:

- [F] Colab, T4 GPU. Code comes from `git clone https://github.com/LucasKre/dilated_tooth_seg_net` (no commit pinned) plus `sed` patches that only affect training.
- [F] Training history: runs `poc/1` to `poc/16` on Teeth3DS+ parts 1 to 6 (1800 scans, 900 patients), patient-wise split seed 0: 740/40/120 scans per jaw for train/val/test. The cells that trained runs `poc/12`, `poc/13` and `poc/14` are **not in the notebook** [M].
- [F] Epoch 35 checkpoint: `teeth3ds_runs/poc/14/epoch=35-step=21104.ckpt` (cell 143) and `poc/14/last.ckpt` (cell 140), both report `epoch 35 | global_step 21104`. Lightning's epoch index is zero-based, so this is the 36th epoch.
- [F] Epoch 35 test baseline (cell 149, raw predictions on the 16,000-face meshes, 240 test scans): accuracy 0.9422, mIoU 0.7924, pooled Dice 0.8639, per-scan Dice 0.9160, wisdom-teeth Dice 0.632 / 0.370, 30 of 240 scans with at least one whole tooth mislabelled. Cell 150 shows all 30 of those scans have missing teeth.
- [F] Inference pipeline (cell 141, latest version): load mesh (mm) → optional flat-base removal → simplify to 16,000 faces (pyfqmr) → orientation search (48 axis-aligned candidates + 12 fine-tuning rotations) → softmax → argmax + max-prob confidence → connected-component clean-up → nearest face-centroid transfer to the original mesh → tiny-label removal (< 100 faces → gum) → FDI numbering → per-tooth table → Plotly view → `export_tooth(fdi)` STL in original scanner coordinates.
- [F] Cell 141 loads `poc/16/epoch=39-step=24064.ckpt` with the comment `# epoch 35` and `assert _c['epoch'] == 39`. This must change to the epoch 35 file with `assert epoch == 35 and global_step == 21104`.
- [F] No jaw detection from geometry exists: jaw comes from the file name (`lower`/`mandib`, `upper`/`maxill`) or an `input()` prompt.
- [F] No gum-line, margin, contact, insertion-direction, undercut or clinical report code exists in the notebook. Cell 114 builds a **model evaluation** report (HTML), not a case analysis report.

## 7. Cross-reference validation

### 7.1 UI feature → backend responsibility

| UI element (screen) | Class / method | ERD | POC scope |
|---|---|---|---|
| Upload scan, FDI, restoration, material, shade (Lab tech 2) | CaseFormPage → CaseController.createCase → CaseService.validateFile/create, QuotaService.check | dental_case, scan | **Core** (upload, metadata). Quota check: stub |
| Cases table, pipeline status chips, Retry (Lab tech 1) | DashboardPage, CaseController.listCases, JobController.retryJob | dental_case, job | **Core** |
| Cases processed this month / allowance (Lab tech 1) | UsageController.getUsage, MeteringService.summary | usage_record, plan, subscription | Stub (returns seeded numbers) |
| Segmentation summary, target tooth select, "Overrides are logged" (Lab tech 3) | CaseDetailPage.showTeethForConfirmation/confirmTarget → JobController.confirmTarget → CaseService.setTarget, AuditService.record; FdiNumbering.toRegions/matches | tooth_region, dental_case.target_fdi, audit_entry | **Core** |
| Margin line, mean deviation, insertion direction arrow, Edit margin points, Undo (Lab tech 3.1) | ViewerPage.editMargin → DesignController.saveEdit; MarginDetector.detect; InsertionDirectionFinder.find | design.margin_key | **Core** |
| Crown sliders, Contacts, Occlusal height, checks (Lab tech 3.2) | DesignController.saveEdit; CrownGenerator, ConstraintChecker | design.mesh_key, material_rule | Frontend only, backend stub |
| Repair crown mesh, Export STL + metadata (Lab tech 3.3) | ExportPanel → ExportController.requestExport → PipelineWorker.runExport → MeshRepairer, StlExporter | export_file | Export of **teeth and analysis**: core. Crown repair/export: stub |
| Color map legend −0.10 … 0.10 (workspace) | ViewerPage.showWarnings [A] | none | **Core**, reused for undercut and contact distance maps (see C-07) |
| Views (Front/Top/Left/Right/Bottom/Reset), Measure distance (workspace) | ViewerPage (client only) | none | **Core**, client side |
| Note + Save note (workspace) | none | none [M] | Frontend only, stub |
| Model list Upper/Lower/Crown toggles | ViewerPage (client only) | scan.jaw | **Core** for Upper/Lower |
| Dentist feedback panel; Dentist review page | ViewerPage.approveDesign → DesignController.approve | none for link/comments [M] | Frontend only, stub |
| Users & roles (Lab admin 2) | DashboardPage.manageUsers/assignRole → AdminController.createUser/assignRole → AuthService | app_user | Minimal real (needed for login); see C-11 |
| Subscription plan (Lab admin 3) | DashboardPage.changePlan → UsageController.changePlan → BillingGateway | plan, subscription | Stub |
| Audit log with case/user/date filters (Lab admin 4) | DashboardPage.openAuditLog → AdminController.listAudit → AuditService.list | audit_entry | **Core** (POC needs traceability of overrides and edits) |
| Templates & material rules (Platform admin) | PlatformAdminPage → PlatformController.saveTemplate/saveMaterialRule | tooth_template, material_rule | Stub (read returns seed) |
| Login | LoginPage → AuthController.login → AuthService.verify/issueToken | app_user | **Core** minimal; no screen supplied (C-09) |

### 7.2 Class ↔ ERD

| Class | Table | Match | Difference |
|---|---|---|---|
| Lab | lab | Yes | |
| User | app_user | Mostly | Table adds `lab_id` FK (association). **Neither has a display name**, but the UI shows "Maryam S.", "Fabiha M." (C-11) |
| Plan | plan | Yes | |
| Subscription | subscription | Cardinality | Class: Lab subscribes **0..1** Subscription. ERD: lab → subscription **0..\*** (C-13) |
| UsageRecord | usage_record | Yes | |
| Case | dental_case | Mostly | Table adds `lab_id`, `created_by` FKs. Renamed because `case` is a SQL keyword (fine) |
| Scan | scan | Cardinality | Class: Case has **1..\*** Scan. ERD: dental_case → scan **0..\*** (C-13) |
| Job | job | Yes | |
| ToothRegion | tooth_region | Yes | |
| Design | design | Partial | ERD has `parent_id` self-FK; class diagram has no parent association (C-13) |
| ExportFile | export_file | Yes | |
| AuditEntry | audit_entry | Yes | Both lack case id and actor type the UI needs (C-04) |
| Notification | notification | Yes | |
| ToothTemplate | tooth_template | Yes | UI lists categories, not FDI (C-12) |
| MaterialRule | material_rule | Yes | UI edits 3 more fields (C-05) |

### 7.3 Architecture ↔ features

| Brief feature | Architecture component | Present? |
|---|---|---|
| 1 Upload STL/PLY/OBJ | CaseFormPage, CaseController, CaseService, StorageGateway | Yes |
| 2 Scan metadata | CaseService.validateFile | Partly: `scan` stores format, jaw, size only (C-06) |
| 3 17-class segmentation | Preprocessor, SegmentationModel, DilatedToothSegNet | Yes. Orientation search, post-processing and original-mesh transfer have no class [M] |
| 4 Colour visualisation | ViewerPage | Yes |
| 5 Tooth extraction + FDI | FdiNumbering, ToothRegion | Numbering yes; extraction to a mesh has no class [M] |
| 6 Gum line | none | **Missing** [M] |
| 7, 8 Mesial / distal contacts | none (ConstraintChecker is for crowns) | **Missing** [M] |
| 9 Insertion direction | InsertionDirectionFinder | Yes |
| 10 Undercuts | none | **Missing** [M] |
| 11 Analysis report | none | **Missing** [M] |
| 12 Export | ExportController, StlExporter | Yes |
| Margin (brief section 6) | MarginDetector | Yes; spline fitting and editing are not modelled separately |

### 7.4 AI requirements needing backend integration

- Checkpoint storage, verification (epoch and global_step), model-version stamping on `job.model_version`.
- GPU/CPU worker placement; batch size must stay 1 per scan (see DATA_PIPELINE §6).
- Per-face results (labels, confidence) for meshes up to ~700k faces must be stored as binary blobs in MinIO, not rows.
- Jaw must be known before numbering: the UI must collect it (C-03).
- Original-mesh face order must be preserved from upload to export.

## 8. Conflicts and gaps (not silently resolved)

Each item has a proposed resolution in `ARCHITECTURE.md` or `DATABASE_DESIGN.md`. Nothing here is decided until you approve.

| ID | Conflict / gap | Between | Proposed resolution (needs approval) |
|---|---|---|---|
| C-01 | Brief features 6, 7, 8, 10, 11 (gum line, contacts, undercuts, report) have no screen; prototypes are crown-design oriented | Brief ↔ UI | Keep the 4-step bar. Put gum line and tooth list in step 1, margin + insertion + undercut + contacts in step 2, keep step 3 as the crown UI (stubbed), add "Analysis report" and tooth STL export to step 4. Reuse the Color map panel for distance maps. No new navigation item |
| C-02 | Crown design, crown repair, subscriptions, billing, templates appear in UI and diagrams but are out of scope per brief | Brief ↔ UI, class, ERD | Build the UI fully; backend endpoints exist and return a uniform `501 not_in_poc` (or seeded read-only data); UI shows a small "Not part of the POC" notice. Tables are still created (ERD fidelity) |
| C-03 | One scan file per case in the form, but the workspace shows Upper + Lower and Model list toggles; ERD/class allow many scans; notebook handles one jaw per run | UI ↔ ERD ↔ notebook | Allow 1 or 2 files in the drop zone, each with a jaw selector pre-filled from the file name and confirmed by the user. Segmentation runs per scan |
| C-04 | Audit log filters by case and shows actors "System" and "Dentist (link)"; `audit_entry` has no case id, no entity id and `user_id` is a FK to app_user | UI ↔ ERD/class | Add nullable `case_id` FK, `entity_id`, and `actor_label`; keep `user_id` nullable |
| C-05 | Material rules UI edits min thickness, cement gap, contact tolerance and source; ERD has only `min_thickness`. "A change applies to new cases only" implies snapshotting | UI ↔ ERD | Out of POC; document the 3 columns as a deferred migration. Contact analysis uses a config default (0.05 mm, shown as "sample value") |
| C-06 | Brief feature 2 needs vertex/face counts, extents, units sanity, original file name; `scan` has only format, jaw, size | Brief ↔ ERD | Store full metadata as `scans/{id}/metadata.json` in MinIO (no schema change); optionally add `original_name` column |
| C-07 | Color map legend is fixed at −0.10 … 0.10 with no unit or meaning; undercut depths can exceed 0.5 mm | UI ambiguity | Treat as a signed-distance legend in mm whose range adapts to the active map (undercut depth, contact gap); label the unit |
| C-08 | Status tracker lacks "Failed", but dashboard shows "Failed – margin not found" | UI ↔ UI | Show Failed in the tracker only when the case failed, with the reason |
| C-09 | ARCH lists LoginPage; no login or notifications screen in prototypes; header uses a role-switcher dropdown | ARCH ↔ UI | Build LoginPage in the prototype style. Keep the role switcher as a dev/demo-only control behind a flag. Notifications: small bell in the header (C-15) |
| C-10 | Dentist actor, share link, approval and comments are in the UI but not in ARCH or ERD | UI ↔ ARCH/ERD | Out of POC backend. Document `share_link` and `case_comment` tables as deferred |
| C-11 | Users table shows names; `app_user` has none. Lab admin can remove their own account. No "Create case" in admin menu though admin dashboard has "+ New case" | UI ↔ ERD, UI ↔ UI | Add `display_name`. Disable Remove on own row. Keep admin menu as drawn; "+ New case" navigates to the same form |
| C-12 | Tooth templates: ERD/class key by `fdi`; UI shows Incisor / Canine / Premolar / Molar | UI ↔ ERD | Out of POC; note only |
| C-13 | Cardinalities: Lab–Subscription 0..1 (class) vs 0..* (ERD); Case–Scan 1..* (class) vs 0..* (ERD); Design parent link only in ERD | Class ↔ ERD | Follow ERD for schema (it is the DB reference); enforce "≥ 1 scan" and "≤ 1 active subscription" in services |
| C-14 | Case number "#1042" and "Updated" column; ERD has uuid ids and only `created_at` | UI ↔ ERD | Add `case_number` (per-lab sequence). Derive "Updated" from the latest job/design timestamp |
| C-15 | "Notifications appear when a design is ready"; `notification` has no case link; no UI for the list | UI ↔ ERD | Minimal: header bell lists notifications; add nullable `case_id` later if needed |
| C-16 | Lab management: PlatformAdminPage.createLab exists, no UI for it | Class ↔ UI | Out of POC; labs are seeded |
| C-17 | Stack lists PyTorch Geometric; the model uses **plain PyTorch** (custom kNN / edge conv, optional `pointnet2_ops`) | Brief ↔ code | **Decided 2026-12-09: PyG dropped from the stack** |
| C-18 | Stack does not list `pyfqmr`, `scipy`, `scikit-learn`, `lightning`, `torchmetrics`, `pandas`, which the notebook needs | Brief ↔ notebook | Keep `pyfqmr`, `scipy` (required for parity). Keep `lightning`+`torchmetrics` only for checkpoint loading, or load the state dict directly (decision in DATA_PIPELINE §5). Drop `pandas`, `plotly`, `scikit-learn` (only used by off-by-default `SPLIT_INCISORS`) |
| C-19 | Upstream repo has **no licence file**; Teeth3DS+ data is CC BY-NC-ND 4.0 (non-commercial) | Legal | Vendor the code at a pinned commit with attribution for research use; confirm with your supervisor before any non-academic use |
| C-20 | The margin module needs a **prepared** tooth; Teeth3DS scans are natural dentitions, and no prepared-tooth scan was supplied | Brief ↔ data | Ask for prepared-tooth scans. Without them the margin result is reported as low-confidence |
| C-21 | Brief says "AI-assisted report"; no LLM is in the stack | Brief | **Decided 2026-12-09: LLM-assisted report** with number and status guardrails (ANALYSIS_METHODS §6) |

## 9. Missing information to request

1. ~~Epoch 35 checkpoint~~ received.
2. ~~Sample scans and prepared-tooth scans~~ received. Still useful: one Teeth3DS test-split scan with its label JSON, for evaluation.
3. The notebook cells that trained `poc/12` to `poc/14` (loss weights, augmentation) so the model card is accurate.
4. Whether a GPU is available where the POC will run (affects orientation-search time).
5. Fonts used in the prototypes (the heading face looks like a geometric grotesque; not identifiable from PNGs).
