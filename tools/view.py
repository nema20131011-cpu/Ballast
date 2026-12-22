"""Takes pictures of places in the boat without starting the game. py -3 tools/view.py OUT_DIR name:x,y,z,h,p[,fov] ..."""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from panda3d.core import loadPrcFileData, Filename
loadPrcFileData("", "window-type offscreen\nwin-size 960 540\naudio-library-name null\nsync-video 0\nnotify-level-glgsg warning\ntextures-power-2 none")
from direct.showbase.ShowBase import ShowBase
from game.gfx import Gfx
from game import shared as S
import math
b = ShowBase(); t = time.time(); g = Gfx(b, "High"); print("load %.1fs" % (time.time() - t)); b.disableMouse(); out = sys.argv[1]; os.makedirs(out, exist_ok=True)
for a in sys.argv[2:]:
    n, v = a.split(":"); v = [float(q) for q in v.split(",")]; dark = n.startswith("d"); b.camLens.setFov(v[5] if len(v) > 5 else 78); b.cam.setPosHpr(*v[:5], 0); h, p = math.radians(v[3]), math.radians(v[4]); d = (-math.sin(h) * math.cos(p), math.cos(h) * math.cos(p), math.sin(p)); g.room_level = [0.0 if dark else 1.0] * 7
    m = b.cam.getMat(b.render); o = m.xformPoint((.2, .1, -.17)); g.spots = [dict(pos=tuple(o), dir=d, col=(13, 11.8, 9.4), room=S.room_at(*v[:2]))] if dark or n.startswith("f") else []
    for _ in range(3): g.frame(1 / 60, [1] * 9, [0] * 7, {}, True); b.graphicsEngine.renderFrame()
    t = time.time(); [(g.frame(1 / 60, [1] * 9, [0] * 7, {}), b.graphicsEngine.renderFrame()) for _ in range(30)]; b.graphicsEngine.syncFrame(); dt = (time.time() - t) / 30; b.win.saveScreenshot(Filename.fromOsSpecific(os.path.join(out, n + ".jpg"))); print(n, "%.1f ms" % (dt * 1000))
