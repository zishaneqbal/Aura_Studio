"""Real-time lighting effect engine driving all connected RGB keyboards & live previews."""

import colorsys
import math
import time
from dataclasses import dataclass, field

from aura_studio.config import BRIGHTNESS_SCALES, MUSIC_PALETTES, Profile
from aura_studio.effects.layouts import KEYBOARD_LAYOUTS, is_gap_token, key_unit_width
from aura_studio.sensors import (
    AudioLoopbackSensor,
    KeystrokeSensor,
    ScreenAmbilightSensor,
    SystemStatsSensor,
    WallpaperSensor,
)
from aura_studio.sensors.audio_loopback import AudioMetrics
from aura_studio.sensors.system_stats import SystemStats

RGB = tuple[int, int, int]

def lerp_rgb(c1: RGB, c2: RGB, t: float) -> RGB:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )

def hsv_to_rgb(h: float, s: float, v: float) -> RGB:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return (int(r * 255), int(g * 255), int(b * 255))

def sample_palette(stops: list[RGB], t: float) -> RGB:
    if not stops:
        return (0, 212, 255)
    if len(stops) == 1:
        return stops[0]
    t = max(0.0, min(1.0, t))
    scaled = t * (len(stops) - 1)
    idx = min(len(stops) - 2, int(scaled))
    frac = scaled - idx
    return lerp_rgb(stops[idx], stops[idx + 1], frac)

@dataclass
class EffectFrame:
    zone_color: RGB = (0, 212, 255)
    per_key_map: dict[str, RGB] = field(default_factory=dict)
    brightness: float = 1.0  # 0.0 .. 1.0
    audio: AudioMetrics | None = None
    stats: SystemStats | None = None
    wallpaper_palette: list[RGB] = field(default_factory=list)

# Logical key names for universal ANSI 75%/laptop keyboard layout (row, col) -> name
KEYBOARD_KEY_ROWS: list[list[str]] = KEYBOARD_LAYOUTS["75%"].rows

def _build_key_xy_positions(
    rows: list[list[str]] | None = None,
    width_overrides: dict[str, float] | None = None,
) -> tuple[dict[str, float], dict[str, float]]:
    """Return normalized [0.0, 1.0] (x, y) center for each key across the full keyboard."""
    target_rows = rows if rows is not None else KEYBOARD_KEY_ROWS
    overrides = width_overrides if width_overrides is not None else KEYBOARD_LAYOUTS["75%"].width_overrides
    pos_x: dict[str, float] = {}
    pos_y: dict[str, float] = {}
    n_rows = max(1, len(target_rows))
    for r_idx, row in enumerate(target_rows):
        total = sum(key_unit_width(k, overrides) for k in row)
        cursor = 0.0
        y_val = r_idx / max(1, n_rows - 1)
        for k in row:
            w = key_unit_width(k, overrides)
            if not is_gap_token(k):
                pos_x[k] = (cursor + w * 0.5) / max(1.0, total)
                pos_y[k] = y_val
            cursor += w
    return pos_x, pos_y

KEY_X_NORM, KEY_Y_NORM = _build_key_xy_positions()

