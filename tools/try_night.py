import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from play_test import *
t = T(sys.argv[1]); g = t.g; w = t.night(1); w.m.next_act = 999; me = g.me
t.run(.8, real=True); t.shot("n01_start")
def look(n, x, y, h, p=0, s=.45): t.at(x, y, h, p); t.run(s, real=True); t.shot(n)
look("n02_corridor_dark_door", 0, -5.0, 0); look("n03_bay", -1.9, 9.2, -28, -10); look("n04_pool", 1.5, 10.2, 40, -32); look("n05_control", 1.6, 3.2, -62, -6, 1.0); look("n06_listen", -1.6, 3.9, 80, -8); look("n07_lab", 1.6, -5.2, -30, -6); look("n08_engine", .6, -10.2, 150, -8); look("n09_quarters", -1.5, -4.6, 60, -10)
w.trip(0); w.open_leak(1, .8); look("n10_engine_dark_leak", 2.2, -10.6, -20, -4, 1.0); g.key_use(); t.run(.3, real=True); t.shot("n11_patch"); g.leave_job(); t.at(2.0, -12.9, -90, -5); t.run(.4, real=True); g.key_use(); t.run(.3, real=True); t.shot("n12_breakers"); g.panel_close()
print("frame ms avg %.1f max %.1f" % (1000 * sum(t.ms) / len(t.ms), 1000 * max(t.ms[60:]))); g.leave()
