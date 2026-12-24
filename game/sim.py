# Ballast 1.6.0
"""The rules of the game. Runs on the host only, knows nothing about graphics or sockets."""
import json
import math
import os
import random

from . import shared as S
from .monster import Monster, bearing


class Player:
    def __init__(self, pid, name):
        self.id, self.name = pid, name
        self.x, self.y = S.SPAWNS[pid % len(S.SPAWNS)]
        self.h = self.p = 0.0
        self.crouch = self.light = self.breath = self.held = False
        self.anim = 0                      # 0 normal, 1 working at a console
        self.hp = 100.0; self.alive = True; self.ready = False
        self.item = None; self.flares = 0; self.bandages = 0; self.lures = 0; self.wedges = 0; self.gas = 0.0; self.holding = -9.0
        self.hide = None; self.station = None; self.struggle = 0; self.step = 0.0; self.lx = self.x; self.ly = self.y
        self.ping = 0; self.tap = 0.0; self.moved = 0.0


def num(v, lo, hi, d=0.0):
    """A number from the network, forced into a sane range."""
    try: v = float(v)
    except (TypeError, ValueError): return d
    return min(hi, max(lo, v)) if v == v else d


class World:
    def __init__(self, save_path=None, seed=None):
        self.rng = random.Random(seed)
        self.save_path = save_path
        self.players = {}
        self.phase = "lobby"; self.phase_t = 0.0
        self.night = self.top = 1; self.money = 0; self.up = {}         # top: the furthest night this crew has reached
        self.kits = {}                     # night: [money, upgrades], what the crew had when it got there
        self.out = []                      # (player id or None for everybody, message)
        self.result = None
        self.load()
        self.reset()

    # ------------------------------------------------------------------------------ saving
    def load(self):
        try:
            with open(self.save_path, encoding="utf8") as f: d = json.load(f)
            self.night = self.top = int(num(d.get("night"), 1, 999, 1)); self.money, self.up = self.kit(d.get("money"), d.get("up", {}))
            if "kits" in d: self.kits = {int(n): self.kit(*q) for n, q in d["kits"].items() if 1 <= int(n) <= self.top}
            else:                                                       # a save from before 1.4.0: earlier nights get their share of what was earned, to spend again
                worth = self.money + sum(S.OLD_PRICE[k] * n * (n + 1) // 2 for k, n in self.up.items())
                self.kits = {n: [worth * (n - 1) // (self.top - 1), {}] for n in range(1, self.top)}
        except (OSError, ValueError, TypeError, AttributeError): pass
        self.stow()

    def kit(self, money, up): return [int(num(money, 0, 10 ** 7)), {k: int(num(v, 0, S.SHOP[k][2])) for k, v in up.items() if k in S.SHOP}]
    def stow(self): self.kits[self.night] = [self.money, dict(self.up)]

    def go_to(self, n):
        """Another night, with what the crew had on that night."""
        self.stow(); self.night = n; money, up = self.kits.get(n) or [0, {}]; self.money, self.up = money, dict(up)

    def save(self):
        self.stow()
        if not self.save_path: return
        money, up = self.kits.get(self.top) or [self.money, self.up]
        try:
            with open(self.save_path + ".tmp", "w", encoding="utf8") as f: json.dump(dict(night=self.top, money=money, up=up, kits=self.kits), f)
            os.replace(self.save_path + ".tmp", self.save_path)
        except OSError: pass

    def emit(self, m, to=None): self.out.append((to, m))

    # ------------------------------------------------------------------------------ a new night
    def reset(self):
        self.time = 0.0; self.broken = []                       # windows it has come through
        self.hatch = 0.0                                        # how far the hatch stands open
        self.door_t = [1.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 0.0, 0.0]; self.door = list(self.door_t)
        self.pool = self.pool_t = 0.0
        self.cap = 100 * (1 + .25 * self.up.get("cells", 0)); self.batt = self.cap * .8
        self.gen = False; self.heat = 0.0; self.breaker = [True] * 7
        self.o2 = 100.0; self.filter = 100.0; self.scrub = True; self.pump = False; self.floods = True
        self.hull = 100.0; self.leaks = {}; self.worked = {}; self.flood = [0.0] * 7; self.leak_t = self.next_leak() * .8
        self.items = {}; self.next_item = 1; self.busy = {}
        self.stock = dict(flare=2 + self.up.get("flare", 0) + len(self.players) // 2, medkit=1 + self.up.get("medkit", 0) + len(self.players) // 3, filter=4)
        n = self.night; self.cave = S.cave_kind(n); self.lures = []; self.wedge = {}; self.gas = {}; self.cave_t = self.rng.uniform(40, 60); self.water_cd = 0.0; self.told = set()
        if S.has("lure", n): self.stock["lure"] = 2 + len(self.players) // 3
        if S.has("wedge", n): self.stock["wedge"] = 2 + len(self.players) // 4
        self.flares = []; self.spec = {}; self.next_spec = 1; self.spec_t = 0.0
        self.contacts = {}; self.next_contact = 1
        self.got = [0, 0]; self.pay = 0; self.found = []; self.ascend = None; self.shock_cd = 0.0; self.arm_out = 0.0
        self.need = S.quota(self.night, max(1, len(self.players)))
        self.event_t = self.rng.uniform(80, 120); self.env_t = 0.0; self.blackout = 0.0; self.drill_n = 0; self.end_in = None
        self.m = Monster(self)
        for i, p in enumerate(self.players.values()):
            p.x, p.y = S.SPAWNS[i % len(S.SPAWNS)]; p.hp = 100.0; p.alive = True; p.item = p.hide = p.station = None
            p.held = p.breath = False; p.flares = 1; p.bandages = 0; p.lures = p.wedges = 0; p.gas = 0.0; p.holding = -9.0; p.anim = 0; p.lx, p.ly = p.x, p.y
        for _ in range(6): self.new_spec()
        for _ in range(3): self.new_contact()
        if S.has("harpoon", n): self.add_item("harpoon", "1", *S.RACK)

    def new_spec(self):
        kinds = list(S.SPECIMENS); have = [s["k"] for s in self.spec.values()]
        eggs = self.cave == "eggs"
        k = self.rng.choices(kinds, [9 if q == "egg" and eggs and have.count(q) < 4 else 0 if q in S.RARE and (q in have or self.night < S.RARE[q]) else S.SPECIMENS[q][3] for q in kinds])[0]
        for _ in range(30):
            x, y = self.rng.uniform(-3.0, 3.0), self.rng.uniform(19.2, 23.6)
            if all(math.hypot(x - s["x"], y - s["y"]) > .9 for s in self.spec.values()): break
        self.spec[self.next_spec] = dict(k=k, x=round(x, 2), y=round(y, 2), h=self.rng.randrange(360)); self.next_spec += 1

    def new_contact(self):
        have = [c["s"] for c in self.contacts.values()] + [f for f in self.found]
        c = [s for s in S.SIGNALS if s != "tenant" and s not in have] or [s for s in S.SIGNALS if s != "tenant"]
        for _ in range(30):
            b = self.rng.uniform(0, 360)
            if all(abs((b - o["b"] + 180) % 360 - 180) > 50 for o in self.contacts.values()): break
        self.contacts[self.next_contact] = dict(s=self.rng.choice(c), b=b, f=self.rng.uniform(.12, .88), d=self.rng.uniform(-1.6, 1.6)); self.next_contact += 1

    # ------------------------------------------------------------------------------ joining
    def join(self, pid, name):
        p = self.players[pid] = Player(pid, name); p.ready = True
        if self.phase == "night": p.alive = False; p.hp = 0                     # late arrivals watch until the next night
        self.emit(self.hello(p), pid); self.roster(); self.emit(dict(k="note", t=f"{name} came aboard"))

    def leave(self, pid):
        p = self.players.pop(pid, None)
        if not p: return
        self.drop(p); self.busy = {k: v for k, v in self.busy.items() if v != pid}
        if self.m.target is p: self.m.target = None
        self.roster(); self.emit(dict(k="note", t=f"{p.name} left the boat"))
        if self.phase == "night" and not any(q.alive for q in self.players.values()): self.finish(False, "crew")

    def hello(self, p):
        return dict(k="welcome", id=p.id, phase=self.phase, night=self.night, items=list(self.items.values()), spec=self.spec, contacts=self.contacts,
                    leaks=self.leaks, result=self.result, env=self.env(), alive=p.alive)

    def roster(self):
        self.emit(dict(k="roster", p=[[p.id, p.name, p.alive] for p in self.players.values()], night=self.night, top=self.top, money=self.money, up=self.up,
                       phase=self.phase, need=S.quota(self.night, max(1, len(self.players)))))

    # ------------------------------------------------------------------------------ small rules
    def powered(self, r): return 0 <= r < 7 and self.breaker[r] and self.batt > 0 and self.blackout <= 0
    def flare_near(self, x, y, d): return any(math.hypot(f["x"] - x, f["y"] - y) < d for f in self.flares)

    def noise(self, x, y, loud, p=None): self.m.hear(x, y, loud * (1.3 if self.cave == "echo" else 1), p)

    def break_door(self, i):
        """The creature forces a door. A wedge under it is gone too."""
        self.door_t[i] = 1.0; self.wedge.pop(i, None); self.emit(dict(k="doorbreak", d=i))

    def trip(self, r):
        if self.breaker[r]: self.breaker[r] = False; self.emit(dict(k="trip", r=r)); self.env_t = 0

    def open_leak(self, i, size):
        if i not in self.leaks: self.leaks[i] = round(size, 2); self.emit(dict(k="leak", i=i, s=self.leaks[i])); self.env_t = 0

    def next_leak(self):
        """Seconds until the hull cracks again. A small crew gets more time."""
        return self.rng.uniform(30, 50) * (1 + 1 / max(1, len(self.players))) * S.hard("leak", self.night) * (1 + .12 * self.up.get("welds", 0))

    def arm_attack(self):
        self.arm_out = 14.0; self.emit(dict(k="armattack")); self.m.menace += 8

    def hurt(self, p, dmg, why, x=None, y=None):
        if not p.alive: return
        p.hp -= dmg
        if p.station: self.busy.pop(p.station, None); p.station = None
        self.emit(dict(k="hurt", p=p.id, d=round(dmg), why=why, x=x if x is not None else p.x, y=y if y is not None else p.y))
        if p.hp <= 0: self.kill(p, why)

    def drain(self, p, amount, why):
        """Slow damage: no hit sound, no thrown-back camera."""
        p.hp -= amount
        if p.hp <= 0: self.kill(p, why)

    def kill(self, p, why):
        if not p.alive: return
        p.alive = False; p.hp = 0; self.drop(p); p.hide = None; p.held = False
        self.busy = {k: v for k, v in self.busy.items() if v != p.id}; p.station = None
        self.emit(dict(k="died", p=p.id, why=why, x=round(p.x, 2), y=round(p.y, 2)))
        if not any(q.alive for q in self.players.values()): self.end_in = 6.0

    def unhide(self, p, forced=False):
        if p.hide is None: return
        q = S.HIDES[p.hide]; p.x, p.y = q[3]; p.hide = None
        self.emit(dict(k="unhide", p=p.id, x=p.x, y=p.y, f=forced))

    # ------------------------------------------------------------------------------ carried things
    def add_item(self, kind, sub, x, y, holder=None):
        i = self.next_item; self.next_item += 1
        self.items[i] = dict(i=i, k=kind, s=sub, x=round(x, 2), y=round(y, 2), h=holder.id if holder else -1)
        if holder: holder.item = i
        self.emit(dict(k="item", it=self.items[i])); return i

    def drop(self, p):
        it = self.items.get(p.item) if p.item else None
        if it:
            it["h"] = -1; a = math.radians(p.h); x, y = S.collide(p.x - math.sin(a) * .5, p.y + math.cos(a) * .5, .15, self.door, self.pool > .5)
            it["x"], it["y"] = round(x, 2), round(y, 2); self.emit(dict(k="item", it=it)); self.noise(x, y, 4)
        p.item = None

    def take(self, i): self.items.pop(i, None); self.emit(dict(k="itemgone", i=i))

    def near(self, p, st, d=1.7):
        s = S.STATIONS[st]; return math.hypot(p.x - s[0], p.y - s[1]) < d

    # ------------------------------------------------------------------------------ messages from players
    def handle(self, pid, m):
        p = self.players.get(pid)
        if not p or not isinstance(m, dict): return
        f = getattr(self, "on_" + str(m.get("k", ""))[:16], None)
        if f:
            try: f(p, m)
            except (KeyError, TypeError, ValueError, IndexError): pass          # a broken message must not stop the host

    def on_s(self, p, m):
        if self.phase != "night" or not p.alive: return
        x, y = num(m.get("x"), -4, 4), num(m.get("y"), -18, 18)
        if p.hide is None: p.x, p.y = x, y
        p.h = num(m.get("h"), -1e5, 1e5) % 360; p.p = num(m.get("p"), -90, 90)
        fl = int(num(m.get("f"), 0, 255)); p.crouch, p.light, p.breath, p.run = bool(fl & 1), bool(fl & 2), bool(fl & 4), bool(fl & 8)
        p.anim = 1 if p.station else 0

    def on_say(self, p, m):
        t = "".join(c for c in str(m.get("t", ""))[:140] if c.isprintable()).strip()
        if not t: return
        if self.phase == "night" and not p.alive:
            for q in self.players.values():
                if not q.alive: self.emit(dict(k="say", who=p.name, room=-2, text=t), q.id)
            return
        if self.phase == "night" and self.cave == "radio":                                  # no radio in this cave: only for those who are near
            r = S.room_at(p.x, p.y)
            for q in self.players.values():
                if q.alive and (S.room_at(q.x, q.y) == r or math.hypot(q.x - p.x, q.y - p.y) < 6): self.emit(dict(k="say", who=p.name, room=r, text=t), q.id)
            if p.id not in self.told: self.told.add(p.id); self.emit(dict(k="note", t="The radio is dead. Only people near you hear this."), p.id)
        else: self.emit(dict(k="say", who=p.name, room=S.room_at(p.x, p.y) if self.phase == "night" else -1, text=t))
        if self.phase == "night": self.noise(p.x, p.y, 4)

    def on_start(self, p, m):
        if p.id != min(self.players) or self.phase not in ("lobby", "result"): return
        self.reset(); self.phase = "descent"; self.phase_t = 0.0; self.result = None
        self.roster(); self.emit(dict(k="descent", night=self.night, items=list(self.items.values()), spec=self.spec, contacts=self.contacts, need=self.need))

    def on_choose(self, p, m):
        """The host chooses which night to play: any that the crew has reached."""
        if p.id != min(self.players) or self.phase not in ("lobby", "result"): return
        self.go_to(int(num(m.get("n"), 1, self.top, self.night))); self.roster()

    def on_buy(self, p, m):
        k = m["i"]; n = self.up.get(k, 0)
        if self.phase not in ("lobby", "result") or n >= S.SHOP[k][2]: return
        cost = S.cost(k, n)
        if self.money >= cost:
            self.money -= cost; self.up[k] = n + 1; self.save(); self.emit(dict(k="bought", i=k, who=p.name)); self.roster()

    def on_tap(self, p, m):
        """The dead can tap on a camera's speaker. It makes a noise in that room."""
        c = S.CAMS[int(m["c"]) % len(S.CAMS)]
        if p.alive or self.phase != "night" or self.time - p.tap < 12: return
        p.tap = self.time; self.emit(dict(k="tap", c=int(m["c"]) % len(S.CAMS))); self.noise(c[0], c[1], 11)

    def ok(self, p): return self.phase == "night" and p.alive and not p.held

    def on_door(self, p, m):
        i = int(m["i"]); d = S.DOORS[i]
        if not self.ok(p) or math.hypot(d[0] - p.x, d[1] - p.y) > 2: return
        if self.m.state == "bash" and self.m.block == i and self.door_t[i] < .5: return            # something is leaning on it
        if i in self.wedge:
            del self.wedge[i]; p.wedges = min(2, p.wedges + 1); self.emit(dict(k="wedge", i=i, o=0)); self.env_t = 0; return
        self.door_t[i] = 0.0 if self.door_t[i] > .5 else 1.0
        self.emit(dict(k="door", i=i, o=self.door_t[i], p=p.id)); self.noise(d[0], d[1], 6)

    def on_hide(self, p, m):
        if not self.ok(p): return
        if p.hide is not None: return self.unhide(p)
        i = int(m["i"]); q = S.HIDES[i]
        if math.hypot(q[3][0] - p.x, q[3][1] - p.y) > 1.7 or any(o.hide == i for o in self.players.values()): return
        self.m.witness(p, i); p.hide = i; p.x, p.y = q[0], q[1]; self.m.hide_use[i] += 1; self.emit(dict(k="hide", p=p.id, i=i)); self.noise(p.x, p.y, 3)

    def on_pick(self, p, m):
        it = self.items.get(int(m["i"]))
        if not self.ok(p) or not it or it["h"] != -1 or p.item or math.hypot(it["x"] - p.x, it["y"] - p.y) > 2.1: return
        it["h"] = p.id; p.item = it["i"]; self.emit(dict(k="item", it=it, by=p.id))

    def on_drop(self, p, m):
        if self.ok(p): self.drop(p)

    def on_struggle(self, p, m):
        if p.held: p.struggle += 1

    def on_flare(self, p, m):
        if not self.ok(p) or p.flares <= 0 or p.hide is not None: return
        p.flares -= 1; a = math.radians(p.h); x, y = p.x - math.sin(a) * 2.4, p.y + math.cos(a) * 2.4
        x, y = S.collide(x, y, .1, self.door)
        if not S.sees(p.x, p.y, x, y, self.door): x, y = p.x, p.y
        self.flares.append(dict(x=round(x, 2), y=round(y, 2), t=20.0)); self.emit(dict(k="flare", x=round(x, 2), y=round(y, 2), p=p.id)); self.noise(x, y, 7)

    def on_hold(self, p, m):
        """Somebody holds the wheel of the hatch, to keep it shut or to wind it shut again."""
        if self.ok(p) and p.hide is None and (self.m.state == "hatch" or self.hatch > 0) and math.hypot(S.HATCH[0] - p.x, S.HATCH[1] - p.y) < 1.7: p.holding = self.time; self.noise(p.x, p.y, 4, p)

    def on_lure(self, p, m):
        """Throws a ringing alarm clock as far as the room allows, at most six metres."""
        if not self.ok(p) or p.lures <= 0 or p.hide is not None or p.station: return
        p.lures -= 1; a = math.radians(p.h); x, y = p.x, p.y
        for _ in range(24):
            u, v = S.collide(x - math.sin(a) * .25, y + math.cos(a) * .25, .1, self.door, self.pool > .5)
            if math.hypot(u - x + math.sin(a) * .25, v - y - math.cos(a) * .25) > .05: break
            x, y = u, v
        self.lures.append(dict(x=round(x, 2), y=round(y, 2), t=13.0, n=0.0)); self.emit(dict(k="lure", x=round(x, 2), y=round(y, 2), p=p.id))

    def on_wedge(self, p, m):
        i = int(m["i"]); d = S.DOORS[i]
        if not self.ok(p) or p.wedges <= 0 or i in self.wedge or math.hypot(d[0] - p.x, d[1] - p.y) > 2: return
        if self.door_t[i] > .5: return self.emit(dict(k="note", t="Close the door first."), p.id)
        p.wedges -= 1; self.wedge[i] = 1 if (p.y - d[1] if d[2] == "y" else p.x - d[0]) > 0 else -1; self.emit(dict(k="wedge", i=i, o=1)); self.noise(d[0], d[1], 5); self.env_t = 0

    def on_beep(self, p, m):
        if self.ok(p) and S.has("tracker", self.night): self.noise(p.x, p.y, 3.2, p)

    def on_fire(self, p, m):
        """One shot with the harpoon gun, straight ahead."""
        it = self.items.get(p.item) if p.item else None
        if not self.ok(p) or not it or it["k"] != "harpoon" or p.hide is not None: return
        if it["s"] != "1": return self.emit(dict(k="note", t="It is empty. There was only one harpoon."), p.id)
        it["s"] = ""; self.emit(dict(k="item", it=it)); c = self.m; d = math.hypot(c.x - p.x, c.y - p.y); off = abs((bearing(c.x - p.x, c.y - p.y) - p.h + 180) % 360 - 180)
        hit = c.inside and d < 14 and d * math.sin(math.radians(min(90, off))) < .65 and off < 80 and S.sees(p.x, p.y, c.x, c.y, self.door)
        self.emit(dict(k="shot", p=p.id, hit=hit, d=round(d, 1) if hit else 0)); self.noise(p.x, p.y, 15)
        if hit: c.speared()

    def on_study(self, p, m):
        it = self.items.get(p.item) if p.item else None
        if p.station != "scope" or not it or it["k"] not in ("jar", "core", "vial") or it.get("st"): return
        it["st"] = 1; self.emit(dict(k="item", it=it)); self.emit(dict(k="studied", p=p.id))

    def on_water(self, p, m):
        if p.station != "sampler" or self.water_cd > 0: return
        k = self.rng.choices(list(S.WATER), [4, 3, 3, 1])[0]; self.water_cd = 50.0; self.add_item("vial", k, -2.1, 12.62); self.env_t = 0

    def blast(self, r):
        """Gas and an open flame."""
        self.gas.pop(r, None); self.emit(dict(k="blast", r=r)); self.trip(r); q = S.ROOMS[r]; self.hull = max(1, self.hull - 6)
        for p in list(self.players.values()):
            if p.alive and S.room_at(p.x, p.y) == r: self.hurt(p, 45, "fire", (q[0] + q[2]) / 2, (q[1] + q[3]) / 2)
        if self.m.inside and self.m.room() == r: self.m.speared()
        self.env_t = 0

    def on_heal(self, p, m):
        if not self.ok(p) or p.bandages <= 0: return
        q = min((o for o in self.players.values() if o.alive and math.hypot(o.x - p.x, o.y - p.y) < 1.8), key=lambda o: o.hp)
        if q.hp < 100: p.bandages -= 1; q.hp = min(100, q.hp + 60); self.emit(dict(k="heal", p=q.id, by=p.id))

    def on_shelf(self, p, m):
        w = m["w"]
        if not self.ok(p) or not self.near(p, "supplies", 2.2) or self.stock.get(w, 0) <= 0: return
        if w == "flare":
            if p.flares >= 2: return self.emit(dict(k="note", t="You can carry two flares."), p.id)
            p.flares += 1
        elif w == "medkit":
            if p.bandages >= 1: return self.emit(dict(k="note", t="You can carry one bandage."), p.id)
            p.bandages += 1
        elif w == "lure":
            if p.lures >= 1: return self.emit(dict(k="note", t="You can carry one noise maker."), p.id)
            p.lures += 1
        elif w == "wedge":
            if p.wedges >= 2: return self.emit(dict(k="note", t="You can carry two wedges."), p.id)
            p.wedges += 1
        elif w == "filter":
            if p.item: return self.emit(dict(k="note", t="Your hands are full."), p.id)
            self.add_item("filter", "", p.x, p.y, p)
        self.stock[w] -= 1; self.emit(dict(k="took", p=p.id, w=w)); self.env_t = 0

    def on_enter(self, p, m):
        """Sit down at a console. Only one person at a time."""
        st = m["s"]
        if st not in S.CONSOLES or not self.ok(p) or not self.near(p, st, 2.0) or st in S.FROM and not S.has(st, self.night): return
        if not self.powered(S.STATIONS[st][3]): return self.emit(dict(k="note", t="No power in this room."), p.id)
        if st == "arm" and self.arm_out > 0: return self.emit(dict(k="note", t="The arm is not responding."), p.id)
        if st == "drill" and self.pool < .9: return self.emit(dict(k="note", t="The drill goes down through the moon pool. Open its cover first."), p.id)
        if st == "sampler" and self.water_cd > 0: return self.emit(dict(k="note", t=f"The pump is rinsing the bottles. {self.water_cd:.0f} s"), p.id)
        if st == "scope":
            it = self.items.get(p.item) if p.item else None
            if not it or it["k"] not in ("jar", "core", "vial"): return self.emit(dict(k="note", t="Bring a specimen first."), p.id)
            if it.get("st"): return self.emit(dict(k="note", t="You have already studied this one. Put it in the freezer."), p.id)
        if self.busy.get(st, p.id) != p.id: return self.emit(dict(k="note", t="Somebody is already using it."), p.id)
        self.busy[st] = p.id; p.station = st; self.emit(dict(k="enter", p=p.id, s=st))

    def on_exit(self, p, m):
        if p.station: self.busy.pop(p.station, None); p.station = None; self.emit(dict(k="exit_st", p=p.id))

    def on_arm(self, p, m):
        """Claw position, passed on so that everybody sees the arm move."""
        if p.station == "arm": self.emit(dict(k="arm", p=p.id, a=[round(num(v, -9, 40), 2) for v in m["a"][:5]]))

    def on_specimen(self, p, m):
        i = int(m["i"]); s = self.spec.get(i)
        if p.station != "arm" or not s: return
        del self.spec[i]; self.emit(dict(k="spec", spec=self.spec))
        if m.get("ok"):
            self.add_item("jar", s["k"], 1.45, 15.2); self.emit(dict(k="note", t=f"{S.SPECIMENS[s['k']][0]} is in the sample lock."))
            if s["k"] == "egg": self.m.menace += 45; self.emit(dict(k="egg"))
        else: self.emit(dict(k="note", t="The sample broke apart."), p.id)

    def on_core(self, p, m):
        if p.station == "drill": self.drill_n += 1; self.add_item("core", "core", 1.95, 10.0); self.noise(2.4, 9.9, 9)

    def on_tape(self, p, m):
        c = self.contacts.get(int(m["i"]))
        if p.station != "sonar" or not c: return
        self.contacts.pop(int(m["i"])); self.add_item("tape", c["s"], -2.1, 2.9); self.found.append(c["s"])
        if c["s"] == "tenant": self.m.menace += 40; self.m.heat[S.LISTEN] += 60
        else: self.new_contact()
        self.emit(dict(k="contacts", c=self.contacts))

    def on_leakfix(self, p, m):
        i = int(m["i"])
        if self.ok(p) and i in self.leaks and math.hypot(S.LEAKS[i][0] - p.x, S.LEAKS[i][1] - p.y) < 2.9:
            self.leaks[i] = round(self.leaks[i] - S.LEAK_HIT, 2); self.worked[i] = self.time; self.noise(p.x, p.y, 6)
            if self.leaks[i] <= 0: del self.leaks[i]
            self.emit(dict(k="leak", i=i, s=self.leaks.get(i, 0))); self.env_t = 0

    def on_leakslip(self, p, m):
        """The wrench slipped, and the crack opens a little further."""
        i = int(m["i"])
        if self.ok(p) and i in self.leaks and math.hypot(S.LEAKS[i][0] - p.x, S.LEAKS[i][1] - p.y) < 2.9: self.widen(i, .1 if i < S.CRACKS else .2); self.noise(p.x, p.y, 8)

    def widen(self, i, d): self.leaks[i] = min(S.LEAK_MAX if i < S.CRACKS else S.WINDOW_FLOW, self.leaks[i] + d)

    def on_breaker(self, p, m):
        r = int(m["r"])
        if not self.ok(p) or not self.near(p, "breakers", 2) or not 0 <= r < 7: return
        if not self.breaker[r] and self.flood[r] > .45: return self.emit(dict(k="note", t=f"{S.ROOM_NAMES[r]} is under water. Pump it out first."), p.id)
        self.breaker[r] = not self.breaker[r]; self.emit(dict(k="breaker", r=r, o=self.breaker[r])); self.noise(p.x, p.y, 4); self.env_t = 0

    def on_use(self, p, m):
        st = m["s"]
        if not self.ok(p) or st not in S.STATIONS or not self.near(p, st, 2.1): return
        it = self.items.get(p.item) if p.item else None; on = self.powered(S.STATIONS[st][3]); say = lambda t: self.emit(dict(k="note", t=t), p.id)
        if st == "freezer":
            if not it or it["k"] not in ("jar", "core", "vial"): return say("Bring a specimen, a rock core or a water bottle." if S.has("sampler", self.night) else "Bring a specimen jar or a rock core.")
            d = S.CORE if it["k"] == "core" else (S.WATER if it["k"] == "vial" else S.SPECIMENS)[it["s"]]; self.bank(p, it, 0, d)
        elif st == "archive":
            if not it or it["k"] != "tape": return say("Bring a tape from the listening room.")
            self.bank(p, it, 1, S.SIGNALS[it["s"]])
        elif st == "scrubber":
            if it and it["k"] == "filter": self.take(p.item); p.item = None; self.filter = 100.0; self.scrub = True; say("New filter fitted.")
            elif self.filter <= 0: return say("The filter is dead. New ones are on the supply shelf in the lab.")
            else: self.scrub = not self.scrub
        elif st == "generator":
            if not self.gen and self.heat > 60: return say("Too hot to start. Let it cool.")
            self.gen = not self.gen; self.emit(dict(k="gen", o=self.gen)); self.noise(p.x, p.y, 9)
        elif st == "pump":
            if self.batt <= 0: return say("The ship battery is empty.")
            self.pump = not self.pump
        elif st == "pool":
            if not on and self.pool_t < .5: return say("The cover motor has no power.")
            if self.m.state == "cover": return say("It will not move. Something is holding it.")
            if self.busy.get("drill"): return say("The drill is down.")
            self.pool_t = 0.0 if self.pool_t > .5 else 1.0; self.emit(dict(k="pool", o=self.pool_t)); self.noise(*S.POOL[:2], 9)
        elif st == "board":
            if not on: return say("No power in this room.")
            self.floods = not self.floods
        elif st == "shock":
            if not on or self.batt < 20: return say("Not enough power.")
            if self.shock_cd > 0: return say(f"The capacitors are charging. {self.shock_cd:.0f} s")
            self.batt -= 20; self.shock_cd = 25.0; self.blackout = .7; hit = self.m.shock(); self.emit(dict(k="shock", hit=hit)); self.noise(p.x, p.y, 8)
        elif st == "ascend":
            if self.ascend is not None: return
            if self.got[0] < self.need[0] or self.got[1] < self.need[1]: return say("The company wants its samples first.")
            self.ascend = 40.0; self.emit(dict(k="ascend"))
        self.env_t = 0

    def bank(self, p, it, which, d):
        n = 2 if it.get("st") else 1; pay = int(d[1] * (1 + .12 * (self.night - 1)) * (1.5 if n > 1 else 1)); self.take(p.item); p.item = None; was = all(a >= b for a, b in zip(self.got, self.need))
        self.got[which] += n; self.pay += pay
        self.emit(dict(k="bank", w=which, n=d[0], pay=pay, note=d[2], p=p.id)); self.env_t = 0
        if not was and all(a >= b for a, b in zip(self.got, self.need)): self.emit(dict(k="quota"))

    # ------------------------------------------------------------------------------ time passes
    def step(self, dt):
        self.phase_t += dt
        if self.phase == "descent" and self.phase_t > 13.0:
            self.phase = "night"; self.phase_t = 0; self.end_in = None; self.emit(dict(k="night", env=self.env())); self.roster()
        if self.phase == "night": self.step_night(dt)

    def step_night(self, dt):
        self.time += dt; ps = [p for p in self.players.values() if p.alive]; n = len(ps); r = self.rng
        for i, t in enumerate(self.door_t):
            d = t - self.door[i]; self.door[i] += max(-dt / .5, min(dt / .5, d))
        self.pool += max(-dt / 3, min(dt / 3, self.pool_t - self.pool))
        self.blackout = max(0, self.blackout - dt); self.shock_cd = max(0, self.shock_cd - dt); self.arm_out = max(0, self.arm_out - dt)
        # power
        eng = self.breaker[S.ENGINE]
        use = .05 + .012 * sum(self.breaker) + (.05 if self.scrub and eng else 0) + (.10 if self.pump else 0) + (.04 if self.floods else 0)
        use += sum({"arm": .07, "drill": .11, "sonar": .05, "sampler": .05, "scope": .02}.get(k, 0) for k in self.busy)
        if self.gen:
            self.heat += dt * 1.05; self.batt += dt * .62
            if self.heat >= 100 or self.flood[S.ENGINE] > .8: self.gen = False; self.emit(dict(k="gen", o=False, trip=True))
            if r.random() < dt / 3: self.noise(-.8, -13.4, 13)
        else: self.heat = max(0, self.heat - dt * .9)
        was = self.batt; self.batt = min(self.cap, max(0, self.batt - use * dt))
        if was > 0 >= self.batt: self.emit(dict(k="dead_batt")); self.env_t = 0
        if self.batt <= 0: self.pump = False                    # it has its own line to the battery, so it also runs under water
        # air
        run = self.scrub and self.powered(S.ENGINE) and self.filter > 0
        if run:
            self.filter = max(0, self.filter - dt * .42)
            if self.filter == 0: self.emit(dict(k="filter_out"))
        self.o2 = max(0, min(100, self.o2 + dt * ((.30 if run else 0) - .13 - .04 * n)))
        # water
        weld = 1 - .12 * self.up.get("welds", 0); flow = .0105 * S.hard("flow", self.night) * weld
        for i, s in self.leaks.items():
            r_ = S.LEAKS[i][3]; self.flood[r_] += dt * flow * s * S.MEAN / S.AREA[r_]; self.hull -= dt * .013 * s
            if i < S.CRACKS: self.widen(i, dt * .0035 * weld)                                     # the water works on every crack
            elif self.time - self.worked.get(i, -99) > 5: self.widen(i, dt * .05)                 # and pushes everything out of a window that nobody is holding
        if self.hatch > 0:
            self.flood[S.CORRIDOR] = min(S.FLOOD_MAX, self.flood[S.CORRIDOR] + dt * flow * S.HATCH_FLOW * self.hatch * S.MEAN / S.AREA[S.CORRIDOR])
            hold = 0 if self.m.state == "lower" else sum(self.time - p.holding < .5 for p in ps)               # not while it hangs in the opening
            self.hatch = min(1.0, self.hatch + dt * (-hold / 7 * S.hard("wheel", self.night) / S.HARD["wheel"][0] if hold else .05))          # the sea pushes it open again
            if self.hatch <= 0: self.hatch = 0.0; self.emit(dict(k="hatchshut")); self.noise(*S.HATCH, 9); self.env_t = 0
        for i, d in enumerate(S.DOORS):                                                        # through every open door until it stands equally high on both sides
            a, b = d[3], d[4]; h = self.flood[a] - self.flood[b]
            if abs(h) < 1e-5: continue
            u, v = S.AREA[a], S.AREA[b]; q = min(S.spill(self.flood[a], self.flood[b], max(S.SEAM, self.door[i])) * dt, abs(h) * u * v / (u + v)) * (1 if h > 0 else -1)
            self.flood[a] -= q / u; self.flood[b] += q / v
        wet = sum(f * a for f, a in zip(self.flood, S.AREA)) / S.MEAN; pull = min(1, dt * .022 / wet) if self.pump and wet > 0 else 0      # one pump for the whole boat
        for i in range(7):
            self.flood[i] = max(0, min(S.FLOOD_MAX, self.flood[i] * (1 - pull)))
            if self.pump and self.flood[i] < .004: self.flood[i] = 0.0
            if self.flood[i] > .5 and self.breaker[i]: self.trip(i)
        if self.hull <= 0:
            self.emit(dict(k="implode"))
            for p in ps: self.kill(p, "sea")
            self.end_in = 5.0; self.hull = .01
        # crew
        for p in ps:
            if self.o2 < 12: self.drain(p, dt * 1.6, "air")
            deep = self.flood[min(6, S.room_at(p.x, p.y))]
            if deep > S.SWIM + .05: self.drain(p, dt * (9 if deep > 1.95 else 3), "water")         # cold at first, then there is no air left under the ceiling
            d = math.hypot(p.x - p.lx, p.y - p.ly); p.lx, p.ly = p.x, p.y; p.moved = p.moved * (1 - min(1, dt * 4)) + d / dt * min(1, dt * 4)
            p.step -= dt
            if p.step < 0 and p.moved > .5 and p.hide is None:
                p.step = .4; wet = self.flood[min(6, S.room_at(p.x, p.y))] > .06
                self.noise(p.x, p.y, (9.0 if p.moved > 2.7 else 1.2 if p.crouch else 4.2) + (1.5 if wet else 0), p)
            if p.station: self.noise(p.x, p.y, {"drill": 10, "arm": 5, "sonar": 2, "sampler": 3, "scope": 1}[p.station] * (1 if r.random() < dt * 1.2 else 0) or .01, p)
        # flares
        for f in self.flares: f["t"] -= dt; self.m.flare(f["x"], f["y"])
        for f in self.flares:
            if S.room_at(f["x"], f["y"]) in self.gas and f["t"] < 19.2: self.blast(S.room_at(f["x"], f["y"]))
        self.flares = [f for f in self.flares if f["t"] > 0]
        for f in self.lures:
            f["t"] -= dt; f["n"] -= dt
            if f["n"] <= 0: f["n"] = .7; self.noise(f["x"], f["y"], 17); self.m.menace += .5
            if self.m.inside and self.m.state in ("prowl", "investigate", "search") and math.hypot(self.m.x - f["x"], self.m.y - f["y"]) < .9 and f["t"] < 11.5: f["t"] = 0; self.emit(dict(k="luredead", x=f["x"], y=f["y"]))
        self.lures = [f for f in self.lures if f["t"] > 0]
        self.water_cd = max(0, self.water_cd - dt); self.step_cave(dt, ps, run)
        # the cave
        self.spec_t += dt
        if self.spec_t > 45 and len(self.spec) < 6: self.spec_t = 0; self.new_spec(); self.emit(dict(k="spec", spec=self.spec))
        for c in self.contacts.values(): c["b"] = (c["b"] + c["d"] * dt * min(.4, .10 + .03 * self.night)) % 360
        ten = [k for k, c in self.contacts.items() if c["s"] == "tenant"]
        if self.m.state == "out" and self.time > 100 and (self.night >= 2 or self.time > 240):
            if ten: self.contacts[ten[0]]["b"] = bearing(self.m.x, self.m.y - 3) % 360
            elif "tenant" not in self.found: self.contacts[self.next_contact] = dict(s="tenant", b=0, f=r.uniform(.05, .2), d=0); self.next_contact += 1; self.emit(dict(k="contacts", c=self.contacts))
        elif ten: del self.contacts[ten[0]]; self.emit(dict(k="contacts", c=self.contacts))
        # the boat is old
        self.event_t -= dt
        if self.event_t < 0:
            self.event_t = r.uniform(83, 143) * S.hard("wear", self.night)
            k = r.choice(["trip", "steam", "groan"])
            if k == "trip": self.trip(r.randrange(7))
            else: self.emit(dict(k=k, r=r.randrange(7)))
        self.leak_t -= dt
        if self.leak_t < 0:
            self.leak_t = self.next_leak(); c = [i for i in range(S.CRACKS) if i not in self.leaks]
            if c: self.open_leak(r.choice(c), r.uniform(.5, 1.0))
        self.m.step(dt)
        if self.ascend is not None:
            self.ascend -= dt
            if self.ascend <= 0: return self.finish(True, "early")
        if self.end_in is not None:
            self.end_in -= dt
            if self.end_in <= 0: return self.finish(False, "crew" if self.hull > 1 else "hull")
        elif self.time >= S.NIGHT_LEN: self.finish(self.got[0] >= self.need[0] and self.got[1] >= self.need[1], "clock")

    def step_cave(self, dt, ps, run):
        """What makes this cave different from the others."""
        r = self.rng; self.cave_t -= dt
        if self.cave == "current" and self.cave_t < 0: self.cave_t = r.uniform(45, 75); self.emit(dict(k="current", d=r.choice((-1, 1)), t=12))
        if self.cave == "gas" and self.cave_t < 0:
            self.cave_t = r.uniform(50, 75); q = [i for i in range(6) if i not in self.gas]
            if len(self.gas) < 2: i = r.choice(q); self.gas[i] = 45.0; self.emit(dict(k="gas", r=i)); self.env_t = 0
        if self.cave == "eggs": self.m.menace += dt * .5 * sum(i["k"] == "jar" and i["s"] == "egg" for i in self.items.values())
        for i in list(self.gas):
            self.gas[i] -= dt * (1.5 if run else 1)
            if self.gas[i] <= 0: del self.gas[i]; self.env_t = 0
        for p in ps:
            was = p.gas; p.gas = p.gas + dt if S.room_at(p.x, p.y) in self.gas else max(0, p.gas - dt * 1.5)
            if p.gas > 6:
                self.drain(p, dt * 2.5, "gas")
                if int(p.gas / 2.5) != int(was / 2.5): self.emit(dict(k="cough", p=p.id)); self.noise(p.x, p.y, 7, p)

    def finish(self, won, why):
        if self.phase != "night": return
        alive = [p.name for p in self.players.values() if p.alive]; bonus = 0; total = 0
        if won: bonus = 80 + 30 * self.night + 25 * len(alive); total = self.pay + bonus; self.money += total
        self.result = dict(won=won, why=why, night=self.night, pay=self.pay, bonus=bonus, total=total, got=self.got, need=self.need, alive=alive,
                           dead=[p.name for p in self.players.values() if not p.alive], hull=round(self.hull), found=self.found)
        if won: self.kits[self.night] = [self.money - total, dict(self.up)]; self.night += 1; self.top = max(self.top, self.night)          # what was earned goes along to the next night, not back to this one
        self.phase = "result"; self.phase_t = 0; self.save(); self.emit(dict(k="result", r=self.result))
        for p in self.players.values(): p.alive = True; p.held = False; p.hide = p.item = p.station = None
        self.busy = {}; self.roster()

    # ------------------------------------------------------------------------------ what clients are told
    def env(self):
        return dict(t=round(self.time, 1), b=round(self.batt, 1), cap=self.cap, g=self.gen, ht=round(self.heat), br=[int(v) for v in self.breaker], o2=round(self.o2, 1), fi=round(self.filter),
                    sc=self.scrub, pu=self.pump, fl=self.floods, hu=round(self.hull, 1), w=[round(v, 3) for v in self.flood], got=self.got, need=self.need, pay=self.pay,
                    st=self.stock, sh=round(self.shock_cd), asc=None if self.ascend is None else round(self.ascend, 1), busy=self.busy, ao=self.arm_out > 0,
                    cb={k: round(c["b"], 1) for k, c in self.contacts.items()}, inn=self.m.inside, bo=self.blackout > 0, wd=self.wedge, lk={i: round(s, 2) for i, s in self.leaks.items()}, gas=list(self.gas), wc=round(self.water_cd),
                    bw=self.broken, cr=[self.m.ph, self.m.blows] if self.m.state == "window" else None, blk=self.m.wet, hw=round(self.m.turn, 2), ho=round(self.hatch, 2))

    def snap(self):
        db = 0
        for i, t in enumerate(self.door_t): db |= (t > .5) << i
        return dict(k="n", t=round(self.time, 3), d=db, po=round(self.pool, 2), m=self.m.net(),
                    p=[[p.id, round(p.x, 2), round(p.y, 2), round(p.h, 1), round(p.p, 1), p.crouch | p.light << 1 | p.breath << 2 | p.held << 3 | p.alive << 4 | bool(p.station) << 5,
                        round(p.hp), -1 if p.hide is None else p.hide, p.flares, p.bandages, p.item or 0, p.lures | p.wedges << 1] for p in self.players.values()])
