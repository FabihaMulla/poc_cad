# POC results (2026-12-10)

Everything below was run in the build container (4-core CPU, no GPU, no Docker daemon). Research prototype; nothing here is clinically validated.

## What is built

| Area | Where | Tested by |
|---|---|---|
| Database: ERD migration 0001 (15 tables, exact), 0002 (A1–A4), seed | `backend/alembic`, `backend/app/domain/models` | `tests/test_schema.py` (schema compared with a hand transcription of the ERD, up/down, constraints) |
| API: auth, cases + upload (1–2 scans), jobs, segmentation outputs, analysis, designs (margin edit), exports, admin (users, audit), usage, stubs (501) | `backend/app/api` (36 routes, OpenAPI at `/docs`) | `tests/test_api.py` (roles, lab isolation, validation, audit, retry) |
| Segmentation job: cpu inspect → gpu segment, labels/confidence/teeth in MinIO, tooth_region rows, notifications | `backend/app/worker` | `tests/test_worker.py` (full flow on a real scan with a stand-in model) |
| AI engine: notebook cell 141 as functions, epoch 35 only | `ai_engine/dental_ai` | `tests/test_engine_fast.py`, parity (below) |
| Analysis: gum line, margin (ridge + spline + edit), contacts, insertion, undercut | `ai_engine/dental_ai/analysis` | `tests/test_analysis.py` (synthetic shapes with known answers) |
| Report: facts sheet → template writer / LLM slot → guardrails → HTML + JSON | `backend/app/report` | `tests/test_report.py` (template passes guardrails; LLM retry and per-section fallback) |
| Exports: tooth STL, labelled PLY, analysis JSON, report, metadata; usage once | `backend/app/worker/export_worker.py` | `tests/test_worker.py` |

Test totals: backend 29 passed, AI engine 14 passed.

## Parity (gate for Phase 1): PASS

Scan 1 lower, seed 0, CPU: notebook reference and app pipeline are identical (orientation, raw and cleaned labels, confidences, on the 16k mesh and on all 170,798 original faces). See `DATA_PIPELINE.md` §11 and `screenshots/segmentation_scan1_lower.png`.

## Real-scan analysis

| | Scan 1 lower, tooth 36 (natural) | Prepared scan lower, tooth 46 (prepared) |
|---|---|---|
| Segmentation | 14 teeth, tooth 36 confidence 0.98 | 14 teeth, tooth 46 confidence 0.90 |
| Gum line | closed outline, gum part 49.3 mm, measured | gum part 48.0 mm, low confidence (outline in 3 pieces) |
| Margin | not found by detection (expected: tooth not prepared) | **not found by detection** (coverage 25 %); with the gum-line fallback: editable 33.6 mm starting margin, low confidence (ANALYSIS_METHODS §8) |
| Contacts | joined to 35 and 37 in the scan surface; gap not measurable, low confidence | same (joined 1.9 mm / 0.8 mm) |
| Insertion | 21.5° from occlusal axis, low confidence (no margin) | 2.5° from occlusal axis, residual undercut 0.0 mm², low confidence |
| Undercut | 11.7 mm², max depth 0.29 mm, estimated | 0.007 mm², estimated |

## Not verified here

- Docker Compose (no Docker daemon in the container) and the GPU worker (no GPU): GPU timing and GPU parity are untested.
- The frontend against the live API (the frontend thread builds against the same contract).
- The LLM report writer: no provider chosen; reports use the template writer.

## 2026-12-10 Kaggle GPU self-test (docs/KAGGLE_GPU.md, notebook cell 5)

Scan 1 lower, epoch 35 checkpoint (SHA-256 verified), reference mode, Kaggle Tesla T4, torch 2.11.0+cu130 (Kaggle's build; PC uses 2.15 CPU), numpy 2.5.5, scipy 1.18.1, trimesh 5.2.3, lightning 2.6.6.
- Time: 86 s for the whole scan (61 model passes), vs about 38-40 min on the PC CPU (fast mode).
- Labels on the original faces identical to the PC CPU result on 99.8542% of faces (raw labels 99.8208%).
- Same 14 teeth found (31-37, 41-47). Difference comes from GPU mixed precision (autocast, as in the notebook) and the torch build; confined to a few border faces.
