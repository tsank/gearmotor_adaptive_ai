# Gear-Motor Architecture

## Milestone 2 data path

```text
Scenario definition
  -> deterministic signal generator
  -> private full-resolution GeneratedSignal
  -> 5 second low-frequency observations / aligned 2 second HF burst
  -> edge quality checks, FFT, STFT, feature extraction
  -> compact VisualizationWindow and sparse replay events
  -> React waveform and STFT views
```

The generator uses the scenario seed with NumPy's local random generator. It models a shared 30-minute operating context sampled every 5 seconds and a scenario-timed 2-second high-frequency diagnostic burst. It includes shaft frequency, gear-mesh frequency and harmonics, noise, fault-specific impulses or modulation, RPM, temperature, current, and load. It is deliberately understandable rather than physically exact.

The edge processor owns raw high-frequency arrays. It calculates RMS, kurtosis, crest factor, dominant frequency, GMF and sideband energy, basic band energies, and a reduced STFT matrix. Quality checks detect invalid/missing values, clipping, excessive noise, and insufficient sampling rate.

Replay stores full-resolution data only in backend memory. REST and WebSocket responses expose compact features, at most 800 waveform points per window, reduced STFT values, quality status, and event metadata. Raw high-frequency data is never sent to the frontend, future LLM layer, or orchestration layer.

## Contracts

`POST /signals/generate` creates a run and returns a `SignalSummary`. `POST /runs/{run_id}/replay` processes windows and returns visualization windows plus events. Feature and summary endpoints expose stored compact results. `ws://localhost:8000/ws/runs/{run_id}` emits the stored replay events.

Milestone 2 does not include LangGraph, LLM calls, diagnosis, advanced anomaly classification, evaluation, or self-learning.

## Milestone 3 anomaly layer

The anomaly detector consumes only `SignalFeatures`. It combines interpretable rules with a deterministic normal baseline and per-feature z-scores. The baseline records means and standard deviations for RMS, kurtosis, crest factor, GMF energy, sideband energy, and high-band energy, plus dominant-frequency and operating-range metadata. It is held in a runtime repository and can be rebuilt through the baseline API.

Anomaly families are coarse signals, not diagnoses: `GEAR_MESH_ANOMALY`, `MISALIGNMENT_PATTERN`, `LUBRICATION_DEGRADATION_PATTERN`, `SENSOR_FAULT_PATTERN`, `SIGNAL_QUALITY_ANOMALY`, `UNKNOWN_ANOMALY`, and `NORMAL`. Rules produce reason codes such as `RMS_HIGH`, `GMF_ENERGY_HIGH`, `SIDEBAND_ENERGY_HIGH`, `BROADBAND_ENERGY_HIGH`, `IMPULSIVE_PATTERN`, and `SENSOR_QUALITY_WARNING`.

Severity is normalized to 0.0-1.0: 0.00-0.29 NORMAL, 0.30-0.49 WATCH, 0.50-0.69 MODERATE, 0.70-0.84 HIGH, and 0.85-1.00 CRITICAL. `AnomalyStateTracker` applies a two-window recovery debounce and emits sparse onset, escalation, family-change, and recovery events. It does not emit an event for every processed window.

`DiagnosticEvidence` is the downstream orchestration contract. It contains run/window context, coarse anomaly family, severity, feature values, reason codes, signal quality, static visual mapping, confidence, missing evidence, and notes. Poor quality produces `SIGNAL_QUALITY_ANOMALY` with reduced confidence instead of a mechanical fault. Missing scenario evidence is preserved on every evidence object and reduces confidence.

Milestone 3 endpoints are `GET /runs/{run_id}/anomalies`, `GET /runs/{run_id}/diagnostic-evidence`, `GET /runs/{run_id}/anomaly-summary`, `GET /baseline`, and `POST /baseline/rebuild`. WebSocket events include `anomaly_detected`, `anomaly_state_changed`, `anomaly_escalated`, `anomaly_recovered`, and `diagnostic_evidence_updated`. All payloads remain compact; raw high-frequency arrays never cross the API boundary.

