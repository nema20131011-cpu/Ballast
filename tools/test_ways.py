"""Checks every way the creature can get into the boat, without graphics. py -3 tools/test_ways.py"""
import sys, os, math, collections, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from game import shared as S, monster as M
from game.sim import World
bad = []
def check(n, ok, info=""): print("ok  " if ok else "FAIL", n, "" if ok else info); ok or bad.append(n)
def world(night, players=2, seed=1):
    w = World(seed=seed); w.night = w.top = night
    for i in range(players): w.join(i, f"P{i}")
    w.handle(0, dict(k="start")); w.phase = "night"; [setattr(p, "ready", True) for p in w.players.values()]; w.out = []; w.m.next_act = w.event_t = w.cave_t = 9e9; w.m.quiet = 9e9
    for i, p in enumerate(w.players.values()): p.x, p.y = -.4 + .8 * i, -7.0; p.light = False
    return w
def force(w, way):
    r = w.m.r.choices; w.m.r.choices = lambda a, b=None, **k: [way] if way in a else r(a, b, **k); w.m.enter(); w.m.r.choices = r
def run(w, sec, each=None):
    ev = []
    for _ in range(int(sec * 20)):
        each and each(); w.step(.05); json.dumps([m for _, m in w.out]); ev += [m["k"] for _, m in w.out]; w.out = []
    return ev
# ---- which ways are open on which night
for n, want in ((1, {"pool", "vent"}), (2, {"pool", "vent", "window"}), (3, {"pool", "vent", "window", "water"}), (4, {"pool", "vent", "window", "water", "hatch"})):
    c = collections.Counter()
    for s in range(60):
        w = world(n, 2, s); w.leaks[8] = .8; w.flood[S.LAB] = .3
        for v in range(3): w.m.enter(); c[w.m.entry] += 1; w.broken = []
    check(f"night {n}: {dict(c)}", set(c) == want, want)
c = collections.Counter()
for s in range(200): w = world(4, 2, s); w.pool = w.pool_t = 1.0; w.m.enter(); c[w.m.entry] += 1
check(f"an open moon pool is likely, but not the only way {dict(c)}", 65 < c["pool"] < 115 and len(c) == 4)
w = world(1); w.m.enter(); check("the first visit of the first night is the moon pool", w.m.entry == "pool")
# ---- window
for i, q in enumerate(S.PORTHOLES):
    w = world(3); w.m.heat[q[3]] = 1e6; w.m.r.random = lambda: .5; w.broken = [j for j in range(6) if j != i]; force(w, "window"); check(f"window {i} is chosen", w.m.ph == i and w.m.state == "window"); del w.m.r.random; ev = run(w, 14); check("   it breaks after six blows, and water comes in", ev.count("winhit") == 6 and "winbreak" in ev and i in w.broken and S.LEAKS[S.CRACKS + i][3] == q[3] and w.leaks.get(S.CRACKS + i, 0) > 2.9, collections.Counter(ev))
    run(w, 4); m = w.m; check("   it stands in that room", m.inside and S.room_at(m.x, m.y) == q[3] and m.z == 0, (m.state, m.x, m.y)); x, y = S.collide(m.x, m.y, .2, w.door); check("   and not in the furniture", math.hypot(x - m.x, y - m.y) < .12 or m.state != "prowl", (m.x, m.y, x, y))
