"""Windows WASAPI loopback audio capture and FFT beat/spectrum analyzer."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np


@dataclass
class AudioMetrics:
    bass: float = 0.0
    mid: float = 0.0
    treble: float = 0.0
    energy: float = 0.0
    is_beat: bool = False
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
        self._energy_history: List[float] = []
        self._last_beat_time = 0.0
        self._last_audio_cb = 0.0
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
                pa = pyaudio.PyAudio()
                wasapi_info = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
                default_speakers = pa.get_device_info_by_index(wasapi_info["defaultOutputDevice"])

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

                sample_rate = int(loopback["defaultSampleRate"])
                channels = max(1, int(loopback["maxInputChannels"]))
                chunk = 1024
                window = np.hanning(chunk)
                freqs = np.fft.rfftfreq(chunk, d=1.0 / sample_rate)
                band_edges = [20, 60, 150, 350, 800, 1800, 4000, 8000, 16000]
                band_gains = [1.8, 2.2, 2.8, 3.6, 5.0, 7.0, 9.5, 13.0]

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

                        spectrum = np.abs(np.fft.rfft(samples * window)) / (chunk * 0.25)
                        bass = float(np.mean(spectrum[(freqs >= 20) & (freqs < 200)]) or 0.0)
                        mid = float(np.mean(spectrum[(freqs >= 200) & (freqs < 2000)]) or 0.0)
                        treble = float(np.mean(spectrum[(freqs >= 2000) & (freqs < 10000)]) or 0.0)
                        energy = float(np.sqrt(np.mean(samples ** 2)) * 4.0)

                        bands = []
                        for i in range(8):
                            mask = (freqs >= band_edges[i]) & (freqs < band_edges[i + 1])
                            val = float(np.mean(spectrum[mask])) if np.any(mask) else 0.0
                            bands.append(min(1.0, val * band_gains[i]))

                        self._energy_history.append(bass)
                        if len(self._energy_history) > 24:
                            self._energy_history.pop(0)
                        avg_bass = sum(self._energy_history) / max(1, len(self._energy_history))
                        now = time.monotonic()
                        is_beat = (
                            bass > max(0.045, avg_bass * 1.25)
                            and (now - self._last_beat_time) > 0.13
                        )
                        if is_beat:
                            self._last_beat_time = now

                        with self._lock:
                            self._last_audio_cb = now
                            self._metrics.bass = min(1.0, bass * 2.8)
                            self._metrics.mid = min(1.0, mid * 3.5)
                            self._metrics.treble = min(1.0, treble * 4.5)
                            self._metrics.energy = min(1.0, energy)
                            self._metrics.is_beat = is_beat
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

                # Watchdog loop: reopen if stream stops, stalls, or mode switched away
                while self._running and self._enabled and stream.is_active():
                    time.sleep(0.25)
                    if (time.monotonic() - self._last_audio_cb) > 1.5:
                        # Decay stale metrics smoothly if WASAPI went silent/idle
                        with self._lock:
                            self._metrics.bass *= 0.5
                            self._metrics.mid *= 0.5
                            self._metrics.treble *= 0.5
                            self._metrics.energy *= 0.5
                            self._metrics.is_beat = False
                            self._metrics.bands = [b * 0.5 for b in self._metrics.bands]
                        if (time.monotonic() - self._last_audio_cb) > 4.0:
                            break

            except Exception:
                with self._lock:
                    self._metrics.active = False
                    self._metrics.device_name = "Audio unavailable (retrying...)"
                time.sleep(1.5)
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
