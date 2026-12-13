# Implementation Roadmap

Status: draft for approval, 2026-12-09. **No phase starts until you approve this plan.** Legend: [F] fact, [A] assumption, [M] missing, [R] recommendation.

## 1. Proposed folder structure

```
dental-cad-poc/
  CLAUDE.md
  README.md
  docker-compose.yml            frontend, api, worker, postgres, redis, minio, minio-init (+ gpu profile)
  .env.example
  docs/                         the 8 documents in this set
  frontend/                     React + TS + Vite + Three.js (ARCHITECTURE §4)
  backend/
    app/                        api/routers, services, domain/models, schemas, gateways, worker (ARCHITECTURE §5)
    alembic/                    0001_erd_baseline, 0002_poc_additions
    tests/                      unit, integration
    pyproject.toml
    Dockerfile.api, Dockerfile.worker
  ai_engine/
    dental_ai/
      vendor/dilated_tooth_seg_net/   models/, dataset/preprocessing.py, process_mesh (pinned 3c3f7c6, unmodified, with NOTICE)
      checkpoint.py             load + verify epoch 35 / step 21104 / sha256
      io.py                     load STL/PLY/OBJ, merge_vertices, metadata, units check
      preprocess.py             Preprocessor: remove_base, simplify16k
      orientation.py            rot24, rax, orientation search
      segmentation.py           SegmentationModel protocol, DilatedToothSegNet.segment (B=1, seeded)
      postprocess.py            postprocess, smooth_*, split_pair (unchanged logic)
      transfer.py               nearest face-centroid transfer, MIN_FACES
      fdi.py                    FdiNumbering (fdi, inverse, neighbours)
      extraction.py             tooth_mesh, per-tooth table
      analysis/                 gumline.py, margin/{ridge.py, spline.py}, contacts.py, insertion.py, undercut.py
      report/                   facts.py, writer.py (LLM + template fallback), guardrails.py, templates/report.html.j2
      export.py                 StlExporter
    scripts/                    notebook_reference_epoch35.py, parity_check.py, evaluate.py, benchmark.py
    tests/                      unit tests + synthetic meshes
    pyproject.toml
  models/                       (git-ignored) poc14_epoch35_step21104.ckpt
  samples/                      (git-ignored) test scans
```

Nothing here overwrites an existing file: the project has no repository yet [F]. The notebook stays untouched as the reference.

## 2. Phases

Each phase ends with a demo and a short report. Dependencies flow downward; Phases 5–6 (frontend) can run in parallel with 3–4.

### Phase 0: Repository and infrastructure skeleton
- **Files**: `docker-compose.yml`, `.env.example`, Dockerfiles, empty FastAPI app with `/health`, empty Celery worker, Vite app shell, CI script (lint + tests).
- **Features**: `docker compose up` brings up 6 services; MinIO bucket created; API reaches Postgres, Redis, MinIO.
- **Depends on**: your approval; a Git repository (attach one or I create a private one for you).
- **Output**: running stack, health endpoint green.
- **Tests**: smoke test hitting `/health`; worker ping task.
- **Done when**: fresh clone → one command → all health checks pass.

### Phase 1: AI engine extraction and epoch 35 parity (gate)
- **Files**: `ai_engine/dental_ai/{vendor,checkpoint,io,preprocess,orientation,segmentation,postprocess,transfer,fdi,extraction,export}.py`, `scripts/notebook_reference_epoch35.py`, `scripts/parity_check.py`, `scripts/benchmark.py`.
- **Features**: notebook pipeline as functions; checkpoint verification; seeded B = 1 inference; raw + cleaned labels; tooth STL export.
- **Depends on**: **the epoch 35 checkpoint file** and 3 sample scans [M].
- **Output**: CLI `python -m dental_ai.segment scan.stl --jaw lower` → labels, confidences, per-tooth table, tooth STLs.
- **Tests**: FDI mapping (all 32), feature tensor shape (F, 24) and `pos` equality to `x[:, 9:12]`, checkpoint rejection for wrong epoch, parity with the notebook reference (DATA_PIPELINE §10), face-order preservation, determinism (two runs identical).
- **Done when**: parity passes on all sample scans on the target device; CPU/GPU timings recorded; Option A or B for checkpoint loading chosen.

