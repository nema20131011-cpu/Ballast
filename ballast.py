"""BALLAST: a first-person co-op horror game in an old research submarine. Start it with play_ballast.bat."""
import glob
import json
import os
import sys
import threading
import time
import urllib.request

VERSION = "1.3.0"
TITLE = "Ballast"
HERE = os.path.dirname(os.path.abspath(__file__))


def number(v):
    try: return tuple(int(p) for p in str(v).strip().lstrip("v").split("."))
    except ValueError: return (0,)


def wrong_files():
    """Game files that carry another version: an update that did not finish, or a mix of two copies."""
    out = []
    for f in sorted(glob.glob(os.path.join(HERE, "game", "*.py"))):
        with open(f, encoding="utf8") as h:
            if h.readline().strip() != f"# Ballast {VERSION}": out.append(os.path.basename(f))
    return out


def watch_updates(game):
    """Only looks. launcher.py does the updating, the next time the game starts."""
    time.sleep(5)
    while True:
        try:
            with open(os.path.join(HERE, "update_config.json"), encoding="utf8") as f: url = json.load(f).get("version_url", "")
            if url and "YOUR_" not in url:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "GameUpdateChecker"}), timeout=5) as r: new = r.read(64).decode("utf8", "ignore").strip().lstrip("v")
                if number(new) > number(VERSION): game.update_note = f"Version {'.'.join(map(str, number(new)))} is out. Close the game and start it again to update."
        except Exception: pass                                       # offline: say nothing, try again later
        time.sleep(60)


def main():
    bad = wrong_files()
    if bad: print("The update did not finish. These files are from another version:\n  " + "\n  ".join(bad) + "\nDelete them and start play_ballast.bat again, or download the whole game again."); return 1
    from panda3d.core import loadPrcFileData
    loadPrcFileData("", f"window-title {TITLE}\nwin-size 1440 810\nsync-video 1\ntextures-power-2 none\naudio-library-name p3openal_audio\naudio-num-channels 192\naudio-preload-threshold 6000000\nnotify-level-audio error\nnotify-level-display error\ntext-minfilter linear_mipmap_linear\nstdout-buffered 0")
    from game.client import Game
    g = Game(TITLE); g.exitFunc = lambda: g.leave(False)
    if g.cfg["full"]: g.set_window()
    threading.Thread(target=watch_updates, args=(g,), daemon=True).start()
    g.run()


if __name__ == "__main__": sys.exit(main())
