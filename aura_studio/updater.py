"""GitHub Release update checker, downloader, and installer launcher for Aura Studio."""

import http.client
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable

GITHUB_LATEST_RELEASE_API = "https://api.github.com/repos/zishaneqbal/Aura_Studio/releases/latest"
UPDATE_DIR = Path(tempfile.gettempdir()) / "AuraStudio_Update"
_INSTALL_MARKER = ".installing"
_STALE_DOWNLOAD_AGE_S = 24 * 60 * 60


def _format_update_error(exc: Exception) -> str:
    """Return a concise, user-friendly message for update check/download errors."""
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code in (403, 429):
            return "GitHub rate limit reached. Try again later."
        return f"Server error (HTTP {exc.code}). Try again later."
    reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    if isinstance(reason, socket.gaierror) or "11001" in str(reason):
        return "No internet connection or DNS lookup failed."
    if isinstance(reason, (TimeoutError, socket.timeout)) or "timed out" in str(reason).lower():
        return "Connection timed out. Please try again."
    if isinstance(exc, urllib.error.URLError):
        return "Could not reach GitHub. Check your network."
    return f"Update check failed: {exc}"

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

def _create_ipv4_opener() -> urllib.request.OpenerDirector:
    """Build a thread-safe urllib opener that connects over IPv4 only.

    Works around Windows IPv6 / NAT64 routes (e.g. 64:ff9b::) where Python's
    default urlopen waits out the full socket timeout without Happy Eyeballs.
    """
    ssl_ctx = ssl.create_default_context()

    class _IPv4HTTPSConnection(http.client.HTTPSConnection):
        def connect(self) -> None:
            infos = socket.getaddrinfo(self.host, self.port, socket.AF_INET, socket.SOCK_STREAM)
            last_err: Exception | None = None
            for family, socktype, proto, _canon, addr in infos:
                sock = None
                try:
                    sock = socket.socket(family, socktype, proto)
                    sock.settimeout(self.timeout)
                    sock.connect(addr)
                    self.sock = ssl_ctx.wrap_socket(sock, server_hostname=self.host)
                    return
                except Exception as exc:
                    last_err = exc
                    if sock is not None:
                        try:
                            sock.close()
                        except OSError:
                            pass
            raise last_err if last_err is not None else OSError("No IPv4 address available")

    class _IPv4HTTPSHandler(urllib.request.HTTPSHandler):
        def https_open(self, req):  # type: ignore[override]
            return self.do_open(_IPv4HTTPSConnection, req)

    return urllib.request.build_opener(_IPv4HTTPSHandler())


def _open_url(req: urllib.request.Request, timeout: float):
    """Open URL normally first, falling back to IPv4-only on timeout/connection errors."""
    first_timeout = min(float(timeout), 5.0)
    try:
        return urllib.request.urlopen(req, timeout=first_timeout)
    except urllib.error.HTTPError:
        raise
    except (TimeoutError, socket.timeout, urllib.error.URLError, ConnectionError):
        opener = _create_ipv4_opener()
        return opener.open(req, timeout=max(float(timeout), 8.0))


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
        with _open_url(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return UpdateCheckResult(
            available=False,
            latest_version=current_version,
            error=_format_update_error(exc),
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
    """Download the GitHub release asset to %TEMP%/AuraStudio_Update/ atomically."""
    UPDATE_DIR.mkdir(parents=True, exist_ok=True)
    # Remove old/unused installers and partial files before downloading a fresh one
    for child in list(UPDATE_DIR.iterdir()):
        try:
            if child.is_file() or child.is_symlink():
                child.unlink(missing_ok=True)
            elif child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
        except OSError:
            pass

    dest = UPDATE_DIR / asset_name
    part = UPDATE_DIR / f"{asset_name}.part"

    req = urllib.request.Request(url, headers={"User-Agent": "AuraStudio-Updater"})
    try:
        with _open_url(req, timeout=timeout) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            chunk_size = 65536
            with open(part, "wb") as fh:
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    fh.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb and total > 0:
                        pct = max(0, min(100, int(downloaded * 100 / total)))
                        progress_cb(pct)
        os.replace(part, dest)
    except Exception:
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    if progress_cb:
        progress_cb(100)
    return dest

def launch_update_installer(installer_path: Path) -> None:
    """Launch the downloaded installer (silently for Inno Setup) and let caller exit."""
    try:
        marker = installer_path.parent / _INSTALL_MARKER
        marker.write_text(f"{installer_path.name}\n{int(time.time())}", encoding="utf-8")
    except OSError:
        pass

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


def cleanup_update_artifacts(
    update_dir: Path | None = None,
    max_retries: int = 8,
    retry_delay: float = 1.0,
) -> int:
    """Clean downloaded installers, temp cache, and old redundant files after an update.

    Safe to call on every startup in a background thread. Only deletes an active
    update download if the post-install marker exists or the file is older than 24h.
    Never touches user settings or plugins in %APPDATA%/AuraStudio/.
    """
    target_dir = Path(update_dir) if update_dir is not None else UPDATE_DIR
    removed = 0
    now = time.time()

    marker_path = target_dir / _INSTALL_MARKER
    just_updated = marker_path.exists()

    if target_dir.exists():
        for attempt in range(max(1, int(max_retries))):
            pending_locked = False
            for child in list(target_dir.iterdir()):
                try:
                    name_l = child.name.lower()
                    if child == marker_path:
                        continue  # Remove marker last after installer unlocks
                    is_partial = name_l.endswith(".part") or name_l.endswith(".tmp")
                    age = now - child.stat().st_mtime
                    should_delete = just_updated or is_partial or (age >= _STALE_DOWNLOAD_AGE_S)
                    if not should_delete:
                        continue
                    if child.is_file() or child.is_symlink():
                        child.unlink(missing_ok=True)
                        removed += 1
                    elif child.is_dir():
                        shutil.rmtree(child)
                        removed += 1
                except PermissionError:
                    pending_locked = True
                except OSError:
                    pending_locked = True
            if just_updated and not pending_locked and marker_path.exists():
                try:
                    marker_path.unlink(missing_ok=True)
                    removed += 1
                except OSError:
                    pending_locked = True
            # Remove update folder once empty
            try:
                if target_dir.exists() and not any(target_dir.iterdir()):
                    target_dir.rmdir()
                    removed += 1
                    break
            except OSError:
                pending_locked = True
            if not pending_locked or not just_updated:
                break
            if attempt + 1 < max_retries and retry_delay > 0:
                time.sleep(retry_delay)

    # Clean stale Aura Studio temp files (never touch other apps' temp files)
    temp_root = Path(tempfile.gettempdir())
    try:
        for child in temp_root.iterdir():
            name_l = child.name.lower()
            if (
                name_l.startswith("aura_studio_update")
                or (name_l.startswith("aurastudio_setup") and name_l.endswith(".tmp"))
            ):
                try:
                    if child.is_file() or child.is_symlink():
                        child.unlink(missing_ok=True)
                        removed += 1
                    elif child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
                        removed += 1
                except OSError:
                    pass
    except OSError:
        pass

    # Clean leftover backup/old files next to the frozen executable after upgrading
    if getattr(sys, "frozen", False):
        app_dir = Path(sys.executable).resolve().parent
        try:
            for pattern in ("*.old", "*.bak", "*.tmp"):
                for old_file in app_dir.glob(pattern):
                    try:
                        if old_file.is_file():
                            old_file.unlink(missing_ok=True)
                            removed += 1
                    except OSError:
                        pass
        except OSError:
            pass

    return removed
