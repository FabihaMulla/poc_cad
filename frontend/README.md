# Dental CAD POC — frontend

React 19 + TypeScript + Vite + Three.js. Every screen of the 12 prototypes (S1–S11) plus Login (S12) and the analysis report (S13), per `docs/UI_SPECIFICATION.md`.

## Run

```bash
npm install
npm run dev                      # mock API (default), http://localhost:5173
VITE_API_MODE=real npm run dev   # real FastAPI backend through the /api proxy (localhost:8000)
npm test                         # Vitest unit tests
npm run build                    # type-check + production build
```

| Variable | Default | Meaning |
|---|---|---|
| `VITE_API_MODE` | `mock` | `mock` = in-browser mock API (`src/api/mock`), `real` = `src/api/http.ts` against `/api/v1` |
| `VITE_API_BASE` | `/api/v1` | Base path of the real API |
| `VITE_DEMO_ROLE_SWITCHER` | on | Header role select of the prototypes; `false` hides it |
| `MOCK_SAMPLES_DIR` | `../..` (the project-files folder) | Dev server serves `1..4/{upper,lower}.stl` from here at `/mock-samples` |

Mock mode sign-in: `tech@demo.lab`, `admin@demo.lab`, `platform@demo.lab`, any password (the same seed e-mails as the backend). Mock state lives in `localStorage` (`dentalcad.mock.v2`); clear it to reset. Uploaded files are kept in memory only, so a case created in mock mode loses its scans on reload.

## Layout

```
src/api/types.ts        Api interface (one method per endpoint), ApiError
src/api/http.ts         real client; adapts the as-built shapes (API_SPECIFICATION §11)
src/api/mock/           mock client, seeded from the prototypes; geometric stand-ins for segmentation/analysis (flagged mock)
src/app/session.tsx     auth session + demo role switch
src/components/         AppShell (header, role badge, menus) and shared UI (Button, Card, StatusChip, Table, Alert, ...)
src/pages/              Dashboard, CaseForm, Users, Plan, Audit, PlatformRules, Login, Report, DentistReview
src/workspace/          4-step workspace: step panels, right tool panel, status tracker
src/viewer/             ViewerEngine (Three.js), ViewerCanvas + useCaseScans (mesh + labels + confidence), mesh loaders
scripts/screenshots.mjs every screen at 1352×647 (prototype size)
scripts/e2e.mjs         end-to-end flow on the mock API (upload → ready → pick tooth → confirm → edit margin → measure → export → audit)
```

## What is real and what is stubbed

- POC screens call the endpoints of `API_SPECIFICATION.md`; with `VITE_API_MODE=real` they need the backend.
- Non-POC actions (crown edits, crown repair/export, notes, plan change, material rules, templates, dentist approve/comment) call the stub endpoints; a 501 `not_in_poc` answer shows a "Not part of the POC" toast, and the screens carry a notice.
- **Mock segmentation and analysis are not the model.** In mock mode teeth are split by height and arch angle and the margin is the tooth boundary loop; every such value is flagged `mock: true` and the UI shows a "Mock data" notice. Real values come only from the backend.

## Viewer

Scans load as non-indexed geometry so face *i* of the file is triangle *i* (labels are per original face). Colours: prototype palette (gum, ivory teeth, tan target) or 17 segmentation colours; raw/cleaned labels; colour map (confidence on step 1, undercut depth on step 2). Views Front/Top/Left/Right/Bottom/Reset, click-to-select tooth, two-click Measure, margin tube with draggable control points constrained to the surface, insertion arrow, contact markers, gum line. Step 2 zooms to the target tooth and hides the opposing jaw (Model list brings it back).

See `API_NOTES.md` for what the frontend expects from the backend beyond the spec.
