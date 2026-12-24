# Ballast 1.6.0
"""The Tenant. Runs only on the host. It lives outside, comes in, learns, and leaves when it is hurt or bored."""
import math
import random

from . import shared as S

# what the body is doing; clients animate from this
HIDDEN, PORTHOLE, CLIMB, LOOK, WALK, CHASE, BASH, SWIPE, KILL, DROP, SHIELD, FLEE, SEARCH, CLING, EXIT_POOL, EXIT_VENT, VENTARM, GRAB, CREEP, SCREAM, WINDOW, THROUGH, RISE, LOWER = range(24)
SEA = (PORTHOLE, WINDOW)                                     # it is still on the other side of the hull


def turn(a, b, step):
    d = (b - a + 180) % 360 - 180
    return a + max(-step, min(step, d))


def bearing(dx, dy): return math.degrees(math.atan2(-dx, dy))       # 0 = +y (bow), like Panda3D headings


class Monster:
    def __init__(self, w):
        self.w = w
        self.r = random.Random(w.rng.random())
        n = w.night
        self.inside = False
        self.mode = HIDDEN; self.t = 0.0
        self.x, self.y, self.z, self.h = 0.0, 30.0, 0.0, 180.0
        self.state = "out"
        self.menace = 0.0
        self.nerve = 2 + (n >= 6) + (n >= 10)                        # how many flares it takes to drive it out
        self.quiet = S.hard("quiet", n)                             # how long it leaves the crew alone at first
        self.next_act = self.quiet + self.r.uniform(4, 14)
        self.target = None; self.seen = None; self.lost = 0.0
        self.path = []; self.replan = 0.0; self.goal = None; self.speed = 0.0
        self.burn = 0.0; self.rage = 0.0; self.lit = 0.0; self.cool = 0.0; self.scares = 0
        self.stay = 0.0; self.hits = 0; self.look_t = 0.0; self.info = 0
        self.heat = [0.0] * 8                                       # where the crew spends its time
        self.hide_use = [0] * len(S.HIDES)                          # it remembers favourite hiding places
        self.saw = {}                                               # who it watched getting into which hiding place
        self.spots = None; self.at = None                           # where it wants to look, and how long it has been standing in front of it
        self.checked = {}; self.drip = 0.0; self.told = 0.0
        self.entry = None; self.swim = 0.0
        self.visits = 0; self.faked = False
        self.ph = 0; self.blows = 0; self.glare = 0.0                # at a window
        self.wet = -1                                               # the flooded room it is coming up in
        self.turn = 0.0                                             # how far the hatch is unscrewed

    # ------------------------------------------------------------------------------ helpers
    def set(self, mode, state=None):
        if mode != self.mode: self.mode, self.t = mode, 0.0
        if state: self.state = state; self.t = 0.0; self.at = None

    def alive(self): return [p for p in self.w.players.values() if p.alive and p.ready]
    def dist(self, p): return math.hypot(p.x - self.x, p.y - self.y)
    def room(self): return S.room_at(self.x, self.y)
    def ev(self, k, **a): self.w.emit(dict(k=k, **a))
    def hard(self, what): return S.hard(what, self.w.night)

    def can_see(self, p):
        if p.hide is not None: return False
        d = self.dist(p)
        if d > 14: return False
        fwd = bearing(p.x - self.x, p.y - self.y); off = abs((fwd - self.h + 180) % 360 - 180)
        lit = self.w.powered(S.room_at(p.x, p.y)) or p.light or self.w.flare_near(p.x, p.y, 4)
        rng = (13 if lit else 5.5) * (.55 if p.crouch else 1)
        if d > rng or (off > 75 and d > 1.6): return False
        return S.sees(self.x, self.y, p.x, p.y, self.w.door)

    def witness(self, p, i):
        """Somebody hides. Only if it is looking at them right now does it know where."""
        if self.inside and self.can_see(p): self.saw[p.id] = i
        else: self.saw.pop(p.id, None)

    def watched(self):
        """Is somebody looking straight at it?"""
        for p in self.alive():
            if self.dist(p) < 11 and abs((bearing(self.x - p.x, self.y - p.y) - p.h + 180) % 360 - 180) < 32 and S.sees(p.x, p.y, self.x, self.y, self.w.door): return p
        return None

    def go(self, x, y, speed, dt):
        """Walks the shortest path. Returns 'there', 'door' (something shut in the way) or None."""
        self.replan -= dt
        if self.replan <= 0 or self.goal is None or (self.replan < .3 and math.hypot(self.goal[0] - x, self.goal[1] - y) > .5) or not self.path:
            self.goal = (x, y); self.replan = .35 if speed > 2 else .9
            self.path, _ = S.path(self.x, self.y, x, y, self.w.door, pool_open=self.w.pool > .5)
        if not self.path: return "there"
        k = min(range(len(self.path)), key=lambda i: (self.path[i][0] - self.x) ** 2 + (self.path[i][1] - self.y) ** 2)
        for q in self.path[k:k + 4]:
            if q[2] is not None and self.w.door[q[2]] < .6:
                d = S.DOORS[q[2]]
                if math.hypot(d[0] - self.x, d[1] - self.y) < 1.0: self.block = q[2]; self.speed = 0; return "door"
        tx, ty, _ = self.path[min(k + 3, len(self.path) - 1)]
        dx, dy = tx - self.x, ty - self.y; d = math.hypot(dx, dy)
        if k >= len(self.path) - 2 and d < .3: self.speed = 0; return "there"
        self.h = turn(self.h, bearing(dx, dy), dt * (420 if speed > 2 else 200))
        flood = self.w.flood[self.room()] if self.room() < 7 else 0
        self.speed += (speed * (1 + min(.25, flood * .4)) - self.speed) * min(1, dt * 5)
        m = min(d, self.speed * dt)
        if d > 1e-6: self.x += dx / d * m; self.y += dy / d * m
        return None

    # ------------------------------------------------------------------------------ what it notices
    def hear(self, x, y, loud, who=None):
        self.menace += loud * .012
        if not self.inside or self.state not in ("prowl", "investigate", "search", "cling"): return
        rt, shut = S.room_route(self.room(), S.room_at(x, y), self.w.door)
        d = math.hypot(x - self.x, y - self.y) + 3.2 * shut
        if d > loud: return
        j = d * .12
        self.noise = (x + self.r.uniform(-j, j), y + self.r.uniform(-j, j))
        if self.state != "cling": self.set(WALK, "investigate"); self.path = []
        elif d < 2: self.pounce(who)

    def light(self, dt):
        lit = False
        for p in self.alive():
            if not p.light or p.hide is not None: continue
            d = self.dist(p)
            if d < 8.5 and abs((bearing(self.x - p.x, self.y - p.y) - p.h + 180) % 360 - 180) < 13 and S.sees(p.x, p.y, self.x, self.y, self.w.door): lit = True
        self.lit = min(1, self.lit + dt * 3) if lit else max(0, self.lit - dt * 2)
        if self.rage > 0: self.rage -= dt; return
        if lit and self.state in ("chase", "creep"):
            self.burn += dt
            if self.burn > self.hard("dazzle"):
                self.burn = 0; self.rage = 12; self.ev("scream", n=self.r.randint(1, 3)); self.set(SCREAM, "scream"); self.after = "chase"
        else: self.burn = max(0, self.burn - dt * .5)

    def flare(self, x, y):
        if not self.inside or self.state in ("kill", "climb", "exit", "drop", "goaway", "through", "rise", "lower"): return
        if math.hypot(x - self.x, y - self.y) < 4.5 and S.sees(self.x, self.y, x, y, self.w.door) and self.state != "flee":
            if self.state == "grab": self.release()
            self.scares += 1; self.ev("hiss", x=self.x, y=self.y); self.target = None
            far = max(range(7), key=lambda r: math.hypot((S.ROOMS[r][0] + S.ROOMS[r][2]) / 2 - x, (S.ROOMS[r][1] + S.ROOMS[r][3]) / 2 - y) + self.r.random() * 4)
            r = S.ROOMS[far]; self.away = ((r[0] + r[2]) / 2 + .6, (r[1] + r[3]) / 2 + 1.6); self.path = []
            self.set(FLEE, "flee")
            if self.scares >= self.nerve: self.leave()

    def shock(self):
        """Current through the hull. Works while it is touching the outside, the cover or the ducts."""
        if self.state in ("out", "cover", "vents", "ventarm", "porthole", "climb", "window", "seep", "hatch", "letgo"):
            near = self.state != "out" or self.menace > 40; self.wet = -1; self.turn = 0.0
            self.set(HIDDEN, "out"); self.inside = False; self.z = 0; self.menace = 0 if near else self.menace * .5
            self.next_act = self.r.uniform(28, 45) if near else self.next_act
            if near: self.ev("scream", n=self.r.randint(1, 3), far=1)
            return near
        return False

    # ------------------------------------------------------------------------------ main step
    def step(self, dt):
        self.t += dt; self.cool -= dt
        for p in self.alive():
            r = S.room_at(p.x, p.y)
            if r < 7: self.heat[r] += dt
        if self.w.time > self.quiet: self.menace += dt * self.hard("anger") * (.60 + .22 * (len(self.alive()) - 1))
        if self.w.ascend is not None: self.menace = max(self.menace, 100)
        if self.inside:
            self.light(dt); self.stay += dt
        getattr(self, "s_" + self.state)(dt)
        if self.inside and self.state not in ("kill", "grab", "exit"):
            self.info += dt

    # -- outside
    def s_out(self, dt):
        self.mode = HIDDEN; self.inside = False
        self.swim += dt * .12; a = self.swim
        self.x, self.y = 6 * math.cos(a), 1 + 15 * math.sin(a * .7)         # only the sonar and the hydrophone know
        self.next_act -= dt
        need = self.hard("need")
        if self.next_act > 0: return
        self.next_act = self.r.uniform(9, 17) * self.hard("pause")
        if self.menace > need and self.w.time > self.quiet: return self.enter()
        n = self.w.night; acts = [("knock", 4), ("scrape", 3), ("porthole", 4)]
        if self.w.time > self.quiet + 25: acts += [("ram", 1.4 + .3 * n)]
        if n >= 2: acts += [("breaker", 1.6)]
        if n >= 3: acts += [("mimic", 2.4)]
        if "arm" in self.w.busy: acts += [("arm", 4 if n > 1 else 2)]
        k = self.r.choices([a for a, _ in acts], [b for _, b in acts])[0]
        ps = self.alive(); near = self.r.choice(ps) if ps else None
        ny = (near.y if near else 0) + self.r.uniform(-3, 3); side = self.r.choice((-3.5, 3.5))
        if k == "knock": self.ev("knock", x=side, y=ny, n=self.r.randint(1, 3 if n < 3 else 5))
        elif k == "scrape": self.ev("scrape", x=side, y=ny, x2=side, y2=ny + self.r.choice((-6, 6)))
        elif k == "porthole":
            rooms = {S.room_at(p.x, p.y) for p in ps}
            c = [i for i, q in enumerate(S.PORTHOLES) if q[3] in rooms] or list(range(len(S.PORTHOLES)))
            i = self.r.choice(c); q = S.PORTHOLES[i]
            self.x, self.y, self.z, self.h = q[0] * 4.35, q[1], q[2], 90 * q[0]
            self.set(PORTHOLE, "porthole"); self.ph = i; self.ev("porthole", i=i)
        elif k == "ram": self.ram(ny, side)
        elif k == "breaker":
            on = [r for r in range(7) if self.w.breaker[r]]
            if on: r = self.r.choice(on); self.w.trip(r); self.ev("knock", x=side, y=(S.ROOMS[r][1] + S.ROOMS[r][3]) / 2, n=1)
        elif k == "mimic": self.mimic()
        elif k == "arm": self.w.arm_attack()

    def ram(self, y, side):
        self.w.hull = max(0, self.w.hull - self.hard("ram")); self.ev("ram", x=side, y=y)
        for _ in range(1 + (self.r.random() < self.hard("ram2"))):
            c = [i for i in range(S.CRACKS) if i not in self.w.leaks]
            if c: self.w.open_leak(min(c, key=lambda i: math.hypot(S.LEAKS[i][0] - side, S.LEAKS[i][1] - y) + self.r.random() * 3), self.r.uniform(.6, 1.2))

    def mimic(self):
        r = self.r.randrange(6); room = S.ROOM_NAMES[r]
        names = [p.name for p in self.w.players.values()]
        who = self.r.choice(names) if len(names) > 1 else "Surface"
        t = self.r.choice(["come to the {r}", "i need help in the {r}", "{r}. now. please", "there is something you should see in the {r}", "is anyone there? i am in the {r}",
                           "i am in the {r}. i am {n}. come", "open the moon pool, i am outside", "it left. you can come out", "why did you leave me out here"]).format(r=room.lower(), n=who.lower())
        self.w.emit(dict(k="say", who=who, room=S.OUTSIDE, text=t)); self.lure = r; self.menace += 6

    def s_porthole(self, dt):
        q = S.PORTHOLES[self.ph]
        look = [p for p in self.alive() if S.room_at(p.x, p.y) == q[3] and math.hypot(p.x - q[0] * 3.2, p.y - q[1]) < 4
                and abs((bearing(q[0] * 3.5 - p.x, q[1] - p.y) - p.h + 180) % 360 - 180) < 35]
        if look: self.look_t += dt
        if self.t > 9 or self.look_t > 2.2:
            if self.look_t > 2.2 and self.r.random() < .6: self.ev("knock", x=q[0] * 3.5, y=q[1], n=1)
            self.look_t = 0; self.set(PORTHOLE, "letgo"); self.menace += 4

    def s_letgo(self, dt):
        """Pushes itself off the hull and sinks out of the light."""
        k = 1 if self.x > 0 else -1; self.x += k * dt * (.4 + 3 * self.t); self.z -= dt * 1.1 * self.t
        if self.t > 1.5: self.z = 0; self.set(HIDDEN, "out")

    # -- getting in
    def enter(self):
        n = self.w.night; self.visits += 1; self.scares = 0; self.stay = 0; self.checked = {}; self.rage = self.burn = 0
        # five ways in; the one it used last is less likely, and an open moon pool is still the easiest
        ways = dict(pool=8.0 if self.w.pool > .4 else 2.0); whole = [i for i in range(len(S.PORTHOLES)) if i not in self.w.broken]; wet = self.leaking() if n >= 3 else []
        if n >= 2 or self.visits == 2: ways["vent"] = 3.0
        if n >= 2 and whole: ways["window"] = 4.5
        if wet: ways["water"] = 5.0
        if n >= 4: ways["hatch"] = 8.0 if self.w.hatch > .3 else 3.5                              # an open hatch is an invitation
        if self.entry in ways: ways[self.entry] *= .3
        way = self.entry = self.r.choices(list(ways), list(ways.values()))[0]
        if n >= 4 and self.r.random() < .75:                                                    # the lights go out before it comes
            for r in {max(range(6), key=lambda i: self.heat[i] * self.r.uniform(.6, 1.4)), S.CORRIDOR}: self.w.trip(r)
        if way == "pool":
            self.x, self.y, self.z = S.POOL[0], S.POOL[1], -1.8
            if self.w.pool > .4: self.climb()
            else: self.set(HIDDEN, "cover"); self.cover = (self.r.uniform(11, 15) + 3 * self.w.up.get("bolts", 0)) * self.hard("door"); self.bang = .5
        elif way == "window":
            self.ph = max(whole, key=lambda i: (1 + self.heat[S.PORTHOLES[i][3]] / (1 + max(self.heat)) * 3) * self.r.random()); q = S.PORTHOLES[self.ph]
            self.x, self.y, self.z, self.h = q[0] * 4.35, q[1], q[2], 90 * q[0]; self.blows = 0; self.glare = 0.0; self.bang = 1.8; self.set(WINDOW, "window"); self.ev("window", i=self.ph)
        elif way == "water": self.wet = max(wet, key=lambda r: self.heat[r] * self.r.uniform(.5, 1.5)); self.set(HIDDEN, "seep"); self.ev("seep", r=self.wet)
        elif way == "hatch" and self.w.hatch > .3: self.come_down()
        elif way == "hatch": self.turn = .12; self.set(HIDDEN, "hatch"); self.ev("hatch")
        else:
            self.set(HIDDEN, "vents"); self.duct = [self.r.randrange(len(S.VENTS)) for _ in range(self.r.randint(2, 4))]
            c = sorted(range(len(S.VENTS)), key=lambda i: -self.heat[S.VENTS[i][2]] * self.r.uniform(.5, 1.5))
            self.duct.append(c[0]); self.bang = 1.0; self.ev("ventopen")
            if self.w.up.get("trap"): self.ev("ventalarm")

    def leaking(self, deep=.08): return [r for r in range(6) if self.w.flood[r] > deep and any(S.LEAKS[i][3] == r for i in self.w.leaks)]

    def driven(self, way):
        """The crew kept it out. It is back before long, but somewhere else."""
        self.ev("driven", w=way, i=self.ph, r=self.wet); self.wet = -1; self.turn = 0.0; self.inside = False; self.menace *= .8; self.next_act = self.r.uniform(6, 13) * self.hard("pause")
        if way == "window": self.set(PORTHOLE, "letgo")
        else: self.set(HIDDEN, "out"); self.z = 0

    def s_window(self, dt):
        """Hammers on the glass. A flashlight held on it drives it off."""
        q = S.PORTHOLES[self.ph]; self.bang -= dt
        lit = any(p.light and p.hide is None and S.room_at(p.x, p.y) == q[3] and math.hypot(p.x - q[0] * 3.3, p.y - q[1]) < 5.5 and abs((bearing(q[0] * 3.5 - p.x, q[1] - p.y) - p.h + 180) % 360 - 180) < 16 for p in self.alive())
        self.glare = self.glare + dt if lit else max(0.0, self.glare - dt * .5)
        if self.glare > self.hard("glare"): return self.driven("window")
        if self.bang < 0:
            self.blows += 1; self.bang = self.hard("blow"); self.ev("winhit", i=self.ph, n=self.blows); self.w.env_t = 0
            if self.blows >= S.WINDOW_BLOWS:
                self.w.broken.append(self.ph); self.ev("winbreak", i=self.ph); self.w.open_leak(S.CRACKS + self.ph, S.WINDOW_FLOW); self.w.noise(q[0] * 3, q[1], 14)
                self.inside = True; self.x, self.z = q[0] * 5.2, 0; self.set(THROUGH, "through")

    def s_through(self, dt):
        """Folds itself through a hole that is much too small for it."""
        q = S.PORTHOLES[self.ph]; k = min(1, max(0, self.t / 3.4)); self.x = q[0] * (5.2 - 3.0 * k * k * (3 - 2 * k)); self.y = q[1]
        if self.t > 4.4: self.begin()

    def s_seep(self, dt):
        """The water of a flooded room turns black first."""
        if self.wet not in self.leaking(.035): return self.driven("water")
        if self.t > 8 * self.hard("door"):
            x0, y0, x1, y1, _ = S.ROOMS[self.wet]; ps = self.alive(); best = None
            for _ in range(14):                                                                        # not on top of somebody, but not far from them either
                i, j = S.free_cell(self.r.uniform(x0 + .5, x1 - .5), self.r.uniform(y0 + .5, y1 - .5), True); x, y = S.X0 + i * S.CELL, S.Y0 + j * S.CELL; d = min((math.hypot(p.x - x, p.y - y) for p in ps), default=9); v = abs(d - 2.6) + (9 if d < 1.2 else 0)
                if S.room_at(x, y) == self.wet and (best is None or v < best[0]): best = v, x, y
            if best is None: return self.driven("water")
            self.x, self.y = best[1:]; self.z = -2.2; self.wet = -1; self.inside = True; n = min(ps, key=self.dist, default=None); self.h = bearing(n.x - self.x, n.y - self.y) if n else 0; self.set(RISE, "rise"); self.ev("rise", x=self.x, y=self.y)

    def s_rise(self, dt):
        k = min(1, max(0, (self.t - .3) / 3.2)); self.z = -2.2 * (1 - k * k * (3 - 2 * k))
        if self.t > 4.2: self.z = 0; self.begin()

    def s_hatch(self, dt):
        """Unscrews the hatch from outside. Everybody who holds the wheel turns it back."""
        hold = [p for p in self.alive() if self.w.time - p.holding < .5]
        self.turn += dt * (1 / (self.hard("wheel") + 3 * self.w.up.get("bolts", 0)) - len(hold) / 8.5)
        if self.turn <= 0: return self.driven("hatch")
        if self.turn >= 1: self.come_down()

    def come_down(self):
        """The sea comes in behind it, and nobody shuts the hatch but the crew."""
        self.inside = True; self.x, self.y, self.z, self.h = *S.HATCH, 0, 180.0; self.set(LOWER, "lower"); self.ev("hatchopen"); self.w.hatch = 1.0; self.w.env_t = 0
        for p in self.alive():
            if self.dist(p) < .9 and p.hide is None: self.w.hurt(p, 30, "claw", self.x, self.y)

    def s_lower(self, dt):
        if self.t > 4.3: self.turn = 0.0; self.begin()

    def s_cover(self, dt):
        self.cover -= dt; self.bang -= dt
        if self.w.pool > .4: return self.climb()
        if self.bang < 0: self.bang = self.r.uniform(1.0, 2.1); self.ev("coverbang", left=round(self.cover, 1))
        if self.cover <= 0: self.w.pool_t = 1.0; self.w.pool = max(self.w.pool, .6); self.ev("coverbreak"); self.climb()

    def climb(self):
        self.inside = True; self.z = -1.8; self.h = 180.0; self.set(CLIMB, "climb"); self.ev("climb")

    def s_climb(self, dt):
        self.z = -1.8 + 1.8 * min(1, max(0, (self.t - .6) / 2.6))
        if self.t > 1.6: self.y = S.POOL[1] - 1.35 * min(1, (self.t - 1.6) / 2.0)
        if self.t > 3.9: self.z = 0; self.begin()

    def s_vents(self, dt):
        self.bang -= dt
        if self.bang < 0:
            self.bang = self.r.uniform(1.6, 3.2)
            if len(self.duct) > 1:
                v = S.VENTS[self.duct.pop(0)]; self.x, self.y = v[0], v[1]; self.ev("duct", x=v[0], y=v[1]); return
            v = S.VENTS[self.duct[0]]; self.x, self.y = v[0], v[1]
            under = [p for p in self.alive() if math.hypot(p.x - v[0], p.y - v[1]) < .8 and p.hide is None]
            if under and self.w.night >= 2:
                p = under[0]; self.set(VENTARM, "ventarm"); self.target = p; self.ev("ventarm", x=v[0], y=v[1], p=p.id); self.w.hurt(p, 35, "vent"); return
            self.inside = True; self.set(DROP, "drop"); self.h = self.r.uniform(0, 360); self.ev("drop", x=v[0], y=v[1])

    def s_ventarm(self, dt):
        if self.t > 2.4: self.set(HIDDEN, "vents"); self.duct = [self.r.randrange(len(S.VENTS))]; self.bang = 3

    def s_drop(self, dt):
        self.z = 1.4 * max(0, 1 - self.t / .7) ** 2
        if self.t > 2.0:
            self.z = 0
            if self.w.night >= 2 and self.r.random() < .28: return self.cling()
            self.begin()

    def begin(self):
        self.set(LOOK, "prowl"); self.path = []; self.goal = None; self.wait = 1.4; self.dest = None

    # -- the hunt
    def notice(self):
        c = [p for p in self.alive() if self.can_see(p)]
        return min(c, key=self.dist) if c else None

    def s_prowl(self, dt):
        p = self.notice()
        if p: return self.found(p)
        if self.stay > 52 + 9 * self.w.night and self.w.ascend is None: return self.leave()
        if self.wait > 0:
            self.wait -= dt; self.speed = 0; self.mode = LOOK
            if self.wait <= 0: self.path = []; self.dest = self.pick()
            return
        if self.dest is None: self.dest = self.pick()
        self.mode = WALK
        r = self.go(*self.dest, self.hard("prowl"), dt)
        if r == "door": return self.bash("prowl")
        if r == "there":
            self.set(LOOK); self.wait = self.r.uniform(1.6, 3.6); self.dest = None
            if self.w.night >= 5 and self.room() == S.ENGINE and self.r.random() < .6 and (self.w.gen or self.w.scrub):
                if self.w.gen: self.w.gen = False; self.w.heat = max(self.w.heat, 65)
                else: self.w.scrub = False
                self.ev("sabotage", x=self.x, y=self.y); self.w.env_t = 0
            if self.w.night >= 2 and self.r.random() < .12: self.cling()

    def pick(self):
        w = [1 + self.heat[i] / (1 + max(self.heat)) * 5 + (3 if i == S.ENGINE and self.w.gen else 0) for i in range(7)]
        w[min(6, self.room())] *= .15
        if hasattr(self, "lure"): w[self.lure] += 12; del self.lure
        i = self.r.choices(range(7), w)[0]; x0, y0, x1, y1, _ = S.ROOMS[i]
        c = S.free_cell(self.r.uniform(x0 + .5, x1 - .5), self.r.uniform(y0 + .5, y1 - .5))
        return S.X0 + c[0] * S.CELL, S.Y0 + c[1] * S.CELL

    def s_investigate(self, dt):
        p = self.notice()
        if p: return self.found(p)
        self.mode = WALK; r = self.go(*self.noise, 2.0, dt)
        if r == "door": return self.bash("investigate")
        if r == "there" or self.t > 14: self.set(SEARCH, "search"); self.spots = None

    def found(self, p):
        self.target = p; self.seen = (p.x, p.y); self.lost = 0; self.path = []
        if self.w.night >= 2 and self.dist(p) > 4 and self.watched() is not p and self.r.random() < .5: return self.set(CREEP, "creep")
        self.set(SCREAM, "scream"); self.after = "chase"; self.ev("scream", n=self.r.randint(1, 3), p=p.id)

    def s_scream(self, dt):
        self.speed = 0
        if self.target: self.h = turn(self.h, bearing(self.target.x - self.x, self.target.y - self.y), dt * 300)
        if self.t > .95: self.set(CHASE, self.after); self.path = []

    def s_creep(self, dt):
        """Walks up behind somebody, and stands perfectly still when they turn around."""
        p = self.target
        if not p or not p.alive or not self.can_see(p): self.set(WALK, "investigate"); self.noise = self.seen; return
        self.seen = (p.x, p.y); w = self.watched()
        if w: self.speed = 0; self.lost += dt; self.mode = LOOK
        else: self.mode = CREEP; self.go(p.x, p.y, 1.5, dt)
        if self.lost > 2.2 or self.dist(p) < 1.9: self.lost = 0; self.set(SCREAM, "scream"); self.after = "chase"; self.ev("scream", n=self.r.randint(1, 3), p=p.id)

    def s_chase(self, dt):
        p = self.target
        if p and p.alive and self.can_see(p): self.seen = (p.x, p.y); self.lost = 0
        else:
            q = self.notice()
            if q: self.target = p = q; self.seen = (q.x, q.y); self.lost = 0
            else: self.lost += dt
        if p and p.alive and p.hide is None and self.lost < 1.1: self.seen = (p.x, p.y)       # it guesses which way you ran
        slow = .5 if self.lit > .3 and self.rage <= 0 else 1.0
        self.mode = SHIELD if slow < 1 else CHASE
        sp = (self.hard("chase") + .05 * min(3, len(self.w.players) - 1)) * slow * (1.1 if self.rage > 0 else 1)
        if p and p.alive and self.lost < .4:
            d = self.dist(p)
            if d < 1.35 and self.cool <= 0 and p.hide is None: return self.strike(p)
        if self.seen is None: return self.begin()
        r = self.go(*self.seen, sp, dt)
        if r == "door": return self.bash("chase")
        if (r == "there" and self.lost > .3) or self.lost > 9:
            if p and p.hide is not None and self.lost < 6 and self.saw.get(p.id) == p.hide: self.spots = [p.hide]          # it saw you get in
            else: self.spots = None
            self.set(SEARCH, "search")

    def strike(self, p):
        self.target = p
        if self.w.night >= 3 and self.r.random() < self.hard("grab"): return self.grab(p)
        self.set(SWIPE, "swipe"); self.did = False; self.ev("swipe")

    def s_swipe(self, dt):
        p = self.target; self.speed = 0
        if p: self.h = turn(self.h, bearing(p.x - self.x, p.y - self.y), dt * (260 if self.t < .4 else 40))
        if self.t > .42 and not self.did:
            self.did = True
            if p and p.alive and p.hide is None and self.dist(p) < 1.75:
                dmg = self.hard("claw")
                if p.hp <= dmg and (len(self.w.players) > 1 or p.hp < 40): return self.kill(p)
                dmg = min(dmg, p.hp - 1)
                self.w.hurt(p, dmg, "claw", self.x, self.y)
        if self.t > self.hard("recover"): self.cool = .5; self.set(CHASE, "chase"); self.path = []

    def grab(self, p):
        p.held = True; p.struggle = 0; self.set(GRAB, "grab"); self.ev("grab", p=p.id, need=self.pulls())

    def pulls(self): return math.ceil(self.hard("grip"))

    def release(self):
        if self.target: self.target.held = False; self.w.emit(dict(k="free", p=self.target.id))

    def s_grab(self, dt):
        p = self.target
        if not p or not p.alive: self.set(LOOK, "prowl"); self.wait = 1; self.dest = None; return
        if self.lit > .8 and self.rage <= 0 and len(self.alive()) > 1: p.struggle += dt * 6           # a friend's flashlight helps
        if p.struggle >= self.pulls():
            self.release(); self.w.hurt(p, 15, "claw", self.x, self.y); self.set(SHIELD, "stun"); return
        if self.t > 4.2: self.release(); self.kill(p)

    def s_stun(self, dt):
        self.speed = 0
        if self.t > 2.6: self.set(CHASE, "chase"); self.path = []

    def kill(self, p):
        self.target = p; self.h = bearing(p.x - self.x, p.y - self.y); self.set(KILL, "kill")
        self.w.kill(p, "creature"); self.ev("kill", p=p.id, x=self.x, y=self.y, h=self.h)

    def s_kill(self, dt):
        self.speed = 0
        if self.t > 4.4:
            self.target = None; self.stay += 25; self.set(LOOK, "prowl"); self.wait = 2.5; self.dest = None

    def bash(self, back):
        self.back = back; self.set(BASH, "bash"); self.need = (2.6 if back == "chase" else 4.6) * self.hard("door") * (1 + .45 * self.w.up.get("bolts", 0)) * (3 if self.block in self.w.wedge else 1); self.bang = 0.25

    def s_bash(self, dt):
        i = self.block; d = S.DOORS[i]; self.speed = 0
        self.h = turn(self.h, bearing(d[0] - self.x, d[1] - self.y), dt * 400)
        if self.w.door[i] > .6: self.path = []; self.set(CHASE if self.back == "chase" else WALK, self.back); return
        self.bang -= dt
        if self.bang < 0: self.bang = .85; self.ev("bash", d=i, n=self.r.randint(1, 4))
        if self.t > self.need: self.w.break_door(i); self.w.door[i] = max(self.w.door[i], .7); self.path = []; self.set(CHASE if self.back == "chase" else WALK, self.back)

    def s_search(self, dt):
        """Looks into the hiding places near the spot where it lost you."""
        p = self.notice()
        if p: return self.found(p)
        if self.spots is None:
            self.mode = LOOK; self.speed = 0
            if self.t < 1.6: return                                                # stands still and looks around the room first
            c = sorted((math.hypot(q[0] - self.x, q[1] - self.y), i) for i, q in enumerate(S.HIDES))
            self.spots = [i for d, i in c if d < 6 and self.r.random() < min(.95, .10 + self.hard("snoop") + .15 * self.hide_use[i]) and i not in self.checked][:2]
            self.mode = SEARCH
        if not self.spots:
            self.mode = LOOK; self.speed = 0
            for q in self.alive():                                             # breathing gives you away
                if q.hide is not None and self.dist(q) < 2.4 and not q.breath and self.r.random() < dt * self.hard("breath"): self.spots = [q.hide]; self.path = []; return
            if self.t > 5 + self.r.random() * 3: self.begin(); self.target = None
            return
        i = self.spots[0]; q = S.HIDES[i]; d = math.hypot(q[3][0] - self.x, q[3][1] - self.y)
        if d > .55 and self.at is None:
            self.mode = WALK; r = self.go(*q[3], 1.7, dt)
            if r == "door": return self.bash("search")
            if r == "there":
                if d < 1.1: self.at = 0.0
                else: self.spots.pop(0); self.path = []                             # no way to get there
            return
        self.at = (self.at or 0) + dt; self.mode = SEARCH; self.speed = 0
        self.h = turn(self.h, bearing(q[0] - self.x, q[1] - self.y), dt * 260)
        if self.at > 2.4:
            self.at = None; self.checked[i] = 1; self.spots.pop(0); self.t = 3; self.path = []
            v = [p for p in self.alive() if p.hide == i]
            if v:
                p = v[0]; self.hide_use[i] += 2
                if p.breath and self.r.random() < self.hard("miss"): self.ev("sniff", x=self.x, y=self.y); return
                self.w.unhide(p, forced=True); self.target = p; self.seen = (p.x, p.y); self.lost = 0; self.ev("lockeropen", i=i, p=p.id)
                if p.hp <= 55: self.kill(p)
                else: self.w.hurt(p, 55, "claw", self.x, self.y); self.set(SWIPE, "swipe"); self.did = True

    def s_flee(self, dt):
        self.mode = FLEE; r = self.go(*self.away, 3.9, dt)
        if r == "door": self.w.break_door(self.block); self.path = []
        elif r == "there" or self.t > 12:
            if getattr(self, "going", None): return
            self.begin(); self.wait = 5

    # -- hanging over a doorway in the dark, dripping
    def cling(self):
        r = self.room()
        if r > 6: return self.begin()
        self.z = S.ROOMS[r][4]; self.set(CLING, "cling"); self.drip = .5; self.speed = 0; self.target = None

    def s_cling(self, dt):
        self.drip -= dt
        if self.drip < 0: self.drip = self.r.uniform(.8, 1.7); self.ev("drip", x=self.x, y=self.y)
        near = [p for p in self.alive() if self.dist(p) < 1.25 and p.hide is None]
        if near: return self.pounce(near[0])
        if self.t > 26: self.z = 0; self.set(DROP, "drop"); self.ev("drop", x=self.x, y=self.y)

    def pounce(self, p):
        self.z = 0; p = p or (self.alive() or [None])[0]
        if p is None: return self.begin()
        self.target = p; self.ev("pounce", x=self.x, y=self.y, p=p.id); self.seen = (p.x, p.y)
        self.h = bearing(p.x - self.x, p.y - self.y); self.set(SWIPE, "swipe"); self.did = False

    # -- leaving
    def leave(self):
        c = [("pool", S.POOL[0], S.POOL[1] - S.POOL[2] - .5)] if self.w.pool > .4 else []
        c += [("vent", v[0], v[1]) for v in S.VENTS]
        k = min(c, key=lambda q: math.hypot(q[1] - self.x, q[2] - self.y) - (4 if q[0] == "pool" else 0))
        self.going = k; self.target = None; self.path = []; self.set(WALK, "goaway")

    def s_goaway(self, dt):
        p = self.notice() if self.scares < self.nerve else None
        if p and self.dist(p) < 5: self.going = None; return self.found(p)
        fast = self.scares >= self.nerve; self.mode = FLEE if fast else WALK
        r = self.go(self.going[1], self.going[2], 3.6 if fast else 1.5, dt)
        if r == "door": self.w.break_door(self.block); self.path = []
        elif r == "there": self.set(EXIT_POOL if self.going[0] == "pool" else EXIT_VENT, "exit"); self.h = 0; self.ev("exit", x=self.x, y=self.y, w=self.going[0])

    def s_exit(self, dt):
        pool = self.going[0] == "pool"
        if pool: self.z = -2.0 * min(1, max(0, self.t - .5) / 1.4); self.y += dt * .7 if self.t < 1.6 else 0
        else: self.z = 2.4 * min(1, max(0, self.t - .7) / 1.1)
        if self.t > 2.2:
            if self.w.night >= 6 and not self.faked and self.scares < self.nerve and self.r.random() < .45 and self.lurk(): return
            self.going = None; self.inside = False; self.set(HIDDEN, "out"); self.menace = 0; self.z = 0
            self.next_act = self.r.uniform(16, 28) * self.hard("pause"); self.ev("gone")

    def lurk(self):
        """It sounds as if it left. In truth it hangs from the ceiling of a room nobody is in."""
        ps = self.alive(); c = []
        for v in S.VENTS:
            if v[2] != S.CORRIDOR and all(S.room_at(p.x, p.y) != v[2] and math.hypot(p.x - v[0], p.y - v[1]) > 4 for p in ps): c.append(v)
        if not c: return False
        v = max(c, key=lambda v: self.heat[v[2]] * self.r.uniform(.6, 1.4)); self.faked = True; self.going = None; self.x, self.y = v[0], v[1]; self.stay = 0; self.path = []
        self.ev("gone"); self.cling(); return True

    def speared(self):
        """Hit by the harpoon, or caught in a gas explosion: it lets go and gets out."""
        if not self.inside or self.state in ("kill", "exit"): return
        if self.state == "grab": self.release()
        self.scares = self.nerve; self.rage = self.burn = 0; self.z = 0; self.ev("scream", n=self.r.randint(1, 3)); self.leave()

    def net(self):
        lx, ly = (self.target.x, self.target.y) if self.target else (0, 0)
        return [round(self.x, 2), round(self.y, 2), round(self.z, 2), round(self.h % 360, 1), self.mode, round(self.t, 2), round(self.speed, 2),
                self.target.id if self.target else -1, round(lx, 2), round(ly, 2), 1 if self.rage > 0 else 0]
