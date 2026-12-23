"""Pictures of every new way in. py -3 tools/try_ways.py OUT_DIR [a|b|c]"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from play_test import *
from game import work
import math
part = sys.argv[2] if len(sys.argv) > 2 else "ab"; t = T(sys.argv[1]); g = t.g; me = g.me; R = lambda s, f=None: t.run(s, f, real=True)
def night(n, seed=4): w = t.night(n, seed=seed); g.fade = 1; w.m.next_act = w.event_t = w.cave_t = 9e9; w.m.quiet = 9e9; R(.3); return w, w.players[0]
def force(w, way): r = w.m.r.choices; w.m.r.choices = lambda a, b=None, **k: [way] if way in a else r(a, b, **k); w.m.enter(); w.m.r.choices = r; w.breaker[:] = [True] * 7; w.env_t = 0
if "a" in part:
    w, p = night(3); w.broken = [0, 2, 3, 4, 5]; me.torch = False; t.at(-1.15, .55, 66, -2); R(.5); w.broken = [0, 2, 3, 4, 5]; force(w, "window"); R(3.3); t.shot("w1_first"); R(3.4); t.shot("w2_windup"); R(4.2); t.shot("w3_nearly"); w.broken = []; w.env_t = 0
    while w.m.state == "window": R(.05)
    R(.35); t.shot("w4_break")
    for i, s in enumerate((.55, .3, .3, .3, .35, .5, .7)): R(s); p.hp = 100; t.shot(f"w5_through{i}")
    print("in", w.m.state, w.broken); w.m.set(M.HIDDEN, "out"); w.m.inside = False; w.m.next_act = 9e9; me.torch = True; t.at(-1.7, 1.4, 90, 0); R(1.2); t.shot("w6_shutter")
    w, p = night(3); w.broken = [0, 2, 3, 4, 5]; me.torch = False; t.at(-1.7, 1.4, 86, 0); force(w, "window"); R(3.6); me.torch = True; me.battery = 1; R(.7); t.shot("w7_light"); R(.6); t.shot("w7_light2"); R(1.5); t.shot("w8_letgo"); print("driven off", w.m.state, w.m.inside)
if "b" in part:
    w, p = night(4); w.leaks[8] = .8; w.flood[S.LAB] = .34; w.door_t[4] = w.door_t[8] = 0.0; w.env_t = 0; t.at(1.5, -.8, 168, -16); R(2.5); w.flood[S.LAB] = .34; t.shot("r1_water"); force(w, "water"); R(4.5); t.shot("r2_black")
    while w.m.state == "seep": R(.05)
    m = w.m; m.x, m.y = 1.85, -4.0; m.h = 0
    for i, s in enumerate((1.0, .8, .8, 1.0)): R(s); t.shot(f"r3_rise{i}")
    w, p = night(4); t.at(0, 4.2, 0, 14); R(.4); t.shot("h1_shut"); force(w, "hatch"); R(5); t.at(.2, 5.9, 8, 40); R(.4); print("target", g.target and g.target[1]); g.key_use(); R(.2); v0 = w.m.turn; g.test_keys.add("mouse"); R(1.5); t.shot("h2_hold"); print("job", type(g.job).__name__, "turn %.2f -> %.2f" % (v0, w.m.turn)); g.test_keys.clear(); g.leave_job(); t.at(0, 3.6, 0, 6)
    while w.m.state == "hatch": R(.05)
    for i, s in enumerate((.8, .8, .7, .25, .25, .25, .3, .4, .4)): R(s); p.hp = 100; t.shot(f"h3_down{i}")
if "c" in part:                                                    # every window: the face behind the glass, halfway in, and standing in the room
    for i, q in enumerate(S.PORTHOLES):
        if len(sys.argv) > 3 and str(i) not in sys.argv[3]: continue
        w, p = night(3); w.broken = [j for j in range(6) if j != i]; me.torch = True; me.battery = 1; sd = 1 if q[0] > 0 else -1; x, y = q[0] * 1.55, q[1] - .9; t.at(x, y, math.degrees(math.atan2(-(q[0] * 3.5 - x), q[1] - y)), -2); force(w, "window"); w.m.quiet = 9e9; R(1.5, lambda: setattr(w.m, "glare", 0)); t.shot(f"c{i}_a"); w.m.blows = 5; w.m.glare = 0
        w.broken = []; f = lambda: setattr(w.m, "glare", 0); n = 0
        while w.m.state == "window" and n < 90: R(.05, f); n += 1
        w.env_t = 0; R(1.75); p.hp = 100; t.shot(f"c{i}_b"); R(2.3); p.hp = 100; w.m.set(M.LOOK, "prowl"); w.m.path = []; w.m.dest = None; w.m.wait = 99; R(.3); t.shot(f"c{i}_c"); print(i, S.ROOM_NAMES[q[3]], "stands at %.2f %.2f" % (w.m.x, w.m.y), w.broken)
g.leave(); print("ok")
