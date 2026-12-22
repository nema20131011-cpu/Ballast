"""
GENERIC AUTO-UPDATE LAUNCHER - copy this into ANY Python game folder.
=======================================================================
What it does, in order:
  1. Reads update_config.json (same folder) for: game_file, version_url, game_url.
  2. Reads the local game's VERSION = "x.y.z" line.
  3. Downloads version.txt from GitHub. If it is newer, downloads the new
     game file, sanity-checks it, backs up the old one as <game>.bak,
     and atomically replaces the game file.
  4. Launches the game with the same Python interpreter.
Offline, unconfigured, or ANY error -> it just launches the current version.
It NEVER updates while the game is running (that is the game's job to only
NOTIFY mid-game - see update_checker_snippet.py and LAUNCHER_PLAN.md).

Setup for a new game: see LAUNCHER_PLAN.md in this kit, section 3.
"""
import json
import os
import re
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "update_config.json")
TIMEOUT = 6


def parse_version(text):
    try:
        return tuple(int(p) for p in str(text).strip().lstrip("v").split("."))
    except Exception:
        return (0,)


def load_config():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def local_version(game_path):
    try:
        with open(game_path, "r", encoding="utf-8") as f:
            m = re.search(r'^VERSION\s*=\s*"([^"]+)"', f.read(), re.M)
        return m.group(1) if m else "0.0.0"
    except Exception:
        return "0.0.0"


def fetch_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": "GenericGameLauncher"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read().decode("utf-8", "ignore")


def fetch_bytes(url):
    req = urllib.request.Request(url, headers={"User-Agent": "GenericGameLauncher"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read()


def download_extra_files(cfg, force=False):
    # Asset files (music etc.) from update_config.json "extra_files".
    # Downloaded when missing / too small, or forced after a game update.
    # Any failure is non-fatal: the game should fall back gracefully.
    for item in cfg.get("extra_files", []) or []:
        try:
            rel = str(item.get("path", "")).strip()
            url = str(item.get("url", "")).strip()
            min_size = int(item.get("min_size_bytes", 1000) or 1000)
            if not rel or not url:
                continue
            dest = os.path.join(HERE, rel)
            if not force and os.path.exists(dest) and os.path.getsize(dest) >= min_size:
                print(f"Asset {rel} already present - skipping.")
                continue
            print(f"Downloading asset {rel}...")
            data = fetch_bytes(url)
            if len(data) < min_size:
                print(f"Asset {rel} failed the size check - skipping it.")
                continue
            folder = os.path.dirname(dest)
            if folder:
                os.makedirs(folder, exist_ok=True)
            tmp = dest + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, dest)
            print(f"Asset {rel} downloaded ({len(data)} bytes).")
        except Exception as exc:
            print(f"Asset download failed ({exc}) - continuing without it.")


def check_and_update(cfg):
    game_file = str(cfg.get("game_file", "")).strip()
    version_url = str(cfg.get("version_url", "")).strip()
    game_url = str(cfg.get("game_url", "")).strip()
    marker = str(cfg.get("required_marker", "VERSION")).strip() or "VERSION"
    min_size = int(cfg.get("min_size_bytes", 2000) or 2000)
    if not game_file or not version_url or not game_url:
        print("update_config.json is missing game_file / version_url / game_url - skipping update check.")
        return
    if "YOUR_USERNAME" in version_url or "YOUR_REPO" in version_url or "YOUR_GAME_FILE" in game_url:
        print("Update check not configured yet (edit update_config.json) - starting current version.")
        return
    game_path = os.path.join(HERE, game_file)
    current = local_version(game_path)
    print(f"Current version: v{current} - checking for updates...")
    try:
        latest = fetch_text(version_url).strip().lstrip("v")
    except Exception as exc:
        print(f"Could not check for updates ({exc}) - starting current version.")
        return
    if not latest or parse_version(latest) <= parse_version(current):
        print("You have the latest version.")
        download_extra_files(cfg, force=False)
        return
    print(f"Update found: v{latest} - downloading...")
    try:
        new_code = fetch_text(game_url)
    except Exception as exc:
        print(f"Download failed ({exc}) - starting current version.")
        return
    if len(new_code) < min_size or marker not in new_code or "VERSION" not in new_code:
        print("Downloaded file did not pass the sanity check - keeping current version.")
        return
    if f'VERSION = "{latest}"' not in new_code:
        print("Downloaded game version does not match version.txt - keeping current version.")
        return
    tmp_path = game_path + ".tmp"
    bak_path = game_path + ".bak"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(new_code)
        if os.path.exists(game_path):
            with open(game_path, "rb") as src, open(bak_path, "wb") as dst:
                dst.write(src.read())
        os.replace(tmp_path, game_path)
        print(f"Updated to v{latest}! (previous version backed up as {game_file}.bak)")
    except Exception as exc:
        print(f"Update failed ({exc}) - starting current version.")
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass
    download_extra_files(cfg, force=True)


def main():
    cfg = load_config()
    if cfg is None:
        print("No update_config.json found next to launcher.py - cannot tell which game to launch.")
        return 1
    game_file = str(cfg.get("game_file", "")).strip()
    game_path = os.path.join(HERE, game_file) if game_file else ""
    if not game_file or not os.path.exists(game_path):
        print(f"Game file not found: {game_file!r} - check game_file in update_config.json.")
        return 1
    check_and_update(cfg)
    print(f"Starting {game_file}...")
    return subprocess.call([sys.executable, game_path], cwd=HERE)


if __name__ == "__main__":
    sys.exit(main())
