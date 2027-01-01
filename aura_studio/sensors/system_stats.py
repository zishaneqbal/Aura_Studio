"""System health sensor: CPU load, GPU temp/load, and battery state (non-blocking)."""

import subprocess
import threading
import time
from dataclasses import dataclass

import psutil

@dataclass
class SystemStats:
    cpu_percent: float = 0.0
    gpu_temp: int = 45
    gpu_load: int = 0
    battery_percent: int = 100
    power_plugged: bool = True

class SystemStatsSensor:
    """Polls CPU, NVIDIA GPU (via nvidia-smi), and battery asynchronously without blocking UI."""

    def __init__(self, poll_interval: float = 1.5) -> None:
        self.poll_interval = poll_interval
        self._last_poll = 0.0
        self._lock = threading.Lock()
        self._stats = SystemStats()
        self._polling = False
        self._nvidia_missing = False
        try:
            # Prime psutil baseline so the first poll reports real CPU usage instead of 0.0
            psutil.cpu_percent(interval=None)
        except Exception:
            pass

    def get_stats(self, need_gpu: bool = True) -> SystemStats:
        now = time.monotonic()
        if (now - self._last_poll) >= self.poll_interval and not self._polling:
            self._last_poll = now
            self._polling = True
            t = threading.Thread(target=self._poll_bg, args=(need_gpu,), daemon=True)
            t.start()
        with self._lock:
            return self._stats

    def _poll_bg(self, need_gpu: bool = True) -> None:
        try:
            try:
                cpu = float(psutil.cpu_percent(interval=0.35))
            except Exception:
                cpu = 0.0
            try:
                batt = psutil.sensors_battery()
                batt_pct = int(batt.percent) if batt else 100
                plugged = bool(batt.power_plugged) if batt else True
            except Exception:
                batt_pct, plugged = 100, True

            if need_gpu and not self._nvidia_missing:
                gpu_temp, gpu_load = self._query_nvidia()
            else:
                with self._lock:
                    gpu_temp = self._stats.gpu_temp
                    gpu_load = self._stats.gpu_load
            with self._lock:
                self._stats = SystemStats(
                    cpu_percent=cpu,
                    gpu_temp=gpu_temp,
                    gpu_load=gpu_load,
                    battery_percent=batt_pct,
                    power_plugged=plugged,
                )
            self._last_poll = time.monotonic()
        finally:
            self._polling = False

    def _query_nvidia(self) -> tuple[int, int]:
        try:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            out = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=temperature.gpu,utilization.gpu",
                    "--format=csv,noheader,nounits",
                ],
                stderr=subprocess.DEVNULL,
                timeout=0.8,
                creationflags=creationflags,
                text=True,
            ).strip()
            if out:
                parts = [p.strip() for p in out.splitlines()[0].split(",")]
                return int(float(parts[0])), int(float(parts[1]))
        except FileNotFoundError:
            self._nvidia_missing = True
        except Exception:
            pass
        return 45, 0
