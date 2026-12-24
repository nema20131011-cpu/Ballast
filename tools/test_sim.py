"""Plays whole nights with robot crews, without graphics. py -3 tools/test_sim.py [seeds] [nights 1,2,3] [players 1,3] [gear: 1 = use what the nights unlock] [workers]
BALLAST_SKILL=2 plays like a good crew, .8 like a clumsy one."""
import sys, os, json, math, random, collections, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from concurrent.futures import ProcessPoolExecutor
from game import shared as S
from game.sim import World
from game.monster import bearing

HAS = getattr(S, "has", lambda k, n: False)                  # older versions have no unlocks
class Bot:
    gear = True
    def __init__(s, w, pid, skill): s.w, s.id, s.skill = w, pid, skill; s.job = None; s.t = 0; s.path = []; s.goal = None; s.replan = 0; s.stam = 1; s.wait = 0; s.r = random.Random(f"{pid} {skill} {w.m.quiet} {w.event_t}"); s.stuck = 0; s.hid = 0
    def awake(s, m):
        """Nobody hears everything: three times out of four somebody goes to look."""
        k = (m.visits, m.state)
        if getattr(s.crew[0], "heard", (0, 0))[0] != k: s.crew[0].heard = k, s.r.random() < .75
        return s.crew[0].heard[1]
    def do(self, k, **a): self.w.handle(self.id, dict(k=k, **a))
    def step(s, dt):
        w = s.w; p = w.players[s.id]
        if not p.alive: return
        m = w.m; d = math.hypot(m.x - p.x, m.y - p.y) if m.inside else 99
        if p.held:
            if s.r.random() < dt * 6 * s.skill: s.do("struggle")
            return
        danger = m.inside and d < 9 and (S.sees(p.x, p.y, m.x, m.y, w.door) or d < 4)
        fl = 2
        if p.hide is not None:
            s.hid += dt; s.do("s", x=p.x, y=p.y, h=p.h, p=0, f=4 if d < 3 and s.hid % 9 < 6 else 0)
            if (d > 7 and s.hid > 6) or s.hid > 30: s.do("hide"); s.hid = 0
            return
        if danger:
            if p.station: s.do("exit")
            if d < 4 and p.flares and s.r.random() < dt * 3 * s.skill: s.do("s", x=p.x, y=p.y, h=bearing(m.x - p.x, m.y - p.y), p=0, f=2); S.room_at(p.x, p.y) in getattr(w, "gas", {}) or s.do("flare")
            if s.gear and d > 3 and getattr(p, "lures", 0) and s.r.random() < dt * 2 * s.skill: s.do("s", x=p.x, y=p.y, h=bearing(p.x - m.x, p.y - m.y) + 60, p=0, f=2); s.do("lure")
            if s.job is None or s.job[0] != "flee":
                c = [(math.hypot(q[3][0] - p.x, q[3][1] - p.y) - 1.2 * math.hypot(q[3][0] - m.x, q[3][1] - m.y), i) for i, q in enumerate(S.HIDES)]; s.job = ("flee", min(c)[1]); s.path = []
        if s.gear and not danger and m.state in ("window", "hatch") and m.t > 4.5 and s.awake(m) and s is min((b for b in s.crew if w.players[b.id].alive and w.players[b.id].hide is None), key=lambda b: math.hypot(w.players[b.id].x - m.x, w.players[b.id].y - m.y) if m.state == "window" else math.hypot(w.players[b.id].x, w.players[b.id].y - S.HATCH[1]), default=None):
            if p.station: s.do("exit")
            s.job = None; q = S.PORTHOLES[m.ph]
            if m.state == "hatch": s.go(p, S.HATCH, 2.1, dt, fl) and s.do("hold")
            elif s.go(p, (q[0] * 2.0, q[1]), 2.1, dt, fl) and S.room_at(p.x, p.y) == q[3]: s.do("s", x=p.x, y=p.y, h=bearing(q[0] * 3.5 - p.x, q[1] - p.y), p=0, f=2)
            return
        if getattr(w, "hatch", 0) > 0 and not danger and m.state != "lower" and s in sorted((b for b in s.crew if w.players[b.id].alive and w.players[b.id].hide is None), key=lambda b: math.hypot(w.players[b.id].x - S.HATCH[0], w.players[b.id].y - S.HATCH[1]))[:2]:
            if p.station: s.do("exit")                             # the two who are nearest wind it shut
            s.job = None; s.go(p, S.HATCH, 2.1, dt, fl) and s.r.random() < .75 and s.do("hold"); return
        gas = getattr(w, "gas", {}); r = S.room_at(p.x, p.y)
        if gas and not danger:                                    # nobody works in gas: out into the corridor, and wait for the air to clear
            if r in gas:
                if p.station: s.do("exit")
                s.job = None; q = S.ROOMS[6]; s.go(p, (0, min(q[3] - 1.6, max(q[1] + 1.6, p.y))), 2.1, dt, fl); return
            if s.job and s.job[0] == "st" and S.STATIONS[s.job[1]][3] in gas: s.job = None; s.wait = 0
        if s.job is None: s.pick(p)
        if s.job and s.job[0] == "st" and S.STATIONS[s.job[1]][3] in gas: s.job = None
        if s.job is None: return
        k = s.job[0]; run = k == "flee"
        if k == "flee":
            q = S.HIDES[s.job[1]][3]
            if s.go(p, q, 3.4 if s.stam > 0 else 2.1, dt, fl): s.do("hide", i=s.job[1]); s.hid = 0; s.job = None
            s.stam -= dt / 6; return
        s.stam = min(1, s.stam + dt / 8)
        if k == "st":
            st, act, secs = s.job[1:]; q = S.STATIONS[st]
            if s.wait > 0:
                s.wait -= dt; s.do("s", x=p.x, y=p.y, h=p.h, p=0, f=0)
                if s.wait <= 0: act(p); s.job = None
            elif s.go(p, q, 2.1, dt, fl): s.start(p, st, secs)
        elif k == "leak":
            q = S.LEAKS[s.job[1]]
            if s.job[1] not in w.leaks: s.job = None
            elif s.go(p, q, 2.1, dt, fl):
                s.wait -= dt
                if s.wait <= 0: win = s.job[1] >= S.CRACKS; hit = s.r.random() < (.66 if win else .8); s.do("leakfix" if hit else "leakslip", i=s.job[1]); s.wait = (1.5 if win else 1.35) + (0 if hit else .8)
        elif k == "item":
            it = w.items.get(s.job[1])
            if not it or it["h"] != -1: s.job = None
            elif s.go(p, (it["x"], it["y"]), 2.1, dt, fl): s.do("pick", i=s.job[1]); s.job = None
    def start(s, p, st, secs):
        if st in ("arm", "drill", "sonar", "sampler", "scope"):
            s.do("enter", s=st)
            if p.station != st: s.job = None; return
        s.wait = secs / s.skill
    def go(s, p, q, sp, dt, fl):
        w = s.w; s.replan -= dt
        if math.hypot(q[0] - p.x, q[1] - p.y) < 1.15: return True
        if s.replan <= 0 or s.goal != q[:2]: s.path, _ = S.path(p.x, p.y, q[0], q[1], w.door, 1.0, w.pool > .5); s.replan = 1.0; s.goal = q[:2]
        if not s.path: s.job = None; return False
        k = min(range(len(s.path)), key=lambda i: (s.path[i][0] - p.x) ** 2 + (s.path[i][1] - p.y) ** 2)
        for c in s.path[k:k + 4]:
            if c[2] is not None and w.door_t[c[2]] < .5: s.do("door", i=c[2])
        t = s.path[min(k + 2, len(s.path) - 1)]; dx, dy = t[0] - p.x, t[1] - p.y; d = math.hypot(dx, dy)
        if k >= len(s.path) - 1 and d < .3: return True
        f = w.flood[min(6, S.room_at(p.x, p.y))]; sp *= 1 - min(.45, f * .5)
        x, y = S.collide(p.x + dx / max(d, 1e-6) * sp * dt, p.y + dy / max(d, 1e-6) * sp * dt, .26, w.door, w.pool > .5)
        s.do("s", x=x, y=y, h=bearing(dx, dy), p=0, f=fl | (8 if sp > 2.6 else 0)); return False
    def pick(s, p):
        w = s.w; it = w.items.get(p.item) if p.item else None; use = lambda st: (lambda p: s.do("use", s=st))
        taken = [b.job for b in s.crew if b is not s and b.job]
        free = lambda j: sum(t[:2] == j[:2] for t in taken) < (2 if j[0] == "leak" and j[1] >= S.CRACKS else 1)
        if it and it["k"] == "harpoon": s.do("drop"); return
        if it and s.gear and HAS("scope", w.night) and it["k"] in ("jar", "core", "vial") and not it.get("st") and w.got[0] + 1 < w.need[0] and free(("st", "scope")) and S.LAB not in w.gas and w.powered(S.LAB): s.job = ("st", "scope", lambda p: (s.do("study"), s.do("exit")), 16); return
        if it: s.job = ("st", {"vial": "freezer", "jar": "freezer", "core": "freezer", "tape": "archive", "filter": "scrubber"}[it["k"]], None, .4); s.job = ("st", s.job[1], use(s.job[1]), .4); return
        c = []
        if w.o2 < 60 and w.filter <= 0 or w.filter < 8: c.append(("st", "supplies", lambda p: s.do("shelf", w="filter"), .6))
        if not w.gen and w.batt < w.cap * .45 and w.heat < 40: c.append(("st", "generator", use("generator"), 1))
        for r in range(7):
            if not w.breaker[r] and w.flood[r] <= .45: c.append(("st", "breakers", (lambda p, r=r: s.do("breaker", r=r)), 1.2)); break
        for i in sorted(w.leaks, key=lambda i: -w.leaks[i]): c.append(("leak", i))
        if max(w.flood) > .2 and not w.pump: c.append(("st", "pump", use("pump"), .6))
        if w.pump and max(w.flood) < .02: c.append(("st", "pump", use("pump"), .6))
        for i, v in w.items.items():
            if v["h"] == -1 and v["k"] != "harpoon": c.append(("item", i))
        if p.flares < 2 and w.stock["flare"] > 0: c.append(("st", "supplies", lambda p: s.do("shelf", w="flare"), .5))
        if s.gear and HAS("lure", w.night) and not p.lures and w.stock["lure"] > 0: c.append(("st", "supplies", lambda p: s.do("shelf", w="lure"), .5))
        if s.gear and HAS("sampler", w.night) and w.water_cd <= 0 and w.got[0] < w.need[0] and w.powered(S.STATIONS["sampler"][3]): c.append(("st", "sampler", lambda p: (s.do("water"), s.do("exit")), 15))
        if w.got[0] >= w.need[0] and w.got[1] >= w.need[1]: c.append(("st", "ascend", use("ascend"), .5))
        def arm(p):
            if w.spec and p.station == "arm": s.do("specimen", i=next(iter(w.spec)), ok=s.r.random() < .8)
            s.do("exit")
        def son(p):
            if p.station == "sonar": s.do("tape", i=next(iter(w.contacts)))
            s.do("exit")
        a, b = ("st", "arm", arm, 32), ("st", "sonar", son, 38)
        if w.got[1] / w.need[1] < w.got[0] / w.need[0]: a, b = b, a
        c += [x for x in (a, b) if w.powered(S.STATIONS[x[1]][3])] + [("st", "breakers", lambda p: None, 3)]
        gas = getattr(w, "gas", {}); c = [j for j in c if j[0] != "st" or S.STATIONS[j[1]][3] not in gas]
        s.job = next((j for j in c if free(j)), None); s.path = []