## Milestone 4 diagnostic orchestration

LangGraph owns a deterministic, bounded diagnostic workflow and receives only `DiagnosticEvidence`. Its explicit topology is:

```text
START -> orchestration_intake -> context_retrieval -> hypothesis_generation
  -> evidence_sufficiency
  -> (sufficient -> confidence_update -> critic -> evidence_sufficiency)
  -> (partial/insufficient -> evidence_planner -> evidence_retrieval
      -> confidence_update -> critic -> evidence_sufficiency)
  -> closure -> END
```

The graph state contains run identity, compact diagnostic evidence, safe asset/operating/maintenance context, competing hypotheses, requested/acquired/unavailable evidence, sufficiency, confidence history, critic findings, node status, closure, events, and bounded metrics. It contains no hidden ground truth, root cause, evaluator metadata, or raw signal arrays.

Context retrieval exposes observable symptoms and generated operational records only. Deterministic tools selectively retrieve maintenance history, oil analysis, operator observations, asset metadata, OEM limits, historical incidents, and secondary sensor data. Missing tools return unavailable evidence and trigger fallback planning rather than an exception.

Hypotheses retain competing labels and explicit support/contradiction lists. Confidence is updated from deterministic evidence reliability weights and missing-evidence penalties; no model or future LLM may invent routing, sufficiency, confidence, or closure decisions. The critic flags unreliable, contradictory, stale, or unsupported evidence. Closure returns `READY_FOR_DIAGNOSIS`, `NEED_MORE_EVIDENCE`, `INSUFFICIENT_EVIDENCE`, `CONFLICTING_EVIDENCE`, or `NOVEL_OR_UNRESOLVED` after considering confidence separation, evidence quality, and iteration limits.

The orchestration API is `POST /runs/{run_id}/investigate` plus compact state, hypothesis, evidence, sufficiency, critic, and summary retrieval endpoints. `POST /orchestration/investigate` accepts jury-style compact evidence directly, including unknown anomaly families. LangGraph events report node activity, evidence decisions, confidence updates, critic findings, and closure. LLM integration remains optional and non-authoritative; self-learning and unrestricted graph mutation are intentionally excluded.

## Milestone 5 final output and evaluation

The graph extends only after deterministic closure:

```text
closure -> diagnosis_generation -> action_recommendation
  -> final_critic -> release_gate -> END
```

Diagnosis status, confidence, sufficiency, routing, action safety, and release are deterministic. A diagnosis cannot be `CONFIRMED_ENOUGH` or `PROBABLE` when closure is insufficient, conflicting, or unresolved. Actions are conservative: missing evidence produces data acquisition, novel conditions escalate, and sensor-quality evidence never produces a component-replacement recommendation.

The final critic checks evidence linkage, ignored missing evidence, confidence/sufficiency consistency, unsafe actions, unsupported causal claims, false synthesis, and contradictions. It returns `PASS`, `WARN`, or `BLOCK`; the release gate returns `APPROVED`, `APPROVED_WITH_WARNING`, `REVIEW_REQUIRED`, or `ABSTAIN`.

Evaluation is outside the diagnostic graph. Only the evaluator may read scenario-bank hidden ground truth. Jury runs receive behavioral scores with correctness unset. Evaluation covers diagnosis, abstention, sufficiency, efficiency, action quality, calibration, critic effectiveness, tool calls, and failure taxonomy, and emits a compact `evaluation_completed` event. No self-learning or policy adaptation is included.

Milestone 5 endpoints are `GET /runs/{run_id}/diagnosis`, `/actions`, `/final-critic`, `/final-result`, `/evaluation`, and `POST /runs/{run_id}/evaluate`. Optional language-model assistance may be added for wording or summaries, but deterministic status, confidence, sufficiency, safety, routing, and release policies remain authoritative. The final result contains no hidden ground truth or raw high-frequency arrays.

## Milestone 6 governed learning

