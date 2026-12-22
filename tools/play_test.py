"""Plays the real client without a window and takes pictures. py -3 tools/play_test.py OUT_DIR script"""
import sys, os, time, math, random
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); sys.path.insert(0, ROOT)
from panda3d.core import loadPrcFileData, Filename
W, H = map(int, os.environ.get("BALLAST_SIZE", "960x540").split("x"))
loadPrcFileData("", f"window-type offscreen\nwin-size {W} {H}\nsync-video 0\ntextures-power-2 none\naudio-library-name {'p3openal_audio' if '--sound' in sys.argv else 'null'}\naudio-num-channels 192\nnotify-level-display error\nnotify-level-glgsg warning\nnotify-level-audio error\ntext-minfilter linear_mipmap_linear")
from game import shared as S; S.PORT = int(os.environ.get("BALLAST_PORT", 47990))          # not the port of the real game, which may be open at the same time
from game.client import Game
from game import netcode, monster as M
class T:
    def __init__(self, out, **k):
        self.out = out; os.makedirs(out, exist_ok=True); t = time.time(); save = os.path.join(out, "save.json"); os.path.exists(save) and os.remove(save); self.g = Game("test", save, True, **k); self.g.save_settings = lambda: None; self.g.quit = lambda: None; print("loaded in %.1f s" % (time.time() - t)); self.ms = []
    def run(self, sec, each=None, dt=1 / 60, real=False):
        for _ in range(int(sec / dt)):
            t = time.perf_counter(); self.g.step(dt); each and each(); self.g.graphicsEngine.renderFrame(); self.g.taskMgr.step() if 0 else None; d = time.perf_counter() - t; self.ms.append(d)
            if real and d < dt: time.sleep(dt - d)
    def shot(self, n): self.g.graphicsEngine.renderFrame(); self.g.win.saveScreenshot(Filename.fromOsSpecific(os.path.join(self.out, n + ".jpg"))); print("shot", n)
    def night(self, n=1, solo=True, seed=5):
        """Straight into a night, without the wait."""
        g = self.g; g.open_boat(solo); self.run(.6, real=True); w = g.host.world; w.night = n; g.send(dict(k="start")); self.run(.4, real=True); w.phase_t = 12.9; self.run(1.2, real=True); assert g.st.phase == "night", g.st.phase; g.fade = 1; return w
    def at(self, x, y, h, p=0): m = self.g.me; m.x, m.y, m.h, m.p = x, y, h, p; m.vx = m.vy = 0
