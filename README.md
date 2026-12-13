# Gear-Motor Adaptive AI

**Evidence-driven industrial fault diagnostics and governed adaptive learning for rotating machinery**

An industrial AI reference implementation that combines multi-rate vibration signal analysis, shift-left time-series forecasting, interpretable anomaly detection, bounded agentic investigation and evaluation-driven workflow-policy adaptation. Built with Python, LangGraph, FastAPI, React/Vite and SQLite.

## Business problem

Industrial condition monitoring can identify unusual vibration patterns, but an anomaly is not necessarily a diagnosis. A maintenance engineer must distinguish possible mechanical faults from unreliable sensors, inspect competing explanations, decide what additional evidence is worth acquiring, and recommend an appropriate next action.

Gear-Motor Adaptive AI models this investigation as a structured decision process under uncertainty. It can seek additional evidence, qualify its confidence, abstain when evidence is insufficient, and propose reviewed improvements to the investigation policy after evaluation failures.

The project uses deterministic synthetic machine scenarios and pseudo-real-time replay. It is a research and demonstration implementation, not a live plant monitoring deployment.

## Architecture

```mermaid
flowchart TD
    A[Seeded machine scenario] --> B[Multi-rate telemetry generation]
    B --> S[Shift-left forecasting and drift analysis]
    B --> C[Edge signal processing and quality checks]
    C --> D[Compact features and anomaly detection]
    S --> U[Operational health and forecast dashboard]
    D --> E[LangGraph diagnostic investigation]
    E --> F[Hypotheses, evidence planner and retrieval]
    F --> G[Deterministic confidence and critic]
    G --> H{Evidence sufficient?}
    H -->|More investigation within bounds| F
    H -->|Sufficient or investigation closed| I[Diagnosis or abstention]
    I --> J[Recommended actions and final critic]
    J --> K[Release gate]
    K --> L[Independent evaluator]
    A -. Scenario labels, evaluation-side only .-> L
    L --> M[Failure analysis and proposal]
    M --> N[Scenario replay validation]
    N --> O{Human approval}
    O -->|Approved| P[Versioned policy and controlled rerun]
    P -. Bounded policy update .-> E
    O -->|Rejected| Q[Retain active policy]
```

Full-resolution vibration samples are processed in the Python signal layer, rather than passed to the frontend or diagnostic graph. Only compact features, reduced visualisation data, quality indicators and evidence records cross the interface. Scenario ground truth is reserved for the independent evaluator.

See [Architecture](docs/ARCHITECTURE.md) for workflow topology, data contracts and milestone-specific design details.

## Technical capabilities and implementation

### 1. Multi-rate synthetic telemetry and edge analytics

- Seeded scenarios represent shaft speed, gear-mesh harmonics, noise, fault-related impulses or modulation, current, temperature and load.
- The demo aligns a 60-second operational timeline sampled at 1 Hz with a two-second vibration burst sampled at 12.8 kHz.
- SciPy periodograms (FFT-based spectral estimation) and STFT expose frequency-domain and time-frequency behaviour. The default gear-mesh frequency is 480 Hz; the prototype sums spectral-bin power in a Â±20 Hz gear-mesh band, with surrounding Â±80 Hz power minus the central band forming a sideband indicator. The STFT is reduced to at most 64 frequency bins by 80 time bins and normalized for visualization. These are relative spectral features, not independently calibrated physical energy measurements.
- Features include RMS, kurtosis, crest factor, dominant frequency, gear-mesh and sideband energy, and frequency-band energy.
- Signal-quality checks cover missing or invalid data, clipping, excessive noise and inadequate sampling. Degraded data is flagged rather than interpreted as a mechanical fault.

**Implementation:** [signal processor](backend/services/signal_processor.py), [signal generator](backend/services/signal_generation.py).

### 2. Shift-left health forecasting

The [shift-left analyser](backend/services/shift_left.py) provides a complementary view of the low-frequency operational channels (RPM, motor current, temperature and load):

- A 15-minute forecast from a non-seasonal SARIMAX state-space model with order (1,1,0), equivalent to an ARIMA(1,1,0) specification without a deterministic trend; converged fits provide 95% model-based prediction intervals.
- Linear trend fallback when fitting fails or does not converge. Its spread is a heuristic rather than an equivalent model-based 95% interval.
- Threshold-crossing indicators, deviations relative to an initial baseline and a simple drift/change-point heuristic.
- A 0â100 heuristic health index, annotated diagnostic burst timing and missing-evidence indicators. Missing or inadequate histories are not forecast.

The intervention-horizon text and scheduled vibration capture are demonstration logic, not a learned remaining-useful-life estimate or autonomous sensor trigger. The shift-left view is exposed through `GET /runs/{run_id}/shift-left` and is covered by [API contract tests](tests/test_shift_left.py).

### 3. Interpretable anomaly detection

