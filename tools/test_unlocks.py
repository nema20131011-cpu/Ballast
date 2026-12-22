"""Checks what every night adds, without graphics. py -3 tools/test_unlocks.py"""
import sys, os, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from game import shared as S, monster as M
from game.sim import World
bad = 0
def check(n, ok, info=""):
    global bad; bad += not ok; print("ok  " if ok else "FAIL", n, info)
def world(night, n=2, seed=5):
    w = World(None, seed); w.night = night; [w.join(i, "ABCDEF"[i]) for i in range(n)]; w.handle(0, dict(k="start"))
    while w.phase == "descent": w.step(.1)
    w.m.next_act = 9e9; w.event_t = 9e9; w.cave_t = 9e9; w.out.clear(); return w
def msgs(w, k): return [m for _, m in w.out if m["k"] == k]
def at(w, i, x, y, h=0): p = w.players[i]; p.x, p.y, p.h = x, y, h; p.lx, p.ly = x, y; return p
def run(w, s, dt=.05):
    for _ in range(int(s / dt)): w.step(dt)
def put(w, x, y, state="prowl", mode=M.LOOK): m = w.m; m.inside = True; m.x, m.y, m.z, m.h = x, y, 0, 0; m.set(mode, state); m.path = []; m.dest = None; m.wait = 99; return m
def st(s): return S.STATIONS[s][:2]

# ---- nothing comes early, nothing is missing
for n in range(1, 10):
    w = world(n); it = [i["k"] for i in w.items.values()]; have = dict(lure="lure" in w.stock, wedge="wedge" in w.stock, harpoon="harpoon" in it)
    for q in ("sampler", "scope"): p = at(w, 0, *st(q)); w.players[0].item = w.add_item("jar", "coral", 0, 0, p) if q == "scope" else None; w.handle(0, dict(k="enter", s=q)); have[q] = p.station == q; w.handle(0, dict(k="exit")); p.item = None
    want = {k: n >= S.FROM[k] for k in have}; check(f"night {n}: {S.cave_kind(n)}", have == want, [k for k in have if have[k]])
