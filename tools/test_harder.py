"""Checks money per night, leaks, broken windows, flooding, and that every night is harder. py -3 tools/test_harder.py"""
import sys, os, json, tempfile, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from game import shared as S, monster as M
from game.sim import World
bad = []
def check(n, ok, info=""): print("ok  " if ok else "FAIL", n, "" if ok else info); ok or bad.append(n)
def world(night, players=2, seed=1, quiet=True, up=None):
    w = World(seed=seed); w.night = w.top = night; w.up = up or {}
    for i in range(players): w.join(i, f"P{i}")
    w.handle(0, dict(k="start")); w.phase = "night"; w.out = []
    if quiet: w.m.next_act = w.m.quiet = w.event_t = w.cave_t = w.leak_t = 9e9
    for i, p in enumerate(w.players.values()): p.x, p.y = -.4 + .8 * i, -7.0; p.hide = None
    return w
def run(w, sec, each=None):
    for _ in range(int(sec * 20)): each and each(); w.step(.05)
def at(w, i, leak): p = w.players[i]; x, y = S.LEAKS[leak][:2]; p.x, p.y = x * .7, y; return p
DEEP = 35
# ---- every night is harder than the one before
for k, (a, b, _) in S.HARD.items():
    v = [S.hard(k, n) for n in range(1, DEEP + 1)]; check(f"{k}: {v[0]:.2f} {v[1]:.2f} {v[2]:.2f} {v[4]:.2f} {v[6]:.2f} {v[9]:.2f} moves the same way every night", all((q < p) == (b < a) and q != p for p, q in zip(v, v[1:])) and abs(v[0] - a) < 1e-9)
