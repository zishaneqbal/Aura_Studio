"""Windows WASAPI loopback audio capture and FFT beat/spectrum analyzer."""

import array
import cmath
import ctypes
from ctypes import wintypes
import math
import threading
import time
from dataclasses import dataclass, field


class _RealFFT:
    """Fast pure-Python iterative radix-2 real FFT using a half-size complex FFT."""

    def __init__(self, size: int) -> None:
        if size < 2 or (size & (size - 1)) != 0:
            raise ValueError("FFT size must be a power of 2")
        self.size = size
        self.half = size // 2
        self.scale = 1.0 / (size * 0.25)

        # Bit-reversal permutation for half-size complex FFT
        half = self.half
        bits = half.bit_length() - 1
        self._bitrev = [int(f"{i:0{bits}b}"[::-1], 2) for i in range(half)]

        # Precompute stage twiddle factors
        self._twiddles: list[list[complex]] = []
        length = 2
        while length <= half:
            step = -2.0 * math.pi / length
            self._twiddles.append([cmath.exp(1j * step * k) for k in range(length // 2)])
            length <<= 1

        # Precompute unpack twiddles for converting half-size complex FFT -> real FFT
        self._unpack_tw = [cmath.exp(-2j * math.pi * k / size) for k in range(1, half)]

    def magnitude(self, real_samples: list[float]) -> list[float]:
        """Compute magnitude spectrum (length size // 2 + 1), scaled by 1 / (size * 0.25)."""
        half = self.half
        bitrev = self._bitrev
        # Pack real sequence into half-size complex array: z[k] = x[2k] + j*x[2k+1]
        a = [
            complex(real_samples[2 * bitrev[k]], real_samples[2 * bitrev[k] + 1])
            for k in range(half)
        ]

        length = 2
        stage = 0
        while length <= half:
            half_len = length >> 1
            tw = self._twiddles[stage]
            for start in range(0, half, length):
                for k in range(half_len):
                    u = a[start + k]
                    v = a[start + k + half_len] * tw[k]
                    a[start + k] = u + v
                    a[start + k + half_len] = u - v
            length <<= 1
            stage += 1

        scale = self.scale
        mags = [0.0] * (half + 1)
        z0 = a[0]
        mags[0] = abs(z0.real + z0.imag) * scale
        mags[half] = abs(z0.real - z0.imag) * scale

        unpack_tw = self._unpack_tw
        for k in range(1, half):
            zk = a[k]
            zconj = a[half - k].conjugate()
            even = 0.5 * (zk + zconj)
            odd = -0.5j * (zk - zconj) * unpack_tw[k - 1]
            mags[k] = abs(even + odd) * scale
        return mags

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
    bands: list[float] = field(default_factory=lambda: [0.0] * 8)
    device_name: str = "Unavailable"
    active: bool = False

class AudioLoopbackSensor:
    """Captures system audio via PyAudioWPatch WASAPI loopback with non-blocking callback."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._metrics = AudioMetrics()
        self._stop_event: threading.Event | None = None
        self._thread: threading.Thread | None = None
        self._prev_thread: threading.Thread | None = None
        self._bass_flux_hist: list[float] = []
        self._mid_flux_hist: list[float] = []
        self._treble_flux_hist: list[float] = []
        self._prev_log_spec: list[float] | None = None
        self._smooth_bands: list[float] = [0.0] * 8
        self._band_bg: list[float] = [0.0] * 8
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
        with self._state_lock:
            if enabled == self._enabled:
                return
            self._enabled = enabled
            if enabled:
                self._start_locked()
            else:
                self._stop_locked(wait=False)

    def start(self) -> None:
        with self._state_lock:
            self._start_locked()

    def _start_locked(self) -> None:
        if self._stop_event is not None and not self._stop_event.is_set():
            return
        stop_ev = threading.Event()
        self._stop_event = stop_ev
        prev = self._prev_thread
        self._prev_thread = None
        self._thread = threading.Thread(
            target=self._run, args=(stop_ev, prev), name="AudioLoopback", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        with self._state_lock:
            self._enabled = False
            thread = self._stop_locked(wait=True)
        if thread and thread.is_alive():
            thread.join(timeout=1.5)

    def _stop_locked(self, wait: bool) -> threading.Thread | None:
        if self._stop_event is not None:
            self._stop_event.set()
            self._stop_event = None
        thread = self._thread
        if not wait:
            if thread is not None and thread.is_alive():
                self._prev_thread = thread
            self._thread = None
            with self._lock:
                self._metrics.active = False
        return thread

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

    def _run(self, stop_ev: threading.Event, prev_thread: threading.Thread | None = None) -> None:
        if prev_thread is not None and prev_thread.is_alive():
            prev_thread.join(timeout=1.5)
        if stop_ev.is_set() or not self._enabled:
            return
        try:
            import pyaudiowpatch as pyaudio  # type: ignore
        except Exception:
            return

        while not stop_ev.is_set() and self._enabled:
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
                fft = _RealFFT(chunk)
                window = [0.5 - 0.5 * math.cos(2.0 * math.pi * i / (chunk - 1)) for i in range(chunk)]
                inv_chunk_dur = sample_rate / chunk
                n_bins = chunk // 2 + 1
                freqs = [k * inv_chunk_dur for k in range(n_bins)]
                band_edges = [20, 65, 140, 320, 750, 1700, 3800, 7800, 16000]
                band_gains = [0.95, 1.25, 1.65, 2.15, 2.85, 3.85, 5.2, 7.0]
                band_bins = [
                    [k for k, f in enumerate(freqs) if band_edges[i] <= f < band_edges[i + 1]]
                    for i in range(8)
                ]
                bass_bins = [k for k, f in enumerate(freqs) if 20 <= f < 180]
                mid_bins = [k for k, f in enumerate(freqs) if 200 <= f < 2400]
                treble_bins = [k for k, f in enumerate(freqs) if 2600 <= f < 14000]

                def _detect_band_onset(flux_val: float, hist: list[float], min_thresh: float, k_std: float) -> bool:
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
                    if stop_ev.is_set() or not self._enabled:
                        return (None, pyaudio.paComplete)
                    try:
                        pcm = array.array("h")
                        pcm.frombytes(in_data)
                        total_samples = len(pcm)
                        if channels > 1:
                            n_frames = total_samples // channels
                            if n_frames != chunk:
                                self._last_audio_cb = time.monotonic()
                                return (None, pyaudio.paContinue)
                            inv_ch = 1.0 / (channels * 32768.0)
                            samples = [
                                sum(pcm[i * channels : (i + 1) * channels]) * inv_ch
                                for i in range(chunk)
                            ]
                        else:
                            if total_samples != chunk:
                                self._last_audio_cb = time.monotonic()
                                return (None, pyaudio.paContinue)
                            inv_s16 = 1.0 / 32768.0
                            samples = [v * inv_s16 for v in pcm]

                        raw_rms = math.sqrt(sum(s * s for s in samples) / chunk)
                        if raw_rms > 0.00025:
                            if raw_rms > self._agc_rms:
                                self._agc_rms = self._agc_rms * 0.65 + raw_rms * 0.35
                            else:
                                self._agc_rms = max(0.0018, self._agc_rms * 0.965 + raw_rms * 0.035)
                            agc_gain = min(140.0, 0.10 / max(0.0015, self._agc_rms))
                        else:
                            self._agc_rms = max(0.0025, self._agc_rms * 0.99)
                            agc_gain = 1.0

                        norm_windowed = [s * agc_gain * w for s, w in zip(samples, window)]
                        spectrum = fft.magnitude(norm_windowed)

                        bass = math.sqrt(sum(spectrum[k] * spectrum[k] for k in bass_bins) / len(bass_bins)) if bass_bins else 0.0
                        mid = math.sqrt(sum(spectrum[k] * spectrum[k] for k in mid_bins) / len(mid_bins)) if mid_bins else 0.0
                        treble = math.sqrt(sum(spectrum[k] * spectrum[k] for k in treble_bins) / len(treble_bins)) if treble_bins else 0.0
                        energy = raw_rms * agc_gain * 2.5

                        bands = []
                        for i in range(8):
                            bins = band_bins[i]
                            if bins:
                                seg_vals = [spectrum[k] for k in bins]
                                raw_val = 0.65 * (sum(seg_vals) / len(seg_vals)) + 0.35 * max(seg_vals)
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
                        log_spec = [math.log1p(v * 12.0) for v in spectrum]
                        bass_flux = 0.0
                        mid_flux = 0.0
                        treble_flux = 0.0
                        prev_spec = self._prev_log_spec
                        if prev_spec is not None and len(prev_spec) == len(log_spec):
                            if bass_bins:
                                bass_flux = sum(max(0.0, log_spec[k] - prev_spec[k]) for k in bass_bins) / len(bass_bins)
                            if mid_bins:
                                mid_flux = sum(max(0.0, log_spec[k] - prev_spec[k]) for k in mid_bins) / len(mid_bins)
                            if treble_bins:
                                treble_flux = sum(max(0.0, log_spec[k] - prev_spec[k]) for k in treble_bins) / len(treble_bins)
                        self._prev_log_spec = log_spec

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
                while not stop_ev.is_set() and self._enabled and stream.is_active():
                    if stop_ev.wait(0.25):
                        break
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
                stop_ev.wait(0.5)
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