kinds = {n: {k for s in range(60) for k in [q["k"] for q in world(n, 1, s).spec.values()]} for n in (1, 2, 4, 6)}; check("rare finds start on their night", all((k in kinds[n]) == (n >= f) for k, f in S.RARE.items() for n in kinds), {n: sorted(k & set(S.RARE)) for n, k in kinds.items()})
check("nights after 7 use every cave again", {S.cave_kind(n) for n in range(8, 40)} == set(S.CAVE), [S.cave_kind(n) for n in range(8, 16)])
for q in ("arm", "drill", "sonar"): w = world(1); w.pool = w.pool_t = 1.0; p = at(w, 0, *st(q)); w.handle(0, dict(k="enter", s=q)); check(f"{q} works from the first night", p.station == q)
w = world(3); m = w.m; m.inside = True; m.x, m.y = 0, -7; m.seen = None; m.target = w.players[0]; m.lost = 5; m.set(M.CHASE, "chase"); w.players[0].x, w.players[0].y = 2.5, 6; m.s_chase(.05); check("chasing somebody it never saw does not stop the game", True)
# ---- choosing a night
import tempfile, json; f = os.path.join(tempfile.mkdtemp(), "s.json"); json.dump(dict(night=5, money=39, up={}), open(f, "w")); w = World(seed=1, save_path=f); w.join(0, "A"); w.join(1, "B"); pick = lambda p, n: (w.handle(p, dict(k="choose", n=n)), w.night)[1]
check("the save starts at the furthest night", (w.night, w.top) == (5, 5)); check("the host can pick an earlier night", pick(0, 2) == 2); check("the others cannot", pick(1, 4) == 2)
check("no night that was not reached", pick(0, 6) == 5 and pick(0, 0) >= 1 and pick(0, "x") >= 1 and pick(0, None) >= 1); pick(0, 2); w.handle(0, dict(k="start")); check("the picked night starts", w.phase == "descent" and w.night == 2); check("not during a night", pick(0, 4) == 2)
w.phase = "night"; w.finish(True, "early"); check("a won replay goes on to the next night and keeps the progress", (w.night, w.top) == (3, 5)); w.save(); check("the save keeps the furthest night", json.load(open(f))["night"] == 5)
pick(0, 5); w.reset(); w.phase = "night"; w.finish(False, "crew"); check("a lost night changes nothing", (w.night, w.top) == (5, 5)); w.reset(); w.phase = "night"; w.finish(True, "early"); w.save(); check("winning the furthest night opens the next", (w.night, w.top, json.load(open(f))["night"]) == (6, 6, 6))
# ---- noise maker
w = world(2); p = at(w, 0, *st("supplies")); w.handle(0, dict(k="shelf", w="lure")); w.handle(0, dict(k="shelf", w="lure")); check("one noise maker at a time", p.lures == 1 and w.stock["lure"] == 1)
at(w, 0, 0, 6.5, 180); at(w, 1, 2.6, -5); m = put(w, 0, -3); w.handle(0, dict(k="hide", i=3)); w.handle(0, dict(k="lure")); L = w.lures[0]; check("flies up to six metres", 5 < 6.5 - L["y"] < 6.2, (L["x"], L["y"])); w.players[0].hide = 3; w.players[1].hide = 6; run(w, 6); check("the creature goes there and breaks it", math.hypot(m.x - L["x"], m.y - L["y"]) < 1.6 and bool(msgs(w, "luredead")), (round(m.x, 1), round(m.y, 1), m.state))
at(w, 0, 0, 7.4, 0).lures = 1; w.players[0].hide = None; w.door_t[1] = w.door[1] = 0.0; w.handle(0, dict(k="lure")); check("does not fly through a closed door", w.lures[-1]["y"] < 8.05, w.lures[-1]["y"])
# ---- water sampler
w = world(3); p = at(w, 0, *st("sampler")); w.handle(0, dict(k="enter", s="sampler")); w.handle(0, dict(k="water")); w.handle(0, dict(k="water")); v = [i for i in w.items.values() if i["k"] == "vial"]; check("one bottle, then the pump rinses", len(v) == 1 and w.water_cd > 0); w.handle(0, dict(k="exit")); w.handle(0, dict(k="enter", s="sampler")); check("not usable while rinsing", p.station is None)
w.handle(0, dict(k="pick", i=v[0]["i"])); at(w, 0, *st("freezer")); w.handle(0, dict(k="use", s="freezer")); check("a bottle counts as a specimen", w.got == [1, 0] and p.item is None, w.pay)
# ---- echo
def heard(n): w = world(n); m = put(w, 0, 0); w.noise(0, 6, 5); return m.state == "investigate"
check("noise carries further in the echo cave", heard(3) and not heard(2))
# ---- radio
w = world(4, 3); at(w, 0, 0, 0); at(w, 1, 0, 3); at(w, 2, 2, -14); w.out.clear(); w.handle(0, dict(k="say", t="hello")); check("no radio: only people near hear it", sorted(t for t, m in w.out if m["k"] == "say") == [0, 1]); w.m.mimic(); check("the creature still writes to everybody", any(t is None for t, m in w.out if m["k"] == "say"))
n = 0
for s in range(20): w = world(4, 2, s); w.m.heat[S.LAB] = 50; w.m.enter(); n += not w.breaker[S.CORRIDOR]
check("cuts the lights before it comes in", 9 <= n <= 20, f"{n} of 20"); w = world(3); w.m.enter(); check("not before night 4", all(w.breaker))
# ---- microscope
w = world(5); p = at(w, 0, *st("scope")); w.handle(0, dict(k="enter", s="scope")); check("needs a specimen", p.station is None); i = w.add_item("jar", "coral", p.x, p.y, p); w.handle(0, dict(k="enter", s="scope")); w.handle(0, dict(k="study")); w.handle(0, dict(k="exit")); w.got = [w.need[0] - 1, w.need[1]]; w.out.clear(); at(w, 0, *st("freezer")); w.handle(0, dict(k="use", s="freezer")); check("a studied specimen counts as two", w.got[0] == w.need[0] + 1 and len(msgs(w, "quota")) == 1, w.pay)
# ---- gas
w = world(5); w.gas[S.LAB] = 45; p = at(w, 0, 2, -5); at(w, 1, 0, 0); run(w, 5); a = p.hp; run(w, 5); check("gas hurts after six seconds", a == 100 and 80 < p.hp < 95 and bool(msgs(w, "cough")), round(p.hp)); p.flares = 1; w.handle(0, dict(k="flare")); run(w, 1.5); check("a flare in gas explodes", bool(msgs(w, "blast")) and S.LAB not in w.gas and p.hp < 60, round(p.hp)); check("the others are fine", w.players[1].hp == 100)
w = world(5); w.cave_t = .1; run(w, 1); check("gas comes by itself and goes again", len(w.gas) == 1); w.cave_t = 9e9; run(w, 46); check("gas is gone", not w.gas)
# ---- sabotage
w = world(5); at(w, 0, 2, -5); w.players[0].hide = 6; w.players[1].hide = 5; w.gen = True; m = w.m; n = 0
for q in range(12): put(w, .9, -10.2); m.wait = 0; m.dest = (.9, -10.4); m.stay = 0; w.gen = True; w.heat = 0; run(w, .5); n += not w.gen
check("breaks things in the engine room", 3 <= n <= 12, f"{n} of 12")
# ---- wedges
def bash(wedge):
    w = world(6); w.door_t[0] = w.door[0] = 0.0; p = at(w, 0, 0, -7.3)
    if wedge: p.wedges = 1; w.handle(0, dict(k="wedge", i=0))
    p.hide = 6; w.players[1].hide = 5; m = put(w, 0, -8.7); m.block = 0; m.bash("prowl"); t = 0
    while w.door_t[0] < .5 and t < 60: w.step(.05); t += .05
    return t, w