def refit(n, k, each=380):
    """What a crew of k can have bought before night n, the cheapest things first."""
    money, up = each * k * (n - 1), {}
    while True:
        c = min(((S.cost(q, up.get(q, 0)), q) for q in S.SHOP if up.get(q, 0) < S.SHOP[q][2]), default=(9e9, 0))
        if c[0] > money: return up
        money -= c[0]; up[c[1]] = up.get(c[1], 0) + 1

def night(a):
    seed, n, k, skill, Bot.gear = a; w = World(seed=seed); w.night = n; w.up = json.loads(os.environ["BALLAST_UP"]) if "BALLAST_UP" in os.environ else refit(n, k)          # what the crew has bought
    for i in range(k): w.join(i, f"Bot{i}")
    w.handle(0, dict(k="start")); bots = [Bot(w, i, skill) for i in range(k)]
    for b in bots: b.crew = bots
    seen = set()
    ev = collections.Counter(); why = []; states = collections.Counter(); first = None; dt = 1 / 20; low = dict(o2=100, batt=100)
    t0 = time.perf_counter(); N = 0; modes = set(); wet = peak = 0
    while w.phase in ("descent", "night") and N < 20 * 760:
        w.step(dt); N += 1
        if w.phase == "night":
            for b in bots: b.step(dt)
            states[w.m.state] += dt; modes.add(w.m.mode); low["o2"] = min(low["o2"], w.o2); low["batt"] = min(low["batt"], w.batt); w.snap() if N % 20 == 0 else 0; wet += dt * (max(w.flood) > .5); peak = max(peak, sum(w.flood) / 7)
            assert all(0 <= f <= S.FLOOD_MAX for f in w.flood) and w.m.inside in (True, False)
            if w.m.inside and w.m.state not in ("climb", "exit", "vents", "kill", "through"): assert S.room_at(w.m.x, w.m.y) < 7, (w.m.state, w.m.x, w.m.y)
            if w.m.inside and first is None: first = round(w.time)
        for to, m in w.out:
            ev[m["k"]] += 1; ev["burst"] += m["k"] == "leak" and m["i"] not in seen and m["i"] < S.CRACKS
            if m["k"] == "leak": seen.add(m["i"]) if m["s"] > 0 else seen.discard(m["i"])
            if m["k"] == "died": why.append((m["why"], round(w.time)))
        w.out = []
    assert w.result, "night never ended"
    return dict(seed=seed, n=n, k=k, won=w.result["won"], why=w.result["why"], t=round(w.time), got=w.result["got"], need=w.result["need"], first=first, visits=w.m.visits, died=why, ev=ev, st=states, low=low, ms=(time.perf_counter() - t0) / N * 1000, modes=modes, hull=w.result["hull"], wet=wet, peak=peak, total=w.result["total"])

