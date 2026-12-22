import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from play_test import *
t = T(sys.argv[1]); g = t.g; g.open_boat(True); t.run(.5, real=True); B = [netcode.Client("127.0.0.1", g.host.port, n) for n in ("Anna", "Marci")]; t.run(.6, real=True); t.shot("w1_lobby"); w = g.host.world; w.phase_t = 0; g.send(dict(k="start")); t.run(.4, real=True); w.phase_t = 12.9; t.run(1, real=True); g.fade = 1; w.m.next_act = 9999; w.event_t = 9999
pos = [[-1.2, -9.6, 200, 0, 2], [.9, -9.9, 150, -5, 2]]
def each():
    for b, p in zip(B, pos): b.state(dict(k="s", x=p[0], y=p[1], h=p[2], p=p[3], f=p[4])); b.poll()
t.at(-.2, -12.0, 8, -2); t.run(1.2, each, real=True); t.shot("w2_crew"); w.players[1].item = None; w.add_item("jar", "tooth", -1.2, -9.6, w.players[1])
def walk(): pos[0][0] += 1.6 / 60; pos[0][2] = -90; pos[1][1] -= .6 / 60; pos[1][4] = 3; each()
t.run(1.1, walk, real=True); t.shot("w3_walk"); B[0].send(dict(k="say", t="szia, gyere a laborba, őű")); t.run(.6, each, real=True); t.shot("w4_say"); w.trip(0); t.run(.8, each, real=True); t.shot("w5_dark"); pos[1][:] = [.3, -10.1, 170, 5, 0]; t.run(.6, each, real=True); w.m.x, w.m.y, w.m.z, w.m.inside = .9, -9.2, 0, True; w.breaker[0] = True; w.m.h = 150; w.m.grab(w.players[2]); t.run(1.4, each, real=True); t.shot("w6_grab"); w.players[2].held = False; w.m.kill(w.players[2]); t.run(2.6, each, real=True); t.shot("w7_friend_killed"); t.run(2.4, each, real=True); t.shot("w8_body"); print("ok", [(p.name, p.alive) for p in w.players.values()]); g.leave()
