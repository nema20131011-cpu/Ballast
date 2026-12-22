"""Frame times at full size in the heaviest scenes. BALLAST_SIZE=1920x1080 py -3 tools/measure.py High"""
import sys, os, tempfile; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from play_test import *
q = sys.argv[1]; t = T(tempfile.mkdtemp()); g = t.g; g.g.set_quality(q); names = []
def part(n, sec, each=None):
    t.ms = []; t.run(sec, each, real=True); a = sorted(t.ms); k = len(a); print(f"{q:6} {n:28} avg {sum(a) / k * 1000:5.1f} ms  slowest 1% {a[int(k * .99)] * 1000:5.1f}  worst {a[-1] * 1000:6.1f} at frame {t.ms.index(a[-1])} of {k}")
t.ms = []; w = t.night(3); a = sorted(range(len(t.ms)), key=lambda i: -t.ms[i])[:4]; print(q, "getting into the night, slowest frames:", [(i, round(t.ms[i] * 1000)) for i in a]); m = w.m; m.next_act = 9999; w.event_t = 9999
t.at(0, 7, 180, 0); part("corridor", 2.5); t.at(0, 10, 0, -5); w.pool = w.pool_t = 1.0; part("bay, pool open", 2.5); t.at(2.1, 4.6, 0, 0); part("control room, 4 cameras", 2.5); w.flood[0] = .7; t.at(0, -9.2, 180, -5); part("engine room under water", 2.5)
P = w.players[0]; P.hp = 1e9; t.at(0, 5, 180, 0); m.x, m.y, m.z, m.h = 0, -5, 0, 0; m.inside = True; m.set(M.CHASE, "chase"); m.target = P; m.path = []; part("chase", 4); g.leave()