### Phase 2: Database
- **Files**: `backend/app/domain/models/*`, `alembic/0001_erd_baseline.py`, `0002_poc_additions.py` (only approved items), seed script.
- **Features**: ERD tables, constraints, indexes, seed lab/users/plan/material rules.
- **Depends on**: Phase 0; your decision on DATABASE_DESIGN §4.
- **Tests**: migration up/down on empty DB; schema diff test against a table/column list transcribed from the ERD; FK and CHECK constraint tests.
- **Done when**: `alembic upgrade head` creates exactly the ERD + approved additions.

### Phase 3: Backend core (auth, cases, upload, audit)
- **Files**: routers `auth, cases, jobs, admin`; services `auth, case, job_queue, audit, notification`; gateways `storage`, `billing` (stub); all stub routers returning 501.
- **Features**: login, case creation with 1–2 scans, MinIO upload, scan metadata endpoint, case list/detail, audit log with filters, users & roles minimal.
- **Depends on**: Phases 0, 2.
- **Tests**: API integration tests (pytest + httpx against Compose services), role and lab isolation, upload limits and bad files, audit immutability.
- **Done when**: OpenAPI published; every endpoint in API_SPECIFICATION exists (core or stub).

### Phase 4: Segmentation job end to end
- **Files**: `worker/tasks.py`, `worker/pipeline_worker.py`.
- **Features**: segmentation task, results in MinIO, tooth_region rows, target matching, notifications, retry, case status derivation.
- **Depends on**: Phases 1, 3.
- **Tests**: integration test uploading a sample scan and polling to `ready_for_review`; failure path (corrupt file, wrong units) → `failed` with reason; retry creates a new job.
- **Done when**: upload → coloured labels available via API in the measured time budget.

### Phase 5: Frontend shell and all screens (mock data)
- **Files**: `styles/tokens.css`, `components/*`, all `pages/*`, `workspace/*` panels without 3D.
- **Features**: every screen S1–S13 matching the prototypes, role-based menus, login, stub notices.
- **Depends on**: Phase 0 (can start before Phase 3 using mocks from the OpenAPI draft).
- **Tests**: Vitest component tests; Playwright screenshots of each screen at 1352×647 compared side by side with the prototype PNGs (manual review, not pixel-exact).
- **Done when**: you sign off visual fidelity screen by screen.

### Phase 6: 3D workspace
- **Files**: `viewer/*`, `hooks/useJobPolling.ts`, wiring S3/S4 to the API.
- **Features**: load scan(s), per-face colours, raw/clean toggle, click-to-select tooth, target confirm/override, Views, Measure, Model list.
- **Depends on**: Phases 4, 5.
- **Tests**: Playwright on a sample case (select tooth → chip updates → override audited); measure on a known synthetic mesh; performance check with the largest sample.
- **Done when**: S3 works end to end on real data.

### Phase 7: Tooth extraction and export
- **Files**: `ai_engine/export.py`, `routers/exports.py`, export panel.
- **Features**: per-tooth STL, all-teeth zip, labelled PLY, metadata sidecar; usage record on first success.
- **Tests**: exported tooth STL faces ⊂ original faces, coordinates unchanged; metadata fields present.
- **Done when**: downloads open correctly in a mesh viewer (e.g. MeshLab).

### Phase 8: Gum line
- **Files**: `analysis/gumline.py`, overlay `GumLine.ts`.
- **Tests**: synthetic labelled mesh with a known boundary loop; fragment handling.
- **Done when**: shown on all sample scans with status.

### Phase 9: Margin (ridge detection, spline, editing)
- **Files**: `analysis/margin/{ridge,spline}.py`, `routers/designs.py` (margin), `overlays/MarginEditor.ts`.
- **Depends on**: Phase 8; prepared-tooth scans [M].
- **Tests**: synthetic prepared cylinder with a known shoulder (curve within 0.05 mm); coverage failure → "margin not found"; edit → new design version with `parent_id`; undo client-side.
- **Done when**: margin shown and editable; validation metrics displayed as in S4.

### Phase 10: Mesial and distal contacts
- **Files**: `analysis/contacts.py`, `ContactsBlock`, distance map overlay.
- **Tests**: two boxes at 0.10 mm gap → 0.10 ± 0.005; missing neighbour → unavailable; central incisor crossing midline.
- **Done when**: both sides reported with statuses.

