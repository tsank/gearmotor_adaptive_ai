# Five-Minute Jury Demo

1. Explain the architecture in 30 seconds: raw sensor data stays at the edge, and only compact features enter anomaly detection and orchestration.
2. Select `SCN-001` or `SCN-002` and run the investigation. Show the waveform, reduced STFT, anomaly family, hypotheses, evidence decision, diagnosis, action, and evaluation.
3. Highlight adaptive evidence and skipped sources for 45 seconds.
4. Run `SCN-005` to show `INSUFFICIENT_EVIDENCE`, data acquisition, and `ABSTAIN` as a safe decision under uncertainty.
5. Use the learning API or dashboard to show failure classification, validation, approval, policy application, and a before/after rerun.
6. If time permits, enter a jury scenario that is not in the bank and show `NOVEL_OR_UNRESOLVED` with behavioral evaluation only.

Pre-demo:

```bash
source gearmotor/bin/activate
python -m backend.demo.healthcheck
uvicorn backend.main:app --reload
cd frontend && npm run dev
```

The demo uses deterministic synthetic replay. It does not represent a live machine or claim that an LLM retrained itself.