harder = dict(quiet=-1, need=-1, anger=1, pause=-1, prowl=1, chase=1, claw=1, recover=-1, grab=1, grip=1, dazzle=-1, snoop=1, miss=-1, breath=1, door=-1, blow=-1, glare=1, wheel=-1, ram=1, ram2=1, leak=-1, wear=-1, flow=1, green=-1, hand=1)
check("and always towards harder", set(harder) == set(S.HARD) and all((S.HARD[k][1] - S.HARD[k][0]) * d > 0 for k, d in harder.items()), set(harder) ^ set(S.HARD))
# ---- and night 5 is a big step, because of the microscope
steps = {k: [abs(S.hard(k, n + 1) - S.hard(k, n)) for n in range(1, 8)] for k in S.HARD}; check("night 5 is a bigger step than the ones before and after it", all(v[3] > 1.6 * max(v[2], v[4]) for v in steps.values()), {k: [round(q, 3) for q in v] for k, v in steps.items()})
check("nights 1 to 4 are as they were", [round(S.hard(k, n), 2) for k in ("quiet", "chase", "leak", "green") for n in (1, 4)] == [78, 42.25, 3.03, 3.32, 1.4, .96, 20, 17.15] and [S.quota(n, 4) for n in (1, 2, 3, 4)] == [(5, 3), (5, 3), (5, 4), (6, 4)])
check(f"the company wants more from night 5 on {[S.quota(n, 4) for n in (4, 5, 8, 12)]}", all(S.quota(5, p)[0] >= 1.5 * S.quota(4, p)[0] and S.quota(5, p)[1] == S.quota(4, p)[1] and all(a <= b for n in range(1, 20) for a, b in zip(S.quota(n, p), S.quota(n + 1, p))) for p in range(1, 9)))
# ---- money and refit belong to the night
f = os.path.join(tempfile.mkdtemp(), "s.json"); w = World(f, 1); w.join(0, "A"); buy = lambda k: w.handle(0, dict(k="buy", i=k)); go = lambda n: w.handle(0, dict(k="choose", n=n))
def win(pay): w.reset(); w.phase = "night"; w.pay = pay; w.finish(True, "early")
check("a new crew has nothing", (w.money, w.up) == (0, {})); buy("flare"); check("and can buy nothing", not w.up)
win(400); a = w.money; check("pay arrives on the next night", w.night == 2 and a > 400); buy("flare"); check("buying works", w.up == {"flare": 1} and w.money == a - 90); b = w.money
win(600); buy("bolts"); c = (w.money, dict(w.up)); check("upgrades come along", w.night == 3 and c[1] == {"flare": 1, "bolts": 1})
go(1); check("back on night 1 there is nothing", (w.money, w.up) == (0, {})); buy("medkit"); check("nothing to spend either", not w.up)
go(2); check("night 2 has what it had", (w.money, w.up) == (b, {"flare": 1})); go(3); check("night 3 as well", (w.money, w.up) == c)
go(1); w.save(); d = json.load(open(f)); check("the save is written for the furthest night", (d["night"], d["money"], d["up"]) == (3, *c), d); w = World(f, 1); w.join(0, "A"); check("after a restart", (w.night, w.money, w.up) == (3, *c)); go(2); check("the nights are still there", (w.money, w.up) == (b, {"flare": 1}))
go(1); win(50); check("a new run goes on with what it earned", w.night == 2 and w.up == {} and 50 < w.money < 300); go(3); check("later nights stay until it gets there", (w.money, w.up) == c); go(1); check("winning a night again and again earns nothing extra", w.money == 0)
go(3); w.reset(); w.phase = "night"; w.pay = 999; w.finish(False, "crew"); check("a lost night pays nothing and takes nothing", (w.night, w.money, w.up) == (3, *c))
everything = sum(S.cost(k, l) for k, v in S.SHOP.items() for l in range(v[2])); check(f"four good nights of a full crew (6300) do not buy everything ({everything})", .45 < 6300 / everything < .65)
old = dict(night=5, money=1864, up=dict(trap=1, welds=3, cells=3, bolts=3, medkit=3, grip=2, filter=2, flare=3, battery=3)); json.dump(old, open(f, "w")); w = World(f, 1); w.join(0, "A"); check("an old save keeps its furthest night", (w.night, w.money, w.up) == (5, 1864, old["up"])); m = []
for n in (1, 2, 3, 4): go(n); m.append(w.money); check(f"   and night {n} starts without upgrades", w.up == {})
check(f"   with a share of the money {m}", m[0] == 0 and m[3] == 3 * 6284 // 4 and m == sorted(m))
for junk in ({"night": 3, "kits": {"x": 1}}, {"night": 3, "kits": []}, {"night": 3, "money": 5, "up": 7}, {"night": 2, "kits": {"1": [1]}}, [], {"night": 3, "up": {"flare": 99}, "kits": {"2": ["a", {"flare": "b", "zzz": 1}]}}): json.dump(junk, open(f, "w")); w = World(f, 1); w.join(0, "A"); go(2); go(1); w.save()
check("a damaged save does not stop the game", True)
# ---- leaks
def leaks(n, k, s): w = world(n, k, s, False); w.m.next_act = w.m.quiet = 9e9; c = [0]; o = w.open_leak; w.open_leak = lambda i, z: (c.__setitem__(0, c[0] + 1), o(i, z), w.leaks.clear()); run(w, 600); return c[0]
c = {n: sum(leaks(n, 4, s) for s in range(4)) / 4 for n in (1, 3, 5, 8)}; check(f"leaks in ten minutes, four players {c}", 8 <= c[1] < c[3] < c[5] < c[8] < 25); check("fewer when you are alone", leaks(1, 1, 1) < c[1])
w = world(1); w.open_leak(8, .6); run(w, 60); check("a leak grows", .75 < w.leaks[8] < .85, w.leaks); run(w, 600); check("but not for ever", w.leaks[8] == S.LEAK_MAX)
w = world(1); w.open_leak(8, .7); at(w, 0, 8); n = 0
while 8 in w.leaks: w.handle(0, dict(k="leakfix", i=8)); n += 1
check("a fresh leak takes four turns", n == 4, n); w.open_leak(8, .7); w.handle(0, dict(k="leakslip", i=8)); check("a slip makes it bigger", abs(w.leaks[8] - .8) < 1e-6); w.players[1].x = 0; w.handle(1, dict(k="leakslip", i=8)); w.handle(1, dict(k="leakfix", i=8)); check("not from another room", abs(w.leaks[8] - .8) < 1e-6)
# ---- windows
W = S.CRACKS + 2
def seal(people, every, miss=0, night=2):
    w = world(night, 4); w.open_leak(W, S.WINDOW_FLOW); [at(w, i, W) for i in range(people)]; n = 0
    while W in w.leaks and w.time < 200:
        for i in range(people): w.players[i].hp = 100; w.handle(i, dict(k="leakslip" if miss and n % miss == miss - 1 else "leakfix", i=W)); n += 1
        run(w, every)
    return w.time, n
a, b, c = seal(1, 1.5), seal(2, 1.5), seal(1, 1.7, 3); check(f"one perfect player {a}, two {b}, one who slips every third time {c}", 20 < a[0] < 26 and b[0] < a[0] * .6 and c[0] > 45, (a, b, c))
w = world(2); w.open_leak(W, 3); at(w, 0, W); [w.handle(0, dict(k="leakfix", i=W)) for _ in range(10)]; run(w, 4.5); v = w.leaks[W]; run(w, 20); check("the water pushes back when nobody holds it", v < 1.05 and w.leaks[W] > 1.9, (v, w.leaks))
w = world(2); w.broken = [2]; check("the state can be sent", bool(json.dumps(w.env())) and "lk" in w.env())
# ---- water finds its level
volume = lambda w: sum(f * a for f, a in zip(w.flood, S.AREA))
def still(doors, **water):
    w = world(1, 1); w.players[0].hp = 1e9; w.hull = 1e6; w.door_t = [float(i in doors) for i in range(9)]; w.door = list(w.door_t); w.flood = [water.get(f"r{i}", 0.0) for i in range(7)]; return w
w = still({3, 5}, r2=2.0); a = volume(w); run(w, 10); q = [w.flood[i] for i in (2, 4, 6)]; check(f"ten seconds after the doors open it is nearly level {[round(f, 2) for f in w.flood]}", max(q) - min(q) < .25)
run(w, 40); q = [w.flood[i] for i in (2, 4, 6)]; check(f"then it stands equally high in all three rooms {[round(f, 3) for f in w.flood]}", max(q) - min(q) < .01 and abs(q[0] - 2 * S.AREA[2] / (S.AREA[2] + S.AREA[4] + S.AREA[6])) < .12)
check("rooms behind shut doors stay almost dry", max(w.flood[i] for i in (0, 1, 3, 5)) < .1); check(f"and no water is lost or made {a:.2f} {volume(w):.2f}", abs(volume(w) - a) < 1e-6)
w = still(set(range(9)), r5=1.5); a = volume(w); run(w, 60); check(f"with every door open it spreads through the whole boat {[round(f, 3) for f in w.flood]}", max(w.flood) - min(w.flood) < .01 and abs(volume(w) - a) < 1e-6)
w = still({2}, r1=1.0); h = []
for _ in range(400): w.step(.05); h.append(w.flood[1] - w.flood[6])
check("the levels meet without swinging back and forth", min(h) > -1e-6 and all(p >= q - 1e-9 for p, q in zip(h, h[1:])))
w = world(2, 1); w.door_t = w.door = [0.0] * 9; w.open_leak(1, 1.0); run(w, 20); a = w.flood[0]; w = world(2, 1); w.door_t = w.door = [0.0] * 9; w.open_leak(8, 1.0); run(w, 20); check(f"the same leak fills a small room faster than a big one {w.flood[3]:.2f} {a:.2f}", w.flood[3] > 2.5 * a)
full, dry = [0, 0, 1.3, 0, 0, 0, .1], [1.0] * 9; u, v = S.stream(-.4, 2.6, full, dry); check("the current pushes you away from the wave", u > .8 and abs(v) < .01, (u, v)); u, v = S.stream(-1.8, 3.4, full, dry); check("and drags you to the door on the other side", u > .3 and v < -.2, (u, v)); check("no current through a shut door, or between equal levels", S.stream(-.4, 2.6, full, [0.0] * 9) == (0, 0) and S.stream(-.4, 2.6, [.7] * 7, dry) == (0, 0))
# ---- the whole boat fills up
w = world(2, 1); w.door_t = [0.0] * 9; w.door = [0.0] * 9; w.open_leak(W, 3); run(w, 40); r = S.LEAKS[W][3]; check("behind shut doors the water stays in one room", w.flood[r] > .6 and max(f for i, f in enumerate(w.flood) if i != r) < .25, [round(f, 2) for f in w.flood])
w = world(2, 1); w.door_t = [1.0] * 9; w.door = [1.0] * 9; w.open_leak(W, 3); run(w, 40); check("through open doors it goes everywhere", min(w.flood) > .04 and max(w.flood) < .45, [round(f, 2) for f in w.flood])
w = world(3, 1); w.door_t = [1.0] * 9; w.door = [1.0] * 9; [w.open_leak(i, 1.6) for i in (1, 5, 8)]; w.open_leak(W, 3); w.hull = 1e6; w.players[0].hp = 1e9; run(w, 420); check(f"left alone, the whole boat is under water {[round(f, 1) for f in w.flood]}", min(w.flood) > 1.9 and max(w.flood) <= S.FLOOD_MAX); w.leaks.clear(); w.batt = 100; w.breaker = [False] * 7; w.players[0].x, w.players[0].y = S.STATIONS["pump"][:2]; w.handle(0, dict(k="use", s="pump")); a = sum(w.flood); run(w, 60); check("the pump runs under water and without its breaker", w.pump and a - sum(w.flood) > 1, (a, sum(w.flood))); w.batt = 0; run(w, 1); check("but not without a battery", not w.pump)
w = world(2, 1); p = w.players[0]; w.flood[6] = 1.2; w.hull = 1e6; w.door_t = w.door = [0.0] * 9; run(w, 5); check("water up to the chest does not hurt", p.hp == 100); w.flood[6] = 1.6; run(w, 5); a = p.hp; w.flood[6] = 2.2; run(w, 5); check("deep water does, and under the ceiling it is quick", 80 < a < 90 and p.hp < a - 35, (a, p.hp))
w = world(9, 4, 3, False); run(w, 660, lambda: None); check("a deep night runs to its end", w.phase in ("night", "result")); print("ALL GOOD" if not bad else f"{len(bad)} FAILED: {bad}"); sys.exit(bool(bad))
