"""GitHub Release update checker, downloader, and installer launcher for Aura Studio."""

import json
import re
import subprocess
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable

GITHUB_LATEST_RELEASE_API = "https://api.github.com/repos/zishaneqbal/Aura_Studio/releases/latest"

@dataclass(frozen=True)
class UpdateCheckResult:
    available: bool
    latest_version: str
    download_url: str = ""
    asset_name: str = ""
    size_bytes: int = 0
    error: str = ""

def parse_version_tuple(version_str: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", version_str or "")]
    return tuple(nums) if nums else (0,)

def check_for_updates(current_version: str, timeout: float = 8.0) -> UpdateCheckResult:
    """Query GitHub Releases for a newer Aura Studio version."""
    try:
        req = urllib.request.Request(
            GITHUB_LATEST_RELEASE_API,
            headers={
                "User-Agent": f"AuraStudio/{current_version}",
                "Accept": "application/vnd.github+json",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return UpdateCheckResult(
            available=False,
            latest_version=current_version,
            error=f"Update check failed: {exc}",
        )

    tag = str(data.get("tag_name") or "").strip().lstrip("vV")
    if not tag:
        return UpdateCheckResult(available=False, latest_version=current_version, error="No release tag found.")

    is_newer = parse_version_tuple(tag) > parse_version_tuple(current_version)
    assets = data.get("assets") or []

    chosen_url = ""
    chosen_name = ""
    chosen_size = 0
    for preferred in ("AuraStudio_Setup.exe", "AuraStudio.exe"):
        for asset in assets:
            aname = str(asset.get("name") or "")
            if aname.lower() == preferred.lower():
                chosen_url = str(asset.get("browser_download_url") or "")
                chosen_name = aname
                chosen_size = int(asset.get("size") or 0)
                break
        if chosen_url:
            break

    return UpdateCheckResult(
        available=bool(is_newer and chosen_url),
        latest_version=tag,
        download_url=chosen_url,
        asset_name=chosen_name,
        size_bytes=chosen_size,
        error="" if (not is_newer or chosen_url) else "Release has no Windows .exe asset.",
    )

def download_update(
    url: str,
    asset_name: str,
    progress_cb: Callable[[int], None] | None = None,
    timeout: float = 30.0,
) -> Path:
    """Download the GitHub release asset to %TEMP%/AuraStudio_Update/ and return its path."""
    out_dir = Path(tempfile.gettempdir()) / "AuraStudio_Update"
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / asset_name

    req = urllib.request.Request(url, headers={"User-Agent": "AuraStudio-Updater"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        downloaded = 0
        chunk_size = 65536
        with open(dest, "wb") as fh:
            while True:
                chunk = resp.read(chunk_size)
                if not chunk:
                    break
                fh.write(chunk)
                downloaded += len(chunk)
                if progress_cb and total > 0:
                    pct = max(0, min(100, int(downloaded * 100 / total)))
                    progress_cb(pct)
    if progress_cb:
        progress_cb(100)
    return dest

def launch_update_installer(installer_path: Path) -> None:
    """Launch the downloaded installer (silently for Inno Setup) and let caller exit."""
    import sys

    args = [str(installer_path)]
    if "setup" in installer_path.name.lower():
        args.extend([
            "/VERYSILENT",
            "/SUPPRESSMSGBOXES",
            "/NORESTART",
            "/CLOSEAPPLICATIONS",
        ])
        if getattr(sys, "frozen", False):
            args.append(f"/DIR={Path(sys.executable).resolve().parent}")
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(args, cwd=str(installer_path.parent), creationflags=flags)