class EffectEngine:
    """Computes each RGB frame from active mode + live sensors."""

    def __init__(self) -> None:
        self.audio_sensor = AudioLoopbackSensor()
        self.wallpaper_sensor = WallpaperSensor(poll_interval=3.5)
        self.ambilight_sensor = ScreenAmbilightSensor()
        self.stats_sensor = SystemStatsSensor(poll_interval=1.5)
        self.key_sensor = KeystrokeSensor()

        self._last_time = time.monotonic()
        self._phase = 0.0
        self._beat_flash = 0.0
        self._bass_env = 0.0
        self._mid_env = 0.0
        self._treble_env = 0.0
        self._music_wave: list[float] = [0.0] * 32
        self._wave_accum: float = 0.0
        self._smoothed_zone: RGB = (0, 212, 255)
        self._health_frac: float = 0.0
        self._layout_id: str = "75%"
        self._active_rows: list[list[str]] = KEYBOARD_KEY_ROWS
        self._active_x_norm: dict[str, float] = KEY_X_NORM
        self._active_y_norm: dict[str, float] = KEY_Y_NORM

    def set_layout(self, layout_id: str) -> None:
        """Update active keyboard structure used for per-key effect calculations."""
        spec = KEYBOARD_LAYOUTS.get(layout_id)
        if spec is None or layout_id == self._layout_id:
            return
        self._layout_id = layout_id
        self._active_rows = spec.rows
        self._active_x_norm, self._active_y_norm = _build_key_xy_positions(spec.rows, spec.width_overrides)

    def start_sensors(self) -> None:
        # Sensors now start lazily on demand when Music Rhythm or Keystroke Reactive is active.
        return None

    def stop_sensors(self) -> None:
        self.audio_sensor.stop()
        self.key_sensor.stop()
        self.ambilight_sensor.close()

    def compute_frame(self, profile: Profile) -> EffectFrame:
        now = time.monotonic()
        dt = min(0.25, max(0.0, now - self._last_time))
        self._last_time = now

        # Support both 1..100 speed and legacy 0..2 if passed directly in tests
        raw_speed = int(profile.speed)
        speed_pct = max(1, min(100, raw_speed))
        speed_mult = 0.20 + (speed_pct / 100.0) * 1.5
        self._phase += dt * speed_mult
        t = self._phase

        b_level = max(0, min(3, int(profile.brightness)))
        brightness_scale = BRIGHTNESS_SCALES[b_level]

        # Pause all sensors and skip effect math when lights are Off (brightness == 0)
        if b_level == 0:
            self.audio_sensor.set_active(False)
            self.key_sensor.set_active(False)
            self.ambilight_sensor.close()
            self._smoothed_zone = (0, 0, 0)
            return EffectFrame(
                zone_color=(0, 0, 0),
                per_key_map={},
                brightness=0.0,
                audio=None,
                stats=None,
                wallpaper_palette=[],
            )

        primary: RGB = (profile.color[0], profile.color[1], profile.color[2])
        secondary: RGB = (profile.secondary_color[0], profile.secondary_color[1], profile.secondary_color[2])

        mode = profile.mode
        # Activate only the sensors needed for the current mode (low CPU & power)
        self.audio_sensor.set_active(mode == "Music Rhythm")
        self.key_sensor.set_active(mode == "Keystroke Reactive")
        if mode != "Screen Ambilight":
            self.ambilight_sensor.close()

        audio = self.audio_sensor.get_metrics() if mode == "Music Rhythm" else None
        stats = (
            self.stats_sensor.get_stats(need_gpu=(profile.health_source == "GPU Temp"))
            if mode == "System Health"
            else None
        )
        palette = self.wallpaper_sensor.get_palette(active=(mode == "Wallpaper Sync")) if mode == "Wallpaper Sync" else []

        per_key: dict[str, RGB] = {}
        zone: RGB = primary
        sub_style = profile.get_mode_style(mode)

        if mode == "Static":
            zone = primary
            if sub_style == "Dual Split (L/R)":
                for row in self._active_rows:
                    for key in row:
                        if not is_gap_token(key):
                            per_key[key] = primary if self._active_x_norm.get(key, 0.5) < 0.5 else secondary
            elif sub_style == "Gradient Sweep":
                for row in self._active_rows:
                    for key in row:
                        if not is_gap_token(key):
                            per_key[key] = lerp_rgb(primary, secondary, self._active_x_norm.get(key, 0.5))
            if sub_style in ("Solid Zone", "Per-Key Paint"):
                for k, col in profile.per_key_colors.items():
                    if len(col) == 3:
                        per_key[k] = (int(col[0]), int(col[1]), int(col[2]))

        elif mode == "Breathing":
            if sub_style == "Dual Alternate":
                cyc = (t * 0.7) % 2.0
                wave = 0.5 - 0.5 * math.cos(cyc * math.pi * 2.0)
                col_a = primary if cyc < 1.0 else secondary
                zone = lerp_rgb((0, 0, 0), col_a, wave)
            elif sub_style == "Heartbeat":
                ph = (t * 0.85) % 1.0
                pulse = math.exp(-((ph - 0.16) / 0.06) ** 2) + 0.75 * math.exp(-((ph - 0.34) / 0.07) ** 2)
                zone = lerp_rgb((0, 0, 0), primary, min(1.0, pulse))
            elif sub_style == "Center Pulse":
                wave = 0.5 - 0.5 * math.cos(t * 2.2)
                zone = lerp_rgb((0, 0, 0), primary, wave)
                for row in self._active_rows:
                    for key in row:
                        if not is_gap_token(key):
                            dist = abs(self._active_x_norm.get(key, 0.5) - 0.5) * 2.0
                            lvl = max(0.0, min(1.0, wave * (1.15 - dist * 0.65)))
                            per_key[key] = lerp_rgb((0, 0, 0), primary, lvl)
            else:  # Smooth Sine
                wave = 0.5 - 0.5 * math.cos(t * 2.2)
                zone = lerp_rgb((0, 0, 0), primary, wave)

        elif mode == "Color Cycle":
            if sub_style == "Slow Drift Wave":
                zone = hsv_to_rgb((t * 0.14) % 1.0, 1.0, 1.0)
                for row in self._active_rows:
                    for key in row:
                        if not is_gap_token(key):
                            x = self._active_x_norm.get(key, 0.5)
                            per_key[key] = hsv_to_rgb((t * 0.14 + x * 0.28) % 1.0, 1.0, 1.0)
            elif sub_style == "Neon Step":
                step_idx = int(t * 0.9) % 6
                zone = hsv_to_rgb(step_idx / 6.0, 1.0, 1.0)
            else:  # Global Sync
                zone = hsv_to_rgb((t * 0.14) % 1.0, 1.0, 1.0)

        elif mode == "Strobe":
            if sub_style == "Dual Strobe":
                step = int(t * 4.5) % 4
                zone = primary if step == 0 else (secondary if step == 2 else (0, 0, 0))
            elif sub_style == "Police Split":
                on_left = (int(t * 5.0) % 2) == 0
                zone = primary if on_left else secondary
                for row in self._active_rows:
                    for key in row:
                        if not is_gap_token(key):
                            is_left = self._active_x_norm.get(key, 0.5) < 0.5
                            if is_left == on_left:
                                per_key[key] = primary if is_left else secondary
                            else:
                                per_key[key] = (0, 0, 0)
            elif sub_style == "Sparkle":
                tick = int(t * 9.0)
                zone = lerp_rgb((0, 0, 0), primary, 0.25)
                for row in self._active_rows:
                    for key in row:
                        if not is_gap_token(key):
                            h = (hash((key, tick)) & 0xFF) / 255.0
                            per_key[key] = secondary if h > 0.82 else (primary if h > 0.65 else (4, 6, 12))
            else:  # Sharp Flash
                on = (int(t * 4.5) % 2) == 0
                zone = primary if on else (0, 0, 0)

        elif mode == "Rainbow Wave":
            zone = hsv_to_rgb((t * 0.26) % 1.0, 1.0, 1.0)
            n_rows = max(1, len(self._active_rows))
            for r_idx, row in enumerate(self._active_rows):
                for key in row:
                    if is_gap_token(key):
                        continue
                    x = self._active_x_norm.get(key, 0.5)
                    y = self._active_y_norm.get(key, 0.5)
                    if sub_style in ("Right → Left", "Right -> Left"):
                        hue = (x * 0.85 + t * 0.30) % 1.0
                    elif sub_style == "Center Out":
                        hue = (abs(x - 0.5) * 1.7 - t * 0.34) % 1.0
                    elif sub_style == "Edges In":
                        hue = (abs(x - 0.5) * 1.7 + t * 0.34) % 1.0
                    elif sub_style in ("Top → Bottom", "Top -> Bottom"):
                        hue = (y * 0.85 - t * 0.30) % 1.0
                    elif sub_style in ("Bottom → Top", "Bottom -> Top"):
                        hue = (y * 0.85 + t * 0.30) % 1.0
                    elif sub_style == "Zig-Zag":
                        zig = x if (r_idx % 2 == 0) else (1.0 - x)
                        pos = (r_idx / n_rows) + zig * 0.25
                        hue = (pos * 0.85 - t * 0.34) % 1.0
                    elif sub_style == "Diagonal":
                        hue = ((x * 0.65 + y * 0.35) * 0.9 - t * 0.30) % 1.0
                    else:  # Left -> Right
                        hue = (x * 0.85 - t * 0.30) % 1.0
                    per_key[key] = hsv_to_rgb(hue, 1.0, 1.0)

        elif mode == "Music Rhythm":
            sens = max(0.3, min(3.0, profile.music_sensitivity))
            decay_step = 0.05 + 0.12 * (speed_pct / 100.0)
            if audio.is_beat:
                self._beat_flash = 1.0
            else:
                self._beat_flash = max(0.0, self._beat_flash - decay_step)

            is_bass_hit = getattr(audio, "is_bass_beat", False) or audio.is_beat
            is_mid_hit = getattr(audio, "is_mid_beat", False)
            is_treble_hit = getattr(audio, "is_treble_beat", False)

            self._bass_env = 1.0 if is_bass_hit else max(0.0, self._bass_env - decay_step * 0.95)
            self._mid_env = 1.0 if is_mid_hit else max(0.0, self._mid_env - decay_step * 1.15)
            self._treble_env = 1.0 if is_treble_hit else max(0.0, self._treble_env - decay_step * 1.45)

            stops = MUSIC_PALETTES.get(profile.music_palette, MUSIC_PALETTES["Rainbow"])
            style = profile.music_style

            # Determine beat/pulse injection at the left edge (0.0)
            raw_energy = max(audio.bass, audio.energy) * sens
            if raw_energy < 0.015 and not audio.is_beat:
                raw_energy = 0.0

            if style == "Bass Pulse":
                inject = 1.0 if audio.is_beat else min(1.0, (audio.bass * sens * 1.35) ** 1.35)
                if inject < 0.02:
                    inject = 0.0
            elif style == "Beat Flash":
                transient = max(0.0, (audio.bass * sens - 0.12) * 1.35) + (audio.treble * sens * 0.45)
                inject = 1.0 if audio.is_beat else min(1.0, max(self._beat_flash * 0.85, transient ** 1.25))
                if inject < 0.02:
                    inject = 0.0
            else:  # Spectrum
                boosted = min(1.0, (raw_energy * 1.35) ** 1.15) if raw_energy > 0 else 0.0
                inject = 1.0 if audio.is_beat else boosted

            # Advance left-to-right beat wave buffer at ~38 bins/sec
            self._wave_accum += max(dt, 0.008) * 38.0
            steps = min(6, int(self._wave_accum))
            if steps > 0:
                self._wave_accum -= steps
                for _ in range(steps):
                    self._music_wave.pop()
                    self._music_wave.insert(0, inject)
            else:
                self._music_wave[0] = max(self._music_wave[0], inject)

            # Time-based decay (keeps waves bright across the full keyboard width)
            decay_factor = max(0.0, 1.0 - max(dt, 0.008) * 1.4)
            for i in range(len(self._music_wave)):
                self._music_wave[i] *= decay_factor

            # Zone color for 1-zone hardware follows beat & palette at full brightness
            if profile.music_palette == "Rainbow":
                zone_col = hsv_to_rgb((t * 0.26 + (0.20 if audio.is_beat else 0.0)) % 1.0, 1.0, 1.0)
            else:
                zone_col = sample_palette(stops, (t * 0.18 + (0.25 if audio.is_beat else 0.0)) % 1.0)
            zone_lvl = min(1.0, max(inject, self._beat_flash) ** 1.15)
            zone = lerp_rgb((4, 6, 12), zone_col, zone_lvl)

            # Per-key rendering:
            # - Spectrum: true 8-band vertical EQ
            # - Bass Pulse: center-out radial bass shockwave & whole-keyboard thump
            # - Beat Flash: left-to-right beat flow wave
            n_bins = len(self._music_wave)
            n_rows = max(1, len(self._active_rows))
            is_rainbow = profile.music_palette == "Rainbow"
            bass_lvl = min(1.0, max(1.0 if audio.is_beat else 0.0, (audio.bass * sens * 1.35) ** 1.35))

            for r_idx, row in enumerate(self._active_rows):
                row_thresh = ((n_rows - 1 - r_idx) / max(1, n_rows - 1)) * 0.88
                y_norm = r_idx / max(1, n_rows - 1)
                for key in row:
                    if is_gap_token(key):
                        continue
                    x_norm = self._active_x_norm.get(key, 0.5)
                    if style == "Spectrum":
                        f_idx = x_norm * 7.0
                        b0 = min(7, int(f_idx))
                        b1 = min(7, b0 + 1)
                        frac = f_idx - b0
                        raw_band = audio.bands[b0] * (1.0 - frac) + audio.bands[b1] * frac
                        if b0 <= 2:
                            zone_beat = self._bass_env * 0.34
                        elif b0 <= 4:
                            zone_beat = self._mid_env * 0.34
                        else:
                            zone_beat = self._treble_env * 0.34
                        band_lvl = min(1.0, ((raw_band * sens * 1.35) ** 1.12) + zone_beat)
                        if band_lvl <= row_thresh:
                            lvl = 0.0
                        else:
                            lvl = min(1.0, (band_lvl - row_thresh) / 0.18)
                    elif style == "Bass Pulse":
                        # 3-zone radial beat response: Bass center, Mid inner ring, Treble outer edges
                        dx = (x_norm - 0.5) * 2.0
                        dy = (y_norm - 0.5) * 1.4
                        dist = min(1.0, math.sqrt(dx * dx + dy * dy) / 1.25)
                        bass_pulse = min(1.0, max(bass_lvl, self._bass_env))
                        center_hit = bass_pulse * max(0.0, 1.0 - max(0.0, dist - bass_pulse * 0.55) * 2.2)
                        mid_val = min(1.0, max(self._mid_env, (audio.mid * sens * 1.35) ** 1.2))
                        mid_ring = mid_val * max(0.0, 1.0 - abs(dist - 0.52) * 2.5)
                        treble_val = min(1.0, max(self._treble_env, (audio.treble * sens * 1.55) ** 1.2))
                        treble_edge = treble_val * max(0.0, (dist - 0.48) * 1.95)
                        lvl = min(1.0, max(center_hit, mid_ring, treble_edge))
                    else:  # Beat Flash (Left Bass Wave + Center Mid Pulse + Right Treble Sparkle)
                        pos = x_norm * (n_bins - 1)
                        b0 = min(n_bins - 1, int(pos))
                        b1 = min(n_bins - 1, b0 + 1)
                        frac = pos - b0
                        wave_lvl = self._music_wave[b0] * (1.0 - frac) + self._music_wave[b1] * frac
                        mid_hit = max(self._mid_env, (audio.mid * sens * 1.25) ** 1.2) * max(0.0, 1.0 - abs(x_norm - 0.5) * 2.4)
                        treble_hit = max(self._treble_env, (audio.treble * sens * 1.45) ** 1.2) * max(0.0, (x_norm - 0.58) * 2.38)
                        lvl = min(1.0, max(wave_lvl, mid_hit * 0.9, treble_hit))

                    if is_rainbow:
                        col = hsv_to_rgb((x_norm * 0.85 + t * 0.25) % 1.0, 1.0, 1.0)
                    else:
                        col = sample_palette(stops, x_norm)
                    per_key[key] = lerp_rgb((4, 6, 12), col, lvl)

        elif mode == "Wallpaper Sync":
            if len(palette) >= 2:
                cycle = (t * 0.22) % len(palette)
                idx_a = int(cycle) % len(palette)
                idx_b = (idx_a + 1) % len(palette)
                frac = cycle - int(cycle)
                zone = lerp_rgb(palette[idx_a], palette[idx_b], frac)
                for row in self._active_rows:
                    for key in row:
                        if is_gap_token(key):
                            continue
                        x_norm = self._active_x_norm.get(key, 0.5)
                        pos = (x_norm + t * 0.06) % 1.0
                        per_key[key] = sample_palette(palette, pos)
            else:
                zone = palette[0] if palette else primary

        elif mode == "Screen Ambilight":
            base_sm = profile.ambilight_smoothing
            if sub_style == "Fast Reactive":
                eff_smooth = min(0.95, max(0.35, base_sm * 1.8))
                zone = self.ambilight_sensor.sample(smoothing=eff_smooth)
            elif sub_style == "Vibrant Boost":
                eff_smooth = min(0.95, max(0.05, base_sm * (0.4 + 0.8 * (speed_pct / 100.0))))
                raw_z = self.ambilight_sensor.sample(smoothing=eff_smooth)
                h, s, v = colorsys.rgb_to_hsv(raw_z[0] / 255.0, raw_z[1] / 255.0, raw_z[2] / 255.0)
                zone = hsv_to_rgb(h, min(1.0, s * 1.35), min(1.0, v * 1.15))
            else:  # Smooth Average
                eff_smooth = min(0.95, max(0.05, base_sm * (0.4 + 0.8 * (speed_pct / 100.0))))
                zone = self.ambilight_sensor.sample(smoothing=eff_smooth)

        elif mode == "System Health":
            src = profile.health_source
            if src == "Battery":
                target_frac = max(0.0, min(1.0, stats.battery_percent / 100.0))
                zone_raw = lerp_rgb(secondary, primary, target_frac)
            elif src == "CPU Load":
                target_frac = max(0.0, min(1.0, stats.cpu_percent / 100.0))
                zone_raw = lerp_rgb(primary, secondary, target_frac)
            else:  # GPU Temp (40C cool -> 85C hot)
                target_frac = max(0.0, min(1.0, (stats.gpu_temp - 40.0) / 45.0))
                zone_raw = lerp_rgb(primary, secondary, target_frac)

            alpha = min(1.0, max(0.08, dt * 4.5))
            self._health_frac += (target_frac - self._health_frac) * alpha
            zone = zone_raw

            lvl = self._health_frac
            dim_base = lerp_rgb((6, 10, 18), primary, 0.16)
            for row in self._active_rows:
                for key in row:
                    if is_gap_token(key):
                        continue
                    kx = self._active_x_norm.get(key, 0.5)
                    active_col = lerp_rgb(primary, secondary, min(1.0, kx * 1.15))
                    if kx <= lvl:
                        per_key[key] = active_col
                    elif kx < lvl + 0.09:
                        edge = 1.0 - (kx - lvl) / 0.09
                        per_key[key] = lerp_rgb(dim_base, active_col, max(0.0, min(1.0, edge)))
                    else:
                        per_key[key] = dim_base

        elif mode == "Keystroke Reactive":
            eff_decay = max(180, int(profile.reactive_decay_ms * (1.5 - 0.7 * (speed_pct / 100.0))))
            global_lvl, active_keys = self.key_sensor.get_activity(decay_ms=eff_decay)
            g_flash = min(1.0, global_lvl * 1.5)
            if sub_style == "Ambient Flash":
                base_dim = lerp_rgb((0, 0, 0), primary, 0.22)
                zone = lerp_rgb(base_dim, secondary, g_flash)
                for row in self._active_rows:
                    for key in row:
                        if is_gap_token(key):
                            continue
                        klvl = min(1.0, active_keys.get(key, 0.0) * 1.5)
                        per_key[key] = lerp_rgb(base_dim, secondary, klvl)
            elif sub_style == "Horizontal Wave":
                zone = lerp_rgb((0, 0, 0), secondary, g_flash)
                for row in self._active_rows:
                    for key in row:
                        if is_gap_token(key):
                            continue
                        kx = self._active_x_norm.get(key, 0.5)
                        best = 0.0
                        for src_key, life in active_keys.items():
                            sx = self._active_x_norm.get(src_key)
                            if sx is None:
                                continue
                            age = 1.0 - life
                            wave_front = age * 1.05
                            band = math.exp(-((abs(kx - sx) - wave_front) / 0.11) ** 2)
                            best = max(best, band * (life ** 0.75))
                        per_key[key] = lerp_rgb((0, 0, 0), lerp_rgb(primary, secondary, min(1.0, best * 1.3)), min(1.0, best * 1.4))
            elif sub_style == "Ripple Burst":
                zone = lerp_rgb((0, 0, 0), secondary, g_flash)
                for row in self._active_rows:
                    for key in row:
                        if is_gap_token(key):
                            continue
                        kx = self._active_x_norm.get(key, 0.5)
                        ky = self._active_y_norm.get(key, 0.5)
                        best = 0.0
                        for src_key, life in active_keys.items():
                            sx = self._active_x_norm.get(src_key)
                            sy = self._active_y_norm.get(src_key)
                            if sx is None or sy is None:
                                continue
                            age = 1.0 - life
                            dist = math.sqrt((kx - sx) ** 2 + ((ky - sy) * 0.65) ** 2)
                            wave_front = age * 0.95
                            band = math.exp(-((dist - wave_front) / 0.11) ** 2)
                            best = max(best, band * (life ** 0.75))
                        per_key[key] = lerp_rgb((0, 0, 0), lerp_rgb(primary, secondary, min(1.0, best * 1.3)), min(1.0, best * 1.4))
            else:  # Single Key Fade (all keys off except pressed key)
                zone = lerp_rgb((0, 0, 0), secondary, g_flash)
                for row in self._active_rows:
                    for key in row:
                        if is_gap_token(key):
                            continue
                        klvl = min(1.0, active_keys.get(key, 0.0) * 1.5)
                        per_key[key] = lerp_rgb((0, 0, 0), secondary, klvl)

        # Smooth 1-zone transitions slightly for slow ambient modes, but keep reactive/beat modes instant
        if mode not in ("Strobe", "Static", "Keystroke Reactive", "Music Rhythm"):
            self._smoothed_zone = lerp_rgb(self._smoothed_zone, zone, 0.45)
            zone = self._smoothed_zone
        else:
            self._smoothed_zone = zone

        return EffectFrame(
            zone_color=zone,
            per_key_map=per_key,
            brightness=brightness_scale,
            audio=audio,
            stats=stats,
            wallpaper_palette=palette,
        )

    def frame_to_flat_list(self, frame: EffectFrame) -> list[RGB]:
        """Flatten per-key map into ordered list for LED arrays."""
        colors: list[RGB] = []
        for row in self._active_rows:
            for key in row:
                if not is_gap_token(key):
                    colors.append(frame.per_key_map.get(key, frame.zone_color))
        return colors
