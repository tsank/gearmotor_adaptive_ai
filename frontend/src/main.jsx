import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

const API = "http://127.0.0.1:8001";
const stages = [
  "Scenario",
  "Signal",
  "Edge features",
  "Anomaly",
  "Investigation",
  "Diagnosis",
  "Action",
  "Evaluation",
  "Learning",
];
const channels = [
  ["rpm", "RPM"],
  ["motor_current", "Motor current"],
  ["temperature", "Temperature"],
  ["load", "Load"],
];
const formatDuration = (duration) => {
  if (duration == null) return "Not measured";
  return `${duration < 1 ? duration.toFixed(3) : duration.toFixed(1)} ms`;
};

function Sparkline({
  values = [],
  anomalyPoints = [],
  anomalyObservations = [],
  context,
  changePoint,
  forecast,
}) {
  const forecastValues = forecast?.forecast_values || [];
  const intervalValues = [
    ...(forecast?.lower_interval || []),
    ...(forecast?.upper_interval || []),
  ];
  const chartValues = [...values, ...forecastValues, ...intervalValues];
  const observedLow = chartValues.length ? Math.min(...chartValues) : 0;
  const observedHigh = chartValues.length ? Math.max(...chartValues) : 1;
  const observedSpan = Math.max(0.0001, observedHigh - observedLow);
  const low = observedLow - observedSpan * 0.18;
  const high = observedHigh + observedSpan * 0.18;
  const points = values
    .map(
      (value, index) =>
        `${(index * 100) / Math.max(1, values.length - 1)},${100 - ((value - low) / Math.max(0.0001, high - low)) * 100}`,
    )
    .join(" ");
  const forecastPoints = forecastValues
    .map(
      (value, index) =>
        `${100 + ((index + 1) * 30) / forecastValues.length},${100 - ((value - low) / Math.max(0.0001, high - low)) * 100}`,
    )
    .join(" ");
  const upperPoints = (forecast?.upper_interval || [])
    .map(
      (value, index) =>
        `${100 + ((index + 1) * 30) / forecastValues.length},${100 - ((value - low) / Math.max(0.0001, high - low)) * 100}`,
    )
    .join(" ");
  const lowerPoints = (forecast?.lower_interval || [])
    .map(
      (value, index) =>
        `${100 + ((index + 1) * 30) / forecastValues.length},${100 - ((value - low) / Math.max(0.0001, high - low)) * 100}`,
    )
    .reverse()
    .join(" ");
  const start = context?.window_start ? Date.parse(context.window_start) : 0;
  const end = context?.window_end ? Date.parse(context.window_end) : 0;
  const span = Math.max(1, end - start);
  return (
    <svg className="sparkline" viewBox="0 0 130 100" preserveAspectRatio="none">
      <polyline points={points} />
      {forecastValues.length > 0 && (
        <line className="now-marker" x1="100" x2="100" y1="0" y2="100">
          <title>NOW · observed data ends here</title>
        </line>
      )}
      {forecastValues.length > 0 && (
        <polygon
          className="forecast-band"
          points={`${upperPoints} ${lowerPoints}`}
        />
      )}
      {forecastValues.length > 0 && (
        <polyline
          className="forecast-line"
          points={`100,${100 - ((values.at(-1) - low) / Math.max(0.0001, high - low)) * 100} ${forecastPoints}`}
        />
      )}
      {changePoint?.detected && (
        <line
          className="change-point-marker"
          x1={(changePoint.onset_elapsed_seconds / 1800) * 100}
          x2={(changePoint.onset_elapsed_seconds / 1800) * 100}
          y1="0"
          y2="100"
        >
          <title>{`Change point · ${changePoint.onset_timestamp}`}</title>
        </line>
      )}
      {anomalyPoints.map((point) => {
        const x = ((Date.parse(point.timestamp) - start) / span) * 100;
        const y =
          100 - ((point.value - low) / Math.max(0.0001, high - low)) * 100;
        return (
          <circle
            className="anomaly-marker"
            key={`${point.channel}-${point.timestamp}`}
            cx={Math.max(0, Math.min(100, x))}
            cy={Math.max(2, Math.min(98, y))}
            r="2.2"
          >
            <title>{`${point.reason_code} · ${point.severity} · score ${point.score.toFixed(2)}`}</title>
          </circle>
        );
      })}
      {anomalyObservations.map((observation, index) => {
        const value = values[index];
        if (value === undefined || !observation.anomaly_detected) return null;
        const runJury = async () => {
          if (!juryText.trim()) return;
          setRunning(true);
          try {
            const generated = await fetch(`${API}/demo/run`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ jury_scenario: juryText }),
            }).then((response) => response.json());
            const scenario = await fetch(
              `${API}/scenarios/${generated.scenario_id}`,
            ).then((response) => response.json());
            setSelected(scenario);
            await run(generated.scenario_id);
          } catch (caught) {
            setError(caught.message || "Run failed. Check the backend.");
          } finally {
            setRunning(false);
          }
        };
        const x = (index * 100) / Math.max(1, values.length - 1);
        const y = 100 - ((value - low) / Math.max(0.0001, high - low)) * 100;
        return (
          <circle
            className="anomaly-marker"
            key={`anomaly-${index}`}
            cx={x}
            cy={Math.max(2, Math.min(98, y))}
            r="2.2"
          >
            <title>{`Anomaly · score ${observation.anomaly_score.toFixed(2)} · ${observation.reason_codes.join(", ") || "backend detector"}`}</title>
          </circle>
        );
      })}
    </svg>
  );
}
function ScenarioControls({
  scenarios,
  selected,
  onSelect,
  onRun,
  onJury,
  juryText,
  setJuryText,
  running,
  onReset,
}) {
  return (
    <>
      <section className="scenario-panel">
        <div>
          <p className="eyebrow">Gear-motor adaptive AI copilot</p>
          <h1>See the machine think.</h1>
          <p className="lede">
            Engineering analytics from operating context to evidence-backed
            action.
          </p>
        </div>
        <div className="scenario-controls">
          <label>
            Scenario bank
            <select
              value={selected?.scenario_id || ""}
              onChange={(event) => onSelect(event.target.value)}
            >
              <option value="">Select a scenario</option>
              {scenarios.map((item) => (
                <option key={item.scenario_id} value={item.scenario_id}>
                  {item.title}
                </option>
              ))}
            </select>
          </label>
          <button disabled={!selected || running} onClick={onRun}>
            {running ? "Processing..." : "Run investigation"}
          </button>
          <button className="secondary" disabled={running} onClick={onReset}>
            Reset run
          </button>
        </div>
      </section>
      <section className="jury-row">
        <div>
          <p className="eyebrow">New scenario</p>
          <strong>Describe observable conditions, not a diagnosis.</strong>
        </div>
        <textarea
          value={juryText}
          onChange={(event) => setJuryText(event.target.value)}
          placeholder="Intermittent vibration after maintenance; temperature normal..."
        />
        <button disabled={running || !juryText.trim()} onClick={onJury}>
          Generate world
        </button>
      </section>
    </>
  );
}
function Summary({ evidence, orchestration, evaluation, learning }) {
  const item = evidence.at(-1);
  const diagnosis = orchestration?.diagnosis;
  const action = orchestration?.recommended_actions?.[0];
  const tone = (label, severity = 0) => {
    const value = String(label || "").toUpperCase();
    return value.includes("FAILED") || severity >= 0.85
      ? "tone-red"
      : value.includes("INSUFFICIENT") ||
          value.includes("ABSTAIN") ||
          severity >= 0.3
        ? "tone-amber"
        : "tone-green";
  };
  return (
    <section className="decision-summary">
      <article
        className={`decision-card ${tone(item?.anomaly_family, item?.severity)}`}
      >
        <p className="eyebrow">What we detected</p>
        <h2>{item?.anomaly_family || "Awaiting signal"}</h2>
        <strong>
          {item
            ? `${Math.round(item.severity * 100)}% severity · ${Math.round(item.confidence * 100)}% confidence`
            : "Select a scenario to begin"}
        </strong>
        <p>{item?.reason_codes?.join(" · ") || "No reason codes yet"}</p>
        <p>
          Evidence:{" "}
          {orchestration?.evidence_acquired
            ?.map((source) => source.evidence_type)
            .join(" · ") || "Pending"}
        </p>
      </article>
      <article
        className={`decision-card decision-primary ${tone(diagnosis?.diagnosis_status, diagnosis?.primary_confidence)}`}
      >
        <p className="eyebrow">Why we believe it / recommend</p>
        <h2>{diagnosis?.primary_hypothesis || "Pending orchestration"}</h2>
        <strong>
          {diagnosis
            ? `${diagnosis.diagnosis_status} · ${Math.round(diagnosis.primary_confidence * 100)}% sure`
            : "Evidence first"}
        </strong>
        <p>
          {diagnosis?.explanation ||
            "Competing hypotheses are tested against compact evidence."}
        </p>
        <p>{action?.description || "Recommended action pending."}</p>
      </article>
      <article
        className={`decision-card ${tone(evaluation?.diagnosis_correct === false ? "FAILED" : evaluation ? "APPROVED" : "PENDING")}`}
      >
        <p className="eyebrow">Evaluation / learning</p>
        <h2>
          {evaluation
            ? `${Math.round(evaluation.overall_score * 100)} / 100`
            : "Pending"}
        </h2>
        <p>
          {evaluation?.diagnosis_correct === null
            ? "Behavioral evaluation · no trusted ground truth"
            : evaluation
              ? `Diagnosis ${evaluation.diagnosis_correct ? "correct" : "needs review"}`
              : "Independent evaluation pending"}
        </p>
        <p>
          {learning
            ? `${learning.failure_type} · layer ${learning.failure_layer}`
            : "Learning analysis pending"}
        </p>
      </article>
    </section>
  );
}
function ShiftLeft({ summary }) {
  if (!summary) return null;
  const detected = summary.earliest_change_point;
  const risk = summary.forecasts.some(
    (item) => item.predicted_threshold_crossing,
  )
    ? "WATCH"
    : "NORMAL";
  const formatForecast = (item) => {
    if (!item.current_value || !item.forecast_values?.length)
      return `${item.channel}: unavailable`;
    const value = item.forecast_values.at(-1).toFixed(2);
    const interval = `${item.lower_interval.at(-1).toFixed(2)}–${item.upper_interval.at(-1).toFixed(2)}`;
    return `${item.channel}: ${value} · 95% ${interval}${item.threshold_crossing_range ? ` · crossing ${item.threshold_crossing_range}` : ""}`;
  };
  return (
    <section className="shift-left">
      <div className="section-header">
        <div>
          <p className="eyebrow">Shift-left intelligence</p>
          <h2>Act before the failure</h2>
        </div>
        <strong className={summary.health_index < 75 ? "risk" : "healthy"}>
          Health {summary.health_index.toFixed(0)} / 100
        </strong>
      </div>
      <div className="shift-grid">
        <div>
          <span>Health Index</span>
          <strong>{summary.health_index.toFixed(0)} / 100</strong>
          <small>
            {summary.health_index_trend} · delta{" "}
            {summary.health_delta_recent.toFixed(1)}
          </small>
          <p>
            {summary.health_contributors.join(" · ") ||
              "No leading contributors"}
          </p>
        </div>
        <div>
          <span>Change Point</span>
          <strong>{detected ? "Detected" : "Not detected"}</strong>
          <small>
            {detected
              ? `${detected.onset_elapsed_seconds.toFixed(0)}s into window · ${Math.round(detected.confidence * 100)}% strength`
              : "No sustained shift"}
          </small>
          <p>{detected?.onset_timestamp || "No onset timestamp"}</p>
          <p>
            {summary.change_points
              .filter((item) => item.detected)
              .map((item) => item.channel)
              .join(", ") || "No affected channels"}
          </p>
        </div>
        <div>
          <span>Forecast Risk</span>
          <strong>{risk}</strong>
          <small>15 min horizon · prediction interval</small>
          {summary.forecasts.map((item) => (
            <p key={item.channel}>{formatForecast(item)}</p>
          ))}
        </div>
        <div>
          <span>Estimated Intervention Horizon</span>
          <strong>{summary.intervention_horizon || "Not reliable yet"}</strong>
          <small>
            {summary.intervention_horizon_range || "Insufficient support"}
          </small>
        </div>
        <div>
          <span>Evidence Sufficiency</span>
          <strong>
            {summary.evidence_sufficiency_status} ·{" "}
            {summary.evidence_sufficiency_score.toFixed(2)}
          </strong>
          <small>
            Missing: {summary.missing_evidence.join(", ") || "None"}
          </small>
          <p>
            Next:{" "}
            {summary.next_best_evidence.join(", ") || "No additional evidence"}
          </p>
        </div>
        <div>
          <span>HF Capture</span>
          <strong>
            {summary.hf_trigger_mode.replaceAll("_", " ").toUpperCase()}
          </strong>
          <small>{summary.hf_trigger_time || "No capture time"}</small>
          <p>{summary.hf_trigger_reason.join(" + ")}</p>
        </div>
      </div>
      <div className="shift-note">{summary.context_notes.join(" ")}</div>
    </section>
  );
}
function MachineCondition({ window, summary, evidence }) {
  const values = window?.telemetry || {};
  const anomalyPoints = window?.lf_anomaly_points || [];
  const changePoints = summary?.change_points || [];
  return (
    <section className="machine-visuals">
      <section className="telemetry-panel">
        <div className="section-header">
          <div>
            <p className="eyebrow">Operational context · 0.2 Hz</p>
            <h2>30-minute LF trends</h2>
          </div>
          <span>Solid = observed · dotted = forecast · NOW = boundary</span>
        </div>
        <div className="trend-grid">
          {channels.map(([key, label]) => (
            <article
              className={`trend-card ${values[key]?.length ? "" : "unavailable"}`}
              key={key}
            >
              <div>
                <span>{label}</span>
                <strong>{values[key]?.at(-1)?.toFixed(2) || "--"}</strong>
              </div>
              {values[key]?.length ? (
                <p className="trend-value-note">
                  Latest observed · 30-min average{" "}
                  {(
                    values[key].reduce((total, value) => total + value, 0) /
                    values[key].length
                  ).toFixed(2)}
                </p>
              ) : (
                <p className="trend-value-note">Unavailable</p>
              )}
              <Sparkline
                values={values[key] || []}
                anomalyPoints={anomalyPoints.filter(
                  (point) => point.channel === key,
                )}
                changePoint={changePoints.find(
                  (point) => point.channel === key,
                )}
                context={window?.time_context}
                forecast={summary?.forecasts?.find(
                  (item) => item.channel === key,
                )}
              />
            </article>
          ))}
        </div>
        <div className="burst-ruler">
          <span>0 min</span>
          <b>HF diagnostic burst aligned</b>
          <span>30 min</span>
        </div>
      </section>
      <section className="vibration-panel">
        <div className="section-header">
          <div>
            <p className="eyebrow">Diagnostic burst · 12.8 kHz × 2 sec</p>
            <h2>Waveform / plasma STFT</h2>
          </div>
          <span>{evidence?.at(-1)?.anomaly_family === "BEARING_FAILURE_PATTERN" ? "Bearing impacts · broadband energy" : "GMF 480 Hz · sidebands"}</span>
        </div>
        <div className="vibration-grid">
          <svg viewBox="0 0 800 180" className="waveform">
            <polyline
              points={
                window?.waveform_ds
                  .map(
                    (value, index) =>
                      `${(index * 800) / Math.max(1, window.waveform_ds.length - 1)},${90 - value * 55}`,
                  )
                  .join(" ") || ""
              }
            />
          </svg>
          <div className="heatmap">
            {(window?.stft || []).flatMap((row, rowIndex) =>
              row.map((value, columnIndex) => (
                <i
                  key={`${rowIndex}-${columnIndex}`}
                  style={{ opacity: 0.08 + value * 0.92 }}
                />
              )),
            )}
          </div>
        </div>
      </section>
      <section className="feature-panel">
        <p className="eyebrow">Diagnostic indicators · HF DSP</p>
        <div className="feature-grid">
          {[
            "rms",
            "kurtosis",
            "crest_factor",
            "gmf_energy",
            "sideband_energy",
          ].map((key) => (
            <article key={key}>
              <span>{key.replaceAll("_", " ")}</span>
              <Sparkline
                values={(window?.hf_feature_observations || []).map(
                  (item) => item.features[key] || 0,
                )}
                anomalyObservations={window?.hf_feature_observations || []}
              />
            </article>
          ))}
        </div>
      </section>
      <div className="edge-strip">
        <strong>LF context</strong>
        <span>→</span>
        <strong>HF burst</strong>
        <span>→</span>
        <strong>Edge processing</strong>
        <span>→</span>
        <strong>Compact features</strong>
        <span>RAW HF TO AI: NO</span>
      </div>
    </section>
  );
}
function ExecutionTrace({ trace }) {
  const [selected, setSelected] = useState(null);
  return (
    <section className="trace-panel">
      <div className="section-header">
        <div>
          <p className="eyebrow">Execution observability</p>
          <h2>Execution Trace</h2>
        </div>
        <span className="time-readout">{trace.length} nodes</span>
      </div>
      <div className="trace-map">
        {trace.map((item, index) => (
          <button
            className={`trace-node ${item.status.toLowerCase()}`}
            key={item.node_id}
            onClick={() => setSelected(item)}
          >
            <small>{String(index + 1).padStart(2, "0")}</small>
            <strong>{item.node_name}</strong>
            <span>{item.status}</span>
          </button>
        ))}
      </div>
      <div className="trace-table">
        <div className="trace-row trace-head">
          <span>Node</span>
          <span>Status</span>
          <span>Input</span>
          <span>Output</span>
          <span>Duration</span>
          <span>Evaluation</span>
        </div>
        {trace.map((item, index) => (
          <button
            className="trace-row"
            key={`${item.node_id}-row`}
            onClick={() => setSelected(item)}
          >
            <span>
              {index + 1}. {item.node_name}
            </span>
            <span>{item.status}</span>
            <span>{item.input_summary}</span>
            <span>{item.output_summary}</span>
            <span>{formatDuration(item.duration_ms)}</span>
            <span>{item.evaluation_status || "Not evaluated"}</span>
          </button>
        ))}
      </div>
      {selected && (
        <article className="trace-detail">
          <button onClick={() => setSelected(null)}>Close</button>
          <p className="eyebrow">{selected.node_name}</p>
          <b>INPUT</b>
          <p>{selected.input_summary}</p>
          <b>ACTIVITY</b>
          <p>{selected.decision_summary}</p>
          <b>OUTPUT</b>
          <p>{selected.output_summary}</p>
          <b>EVIDENCE</b>
          <p>
            In: {selected.evidence_in.join(" · ") || "None"} / Out:{" "}
            {selected.evidence_out.join(" · ") || "None"}
          </p>
          <b>TIMING</b>
          <p>{formatDuration(selected.duration_ms)}</p>
        </article>
      )}
    </section>
  );
}
function App() {
  const [scenarios, setScenarios] = useState([]);
  const [selected, setSelected] = useState(null);
  const [window, setWindow] = useState(null);
  const [evidence, setEvidence] = useState([]);
  const [orchestration, setOrchestration] = useState(null);
  const [evaluation, setEvaluation] = useState(null);
  const [learning, setLearning] = useState(null);
  const [shiftLeft, setShiftLeft] = useState(null);
  const [trace, setTrace] = useState([]);
  const [juryText, setJuryText] = useState("");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    fetch(`${API}/scenarios`)
      .then((response) => response.json())
      .then((items) => {
        setScenarios(items);
        setSelected(
          items.find((item) => item.scenario_id === "SCN-002") || items[0],
        );
      })
      .catch(() =>
        setError("Backend unavailable. Start FastAPI on port 8001."),
      );
  }, []);
  const reset = () => {
    setWindow(null);
    setEvidence([]);
    setOrchestration(null);
    setEvaluation(null);
    setLearning(null);
    setShiftLeft(null);
    setTrace([]);
    setError("");
  };
  const run = async (scenarioId = selected?.scenario_id) => {
    if (!scenarioId) return;
    setRunning(true);
    reset();
    try {
      const generated = await fetch(`${API}/signals/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario_id: scenarioId, duration_seconds: 2 }),
      }).then((response) => response.json());
      const replay = await fetch(`${API}/runs/${generated.run_id}/replay`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      }).then((response) => response.json());
      setWindow(replay.windows.at(-1));
      setEvidence(
        await fetch(`${API}/runs/${generated.run_id}/diagnostic-evidence`).then(
          (response) => response.json(),
        ),
      );
      setOrchestration(
        await fetch(`${API}/runs/${generated.run_id}/investigate`, {
          method: "POST",
        }).then((response) => response.json()),
      );
      setEvaluation(
        await fetch(`${API}/runs/${generated.run_id}/evaluate`, {
          method: "POST",
        }).then((response) => response.json()),
      );
      setLearning(
        await fetch(`${API}/learning/analyze/${generated.run_id}`, {
          method: "POST",
        }).then((response) => response.json()),
      );
      setShiftLeft(
        await fetch(`${API}/runs/${generated.run_id}/shift-left`).then(
          (response) => response.json(),
        ),
      );
      setTrace(
        await fetch(`${API}/runs/${generated.run_id}/trace`).then((response) =>
          response.json(),
        ),
      );
    } catch (caught) {
      setError(caught.message || "Run failed. Check the backend.");
    } finally {
      setRunning(false);
    }
  };
  const runJury = async () => {
    if (!juryText.trim()) return;
    setRunning(true);
    try {
      const generated = await fetch(`${API}/demo/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jury_scenario: juryText }),
      }).then((response) => response.json());
      const scenario = await fetch(
        `${API}/scenarios/${generated.scenario_id}`,
      ).then((response) => response.json());
      setSelected(scenario);
      await run(generated.scenario_id);
      setError("Additional context would improve this scenario.");
      setRunning(false);
    } catch (caught) {
      setError(caught.message || "Run failed. Check the backend.");
      setRunning(false);
    }
  };
  return (
    <main>
      <ScenarioControls
        scenarios={scenarios}
        selected={selected}
        onSelect={(id) =>
          setSelected(scenarios.find((item) => item.scenario_id === id) || null)
        }
        onRun={() => run()}
        onJury={runJury}
        juryText={juryText}
        setJuryText={setJuryText}
        running={running}
        onReset={reset}
      />
      <Summary
        evidence={evidence}
        orchestration={orchestration}
        evaluation={evaluation}
        learning={learning}
      />
      <ShiftLeft summary={shiftLeft} />
      <Lifecycle active={orchestration ? 8 : window ? 3 : 0} />
      <MachineCondition window={window} summary={shiftLeft} evidence={evidence} />
      <ExecutionTrace trace={trace} />
      <details className="technical">
        <summary>Technical details</summary>
        <pre>
          {JSON.stringify(
            { evidence: evidence.at(-1), orchestration, evaluation },
            null,
            2,
          )}
        </pre>
      </details>
      {error && <p className="error-banner">{error}</p>}
    </main>
  );
}
function Lifecycle({ active }) {
  return (
    <section className="lifecycle">
      {stages.map((stage, index) => (
        <div className={index <= active ? "complete" : ""} key={stage}>
          <span>{String(index + 1).padStart(2, "0")}</span>
          <b>{stage}</b>
        </div>
      ))}
    </section>
  );
}
createRoot(document.getElementById("root")).render(<App />);
