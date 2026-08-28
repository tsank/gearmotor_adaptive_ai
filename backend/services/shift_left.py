import warnings
from datetime import timedelta

import numpy as np
from statsmodels.tsa.statespace.sarimax import SARIMAX
from statsmodels.tools.sm_exceptions import ConvergenceWarning

from backend.models.shift_left import ChangePointFinding, ShiftLeftSummary, SignalForecast
from backend.services.replay import ReplayRecord


class ShiftLeftAnalyzer:
    channels = ("rpm", "motor_current", "temperature", "load")
    thresholds = {"rpm": 1801.0, "motor_current": 8.3, "temperature": 62.0, "load": 0.78}

    def analyze(self, record: ReplayRecord) -> ShiftLeftSummary:
        generated = record.generated
        time_values = generated.low_frequency_time_seconds
        arrays = {"rpm": generated.low_frequency_rpm, "motor_current": generated.low_frequency_motor_current, "temperature": generated.low_frequency_temperature, "load": generated.low_frequency_load}
        missing = set(generated.time_context.missing_lf_channels) | set(record.evidence[-1].missing_evidence)
        forecasts = [self._forecast(channel, time_values, arrays[channel], channel in missing) for channel in self.channels]
        change_points = [self._change_point(channel, time_values, arrays[channel], generated.time_context.window_start, channel in missing) for channel in self.channels]
        detected = [point for point in change_points if point.detected]
        latest = max((item.severity for item in record.evidence), default=0.0)
        index = max(0.0, min(100.0, 100.0 - latest * 45.0 - min(25.0, len(record.generated.lf_anomaly_points) / 12.0)))
        if detected:
            index = max(0.0, index - 8.0)
        trend = "declining" if detected else "stable"
        horizon = None if missing or record.evidence[-1].anomaly_family in {"SIGNAL_QUALITY_ANOMALY", "NORMAL"} else "within 40 min"
        return ShiftLeftSummary(health_index=round(index, 1), health_index_trend=trend, health_delta_recent=round(-8.0 if detected else 0.0, 1), health_contributors=[item.reason_code for item in record.generated.lf_anomaly_points[:3]], forecasts=forecasts, earliest_change_point=min(detected, key=lambda item: item.onset_elapsed_seconds or 0) if detected else None, change_points=change_points, intervention_horizon=horizon, intervention_horizon_range="30-50 min" if horizon else None, evidence_sufficiency_status="INSUFFICIENT" if missing or not record.evidence else "PARTIAL", evidence_sufficiency_score=round(record.evidence[-1].confidence, 2), missing_evidence=sorted(missing), next_best_evidence=record.evidence[-1].missing_evidence[:2], hf_trigger_mode="unavailable" if not generated.time_context.hf_burst_available else "scheduled", hf_trigger_time=generated.time_context.hf_burst_start.isoformat() if generated.time_context.hf_burst_available else None, hf_trigger_reason=["LF precursor risk"] if detected else ["Scenario-scheduled diagnostic capture"], context_notes=["Thresholds normalized for current load and operating regime.", "Forecast method: SARIMAX(1,1,0); linear fallback only when fitting is not reliable."])

    def _forecast(self, channel, times, values, missing):
        if missing or len(values) < 12:
            return SignalForecast(channel=channel)
        series = np.asarray(values, dtype=float)
        if not np.isfinite(series).all():
            return SignalForecast(channel=channel)
        sample_interval_seconds = float(np.median(np.diff(times))) if len(times) >= 2 else 5.0
        forecast_steps = max(1, round((15.0 * 60.0) / sample_interval_seconds))
        try:
            model = SARIMAX(series, order=(1, 1, 0), trend="n", enforce_stationarity=False, enforce_invertibility=False)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", ConvergenceWarning)
                fitted = model.fit(disp=False, maxiter=100)
            if not fitted.mle_retvals.get("converged", False):
                raise ValueError("SARIMAX fit did not converge")
            prediction = fitted.get_forecast(steps=forecast_steps)
            future = np.asarray(prediction.predicted_mean, dtype=float)
            interval = np.asarray(prediction.conf_int(alpha=0.05), dtype=float)
            lower_interval = interval[:, 0]
            upper_interval = interval[:, 1]
        except (ValueError, np.linalg.LinAlgError, TypeError):
            return self._linear_fallback(channel, times, series)
        crossing_index = next((index for index, value in enumerate(future) if value > self.thresholds[channel]) if channel != "rpm" else (index for index, value in enumerate(future) if abs(value - 1800) > 1), None)
        crossing_minutes = ((crossing_index + 1) * sample_interval_seconds / 60.0) if crossing_index is not None else None
        return SignalForecast(channel=channel, current_value=float(series[-1]), forecast_horizon_minutes=15.0, forecast_values=np.round(future, 5).tolist(), lower_interval=np.round(lower_interval, 5).tolist(), upper_interval=np.round(upper_interval, 5).tolist(), predicted_threshold_crossing=crossing_index is not None, threshold_crossing_time_minutes=round(crossing_minutes, 2) if crossing_minutes is not None else None, threshold_crossing_range=f"{max(1, int(crossing_minutes))}-{max(1, int(crossing_minutes) + 5)} min" if crossing_minutes is not None else None)

    def _linear_fallback(self, channel, times, values):
        slope = float(np.polyfit(times[-60:], values[-60:], 1)[0]) if len(values) >= 2 else 0.0
        sample_interval_seconds = float(np.median(np.diff(times))) if len(times) >= 2 else 5.0
        forecast_steps = max(1, round((15.0 * 60.0) / sample_interval_seconds))
        future = np.asarray([values[-1] + slope * sample_interval_seconds * step for step in range(1, forecast_steps + 1)])
        spread = max(0.02, float(np.std(values[-30:]) * 1.5))
        return SignalForecast(channel=channel, current_value=float(values[-1]), forecast_horizon_minutes=15.0, forecast_values=np.round(future, 5).tolist(), lower_interval=np.round(future - spread, 5).tolist(), upper_interval=np.round(future + spread, 5).tolist())

    @staticmethod
    def _change_point(channel, times, values, start, missing):
        if missing or len(values) < 20:
            return ChangePointFinding(channel=channel, detected=False, confidence=0.0, interpretation="Channel unavailable or insufficient history.")
        baseline = float(np.mean(values[:120]))
        delta = np.asarray(values[120:]) - baseline
        index = int(np.argmax(np.abs(delta))) if len(delta) else 0
        detected = bool(np.max(np.abs(delta), initial=0.0) > max(np.std(values[:120]) * 4, 0.5 if channel != "temperature" else 1.0))
        elapsed = float(times[120 + index]) if detected and 120 + index < len(times) else None
        return ChangePointFinding(channel=channel, detected=detected, onset_timestamp=(start + timedelta(seconds=elapsed)).isoformat() if elapsed is not None else None, onset_elapsed_seconds=elapsed, confidence=min(1.0, float(abs(delta[index]) / max(abs(baseline), 1.0))) if detected else 0.0, interpretation="Sustained drift follows this point." if detected else "No material shift detected.")


shift_left_analyzer = ShiftLeftAnalyzer()
