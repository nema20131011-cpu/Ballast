"""Pictures of the lobby with money per night, a broken window, its repair, and a flooded boat. py -3 tools/try_harder.py OUT_DIR [a|b|c]"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from play_test import *
from game import work
part = sys.argv[2] if len(sys.argv) > 2 else "abc"; t = T(sys.argv[1]); g = t.g; me = g.me; R = lambda s, f=None: t.run(s, f, real=True)
def night(n, seed=4): w = t.night(n, seed=seed); g.fade = 1; w.m.next_act = w.m.quiet = w.event_t = w.cave_t = w.leak_t = 9e9; R(.3); return w, w.players[0]
def water(w, h): w.flood = [h] * 7; g.view.fl = [h] * 7; w.env_t = 0
if "a" in part:
    g.open_boat(True); R(.4); w = g.host.world; w.top = w.night = 5; w.money, w.up = 1864, dict(flare=2, bolts=1, trap=1); w.kits = {3: [420, dict(flare=1)]}; w.stow(); w.roster(); R(.3); t.shot("a1_night5"); g.send(dict(k="choose", n=3)); R(.3); t.shot("a2_night3"); g.send(dict(k="buy", i="medkit")); R(.3); print("night 3", w.money, w.up); g.send(dict(k="choose", n=1)); R(.3); t.shot("a3_night1"); print("night 1", w.money, w.up); g.send(dict(k="choose", n=5)); R(.3); print("night 5", w.money, w.up); g.leave(); R(.2); g.screens.how(); R(.2); t.shot("a4_how")
if "b" in part:
    w, p = night(2); w.broken = [1]; w.open_leak(S.CRACKS + 1, S.WINDOW_FLOW); t.at(-1.3, .5, 60, 0); R(1.6); t.shot("b1_window"); t.at(-1.9, 1.2, 78, 0); R(.4); print("target", g.target and g.target[1]); g.key_use(); R(.2); j = g.job; hits = [0]; t0 = w.time
    def turn():                                                    # clicks like somebody who is good at it
        j = g.job; p.hp = 100
        if isinstance(j, work.Leak) and j.wait <= 0 and abs((j.a - j.c + 180) % 360 - 180) < 6: j.click(); hits[0] += 1
    R(7, turn); t.shot("b2_sealing"); g.job and (setattr(g.job, "a", (g.job.c + 150) % 360), g.job.click()); R(.3); t.shot("b3_slip"); n = 0
    while isinstance(g.job, work.Leak) and n < 60: R(.5, turn); n += .5
    print("sealed after %.0f s with %d turns, water %.2f m" % (w.time - t0, hits[0], w.flood[S.LISTEN]), w.leaks); R(.3); t.shot("b4_sealed"); w.open_leak(6, .8); t.at(-1.9, 7.0, 90, 0); R(.8); print("target", g.target and g.target[1]); g.key_use(); R(.5); t.shot("b5_leak"); g.leave_job()
if "c" in part:
    g.leave(); g.open_boat(True); R(.4); B = netcode.Client("127.0.0.1", g.host.port, "Anna"); R(.5); w = g.host.world; w.night = 3; g.send(dict(k="start")); R(.3); w.phase_t = 12.9; R(.8); g.fade = 1; w.m.next_act = w.m.quiet = w.event_t = w.cave_t = w.leak_t = 9e9; spot = [0, 3.0, 180]
    def each(): B.poll(); B.state(dict(k="s", x=spot[0], y=spot[1], h=spot[2], p=0, f=2)); [setattr(p, "hp", 100) for p in w.players.values()]; w.breaker = [True] * 7
    t.at(0, 0, 0, -4)
    for h in (.6, 1.2, 1.7, 2.2): water(w, h); R(.9, each); water(w, h); R(.1, each); t.shot(f"c_{h}"); print("water", h, "eyes %.2f" % g.eye[2], "under", g.sub, "friend %.2f" % g.view.crew[1].np.getZ() if hasattr(g.view.crew[1], "np") else "")
    water(w, 1.8); t.at(0, 7.4, 0, 0); R(.8, each); water(w, 1.8); R(.1, each); t.shot("c_doorway"); print("doorway eyes %.2f" % g.eye[2], g.sub); water(w, 2.2); t.at(0, 12.9, 0, 25); R(.8, each); water(w, 2.2); R(.1, each); t.shot("c_bay"); print("bay eyes %.2f" % g.eye[2], g.sub); me.crouch = True; t.at(-2, 4.5, 170, 0); water(w, 1.2); R(.8, each); water(w, 1.2); R(.1, each); t.shot("c_dive"); print("crouched eyes %.2f" % g.eye[2], g.sub)
g.leave(); print("ok")