### Phase 11: Insertion direction and undercuts
- **Files**: `analysis/insertion.py`, `analysis/undercut.py`, `InsertionArrow.ts`, `DistanceMap.ts`.
- **Tests**: tilted synthetic abutment (known optimal axis within 1°); cone with known undercut depth; determinism.
- **Done when**: arrow + undercut map + numbers on sample scans.

### Phase 12: Report
- **Files**: `report/{facts,writer,guardrails}.py`, template, `ReportPage`.
- **Features**: LLM-drafted text from the facts sheet, guardrail check, template fallback (decided 2026-12-09).
- **Tests**: every number in the HTML traceable to a JSON field (test parses both); statuses rendered; disclaimer present; missing module → "unavailable".
- **Done when**: report generated for every sample case.

### Phase 13: Hardening and demo
- **Features**: error states, empty states, logging, timeouts, README, demo script, model card page.
- **Tests**: full E2E Playwright run (login → upload → segment → analyse → edit margin → export → report); evaluation script on labelled scans if provided.
- **Done when**: clean run on a fresh machine; known limitations listed.

## 3. Testing and validation strategy

| Level | What | Tools |
|---|---|---|
| Unit (AI) | FDI mapping, feature construction, checkpoint checks, transfer, extraction | pytest |
| Parity (AI) | App pipeline vs corrected notebook cell, same seed and device | `scripts/parity_check.py` |
| Evaluation (AI, optional) | Dice/IoU on labelled scans, reproduce cell 149 baseline | `scripts/evaluate.py` (never in the app path) |
| Unit (geometry) | Each analysis module on synthetic meshes with known answers | pytest, trimesh primitives |
| Determinism | Same input → identical outputs | pytest |
| API integration | Endpoints, roles, lab isolation, uploads, job lifecycle | pytest + httpx + Compose |
| Frontend unit | Components, API client, state | Vitest |
| E2E | Main user journeys, stub notices | Playwright |
| Visual | Screens vs prototype PNGs (reviewed by you) | Playwright screenshots |
| Performance | Segmentation time CPU/GPU, viewer fps on largest scan | `scripts/benchmark.py`, browser profiler |

Validation language: results are research outputs. The app and report never claim clinical accuracy; the only accuracy figures shown are the stored model evaluation numbers, labelled with their test set.

## 4. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Checkpoint not provided / wrong file | Blocks Phase 1 | Ask now; refuse other epochs |
| CPU-only deployment | Orientation search may take minutes | Measure in Phase 1; queue + progress UI; GPU profile |
| Non-deterministic FPS fallback | Results differ between runs | Seed before every forward pass; record seed |
| Batch-statistics BatchNorm | Wrong predictions if batched | Enforce B = 1 |
| Missing teeth cause numbering shifts (30/240 test scans) | Wrong neighbour/target tooth | Show confidences, require target confirmation, contacts never bridge gaps |
| No prepared-tooth scans | Margin module unproven | Ask for scans; mark low confidence |
| Upstream code unlicensed; data non-commercial | Legal use limits | Research use only; attribution; check with supervisor |
| Large meshes in browser | Slow viewer | Decimated preview for display |
| Scope creep into crown design | Delays POC | Stubs with clear notices |

## 5. Questions that block or shape the work

Answered 2026-12-09: see DECISIONS.md.

1. Please upload `teeth3ds_runs/poc/14/epoch=35-step=21104.ckpt` (and confirm it is the one you want; `poc/14/last.ckpt` reports the same epoch and step).
2. Please upload 3–5 sample scans (upper and lower) and at least one prepared-tooth scan.
3. Approve the DB additions A1–A4 (DATABASE_DESIGN §4)?
4. Clean-up defaults: keep the notebook's defaults (connected-component clean-up + MIN_FACES = 100 on, base removal automatic) while storing raw labels and showing what was applied?
5. Placement of the analysis features in the 4-step workspace (UI_SPECIFICATION §3)?
6. Drop PyTorch Geometric from the stack, since the model does not use it?
7. Report as a deterministic template (no LLM)?
8. GPU available for the worker?
9. Allow 1–2 scan files per case with a required jaw selector?
10. Where should the code live: a GitHub repository you attach, or should I create a private one?
