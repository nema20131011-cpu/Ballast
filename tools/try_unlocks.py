"""Pictures of what every night adds. py -3 tools/try_unlocks.py OUT_DIR [a|b|c]"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from play_test import *
part = sys.argv[2] if len(sys.argv) > 2 else "abc"; t = T(sys.argv[1]); g = t.g; me = g.me; R = lambda s, f=None: t.run(s, f, real=True)
def night(n, seed=4):
    w = t.night(n, seed=seed); g.fade = 1; w.m.next_act = 9e9; w.event_t = 9e9; w.cave_t = 9e9; R(.3); return w, w.players[0]
def put(w, x, y, h, mode, state="prowl"): m = w.m; m.x, m.y, m.z, m.h = x, y, 0, h; m.inside = True; m.set(mode, state); m.path = []; m.wait = 99; m.dest = None; return m
def tape(w, k, s, p): w.add_item(k, s, p.x, p.y, p)
if "a" in part:
    g.open_boat(True); R(.4); g.host.world.night = 2; g.host.world.roster(); R(.3); t.shot("u2_lobby"); g.send(dict(k="start")); R(4); t.shot("u2_descent"); g.leave()
    w, p = night(2); p.lures = 1; t.at(0, -6, 0, -8); R(.5); g.key_lure(); R(.35); t.shot("u2_throw"); R(.6); t.at(w.lures[0]["x"] + .25, w.lures[0]["y"] - .8, 10, -52); R(.4); t.shot("u2_ringing"); print("lures", len(w.lures), len(g.st.lures))
    t.at(0, 14.7, 0, -5); R(.3); g.send(dict(k="enter", s="arm")); R(.7); x0 = g.job.x; w.emit(dict(k="current", d=1, t=12)); R(4); t.shot("u2_current"); print("current moved the claw by %.2f m" % (g.job.x - x0)); g.leave_job(); R(.3)
    w, p = night(3); t.at(-1.5, 12.62, 90, -18); R(.5); t.shot("u3_sampler"); print("target", g.target and g.target[1]); g.key_use(); R(.5); K = g.test_keys
    def hold():
        j = g.job; K.clear()
        if isinstance(j, work.Water): (j.a + j.v * .5 > .06 and K.add("a")), (j.a + j.v * .5 < -.06 and K.add("d"))
    from game import work
    R(5, hold); t.shot("u3_filling"); n = 5
    while isinstance(g.job, work.Water) and n < 40: R(.5, hold); n += .5
    K.clear(); R(.6); t.shot("u3_bottle"); print("bottle after %.0f s" % n, [(i["k"], i["s"]) for i in g.st.items.values()], "target", g.target and g.target[1]); g.key_use(); R(.6); t.at(0, 0, 0, 0); R(.5); t.shot("u3_carry")
    w, p = night(4); t.at(0, -2, 0, -4); g.key_tracker(); m = put(w, .1, 6.5, 180, M.WALK); m.wait = 0; m.dest = (0, -6); R(2.2); t.shot("u4_tracker"); print("tracker", me.tracker, [[round(v, 2) for v in q] for q in g.st.ping])
if "b" in part:
    from game import work
    w, p = night(5); K = g.test_keys; t.at(2.05, -6.8, -95, -28); tape(w, "jar", "worm", p); R(.5); t.shot("u5_scope"); print("target", g.target and g.target[1]); g.key_use(); R(.6); t.shot("u5_blurry"); j = g.job; old = [0]
    def focus():
        j = g.job; K.clear()
        if isinstance(j, work.Scope): goal = j.goal + .045 * math.sin(j.t * .55 + j.ph); d = goal - j.f; abs(d) > .012 and K.add("d" if d > 0 else "a"); abs(d) < .06 and K.add("shift")
    R(4.5, focus); t.shot("u5_sharp"); n = 4.5
    while isinstance(g.job, work.Scope) and n < 40: R(.5, focus); n += .5
    K.clear(); R(.3); print("studied after %.0f s" % n, [i.get("st") for i in g.st.items.values()]); g.send(dict(k="drop"))
    w.gas[S.LAB] = 60; w.env_t = 0; t.at(0, -2.6, -90, -4); w.door_t[4] = 1.0; R(3.5); t.shot("u5_gas_door"); t.at(1.7, -2.4, 180, -4); R(1.5); t.shot("u5_gas_inside"); t.at(0, -.8, -140, -4); w.blast(S.LAB); R(.12); t.shot("u5_blast"); R(1)
    w, p = night(6); p.wedges = 1; w.door_t[0] = 0.0; t.at(0, -6.6, 180, -22); R(1); t.shot("u6_wedge_before"); g.key_wedge(); R(.6); t.at(.3, -6.7, 165, -48); R(1.2); t.shot("u6_wedge"); print("wedged", w.wedge, p.wedges); t.at(0, -6.6, 180, -22); R(.3); print("target", g.target and g.target[1]); t.at(-2.0, -6, 0, 0); me.torch = False; R(.6); t.shot("u6_dark"); me.torch = True
    t.at(1.6, -6.4, 180, -6); R(.3); g.panel_open("supplies"); R(.3); t.shot("u6_shelf"); g.panel_close()
    w, p = night(7); t.at(2.1, 2.2, 90, -5); R(.6); t.shot("u7_rack"); print("target", g.target and g.target[1]); g.key_use(); R(.5); t.shot("u7_held"); m = put(w, .1, -2.5, 0, M.LOOK); t.at(0, 2.6, 180, -2); R(.5); t.shot("u7_aim"); g.click(); R(.15); t.shot("u7_shot"); R(.5); print("creature", m.state); g.send(dict(k="drop")); R(.4)
    for i, k in enumerate(("bottle", "glove", "pearl")): w.spec[50 + i] = dict(k=k, x=-.6 + .6 * i, y=20.6, h=0)
    for i in [i for i, s in w.spec.items() if i < 50 and abs(s["x"]) < 1.2]: del w.spec[i]
    w.emit(dict(k="spec", spec=w.spec)); t.at(0, 14.7, 0, -5); R(.3); g.send(dict(k="enter", s="arm")); R(.5); g.job.sw = 0; K.add("space"); R(2.2); K.clear(); t.shot("u7_finds"); g.leave_job(); R(.3); g.key_esc(); R(.3); t.shot("u7_pause"); g.screens.how("pause"); R(.2); t.shot("u7_how"); g.key_esc()
if "c" in part:                                      # what a friend does with them, over a real connection
    g.leave(); g.open_boat(True); R(.5); B = [netcode.Client("127.0.0.1", g.host.port, n) for n in ("Anna", "Marci")]; R(.6); w = g.host.world; w.night = 7; w.phase_t = 0; g.send(dict(k="start")); R(.4); w.phase_t = 12.9; R(1); g.fade = 1; w.m.next_act = w.event_t = w.cave_t = 9e9; pos = [[-.45, -1.5, 180, 0, 2], [.45, -1.7, 180, 0, 2]]; got = [[], []]
    def each():
        for b, q, l in zip(B, pos, got): b.state(dict(k="s", x=q[0], y=q[1], h=q[2], p=q[3], f=q[4])); l.extend(b.poll())
    t.at(0, -4.4, 0, -6); R(1.0, each); a, b = w.players[1], w.players[2]; gun = next(i for i in w.items.values() if i["k"] == "harpoon"); gun["h"] = 1; a.item = gun["i"] if "i" in gun else next(k for k, v in w.items.items() if v is gun); w.emit(dict(k="item", it=gun)); w.add_item("vial", "red", .45, -1.7, b); b.lures = 1; R(.8, each); t.shot("c_friends")
    B[1].send(dict(k="lure")); R(.45, each); t.shot("c_throw"); R(.8, each); print("noise makers here", len(g.st.lures)); m = put(w, -.3, -6.6, 0, M.LOOK); R(.3, each); B[0].send(dict(k="fire")); R(.12, each); t.shot("c_shot"); R(.6, each); print("creature", m.state, "gun", repr(gun["s"]))
    b.wedges = 1; w.gas[S.LAB] = 30; w.env_t = 0; R(.5, each); print("friends know about the gas", [[q["e"]["gas"] for q in l if q.get("k") == "env" and q.get("e", q).get("gas")][-1:] for l in got]); b.hp = 5; pos[1][:] = [2.1, -2.0, 0, 0, 0]; b.x, b.y = 2.1, -2.0; b.gas = 9; R(3.2, each); print("friend in gas alive", b.alive, "last lines", [n[0].s if hasattr(n[0], "s") else n for n in g.notes][-2:]); t.shot("c_gas_death")
g.leave(); print("ok")
