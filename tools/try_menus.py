import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from play_test import *
t = T(sys.argv[1]); g = t.g; sc = g.screens
t.run(1.5); t.shot("m1_menu"); sc.scare = .05; t.run(1.0); t.shot("m2_scare"); sc.join(); t.run(.3); t.shot("m3_join"); sc.settings(); t.run(.2); t.shot("m4_settings"); sc.back(); sc.how(); t.run(.2); t.shot("m5_how"); sc.back()
g.open_boat(False); t.run(1.0, real=True); g.host.world.money = 500; g.host.world.roster(); t.run(.4, real=True); t.shot("m7_shop"); g.send(dict(k="start")); t.run(5, real=True); t.shot("m8_descent"); t.run(5, real=True); t.shot("m9_descent2"); g.leave(); t.run(.3); print("ok")
