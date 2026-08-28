"""Edge-only FFT, STFT, feature extraction, and signal-quality checks."""

import numpy as np
from scipy import signal, stats

from backend.models.anomaly import SignalFeatures, SignalQuality, SensorWindow


class EdgeSignalProcessor:
    def __init__(self, sampling_rate_hz: float, gmf_hz: float = 480.0) -> None:
        self.sampling_rate_hz = sampling_rate_hz
        self.gmf_hz = gmf_hz

    def check_quality(self, samples: np.ndarray) -> SignalQuality:
        invalid = int(np.count_nonzero(~np.isfinite(samples)))
        finite = samples[np.isfinite(samples)]
        clipping = bool(finite.size and np.max(np.abs(finite)) >= 4.0)
        noise = bool(finite.size and np.std(finite) > 0.8)
        insufficient_rate = self.sampling_rate_hz < 2 * self.gmf_hz
        warnings = invalid or clipping or noise or insufficient_rate
        return SignalQuality(
            status="WARNING" if warnings else "GOOD",
            clipping_detected=clipping,
            missing_samples=invalid,
            invalid_values=invalid,
            excessive_noise=noise,
            insufficient_sampling_rate=insufficient_rate,
        )

    def process(self, window: SensorWindow) -> tuple[SignalFeatures, list[list[float]]]:
        samples = np.asarray(window.samples, dtype=np.float64)
        quality = self.check_quality(samples)
        clean = np.nan_to_num(samples, nan=0.0, posinf=0.0, neginf=0.0)
        if not clean.size:
            return SignalFeatures(window_id=window.window_id, signal_quality=quality), []
        rms = float(np.sqrt(np.mean(clean**2))) if clean.size else 0.0
        peak = float(np.max(np.abs(clean))) if clean.size else 0.0
        kurtosis = float(stats.kurtosis(clean, fisher=False, bias=False)) if clean.size > 3 else 0.0
        frequencies, power = signal.periodogram(clean, fs=window.sampling_rate_hz)
        dominant = float(frequencies[np.argmax(power)]) if power.size else 0.0
        gmf_energy = self._band_energy(frequencies, power, self.gmf_hz, 20.0)
        sideband_energy = self._band_energy(frequencies, power, self.gmf_hz, 80.0) - gmf_energy
        features = SignalFeatures(
            window_id=window.window_id,
            rms=rms,
            kurtosis=kurtosis,
            crest_factor=peak / rms if rms else 0.0,
            dominant_frequency_hz=dominant,
            gmf_energy=max(0.0, gmf_energy),
            sideband_energy=max(0.0, sideband_energy),
            band_energy_low=self._band_energy(frequencies, power, 0.0, 200.0),
            band_energy_mid=self._band_energy(frequencies, power, 200.0, 1000.0),
            band_energy_high=self._band_energy(frequencies, power, 1000.0, window.sampling_rate_hz / 2),
            signal_quality=quality,
        )
        _, _, matrix = signal.stft(clean, fs=window.sampling_rate_hz, nperseg=min(1024, max(32, clean.size)), noverlap=512 if clean.size > 512 else 0)
        reduced = self._reduce_stft(np.abs(matrix))
        return features, reduced

    @staticmethod
    def _band_energy(frequencies: np.ndarray, power: np.ndarray, center: float, width: float) -> float:
        mask = (frequencies >= max(0.0, center - width)) & (frequencies <= center + width)
        return float(np.sum(power[mask]))

    @staticmethod
    def _reduce_stft(matrix: np.ndarray, max_frequency_bins: int = 64, max_time_bins: int = 80) -> list[list[float]]:
        reduced = matrix[:max_frequency_bins, :max_time_bins]
        scale = float(np.max(reduced)) if reduced.size else 1.0
        return np.round((reduced / scale if scale else reduced), 4).tolist()
