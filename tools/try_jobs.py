import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from play_test import *
t = T(sys.argv[1]); g = t.g; w = t.night(1); w.m.next_act = 9999; me = g.me; w.event_t = 9999
def use(n=.5): g.key_use(); t.run(n, real=True)
t.at(0, 14.8, 0, -8); t.run(.5, real=True); use(.8); print("job", type(g.job).__name__); t.shot("j1_arm")
i, sp = min(g.st.spec.items(), key=lambda q: abs(q[1]["x"])); j = g.job; done = [0]
def play():
    n = j.near(); sp = g.st.spec.get(i); need = S.SPECIMENS[(j.hold or (0, sp["k"] if sp else "coral"))[1]][4]; g.test_keys.clear()
    if j.hold: (g.test_keys.add("mouse") if j.grip < need else None)
    elif sp:
        dx, dy = sp["x"] - j.x, sp["y"] - j.y; abs(dx) > .08 and g.test_keys.add("d" if dx > 0 else "a"); abs(dy) > .08 and g.test_keys.add("w" if dy > 0 else "s")
        if abs(dx) + abs(dy) < .5: g.test_keys.add("space"); j.z < -1.95 and j.grip < need and g.test_keys.add("mouse")
    if j.hold and not done[0] and j.z > -1.2: done[0] = 1
for _ in range(16):
    t.run(1, play, real=True)
    if done[0] == 1: t.shot("j2_arm_hold"); done[0] = 2
    if any(q["k"] == "jar" for q in g.st.items.values()): break
g.test_keys.clear(); print("jar?", list(g.st.items.values())); use(.4); t.at(1.3, 14.2, -8, -12); t.run(.5, real=True); t.shot("j3_jar"); print("target", g.target and g.target[1]); use(.6); t.shot("j4_carry"); print("carry", me.item); t.at(1.7, -3.9, -90, -5); t.run(.4, real=True); print("target", g.target and g.target[1]); use(.5); print("banked", w.got)
t.at(-1.7, 3.7, 90, -5); t.run(.4, real=True); use(.7); print("job", type(g.job).__name__); j = g.job; i, c = next(iter(g.st.contacts.items()))
def tune(): c = g.st.contacts.get(i); c and (setattr(j, "b", c["b"]), setattr(j, "f", c["f"] + .035 * math.sin(j.t * .5 + float(i))))
t.run(5, real=True); t.shot("j5_sonar_search"); t.run(9, tune, real=True); t.shot("j6_sonar_lock"); g.st.tape[j.cur] = .98; t.run(1, tune, real=True); print("tape", [q["k"] for q in g.st.items.values()]); use(.4); t.run(.4, real=True); t.at(-1.9, 2.95, 90, -28); t.run(.5, real=True); t.shot("j7_tape"); print("target", g.target and g.target[1])
t.at(1.7, 9.9, -90, -5); w.pool = w.pool_t = 1.0; t.run(.6, real=True); use(.8); print("job", type(g.job).__name__); g.test_keys.add("mouse"); t.run(1.5, real=True); g.test_keys.clear(); t.shot("j8_drill"); print("jobs ok"); g.leave()
