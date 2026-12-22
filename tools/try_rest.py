"""Hiding, flares, water, pause, vent arm, porthole, ceiling, the way up."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from play_test import *
t = T(sys.argv[1]); g = t.g; w = t.night(2); me = g.me; m = w.m; m.next_act = 9999; w.event_t = 9999; P = w.players[0]
def put(x, y, h, mode, state="prowl", z=0, inside=True): m.x, m.y, m.z, m.h = x, y, z, h; m.inside = inside; m.set(mode, state); m.path = []; m.wait = 9; m.dest = None
for i, H in enumerate(S.HIDES):
    x, y = H[0], H[1]
    if i == 0: hx, hy = x, y
print("hides", S.HIDES[0]); g.send(dict(k="hide", i=0)); H = S.HIDES[0]; r = S.room_at(H[0], H[1]); q = S.ROOMS[r]; cx, cy = (q[0] + q[2]) / 2, (q[1] + q[3]) / 2; t.at(H[0] * .6 + cx * .4, H[1] * .6 + cy * .4, 0); t.run(.4, real=True); g.send(dict(k="hide", i=0)); t.run(1.0, real=True); print("hidden", me.hide, P.hide); t.shot("h1_hide")
put(-1.1, -10.1, 90, M.LOOK); t.run(1.0, real=True); t.shot("h2_hide_creature"); g.key_use(); t.run(1, real=True); print("out", me.hide); put(0, 40, 0, M.HIDDEN, "out", -30, False)
t.at(0, -4, 180, -14); t.run(.3, real=True); g.key_flare() if hasattr(g, "key_flare") else g.send(dict(k="flare")); t.run(1.2, real=True); t.shot("h3_flare")
w.flood[S.ENGINE if hasattr(S, "ENGINE") else 0] = .75; t.at(0, -10.0, 180, -16); t.run(1.5, real=True); t.shot("h4_water")
t.at(0, 8.8, 0, -14); w.pool = w.pool_t = 1.0; t.run(.6, real=True); put(S.POOL[0], S.POOL[1], 180, M.CLIMB, "climb", -1.8); t.run(1.9, real=True); t.shot("h5_climb"); put(0, 40, 0, M.HIDDEN, "out", -30, False)
g.key_esc() if hasattr(g, "key_esc") else None; t.run(.4, real=True); t.shot("h6_pause"); g.key_esc() if hasattr(g, "key_esc") else None; t.run(.2, real=True)
w.got[:] = w.need[:]; t.at(2.0, 4.35, 90, -8); t.run(.5, real=True); print("target", g.target and g.target[1]); t.shot("h7_lever"); g.key_use(); t.run(1.2, real=True); print("asc", w.asc if 0 else w.ascend); t.shot("h8_ascend")
if w.ascend is not None: w.ascend = .3
t.run(1.5, real=True); print("phase", w.phase); t.shot("h9_result"); print("ok"); g.leave()
