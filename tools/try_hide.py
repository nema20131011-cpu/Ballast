"""The view from inside every locker, and what a friend and the cameras see of it. py -3 tools/try_hide.py OUT_DIR"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from play_test import *
t = T(sys.argv[1]); g = t.g; g.open_boat(True); t.run(.4, real=True); B = netcode.Client("127.0.0.1", g.host.port, "Anna"); t.run(.5, real=True); w = g.host.world; g.send(dict(k="start")); t.run(.4, real=True); w.phase_t = 12.9; t.run(1, real=True); g.fade = 1; me = g.me; m = w.m; m.next_act = 9999; w.event_t = 9999; J = [0, 0, 0, 0, 2]
def each(): B.state(dict(k="s", x=J[0], y=J[1], h=J[2], p=J[3], f=J[4])); B.poll()
def put(x, y, h, mode): m.x, m.y, m.z, m.h = x, y, 0, h; m.inside = True; m.set(mode, "prowl"); m.path = []; m.wait = 9; m.dest = None
def go(i): H = S.HIDES[i]; ox, oy = H[3]; t.at(ox, oy, 0); J[:3] = [ox + (0 if ox < 0 else 0), oy - 1.4, 0]; t.run(.35, each, real=True); g.send(dict(k="hide", i=i)); return H
for i in [i for i, H in enumerate(S.HIDES) if H[4] == "locker"]:
    H = go(i); t.run(.25, each, real=True); i == 0 and t.shot("a_closing"); t.run(1.2, each, real=True); print("locker", i, "hidden", me.hide, "normal door hidden from me", g.view.lockers[i][0].getName(), "slats shown", not g.view.slats.isHidden(), "eye to door %.2f m" % abs(g.eye[0] - g.view.slats.getX())); t.shot(f"b_locker{i}")
    if i == 0:
        me.lh = 30; me.lp = -8; t.run(.2, each, real=True); t.shot("c_turned"); me.lh, me.lp = -36, 14; t.run(.2, each, real=True); t.shot("d_turned"); me.lh = me.lp = 0
        J[:4] = [H[3][0] + 1.0, H[3][1] + .5, 100, 0]; t.run(.8, each, real=True); t.shot("e_friend_light"); J[:2] = [0, 5]; put(H[3][0] + .1, H[3][1] + .05, 90, M.LOOK); t.run(1, each, real=True); t.shot("f_creature"); m.set(M.HIDDEN, "out"); m.inside = False; m.y = 40
    g.key_use(); t.run(.8, each, real=True); assert me.hide == -1 and g.view.slats.isHidden(), "still inside"
i = 0; H = S.HIDES[0]; t.at(H[3][0] + 1.3, H[3][1], 90, -5); J[:3] = [H[3][0], H[3][1], 0]; t.run(.5, each, real=True); B.send(dict(k="hide", i=0)); t.run(2, each, real=True); print("friend hidden", [p.hide for p in g.st.players.values()], "slats shown to me", not g.view.slats.isHidden()); t.shot("g_friend_inside"); g.leave(); print("ok")