a, _ = bash(False); b, w = bash(True); check("a wedged door holds three times as long", 2.7 < b / a < 3.3 and not w.wedge, (round(a, 1), round(b, 1)))
w = world(6); p = at(w, 0, 0, -7.3); p.wedges = 1; w.door_t[0] = 1.0; w.handle(0, dict(k="wedge", i=0)); check("only under a closed door", not w.wedge and p.wedges == 1); w.door_t[0] = 0.0; w.handle(0, dict(k="wedge", i=0)); w.handle(0, dict(k="door", i=0)); check("E takes the wedge back first", p.wedges == 1 and w.door_t[0] == 0 and not w.wedge); w.handle(0, dict(k="door", i=0)); check("then the door opens", w.door_t[0] == 1)
# ---- pretends to leave
n = f = 0
for s in range(30):
    w = world(6, 2, s); at(w, 0, 0, 5); w.players[0].hide = 2; at(w, 1, 0, 6); w.players[1].hide = 4; w.players[0].x, w.players[0].y = S.HIDES[2][:2]; w.players[1].x, w.players[1].y = S.HIDES[4][:2]; m = put(w, 0, -11.5); m.going = ("vent", 0, -11.5); m.set(M.EXIT_VENT, "exit"); run(w, 2.6); n += m.inside and m.state == "cling"; f += bool(msgs(w, "gone"))
    if m.inside:
        t = 0
        while m.state == "cling" and t < 40: w.step(.05); t += .05
        assert m.state == "drop" and 20 < t < 30, (m.state, t)
check("sometimes only pretends to leave", 5 <= n <= 22 and f == 30, f"{n} of 30")
# ---- harpoon
def shoot(h, y=-3, door=1.0, night=7):
    w = world(night); g = [i for i in w.items.values() if i["k"] == "harpoon"][0]; p = at(w, 0, 1.3, 2.2); w.handle(0, dict(k="pick", i=g["i"])); at(w, 0, 0, 3, h); at(w, 1, 3, 3); m = put(w, 0, y); w.handle(0, dict(k="fire")); return w, m, p, g
w, m, p, g = shoot(180); check("a hit drives it out", m.state == "goaway" and msgs(w, "shot")[0]["hit"] and g["s"] == ""); w.out.clear(); w.handle(0, dict(k="fire")); check("only one shot", not msgs(w, "shot")); run(w, 25); check("and it is gone", not m.inside, m.state)
w, m, p, g = shoot(150); check("a shot to the side misses", m.state != "goaway" and not msgs(w, "shot")[0]["hit"])
w, m, p, g = shoot(180); w2 = world(7); m = put(w2, 0, -3, "grab", M.GRAB); q = at(w2, 1, 0, -2.4); q.held = True; m.target = q; w2.players[0].item = w2.add_item("harpoon", "1", 0, 0, w2.players[0]); at(w2, 0, 0, 3, 180); w2.handle(0, dict(k="fire")); check("it saves a friend who is being held", not q.held and m.state == "goaway")
# ---- eggs
w = world(7); at(w, 0, 0, 0); w.players[0].hide = 5; w.players[1].hide = 6; a = w.m.menace; run(w, 10); b = w.m.menace - a; w.add_item("jar", "egg", 1, 15); a = w.m.menace; run(w, 10); check("an egg on board makes it angry", w.m.menace - a > b + 4, (round(b, 1), round(w.m.menace - a, 1)))
# ---- junk from the network must not stop the host
w = world(7)
for k in ("lure", "wedge", "beep", "fire", "study", "water", "enter", "shelf", "pick"):
    for a in ({}, dict(i="x"), dict(i=99), dict(i=-1), dict(s=[]), dict(w={}), dict(i=None)): w.handle(0, dict(k=k, **a))
run(w, 1); check("broken messages are ignored", True); print("ALL GOOD" if not bad else f"{bad} FAILED"); sys.exit(bad > 0)