if __name__ == "__main__":
    seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 6; first = int(os.environ.get("BALLAST_SEED", 0))          # several parts can run side by side with different first seeds
    nums = lambda i, d: tuple(map(int, sys.argv[i].split(","))) if len(sys.argv) > i else d; nights, crews, gear, workers = nums(2, (1, 2, 3, 5, 7)), nums(3, (1, 3)), nums(4, (1,))[0], nums(5, (4,))[0]
    jobs = [(s, n, k, float(os.environ.get("BALLAST_SKILL", .8)), bool(gear)) for n in nights for k in crews for s in range(first, first + seeds)]
    with ProcessPoolExecutor(workers) as ex: R = list(ex.map(night, jobs))
    tot = collections.Counter(); st = collections.Counter(); modes = set()
    for n in nights:
        for k in crews:
            q = [r for r in R if r["n"] == n and r["k"] == k]
            print(f"night {n} crew {k}: won {sum(r['won'] for r in q)}/{len(q)} ends {[r['t'] for r in q]} got {[r['got'] for r in q][:4]} need {q[0]['need']} first in {[r['first'] for r in q]} visits {[r['visits'] for r in q]}")
            print("    water over half a metre %d%% of the time, whole boat at most %s m, leaks %.0f, windows broken %.1f, pay when won %d" % (100 * sum(r["wet"] for r in q) / sum(r["t"] for r in q), sorted(round(r["peak"], 1) for r in q)[::-1][:5], sum(r["ev"]["burst"] for r in q) / len(q), sum(r["ev"]["winbreak"] for r in q) / len(q), sum(r["total"] for r in q) / max(1, sum(r["won"] for r in q))))
            print("    deaths", collections.Counter(d[0] for r in q for d in r["died"]), "min o2 %d batt %d hull %d" % (min(r["low"]["o2"] for r in q), min(r["low"]["batt"] for r in q), min(r["hull"] for r in q)))
    for r in R: tot += r["ev"]; st += r["st"]; modes |= r["modes"]
    print("events", dict(tot)); print("states", {k: round(v) for k, v in st.items()}); print("modes never used", set(range(24)) - modes, "worst ms/step %.2f" % max(r["ms"] for r in R))