Learning is an evaluator-side, approval-controlled loop:

```text
evaluation -> FailureRecord -> classifier -> LearningProposal
  -> validation (failed + related + control)
  -> approval -> versioned policy -> controlled rerun -> before/after
```

Failure records preserve evaluation metrics, evidence trace, policy version, and a context signature. The classifier maps failures to the lowest corrective layer: L1 context updates, L2 workflow selection, LC confidence calibration, L3 model proposals, or L4 capability proposals. L1/L2/LC are bounded and reviewable; L3/L4 never activate automatically.

Workflow policy is stored as JSON with append-only version history. Planning may use a learned context-specific evidence order, but deterministic sufficiency, confidence, closure, safety, and release gates remain authoritative. Calibration updates are separate from hypothesis ranking. Before/after validation checks the failed scenario, a related scenario, and an unaffected control; unsafe regressions reject the proposal.

The evaluator may inspect hidden ground truth; `FailureRecord` stores only evaluator outcomes and never enters diagnostic graph state. Jury cases produce behavioral evaluation with correctness unset and cannot promote a major policy change from one unknown-ground-truth run. Learning events and policy changes are compact and auditable. No self-modifying code, architecture rewriting, or unrestricted LLM-generated policy is allowed.

## Milestone 7 operational learning

Learning records are durably stored in SQLite at `data/gearmotor.sqlite3` through repository abstractions for failures, proposals, policy versions, approvals/audit events, experiments, run metrics, and calibration observations. Only metadata, compact features/evidence summaries, evaluation metrics, and policy state are persisted; raw HF arrays are excluded.

Policy JSON remains the human-readable active-policy artifact, while SQLite records policy-version lineage and audit history. Versions are immutable by convention, rollback restores a selected prior version without deleting newer history, and only explicitly approved L1/L2/LC changes can activate. L3/L4 remain proposal-only.

The scenario-bank batch runner executes identical seeded signal/replay/orchestration/diagnostic/evaluation flows across selected scenarios and repetitions. Analytics expose multi-run metrics, calibration buckets/ECE, failure clusters, before/after deltas with neutral changes marked as not improved, and A/B experiment means/sample counts. Candidate experiments never activate a policy automatically; regression findings can block activation. Audit events include proposal, validation, approval, application, rollback, and experiment completion.

Run metrics and calibration observations are also persisted in SQLite. Regression findings are exposed separately and classify accuracy/abstention drops as blocking while treating efficiency or calibration degradation as warnings. A candidate policy cannot be activated through the governed path when validation fails.

## Multi-rate sensor presentation

Operational context and diagnostic vibration are separate sensor classes. Each generated scenario creates a shared machine state over a 60-second, 1 Hz low-frequency history with RPM, motor current, temperature, and load. A diagnostic vibration burst is sampled from that same seeded state at 12.8 kHz for two seconds, positioned at 25-27 seconds inside the low-frequency context. `SensorTimeContext` validates the temporal containment.

The browser receives only 60-point LF histories, an at-most-800-point HF waveform, reduced STFT values, compact HF feature observations from 250 ms windows with 125 ms hops, and axis/marker metadata. Full HF arrays remain inside Python edge processing. Missing LF channels are represented as unavailable rather than synthesized; missing HF bursts become quality warnings and follow existing fallback/abstention logic.

`NodeTraceRecord` provides compact execution observability for every orchestration node through `/runs/{run_id}/trace`, `/trace/summary`, and `/node-results`. Trace payloads contain summaries, decisions, evidence identifiers, confidence changes, durations, and evaluation status, never raw arrays or hidden ground truth.

The frontend treats low-frequency telemetry as a 60-point rolling operational timeline and highlights the aligned 25-27 second HF burst. HF visualization uses only an 800-point waveform, reduced STFT, axis/marker metadata, and overlapping compact feature observations; missing LF channels and missing HF bursts remain explicitly unavailable. Replay windows are progressively revealed from the actual returned sequence, so the UI does not synthesize telemetry in the browser.