- A default statistical baseline records feature means and standard deviations. Its rebuild procedure generates nominal data with three fixed seeds and uses a floor on the standard deviation. Positive standardized feature deviations and explicit engineering thresholds complement one another.
- Coarse anomaly families include gear-mesh anomalies, misalignment patterns, lubrication degradation, sensor faults, bearing-impact patterns and signal-quality issues.
- Severity and reason codes retain the evidence behind an alert.
- Hysteresis and recovery debounce reduce redundant events and distinguish onset, escalation and recovery.

Anomaly families guide the investigation; they do not establish a root cause.

**Implementation:** [anomaly detector and state tracker](backend/services/anomaly_detection.py).

### 4. Evidence-driven agentic diagnostics

A compiled LangGraph StateGraph consists of 13 named nodes with explicit conditional routing and node-level timing. The default evidence-acquisition iteration budget is three. It coordinates a bounded, stateful investigation:

1. Retrieve available operating and maintenance context.
2. Construct competing diagnostic hypotheses with supporting and contradicting evidence.
3. Assess evidence sufficiency and select additional evidence sources if needed.
4. Retrieve relevant historical incidents, maintenance records, oil analysis, operator observations, asset metadata, OEM limits or secondary sensor observations, where available.
5. Update competing hypothesis scores using additive reliability-weighted supporting/contradicting evidence and missing-evidence penalties.
6. Critique unsupported or contradictory evidence and determine whether further investigation is necessary.
7. Close with an evidence-linked diagnosis, request for further data or explicit abstention.

**Decision mathematics.** For each hypothesis, the baseline implementation starts from a heuristic prior score and adds 0.25 times the reliability of each supporting item, subtracts 0.25 times the reliability of each contradicting item and subtracts 0.08 for each recorded missing discriminative item. The result is clipped to [0, 1]. These are heuristic confidence scores, not Bayesian posterior probabilities. Required evidence sets determine sufficiency, and the diagnostic status uses the highest-ranked score and its margin over the runner-up.

The planner selects the first eligible source in an anomaly-dependent priority list, with a context-specific workflow-policy override. The information-value, cost and latency fields are illustrative constants, not a computed value-of-information optimisation.

Routing, evidence selection, scoring, critic, closure and release decisions are implemented deterministically. The graph does not require an LLM or an API key. A future language-model layer could assist with wording without replacing these controls.

**Implementation:** [graph topology](backend/orchestration/graph.py), [node logic](backend/orchestration/nodes.py), [orchestration tests](tests/test_orchestration_core.py).

### 5. Conservative action recommendations and independent evaluation

- The investigation critic flags reliability and contradictions. The final critic specifically blocks certain interventions for unresolved/insufficient/conflicting diagnoses and actions that fail to address missing critical evidence.
- The release logic supports approval, warning, review or abstention; the current final-critic implementation generally returns PASS or BLOCK.
- Missing or conflicting evidence can trigger additional data acquisition rather than an unjustified component-replacement recommendation.
- The evaluator measures diagnostic performance, appropriate abstention, action quality, calibration, investigation efficiency and critic effectiveness.
- Known scenario labels are used on the evaluation and learning side, not in the diagnostic graph state. Unmapped or unknown scenarios use behavioural scoring without a diagnosis-correctness label. The overall evaluation score is the arithmetic mean of six component scores.

**Implementation:** [evaluation](backend/evaluation.py), [final-output tests](tests/test_final_outputs.py).

### 6. Governed adaptive learning

The adaptive learning mechanism operates on evaluation failures, not unconstrained autonomous code modification.

| Corrective layer | Adaptation |
|---|---|
| L1 | Context updates |
| L2 | Evidence acquisition and workflow selection |
| LC | Confidence calibration |
| L3 | Model improvement suggestions (proposal only) |
| L4 | Capability improvement suggestions (proposal only) |

The system classifies evaluation failures into corrective layers and creates candidate policy records. The implemented L2 proposal changes context-specific evidence retrieval order. L1 and LC can be classified and represented as proposals, but the current policy-store application logic merges workflow preferences rather than performing general knowledge-base or calibration-model updates.

The workflow requires validation before approval, and approval before application; L3/L4 changes cannot be applied. It reruns the failed scenario and two comparison scenarios. Current acceptance conditions are deliberately lightweight (the failed case is checked against its prior sufficiency score, while comparison scenarios are checked for nonnegative sufficiency); stronger paired regression criteria remain future work.

A reward calculation combines diagnosis, sufficiency, action and critic scores with penalties for tool usage, latency and excessive retrieval. This provides an interpretable workflow objective, not a trained reinforcement-learning policy.

SQLite repositories store learning records and experiment metadata alongside versioned JSON workflow policies. Rollback restores a previous policy while retaining history. Diagnostic state receives the selected workflow preferences, not hidden scenario labels.

**Implementation:** [learning service](backend/learning/service.py), [policy store](backend/learning/policy_store.py), [learning policy tests](tests/test_learning_policy.py).

### 7. Observability and experimentation

