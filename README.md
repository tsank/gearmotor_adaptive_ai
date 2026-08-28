# Gear-Motor Adaptive AI Orchestration

Milestone 6 adds governed self-learning from evaluation failures: typed failure records, lowest-layer classification, versioned workflow proposals, approval-controlled reruns, calibration tracking, clustering, and before/after metrics. Architecture rewriting and unrestricted self-modification remain excluded.

Milestone 7 operationalizes learning with SQLite durability, multi-run analytics, calibration curves, policy rollback, scenario-bank batch experiments, regression monitoring, audit history, and a richer learning dashboard. Candidate policies remain inactive until deterministic validation and explicit approval.

## Structure

- `backend/`: FastAPI app, typed domain models, routes, and scenario loader
- `frontend/`: React/Vite scenario-bank interface and visualization placeholders
- `scenarios/`: five reproducible JSON scenario definitions
- `tests/`: backend API and validation tests
- `data/`: reserved for source and generated data
- `artifacts/`: reserved for plots, snapshots, and reports
- `docs/`: project documentation

Raw high-frequency samples remain inside Python signal-processing modules. REST, WebSocket, frontend, and any future AI layer receive only downsampled waveform points, reduced STFT matrices, compact features, and quality status.

## Local startup

Backend:

```bash
source bin/activate
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload
```

Run tests from the repository root:

```bash
pytest
```

Frontend, in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

The API is available at `http://localhost:8000`; the UI is available at the Vite URL, normally `http://localhost:5173`.

Milestone 2 signal endpoints are `POST /signals/generate`, `POST /runs/{run_id}/replay`, `GET /runs/{run_id}/features`, `GET /runs/{run_id}/signal-summary`, and `WS /ws/runs/{run_id}`.

Milestone 3 adds `GET /runs/{run_id}/anomalies`, `GET /runs/{run_id}/diagnostic-evidence`, `GET /runs/{run_id}/anomaly-summary`, `GET /baseline`, and `POST /baseline/rebuild`.

Milestone 4 adds `POST /runs/{run_id}/investigate`, `POST /orchestration/investigate`, and orchestration state, hypotheses, evidence, sufficiency, critic, and summary endpoints. The graph uses explicit conditional edges and a maximum iteration limit. It never receives hidden scenario ground truth or raw high-frequency arrays.

Milestone 5 adds `GET /runs/{run_id}/diagnosis`, `/actions`, `/final-critic`, `/final-result`, `/evaluation`, and `POST /runs/{run_id}/evaluate`. Final outputs are evidence-linked and conservative. Insufficient, conflicting, or novel cases abstain or request data instead of forcing a diagnosis. Ground truth is available only to the separate evaluator, never to the diagnostic graph.

Milestone 6 adds `/learning/failures`, `/learning/proposals`, `/learning/analyze/{run_id}`, proposal validation/approval/rejection/application endpoints, `/learning/policy`, `/learning/policy/history`, `/learning/metrics`, `/learning/clusters`, `/runs/{run_id}/rerun-with-policy`, and `/runs/{run_id}/before-after`. Policy updates are versioned and require validation and approval.

Milestone 7 adds `POST /experiments/scenario-bank`, `GET /experiments/{experiment_id}`, `/learning/calibration`, `/learning/audit`, `/learning/before-after`, `/learning/clusters`, and `POST /learning/policies/{version_id}/rollback`. The SQLite database stores durable learning metadata and never stores raw sensor arrays.

Regression findings are available from `/learning/regressions`; blocking findings prevent policy activation through the approval-controlled workflow.

Milestone 8 adds the jury demo coordinator: `POST /demo/run`, `GET /demo/{run_id}/state`, `POST /demo/{run_id}/reset`, and `GET /demo/health`. See [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) for the five-minute presentation sequence. The browser UI labels synthetic telemetry as pseudo-real-time replay, shows the full lifecycle, and preserves audit history when resetting transient run state.

The jury analytics view separates 1 Hz operational context over 60 seconds from a 12.8 kHz, 2-second diagnostic vibration burst at 25-27 seconds. The LF trends, HF waveform/STFT, and 250/125 ms diagnostic feature trends are all derived from the same deterministic generated machine state. Node traces are available from `/runs/{run_id}/trace` and related endpoints.

Anomaly families are deliberately not diagnoses. The detector identifies coarse engineering patterns and separates poor signal quality from machine anomalies. A sparse state tracker emits anomaly onset, escalation, family changes, and recovery using hysteresis. `DiagnosticEvidence` is ready for a later orchestration layer, but no LangGraph or LLM code exists yet.