w = world(3); w.broken = [0, 2, 3, 4, 5]; force(w, "window"); p = w.players[0]; p.x, p.y, p.h, p.light = -2.0, 1.5, 90, True; ev = run(w, 4); check("a flashlight on the glass drives it off", "driven" in ev and not w.m.inside and w.m.state in ("letgo", "out"), (w.m.state, w.m.glare)); run(w, 3); check("then it is gone, and will be back", w.m.state == "out" and w.m.next_act < 13)
w = world(3); w.broken = [0, 2, 3, 4, 5]; force(w, "window"); p = w.players[0]; p.x, p.y, p.h, p.light = -2.0, 1.5, 0, True; ev = run(w, 5); check("a flashlight that points elsewhere does not", "driven" not in ev)
w = world(3); w.broken = [0, 2, 3, 4, 5]; force(w, "window"); p = w.players[0]; p.x, p.y, p.h, p.light = 0, 1.5, 90, True; ev = run(w, 5); check("nor one behind a closed door", "driven" not in ev)
w = world(3); w.broken = list(range(6)); w.m.enter(); check("no window left, no window attack", w.m.entry != "window")
# ---- flooded room
w = world(3); w.leaks[8] = .5; w.flood[S.LAB] = .3; force(w, "water"); check("the water turns black", w.m.wet == S.LAB and w.env()["blk"] == S.LAB); p = w.players[0]; p.x, p.y = 1.8, -5; ev = run(w, 9); m = w.m; check("it comes up in that room, not on top of anybody", "rise" in ev and S.room_at(m.x, m.y) == S.LAB and math.hypot(m.x - p.x, m.y - p.y) > 1.1, (m.state, m.x, m.y)); p.x, p.y = -.4, -7; run(w, 4); check("and stands up", w.m.z == 0 and w.m.state != "rise")
w = world(3); w.leaks[8] = .5; w.flood[S.LAB] = .3; force(w, "water"); run(w, 3); w.leaks.clear(); ev = run(w, 1); check("patching the leak keeps it out", "driven" in ev and not w.m.inside and w.env()["blk"] == -1)
w = world(3); w.leaks[8] = .5; w.flood[S.LAB] = .3; force(w, "water"); run(w, 3); w.flood[S.LAB] = .01; ev = run(w, 1); check("pumping the water out as well", "driven" in ev and not w.m.inside)
# ---- hatch
w = world(4); force(w, "hatch"); ev = run(w, 12); check("the hatch takes a while", not w.m.inside and .7 < w.m.turn < 1); ev = run(w, 3); check("then it climbs down", "hatchopen" in ev and w.m.state == "lower"); run(w, 4); check("and stands in the corridor", w.m.z == 0 and S.room_at(w.m.x, w.m.y) == S.CORRIDOR and w.m.state != "lower" and w.m.turn == 0, w.m.state)
w = world(4); force(w, "hatch"); run(w, 5); p = w.players[0]; p.x, p.y = .3, 6.2; ev = run(w, 11, lambda: w.handle(0, dict(k="hold"))); check("one person can shut it again", "driven" in ev and not w.m.inside, w.m.turn)
w = world(4); force(w, "hatch"); run(w, 8); [setattr(p, "x", .3 * (1 - 2 * i)) or setattr(p, "y", 6.2) for i, p in w.players.items()]; t0 = w.time; n = 0
while w.m.state == "hatch" and n < 400: [w.handle(i, dict(k="hold")) for i in (0, 1)]; w.step(.05); n += 1
check("two people are much faster", n * .05 < 4.5 and not w.m.inside, n * .05)
w = world(4); force(w, "hatch"); run(w, 5); p = w.players[0]; p.x, p.y = 0, 0; ev = run(w, 11, lambda: w.handle(0, dict(k="hold"))); check("not from across the corridor", "hatchopen" in ev)
w = world(4); force(w, "hatch"); p = w.players[0]; p.x, p.y = .1, 6.7; ev = run(w, 15); check("standing under it hurts", p.hp < 100)
# ---- the shock and the rest
for way in ("window", "hatch", "water"):
    w = world(4); w.leaks[8] = .5; w.flood[S.LAB] = .3; force(w, way); run(w, 2); check(f"current through the hull stops it at the {way}", w.m.shock() and w.m.state == "out" and not w.m.inside and w.m.wet == -1 and w.m.turn == 0); run(w, 2)
w = world(2); w.m.set(M.PORTHOLE, "porthole"); w.m.x, w.m.y, w.m.z = -4.35, 1.5, 1.5; run(w, 12); check("looking in through a window still ends", w.m.state == "out" and w.m.z == 0, w.m.state)
w = world(5); w.broken = [1]; json.dumps(w.env()); w.handle(0, dict(k="hold", x=[[]])); check("the state can be sent", True)
print("ALL GOOD" if not bad else f"{len(bad)} FAILED: {bad}"); sys.exit(bool(bad))
