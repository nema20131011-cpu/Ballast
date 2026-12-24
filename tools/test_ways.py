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
# ---- the sea comes in behind it until somebody winds the hatch shut
def opened(night=4, players=2):
    w = world(night, players); w.door_t = [0.0] * 9; w.door = [0.0] * 9; force(w, "hatch"); run(w, 13); n = 0
    while w.hatch <= 0 and n < 100: run(w, .1); n += 1
    assert w.m.state == "lower"; return w
def away(w): run(w, 4.6); w.m.inside = False; w.m.set(M.HIDDEN, "out"); w.m.next_act = w.m.quiet = 9e9; w.flood = [0.0] * 7; [setattr(p, "hp", 1e9) for p in w.players.values()]; return w
def wind(people, y=6.2):
    w = away(opened(4, 4)); t = w.time; ev = []
    for i in range(people): w.players[i].x, w.players[i].y = .3, y
    while w.hatch > 0 and w.time - t < 30: ev += run(w, .1, lambda: [w.handle(i, dict(k="hold")) for i in range(people)])
    return w, w.time - t, ev
w = away(opened()); run(w, 3); a = w.flood[S.CORRIDOR]; check(f"the hatch stays open and the corridor fills up, {a:.2f} m in three seconds", w.hatch == 1 and a > .2 and w.env()["ho"] == 1)
c = world(4); c.open_leak(S.CRACKS, S.WINDOW_FLOW); run(c, 3); check("much more comes in than through a broken window", a * S.AREA[S.CORRIDOR] > 2.2 * sum(f * k for f, k in zip(c.flood, S.AREA)))
w, one, ev = wind(1); check(f"one person winds it shut in {one:.1f} s", 6 < one < 11 and "hatchshut" in ev and w.hatch == 0); f = sum(w.flood); w.pump = False; run(w, 5); check("   and then nothing more comes in", abs(sum(v * k for v, k in zip(w.flood, S.AREA)) - w.flood[S.CORRIDOR] * S.AREA[S.CORRIDOR]) < 9 and w.flood[S.CORRIDOR] <= f + .01)
_, two, _ = wind(2); check(f"two people in {two:.1f} s", two < one * .6); w, far, ev = wind(1, 3.0); check("nobody can do it from further down the corridor", w.hatch == 1 and "hatchshut" not in ev)
w = away(opened()); w.players[0].x, w.players[0].y = .3, 6.2; run(w, 4, lambda: w.handle(0, dict(k="hold"))); a = w.hatch; run(w, 4); check(f"the sea pushes it open again when nobody holds it {a:.2f} {w.hatch:.2f}", a < .6 and w.hatch > a + .1)
w = opened(); w.players[0].x, w.players[0].y = .8, 6.0; run(w, 2, lambda: w.handle(0, dict(k="hold"))); check("not while it hangs in the opening", w.hatch == 1)
w = away(opened()); force(w, "hatch"); check("through an open hatch it comes at once", w.m.state == "lower" and w.m.inside)
w = world(4); force(w, "hatch"); run(w, 5); p = w.players[0]; p.x, p.y = .3, 6.2; run(w, 11, lambda: w.handle(0, dict(k="hold"))); check("a hatch that was held shut lets nothing in", w.hatch == 0 and max(w.flood) == 0)
w = opened(); w.reset(); check("a new night starts with a shut hatch", w.hatch == 0)
# ---- the shock and the rest
for way in ("window", "hatch", "water"):
    w = world(4); w.leaks[8] = .5; w.flood[S.LAB] = .3; force(w, way); run(w, 2); check(f"current through the hull stops it at the {way}", w.m.shock() and w.m.state == "out" and not w.m.inside and w.m.wet == -1 and w.m.turn == 0); run(w, 2)
w = world(2); w.m.set(M.PORTHOLE, "porthole"); w.m.x, w.m.y, w.m.z = -4.35, 1.5, 1.5; run(w, 12); check("looking in through a window still ends", w.m.state == "out" and w.m.z == 0, w.m.state)
w = world(5); w.broken = [1]; json.dumps(w.env()); w.handle(0, dict(k="hold", x=[[]])); check("the state can be sent", True)
# ---- lockers: it only knows where you are if it saw you get in
def hidden(night, seed, hide, door, out, shut=True, breath=False):
    """Somebody hides behind a door while it is outside. Returns (when the door broke, when it opened the locker, how far away it stood)."""
    w = world(night, 2, seed); w.players[1].alive = False; w.door_t = [0.0] * 9; w.door = [0.0] * 9; p = w.players[0]; q = S.HIDES[hide]; p.x, p.y = q[3]; m = w.m; m.inside = True; m.x, m.y, m.z = *out, 0; m.h = 0; m.target = p; m.seen = q[3]; m.lost = .2; m.set(M.CHASE, "chase")
    if not shut: w.door_t[door] = w.door[door] = 1.0; m.h = M.bearing(p.x - m.x, p.y - m.y)
    w.handle(0, dict(k="hide", i=hide)); w.out = []; broke = 0 if not shut else None; t0 = w.time
    p.breath = breath
    while w.time - t0 < 40 and (broke is None or w.time - t0 - broke < 14):
        w.step(.05)
        for _, e in w.out:
            if e["k"] == "doorbreak" and broke is None: broke = w.time - t0
            if e["k"] in ("lockeropen", "sniff"): h = S.HIDES[hide][3]; return broke, w.time - t0, math.hypot(m.x - h[0], m.y - h[1])
        w.out = []
    return broke, None, 0
CASE = [(0, 0, (0, -7.2)), (1, 2, (-.3, -5.6)), (2, 3, (-.3, 2.6)), (3, 5, (.3, 5.4)), (4, 1, (0, 7.2))]
for night in (2, 5, 8):
    r = [hidden(night, s, *c) for c in CASE for s in range(8)]; b = sum(hidden(night, s, *c, True, True)[1] is not None for c in CASE for s in range(8)); f = [q for q in r if q[1] is not None]; soon = min((q[1] - q[0] for q in f), default=99)
    check(f"night {night}: hidden behind a door it broke down: found {len(f)} of {len(r)} times, {b} when they hold their breath, never before {soon:.1f} s, never from further than {max([q[2] for q in f] or [0]):.1f} m", len(f) < len(r) * .85 and soon > 4 and all(q[0] is not None for q in r) and all(q[2] < 1.2 for q in f))
r = [hidden(3, s, 2, 3, (-1.9, 3.2), False) for s in range(8)]; check("if it sees you get in, it opens that locker", all(q[1] is not None and q[2] < 1.2 for q in r), r)
w = world(3); m = w.m; p = w.players[0]; p.hide = 2; p.x, p.y = S.HIDES[2][:2]; m.inside = True; m.x, m.y = -2.0, -6.9; m.set(M.SEARCH, "search"); m.at = 2.3; m.set(M.CHASE, "chase"); m.set(M.SEARCH, "search"); m.spots = [2]; run(w, .5); check("a stopped search starts again from the beginning", p.hide == 2 and m.at is None)
w = world(3); m = w.m; m.inside = True; m.x, m.y = 0, -7; m.set(M.WALK, "prowl"); m.go(0, 6, 2, .05); m.path = []; check("a forgotten path is not an arrival", m.go(0, 6, 2, .05) != "there")
print("ALL GOOD" if not bad else f"{len(bad)} FAILED: {bad}"); sys.exit(bool(bad))
