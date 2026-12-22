import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from play_test import *
t = T(sys.argv[1]); g = t.g; w = t.night(3); w.event_t = 9999; me = g.me; m = w.m
def put(x, y, h, mode, state, **k):
    m.x, m.y, m.z, m.h = x, y, 0, h; m.inside = True; m.set(mode, state); m.path = []
    for a, b in k.items(): setattr(m, a, b)
t.at(0, 5.5, 180, 0); t.run(.3, real=True); m.w.time = 100; put(0, -3.5, 0, M.LOOK, "prowl", wait=9, dest=None); m.next_act = 999; t.run(.8, real=True); t.shot("c1_far")
P = next(iter(w.players.values())); m.target = P; put(0, -1.5, 0, M.CHASE, "chase", target=P, lost=0, seen=(0, 5.5)); t.run(.7, real=True); t.shot("c2_chase"); print("mode", m.mode, m.state)
for i in range(40):
    t.run(.1, real=True)
    if m.mode in (M.SWIPE, M.GRAB): break
print("mode", m.mode, "after", i * .1); t.run(.36, real=True); t.shot("c3_attack"); t.run(.3, real=True); t.shot("c4_hit"); print("hp", P.hp)
P.hp = 100; P.held = False; g.end_job(); put(0, me.y - 1.1, 0, M.LOOK, "prowl"); m.grab(P); t.run(1.0, real=True); t.shot("c5_grab"); print("job", type(g.job).__name__)
for i in range(14): g.key_side("ad"[i % 2]); t.run(.06, real=True)
t.run(.3, real=True); print("free", not P.held, "hp", P.hp); P.hp = 10; m.kill(P); t.run(.75, real=True); t.shot("d1_kill"); t.run(.6, real=True); t.shot("d2_kill"); t.run(.3, real=True); t.shot("d3_bite"); w.end_in = 99; t.run(4.2, real=True); t.shot("d4_spectate"); g.cam_i = 6; put(0, -2, 0, M.WALK, "prowl", wait=9, dest=None); t.run(.6, real=True); t.shot("d5_spectate_corridor"); w.finish(False, "crew"); t.run(.5, real=True); t.shot("d6_result"); g.leave(); print("ok")
