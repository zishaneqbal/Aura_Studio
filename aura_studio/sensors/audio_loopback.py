"""Windows WASAPI loopback audio capture and FFT beat/spectrum analyzer."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import threading
import time
from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np


def _get_default_output_endpoint_id() -> str:
    """Return the Windows default audio output endpoint ID (or name fallback) for hot-swap detection."""
    try:
        winmm = ctypes.windll.winmm
        drv_reserved = 0x0800
        drv_query_id = drv_reserved + 17
        drv_query_id_size = drv_reserved + 18
        size = wintypes.DWORD(0)
        if winmm.waveOutMessage(0, drv_query_id_size, ctypes.byref(size), 0) == 0 and size.value > 0:
            buf = ctypes.create_unicode_buffer(size.value // 2 + 2)
            if winmm.waveOutMessage(0, drv_query_id, buf, size.value) == 0 and buf.value:
                return buf.value
    except Exception:
        pass
    return ""


@dataclass
class AudioMetrics:
    bass: float = 0.0
    mid: float = 0.0
    treble: float = 0.0
    energy: float = 0.0
    is_beat: bool = False
    is_bass_beat: bool = False
    is_mid_beat: bool = False
    is_treble_beat: bool = False
    bands: List[float] = field(default_factory=lambda: [0.0] * 8)
    device_name: str = "Unavailable"
    active: bool = False


class AudioLoopbackSensor:
    """Captures system audio via PyAudioWPatch WASAPI loopback with non-blocking callback."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._metrics = AudioMetrics()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._bass_flux_hist: List[float] = []
        self._mid_flux_hist: List[float] = []
        self._treble_flux_hist: List[float] = []
        self._prev_log_spec: Optional[np.ndarray] = None
        self._smooth_bands: List[float] = [0.0] * 8
        self._band_bg: List[float] = [0.0] * 8
        self._last_bass_beat = 0.0
        self._last_mid_beat = 0.0
        self._last_treble_beat = 0.0
        self._bass_latch_until = 0.0
        self._mid_latch_until = 0.0
        self._treble_latch_until = 0.0
        self._last_audio_cb = 0.0
        self._agc_rms = 0.05
        self._enabled = False

    def set_active(self, enabled: bool) -> None:
        self._enabled = enabled

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run, name="AudioLoopback", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None

    def get_metrics(self) -> AudioMetrics:
        with self._lock:
            return AudioMetrics(
                bass=self._metrics.bass,
                mid=self._metrics.mid,
                treble=self._metrics.treble,
                energy=self._metrics.energy,
                is_beat=self._metrics.is_beat,
                is_bass_beat=self._metrics.is_bass_beat,
                is_mid_beat=self._metrics.is_mid_beat,
                is_treble_beat=self._metrics.is_treble_beat,
                bands=list(self._metrics.bands),
                device_name=self._metrics.device_name,
                active=self._metrics.active,
            )

    def _run(self) -> None:
        try:
            import pyaudiowpatch as pyaudio  # type: ignore
        except Exception:
            return

        while self._running:
            if not self._enabled:
                time.sleep(0.2)
                continue
            pa = None
            stream = None
            try:
                current_endpoint = _get_default_output_endpoint_id()
                pa = pyaudio.PyAudio()
                wasapi_info = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
                default_idx = int(wasapi_info.get("defaultOutputDevice", -1))
                if default_idx < 0:
                    raise RuntimeError("No default WASAPI output device")
                default_speakers = pa.get_device_info_by_index(default_idx)

                if not default_speakers.get("isLoopbackDevice", False):
                    loopback = None
                    for dev in pa.get_loopback_device_info_generator():
                        if default_speakers["name"] in dev["name"]:
                            loopback = dev
                            break
                    if loopback is None:
                        raise RuntimeError("No WASAPI loopback device found")
                else:
                    loopback = default_speakers

                # Reset adaptive history when opening or switching audio devices
                self._prev_log_spec = None
                self._bass_flux_hist.clear()
                self._mid_flux_hist.clear()
                self._treble_flux_hist.clear()
                self._smooth_bands = [0.0] * 8
                self._band_bg = [0.0] * 8
                self._agc_rms = 0.05

                sample_rate = int(loopback["defaultSampleRate"])
                channels = max(1, int(loopback["maxInputChannels"]))
                chunk = 2048
                window = np.hanning(chunk).astype(np.float32)
                freqs = np.fft.rfftfreq(chunk, d=1.0 / sample_rate)
                band_edges = [20, 65, 140, 320, 750, 1700, 3800, 7800, 16000]
                band_gains = [0.95, 1.25, 1.65, 2.15, 2.85, 3.85, 5.2, 7.0]
                band_masks = [
                    (freqs >= band_edges[i]) & (freqs < band_edges[i + 1])
                    for i in range(8)
                ]
                bass_mask = (freqs >= 20) & (freqs < 180)
                mid_mask = (freqs >= 200) & (freqs < 2400)
                treble_mask = (freqs >= 2600) & (freqs < 14000)

                def _detect_band_onset(flux_val: float, hist: List[float], min_thresh: float, k_std: float) -> bool:
                    hist.append(flux_val)
                    if len(hist) > 22:
                        hist.pop(0)
                    if len(hist) < 4:
                        return flux_val > min_thresh * 1.4
                    mean_v = sum(hist) / len(hist)
                    var_v = sum((x - mean_v) ** 2 for x in hist) / len(hist)
                    std_v = var_v ** 0.5
                    thresh = max(min_thresh, mean_v + k_std * std_v, mean_v * 1.38)
                    return flux_val > thresh

                with self._lock:
                    self._metrics.device_name = loopback["name"]
                    self._metrics.active = True
                    self._last_audio_cb = time.monotonic()

                def audio_callback(in_data, frame_count, time_info, status_flags):
                    if not self._running:
                        return (None, pyaudio.paComplete)
                    try:
                        samples = np.frombuffer(in_data, dtype=np.int16).astype(np.float32)
                        if channels > 1:
                            samples = samples.reshape(-1, channels).mean(axis=1)
                        samples /= 32768.0
                        if len(samples) != chunk:
                            self._last_audio_cb = time.monotonic()
                            return (None, pyaudio.paContinue)

                        raw_rms = float(np.sqrt(np.mean(samples ** 2)))
                        if raw_rms > 0.00025:
                            if raw_rms > self._agc_rms:
                                self._agc_rms = self._agc_rms * 0.65 + raw_rms * 0.35
                            else:
                                self._agc_rms = max(0.0018, self._agc_rms * 0.965 + raw_rms * 0.035)
                            agc_gain = min(140.0, 0.10 / max(0.0015, self._agc_rms))
                        else:
                            self._agc_rms = max(0.0025, self._agc_rms * 0.99)
                            agc_gain = 1.0

                        norm_samples = samples * agc_gain
                        spectrum = np.abs(np.fft.rfft(norm_samples * window)) / (chunk * 0.25)
                        bass = float(np.sqrt(np.mean(spectrum[bass_mask] ** 2))) if np.any(bass_mask) else 0.0
                        mid = float(np.sqrt(np.mean(spectrum[mid_mask] ** 2))) if np.any(mid_mask) else 0.0
                        treble = float(np.sqrt(np.mean(spectrum[treble_mask] ** 2))) if np.any(treble_mask) else 0.0
                        energy = float(np.sqrt(np.mean(norm_samples ** 2)) * 2.5)

                        bands = []
                        for i in range(8):
                            m = band_masks[i]
                            if np.any(m):
                                seg = spectrum[m]
                                raw_val = 0.65 * float(np.mean(seg)) + 0.35 * float(np.max(seg))
                            else:
                                raw_val = 0.0
                            # Noise-floor gate + adaptive background subtraction for rhythmic punch
                            gated = max(0.0, raw_val * band_gains[i] - 0.02)
                            bg = self._band_bg[i] * 0.94 + gated * 0.06
                            self._band_bg[i] = bg
                            transient = max(0.0, gated - bg * 0.65)
                            lvl = min(1.0, 0.42 * gated + 0.95 * transient)
                            prev = self._smooth_bands[i]
                            sm = lvl if lvl >= prev else prev * 0.70
                            self._smooth_bands[i] = sm
                            bands.append(sm)

                        # Per-band log-spectral flux for independent Kick / Snare / Hi-Hat beat tracking
                        log_spec = np.log1p(spectrum * 12.0)
                        bass_flux = 0.0
                        mid_flux = 0.0
                        treble_flux = 0.0
                        if self._prev_log_spec is not None and len(self._prev_log_spec) == len(log_spec):
                            diff = np.maximum(0.0, log_spec - self._prev_log_spec)
                            if np.any(bass_mask):
                                bass_flux = float(np.mean(diff[bass_mask]))
                            if np.any(mid_mask):
                                mid_flux = float(np.mean(diff[mid_mask]))
                            if np.any(treble_mask):
                                treble_flux = float(np.mean(diff[treble_mask]))
                        self._prev_log_spec = log_spec.copy()

                        now = time.monotonic()
                        if raw_rms > 0.00025:
                            if _detect_band_onset(bass_flux, self._bass_flux_hist, 0.08, 1.25) and (now - self._last_bass_beat) > 0.14:
                                self._last_bass_beat = now
                                self._bass_latch_until = now + 0.075
                            if _detect_band_onset(mid_flux, self._mid_flux_hist, 0.07, 1.30) and (now - self._last_mid_beat) > 0.11:
                                self._last_mid_beat = now
                                self._mid_latch_until = now + 0.065
                            if _detect_band_onset(treble_flux, self._treble_flux_hist, 0.055, 1.35) and (now - self._last_treble_beat) > 0.08:
                                self._last_treble_beat = now
                                self._treble_latch_until = now + 0.055

                        is_bass_beat = now <= self._bass_latch_until
                        is_mid_beat = now <= self._mid_latch_until
                        is_treble_beat = now <= self._treble_latch_until
                        is_beat = is_bass_beat or is_mid_beat

                        with self._lock:
                            self._last_audio_cb = now
                            self._metrics.bass = min(1.0, bass * 2.2)
                            self._metrics.mid = min(1.0, mid * 2.8)
                            self._metrics.treble = min(1.0, treble * 3.8)
                            self._metrics.energy = min(1.0, energy)
                            self._metrics.is_beat = is_beat
                            self._metrics.is_bass_beat = is_bass_beat
                            self._metrics.is_mid_beat = is_mid_beat
                            self._metrics.is_treble_beat = is_treble_beat
                            self._metrics.bands = bands
                    except Exception:
                        pass
                    return (None, pyaudio.paContinue)

                stream = pa.open(
                    format=pyaudio.paInt16,
                    channels=channels,
                    rate=sample_rate,
                    frames_per_buffer=chunk,
                    input=True,
                    input_device_index=loopback["index"],
                    stream_callback=audio_callback,
                )
                stream.start_stream()

                # Watchdog loop: reopen if stream stops, stalls, default output device changes, or mode switched away
                ticks = 0
                while self._running and self._enabled and stream.is_active():
                    time.sleep(0.25)
                    ticks += 1
                    if ticks % 2 == 0:
                        latest_endpoint = _get_default_output_endpoint_id()
                        if latest_endpoint and latest_endpoint != current_endpoint:
                            break
                        if not latest_endpoint and current_endpoint:
                            break
                    if (time.monotonic() - self._last_audio_cb) > 1.5:
                        # Decay stale metrics smoothly if WASAPI went silent/idle
                        with self._lock:
                            self._metrics.bass *= 0.5
                            self._metrics.mid *= 0.5
                            self._metrics.treble *= 0.5
                            self._metrics.energy *= 0.5
                            self._metrics.is_beat = False
                            self._metrics.is_bass_beat = False
                            self._metrics.is_mid_beat = False
                            self._metrics.is_treble_beat = False
                            self._metrics.bands = [b * 0.5 for b in self._metrics.bands]
                        if (time.monotonic() - self._last_audio_cb) > 4.0:
                            break

            except Exception:
                with self._lock:
                    self._metrics.active = False
                    self._metrics.device_name = "Audio unavailable (retrying...)"
                time.sleep(0.5)
            finally:
                if stream is not None:
                    try:
                        stream.stop_stream()
                        stream.close()
                    except Exception:
                        pass
                if pa is not None:
                    try:
                        pa.terminate()
                    except Exception:
                        pass
