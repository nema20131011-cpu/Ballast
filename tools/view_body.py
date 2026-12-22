"""Pictures of the creature and crew in every pose. py -3 tools/view_body.py OUT_DIR"""
import sys, os, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from panda3d.core import loadPrcFileData, Filename
loadPrcFileData("", "window-type offscreen\nwin-size 640 480\naudio-library-name null\nsync-video 0\nnotify-level-glgsg warning\ntextures-power-2 none")
from direct.showbase.ShowBase import ShowBase
from game.gfx import Gfx
from game import shared as S, monster as M, rig
b = ShowBase(); g = Gfx(b, "High"); b.disableMouse(); out = sys.argv[1]; os.makedirs(out, exist_ok=True); want = sys.argv[2:]
T = rig.Tenant(g); C = rig.Crew(g, (.9, .35, .1)); g.haze = .01
def shot(n, cam, at, fov=60, light=True):
    if want and not any(n.startswith(w) for w in want): return False
    b.camLens.setFov(fov); b.cam.setPos(*cam); b.cam.lookAt(*at); v = b.render.getRelativeVector(b.cam, (0, 1, 0)); g.spots = [dict(pos=(cam[0] + .15, cam[1], cam[2] - .1), dir=tuple(v), col=(16, 15, 13), room=0, cos=.80)] if light else []
    for _ in range(3): g.frame(1 / 60, [1] * 9, [0] * 7, dict(exposure=1.9), True); b.graphicsEngine.renderFrame()
    b.win.saveScreenshot(Filename.fromOsSpecific(os.path.join(out, n + ".jpg"))); return True
def run(n, mode, x, y, z, h, dur, cam, at, v=0.0, ceil=2.95, look=None, fov=60):
    if want and not any(n.startswith(w) for w in want): return
    T.show(False); T.show(True); T.flip = 0; f = 60; k = int(dur * f)
    for i in range(k + 30):
        mt = max(0, i - 30) / f; m = mode if i >= 30 else M.LOOK if mode not in (M.CLIMB, M.PORTHOLE, M.VENTARM) else mode; d = v * (i - k - 30) / f; zz = z(mt) if callable(z) else z; T.update(1 / f, x - math.sin(math.radians(h)) * d, y + math.cos(math.radians(h)) * d, zz, h, m, mt, look, ceil)
    if cam == 'mouth': q = T.world('head', (0, .75, .05)); cam, at = tuple(q), tuple(T.world('head', (0, .1, .05)))
    shot(n, cam, at, fov)
C.update(.016, 1.6, -11.6, 200, 0, False, True, None, False, True); T.show(False)
for i in range(60): C.update(1 / 60, 1.6, -11.6, 200, 0, False, True, None, False, True)
shot("crew", (2.3, -13.6, 1.5), (1.6, -11.6, .95), 50)
for i in range(60): C.update(1 / 60, 1.6, -12.6 + i / 60 * 1.0, 0, 0, False, True, 1, False, True)
shot("crewwalk", (3.1, -13.2, 1.3), (1.6, -11.6, .9), 50)
for i in range(120): C.update(1 / 60, 1.6, -11.6, 90, 0, False, False, None, False, False)
shot("crewdead", (2.6, -13.2, 1.7), (1.2, -11.6, .2), 60)
C.update(.016, 0, 60, 0, 0, False, False, None, False, True)
E1 = (1.3, -10.9)
run("a_look", M.LOOK, *E1, 0, 180, 2.0, (1.0, -14.0, 1.6), (1.3, -10.9, 1.4)); run("a_side", M.LOOK, *E1, 0, 90, 2.0, (1.6, -14.2, 1.5), (1.3, -10.9, 1.35)); run("b_walk", M.WALK, 0, -2, 0, 180, 3.0, (0, -5.0, 1.6), (0, -2, 1.3), 1.25, 2.3); run("c_chase", M.CHASE, 0, -2.4, 0, 180, 1.6, (0, -5.0, 1.5), (0, -2, .9), 3.2, 2.3, (0, -5, 1.6)); run("c_side", M.CHASE, 1.3, -11.2, 0, 90, 1.0, (1.6, -14.4, 1.2), (1.0, -11.2, .8), 1.5)
run("d_scream", M.SCREAM, *E1, 0, 180, .5, (1.2, -13.0, 1.6), (1.3, -10.9, 1.7), look=(1.2, -13, 1.6)); run("e_swipe", M.SWIPE, *E1, 0, 180, .36, (1.2, -13.2, 1.6), (1.3, -10.9, 1.4), look=(1.2, -13, 1.6)); run("e_swipe2", M.SWIPE, *E1, 0, 180, .52, (1.2, -13.2, 1.6), (1.3, -10.9, 1.4), look=(1.2, -13, 1.6)); run("f_kill", M.KILL, *E1, 0, 180, 1.9, 'mouth', 'mouth', look=(1.3, -11.8, 1.75), fov=70)
run("g_climb", M.CLIMB, 0, 11.0, lambda t: -1.8 + 1.8 * min(1, max(0, (t - .6) / 2.6)), 180, 1.7, (.6, 8.6, 1.5), (0, 10.8, .5)); run("h_cling", M.CLING, 0, 9.6, 2.95, 180, 1.5, (.8, 6.8, 1.2), (0, 9.2, 2.4), look=(.8, 6.8, 1.4)); run("i_port", M.PORTHOLE, 4.35, 12.6, 1.5, 90, 2.0, (2.2, 12.4, 1.6), (3.6, 12.6, 1.5), look=(2.2, 12.4, 1.6), fov=50); run("j_vent", M.VENTARM, 0, -11.5, 0, 180, .9, (1.2, -14.0, 1.4), (0, -11.5, 2.2)); run("k_shield", M.SHIELD, *E1, 0, 180, 1.0, (1.2, -13.4, 1.6), (1.3, -10.9, 1.5), look=(1.2, -13, 1.6)); run("l_bash", M.BASH, 0, -7.2, 0, 0, .7, (.6, -4.8, 1.6), (0, -7.0, 1.4), 0, 2.3)
