"""Pictures of water that runs through doors (a) and of the open hatch (b). py -3 tools/try_water.py OUT_DIR [a|b]"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from play_test import *
part = sys.argv[2] if len(sys.argv) > 2 else "ab"; t = T(sys.argv[1]); g = t.g; me = g.me; R = lambda s, f=None: t.run(s, f, real=True)
def night(n, seed=4): w = t.night(n, seed=seed); g.fade = 1; w.m.next_act = w.m.quiet = w.event_t = w.cave_t = w.leak_t = 9e9; w.door_t = [0.0] * 9; R(.7); return w, w.players[0]
lv = lambda w: " ".join(f"{f:.2f}" for f in w.flood)
if "a" in part:
    w, p = night(4); k = lambda: (setattr(p, "hp", 100), setattr(w, "breaker", [True] * 7))
    w.flood[S.LISTEN] = 1.3; g.view.fl[S.LISTEN] = 1.3; t.at(.35, 2.6, 90, -14); R(1.2, k); t.shot("d1_shut_door"); print("before", lv(w)); w.door_t[3] = 1.0; x = me.x; w.emit(dict(k="door", i=3, o=1.0, p=0)); R(.6, k); t.shot("d2_burst"); R(1.0, k); t.shot("d3_flow"); print("after 1.6 s", lv(w), "pushed to", round(me.x, 2), round(me.y, 2)); R(3, k); t.shot("d4_later"); print("after 4.6 s", lv(w)); w.door_t[5] = 1.0; R(8, k); print("other door open", lv(w)); t.at(-.2, 5.4, -90, -10); R(.3, k); t.shot("d5_even")
    w.flood = [0.0] * 7; w.flood[S.BAY] = 1.6; g.view.fl = list(w.flood); w.door_t[3] = w.door_t[5] = 0.0; t.at(0, 4.6, 0, -8); R(.8, k); w.door_t[1] = 1.0; R(.8, k); t.shot("d6_bay"); print("bay", lv(w), "pushed to", round(me.x, 2), round(me.y, 2))
if "b" in part:
    w, p = night(4); k = lambda: setattr(p, "hp", 100); t.at(0, 3.4, 0, 6); w.hatch = 1.0; w.env_t = 0; R(1.2, k); t.shot("h1_pour"); R(4, k); t.shot("h2_pour"); print("after 5 s", lv(w)); t.at(.5, 5.6, 22, 34); w.breaker = [True] * 7; R(.5, k); t.shot("h3_target"); print("target", g.target and g.target[1]); g.key_use(); R(.3, k); g.test_keys.add("mouse"); R(2.5, k); t.shot("h4_wind"); print("open %.2f" % w.hatch, type(g.job).__name__); n = 0
    while w.hatch > 0 and n < 40:
        R(.25, k); n += .25
        if g.job and g.job.tired: g.test_keys.discard("mouse")
        elif g.job and g.job.st > .8: g.test_keys.add("mouse")
    R(.8, k); t.shot("h5_shut"); print("shut after %.1f s" % (n + 2.5), "job", g.job, lv(w))
g.leave(); print("ok")