- Browser dashboard shows operational trends, vibration waveforms, time-frequency views, hypotheses, evidence decisions, diagnostic outcomes and learning analytics.
- Compact node traces record execution status, decisions, confidence changes and timing.
- Scenario-bank experiments replay selected scenarios against two stored policies and summarize overall score, tool calls and sufficiency by arm. Repetitions of a deterministic seed should not be treated as independent statistical evidence.
- Failure clustering, comparative metrics, a calibration-style dashboard and regression findings support multi-run review. The current calibration aggregation bins evaluation calibration scores; it is a prototype rather than a validated reliability diagram based on raw predicted confidence. Regression reporting is separate from the current policy approval/application flow.

**Implementation:** [learning analytics](backend/learning/analytics.py), [API routes](backend/api/routes.py).

## Technology stack

| Layer | Technology |
|---|---|
| Numerical signal processing | NumPy, SciPy (periodogram, STFT, statistical features) |
| Time-series forecasting | statsmodels SARIMAX, linear fallback |
| Typed contracts | Pydantic v2 |
| Adaptive investigation | LangGraph, typed evidence and bounded state transitions |
| Backend | FastAPI, REST and WebSocket |
| Frontend | React, Vite |
| Persistence | SQLite, versioned JSON policy artifacts |
| Testing | pytest, scenario-bank experiments and validation checks |

## Run locally

Clone the repository and create an isolated Python environment:

```bash
git clone https://github.com/tsank/gearmotor_adaptive_ai.git
cd gearmotor_adaptive_ai
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload
```

Open a second terminal from the repository root:

```bash
cd frontend
npm install
npm run dev
```

- API: http://localhost:8000
- Interactive API documentation: http://localhost:8000/docs
- UI: http://localhost:5173 (or the URL reported by Vite)

From the repository root, with the Python environment active:

```bash
pytest
python -m backend.demo.healthcheck
```

## Demonstrate the system

Use the scenario-bank UI to explore a seeded investigation:

1. Select `SCN-001` or `SCN-002` and inspect how the signal features lead to an anomaly alert, competing hypotheses, evidence acquisition and a final decision.
2. Follow node traces to see why the workflow requests or skips particular evidence.
3. Run `SCN-005` to inspect the documented insufficient-evidence/abstention demonstration.
4. Explore failure analysis, candidate-policy validation, approval and before/after rerun metrics.

See the [demonstration script](docs/DEMO_SCRIPT.md) for the full sequence and [technical Q&A](docs/JURY_QA.md) for design discussion.

## API and testing

Selected endpoints (the complete contract is available through FastAPI's interactive documentation):

| Purpose | Endpoint |
|---|---|
| Generate replay input | `POST /signals/generate` |
| Replay and extract features | `POST /runs/{run_id}/replay` |
| Shift-left forecasts | `GET /runs/{run_id}/shift-left` |
| Run diagnostic investigation | `POST /runs/{run_id}/investigate` |
| Inspect execution trace | `GET /runs/{run_id}/trace` |
| Retrieve final decision | `GET /runs/{run_id}/final-result` |
| Evaluate investigation | `POST /runs/{run_id}/evaluate` |
| Compare policies | `POST /experiments/scenario-bank` |
| Stream replay events | `WS /ws/runs/{run_id}` |

The repository contains 20 test modules, spanning signal processing, multirate telemetry, anomaly detection, shift-left forecasts, graph routing, API contracts, final decisions, evaluation, policy learning, persistence and UI trace contracts. The tests check, among other things, graph execution without an LLM, absence of hidden ground-truth fields in diagnostic output, missing-evidence handling and forecast output contracts. Run the test suite locally to establish the current pass status.

## Repository structure

```text
backend/
  api/             REST and WebSocket routes
  services/        Signal generation, processing, replay, anomaly and shift-left analysis
  orchestration/   LangGraph graph, nodes, tools and state
  learning/        Failure analysis, policy storage and experimental analytics
  models/          Typed domain and API contracts
  storage/         SQLite persistence
  demo/            Demonstration coordination
  evaluation.py    Scenario evaluation and component scoring
frontend/    React/Vite application
scenarios/   Five reproducible scenario definitions
policies/    Policy artifacts
tests/      Automated tests
data/       Data and local learning persistence
artifacts/  Plot, snapshot and report artifacts
docs/       Architecture and demonstration documentation
```

## Scope and limitations

- Synthetic signals are engineering-inspired illustrations rather than a validated digital twin of a particular asset.
- Diagnostic and calibration metrics are scenario-bank results, not evidence of field reliability or industrial performance improvement.
- Confidence values should not be interpreted as calibrated physical failure probabilities without additional field validation.
- The system provides maintenance decision support; autonomous machine control and unrestricted self-modifying code are outside scope.
- No automatic promotion of unapproved policies or model/capability proposals is intended by the application flow. The policy gates are prototype workflow checks, not a production authorization or safety-certification system.
- Future hardening includes baseline-vs-candidate regression enforcement across related/control scenarios, calibration using actual predicted confidence, and persistent audit/approval state with authenticated roles.
- This repository does not claim Bayesian inference, an optimal evidence planner, online model retraining or measured field performance.

## Author

Tarashankar Bandyopadhyay â Applied AI, industrial analytics and decision intelligence.

[GitHub profile](https://github.com/tsank)

