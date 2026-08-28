# Jury Q&A

**Is this real-time data?** No. It is deterministic synthetic telemetry replayed with pseudo-real-time windows for a repeatable demo.

**Why is STFT done at the edge?** High-frequency vibration is transformed into compact diagnostic features close to the signal source, reducing traffic and latency.

**Is raw vibration sent to the LLM?** No. Raw arrays stay in the Python edge-processing path; the orchestration layer receives compact evidence only.

**What is self-learning?** Governed updates to workflow preferences, context metadata, and confidence calibration based on evaluated failures. L3/L4 changes remain proposals.

**Can it handle an unseen failure?** Yes. It can preserve competing hypotheses, request evidence, escalate, and close as novel or unresolved instead of forcing a known label.

**What happens when data is missing?** Missing evidence is explicit. The planner tries fallback sources, lowers confidence, and can abstain safely.

**Can it make unsafe changes automatically?** No. Policy changes require validation and approval. The final critic can block unsafe actions.

**What does the LLM do versus deterministic logic?** An optional LLM may improve wording or summaries. Routing, sufficiency, confidence, safety, and release decisions remain deterministic.

**How is evaluation different from testing?** Tests check whether the workflow behaves as designed. Evaluation checks decision quality, evidence use, calibration, efficiency, and action appropriateness.

**How would this connect to a real plant?** Replace the synthetic generator with an industrial gateway or historian adapter while retaining edge processing, compact evidence contracts, orchestration policies, and approval controls.