"""Records tapes the way a person would: slow reactions, and only what the screen shows. py -3 tools/try_sonar.py OUT_DIR"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from play_test import *
t = T(sys.argv[1]); g = t.g; w = t.night(3, seed=4); w.m.next_act = 9999; w.event_t = 9999; w.time = 0
def sit(): t.at(-1.7, 3.7, 90, -5); t.run(.4, real=True); g.key_use(); t.run(.6, real=True); return g.job
seen = [0.0, None]; K = g.test_keys
def person():
    """Looks at the screen four times a second and then decides what to press."""
    j = g.job
    if j is None or j.t - seen[0] < .25: return
    seen[0] = j.t; K.clear(); m = {q[1:]: (v[0][0] + v[0][1]) / 2 for q, v in j.ring.parts.items() if q[0] == "m"}
    if not m: return
    d = min(((b - j.b + 180) % 360 - 180 for b in m.values()), key=abs); hint = j.sub.s
    if abs(d) > 9: K.add("d" if d > 0 else "a"); abs(d) < 25 and K.add("shift")
    elif hint.startswith("Now the frequency"): K.add("w" if "up with W" in hint else "s"); j.s > .12 and K.add("shift")
j = sit(); done = 0; first = True
for n in range(2):
    t0 = w.time; found = None; seen[0] = 0; a = len([q for q in w.items.values() if q["k"] == "tape"]); shots = {}
    while w.time - t0 < 40:
        t.run(.25, person, real=True); j = g.job
        if n == 0 and j.sub.s.startswith("Turn") and "1" not in shots: shots["1"] = 1; t.shot("s1_turn")
        if n == 0 and j.sub.s.startswith("Now") and "2" not in shots: shots["2"] = 1; t.shot("s2_frequency")
        if found is None and j.s > .5: found = w.time - t0
        p = max(g.st.tape.values(), default=0)
        if first and p > .3: first = False; t.shot("s3_recording"); K.clear(); g.leave_job(); t.run(2, real=True); j = sit(); print("left the desk at %.0f%%, came back to %.0f%%" % (p * 100, max(g.st.tape.values()) * 100)); seen[0] = 0
        if len([q for q in w.items.values() if q["k"] == "tape"]) > a: break
    print(f"tape {n + 1}: found after {found and round(found, 1)} s, finished after {w.time - t0:.1f} s"); K.clear()
g.leave(); print("ok")
