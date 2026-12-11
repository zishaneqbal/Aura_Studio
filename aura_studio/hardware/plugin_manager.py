"""Dynamic hardware encoding & plugin manager for unsupported RGB keyboards.

Detects connected keyboards (USB, 2.4GHz receiver, Bluetooth) that lack a built-in
RGB encoding, searches/downloads community HID protocol plugins or chipset profiles,
and hot-loads them into %APPDATA%/AuraStudio/plugins/.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from aura_studio.config import APPDATA_DIR

PLUGINS_DIR = APPDATA_DIR / "plugins"

# Known community HID plugin URLs indexed by (vid, pid)
CURATED_PLUGIN_URLS: Dict[Tuple[int, int], str] = {
    (0x258A, 0x010C): "https://raw.githubusercontent.com/MRtojisan/portronics-hydra-10-SignalRGB-Plugin/main/zz_Portronics_Hydra10.js",
}


@dataclass
class HardwarePluginSpec:
    vid: int
    pid: int
    name: str
    usage_page: int = 0xFF00
    usage: int = 0x0001
    report_id: int = 0x06
    header: List[int] = field(default_factory=lambda: [0x06, 0x08, 0x00, 0x00, 0x01, 0x00, 0x7A, 0x01])
    packet_size: int = 520
    vleds: List[int] = field(default_factory=list)
    use_feature_report: bool = True
    source_url: str = ""


@dataclass
class UnsupportedDevice:
    vid: int
    pid: int
    name: str
    transport: str


def _ensure_plugins_dir() -> Path:
    try:
        PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
        return PLUGINS_DIR
    except OSError:
        local = Path(__file__).resolve().parent.parent.parent / "plugins"
        local.mkdir(parents=True, exist_ok=True)
        return local


def load_installed_plugins() -> Dict[Tuple[int, int], HardwarePluginSpec]:
    """Load all downloaded/installed hardware encoding JSON specs."""
    plugins: Dict[Tuple[int, int], HardwarePluginSpec] = {}
    try:
        if not PLUGINS_DIR.exists():
            return plugins
        files = list(PLUGINS_DIR.glob("*.json"))
    except OSError:
        return plugins

    for f in files:
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
            spec = HardwarePluginSpec(
                vid=int(raw["vid"]),
                pid=int(raw["pid"]),
                name=str(raw.get("name", f.stem)),
                usage_page=int(raw.get("usage_page", 0xFF00)),
                usage=int(raw.get("usage", 0x0001)),
                report_id=int(raw.get("report_id", 0x06)),
                header=[int(x) for x in raw.get("header", [])],
                packet_size=int(raw.get("packet_size", 520)),
                vleds=[int(x) for x in raw.get("vleds", [])],
                use_feature_report=bool(raw.get("use_feature_report", True)),
                source_url=str(raw.get("source_url", "")),
            )
            plugins[(spec.vid, spec.pid)] = spec
        except Exception:
            continue
    return plugins


def save_plugin_spec(spec: HardwarePluginSpec) -> Path:
    pdir = _ensure_plugins_dir()
    out = pdir / f"{spec.vid:04x}_{spec.pid:04x}.json"
    data = {
        "vid": spec.vid,
        "pid": spec.pid,
        "name": spec.name,
        "usage_page": spec.usage_page,
        "usage": spec.usage,
        "report_id": spec.report_id,
        "header": spec.header,
        "packet_size": spec.packet_size,
        "vleds": spec.vleds,
        "use_feature_report": spec.use_feature_report,
        "source_url": spec.source_url,
    }
    out.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return out


def parse_signalrgb_js_plugin(js_text: str, vid: int, pid: int, source_url: str = "") -> Optional[HardwarePluginSpec]:
    """Extract HID endpoint, packet header, size, and vLeds from a SignalRGB JS plugin."""
    name_m = re.search(r'export\s+function\s+Name\s*\(\)\s*\{\s*return\s*["\']([^"\']+)["\']', js_text)
    name = name_m.group(1) if name_m else f"Keyboard {vid:04X}:{pid:04X}"

    up_m = re.search(r'usage_page\s*===\s*(0x[0-9a-fA-F]+|\d+)', js_text)
    usage_page = int(up_m.group(1), 0) if up_m else 0xFF00

    u_m = re.search(r'usage\s*===\s*(0x[0-9a-fA-F]+|\d+)', js_text)
    usage = int(u_m.group(1), 0) if u_m else 0x0001

    hdr_m = re.search(r'packet\s*=\s*\[([0-9a-fA-FxX,\s]+)\]', js_text)
    if not hdr_m:
        return None
    header = [int(x.strip(), 0) for x in hdr_m.group(1).split(",") if x.strip()]
    if not header:
        return None

    size_m = re.search(r'send_report\s*\(\s*packet\s*,\s*(\d+)\s*\)', js_text)
    pkt_size = int(size_m.group(1)) if size_m else 520
    use_feature = "send_report" in js_text

    vleds_m = re.search(r'vLeds\s*:\s*\[([0-9,\s]+)\]', js_text)
    vleds: List[int] = []
    if vleds_m:
        vleds = [int(x.strip()) for x in vleds_m.group(1).split(",") if x.strip()]

    return HardwarePluginSpec(
        vid=vid,
        pid=pid,
        name=name,
        usage_page=usage_page,
        usage=usage,
        report_id=header[0],
        header=header,
        packet_size=pkt_size,
        vleds=vleds,
        use_feature_report=use_feature,
        source_url=source_url,
    )


def _fetch_text(url: str, timeout: float = 8.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "AuraStudio/2.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


# Known vendor protocol templates for multi-mode USB / 2.4GHz / Bluetooth chipsets
_VENDOR_TEMPLATES: Dict[int, dict] = {
    0x3554: {"usage_page": 0xFF00, "report_id": 0x06, "header": [0x06, 0x08, 0x00, 0x00, 0x01, 0x00, 0x7A, 0x01], "packet_size": 65, "use_feature_report": False},
    0x258A: {"usage_page": 0xFF00, "report_id": 0x06, "header": [0x06, 0x08, 0x00, 0x00, 0x01, 0x00, 0x7A, 0x01], "packet_size": 520, "use_feature_report": True},
    0x0C45: {"usage_page": 0xFF00, "report_id": 0x04, "header": [0x04, 0x02, 0x00, 0x01], "packet_size": 65, "use_feature_report": True},
    0x320F: {"usage_page": 0xFF00, "report_id": 0x04, "header": [0x04, 0x02, 0x00, 0x01], "packet_size": 65, "use_feature_report": True},
    0x3151: {"usage_page": 0xFF00, "report_id": 0x07, "header": [0x07, 0x01, 0x00], "packet_size": 65, "use_feature_report": True},
    0x3434: {"usage_page": 0xFF60, "report_id": 0x00, "header": [0x00, 0x07, 0x83], "packet_size": 33, "use_feature_report": False},
}


def _probe_live_hid_spec(vid: int, pid: int, name: str) -> Optional[HardwarePluginSpec]:
    """Probe connected HID vendor interfaces to build a working plugin spec locally."""
    tmpl = _VENDOR_TEMPLATES.get(vid, {})
    usage_page = int(tmpl.get("usage_page", 0xFF00))
    usage = 0x0001
    report_id = int(tmpl.get("report_id", 0x06))
    header = list(tmpl.get("header", [0x06, 0x08, 0x00, 0x00, 0x01, 0x00, 0x7A, 0x01]))
    pkt_size = int(tmpl.get("packet_size", 65))
    use_feature = bool(tmpl.get("use_feature_report", True))

    try:
        import hid  # type: ignore

        vendor_infos = [
            info for info in hid.enumerate(vid, pid)
            if int(info.get("usage_page", 0)) >= 0xFF00
        ]
        if vendor_infos:
            best = vendor_infos[-1]
            usage_page = int(best.get("usage_page", usage_page))
            usage = int(best.get("usage", usage))
            try:
                dev = hid.device()
                dev.open_path(best["path"])
                for rid in (report_id, 0x06, 0x05, 0x04, 0x07, 0x01):
                    try:
                        rep = dev.get_feature_report(rid, 520)
                        if rep:
                            report_id = rid
                            pkt_size = max(65, len(rep))
                            use_feature = True
                            break
                    except Exception:
                        continue
                dev.close()
            except Exception:
                pass
        elif vid not in _VENDOR_TEMPLATES:
            return None
    except Exception:
        if vid not in _VENDOR_TEMPLATES:
            return None

    return HardwarePluginSpec(
        vid=vid,
        pid=pid,
        name=name,
        usage_page=usage_page,
        usage=usage,
        report_id=report_id,
        header=header,
        packet_size=pkt_size,
        vleds=[],
        use_feature_report=use_feature,
        source_url="aura://auto-hid-profile",
    )


def download_plugin_for_device(vid: int, pid: int, name: str) -> Tuple[bool, str]:
    """Download or synthesize a community/HID encoding plugin for (vid, pid).

    Returns (success, message).
    """
    # 1. Check curated plugin URL first
    url = CURATED_PLUGIN_URLS.get((vid, pid))
    if url:
        try:
            js_text = _fetch_text(url)
            spec = parse_signalrgb_js_plugin(js_text, vid, pid, source_url=url)
            if spec:
                save_plugin_spec(spec)
                return True, f"Installed native HID encoding for {spec.name} ({vid:04X}:{pid:04X})."
        except Exception:
            pass

    # 2. Search GitHub for SignalRGB plugin matching VID & PID
    try:
        query = urllib.parse.quote(f"0x{vid:04x} 0x{pid:04x} send_report")
        api_url = f"https://api.github.com/search/repositories?q={query}&per_page=3"
        raw = json.loads(_fetch_text(api_url, timeout=6.0))
        for repo in raw.get("items", []):
            full_name = repo.get("full_name")
            branch = repo.get("default_branch", "main")
            if not full_name:
                continue
            tree_url = f"https://api.github.com/repos/{full_name}/git/trees/{branch}?recursive=1"
            tree = json.loads(_fetch_text(tree_url, timeout=6.0))
            for node in tree.get("tree", []):
                p = node.get("path", "")
                if p.endswith(".js"):
                    raw_url = f"https://raw.githubusercontent.com/{full_name}/{branch}/{p}"
                    js_text = _fetch_text(raw_url, timeout=6.0)
                    if f"0x{pid:04x}" in js_text.lower():
                        spec = parse_signalrgb_js_plugin(js_text, vid, pid, source_url=raw_url)
                        if spec:
                            save_plugin_spec(spec)
                            return True, f"Downloaded and installed encoding for {name} from {full_name}."
    except Exception:
        pass

    # 3. Fallback: vendor chipset profile + live HID descriptor probe
    spec = _probe_live_hid_spec(vid, pid, name)
    if spec:
        save_plugin_spec(spec)
        return True, f"Installed universal HID profile for {name} ({vid:04X}:{pid:04X})."

    return False, (
        f"No HID vendor interface found for {name} ({vid:04X}:{pid:04X}). Try connecting via USB cable."
    )
