# Ballast 1.6.0
"""The jobs on board: claw arm, core drill, hydrophone, water sampler, microscope, patching leaks, and tearing yourself loose."""
import math
import random

import numpy as np
from panda3d.core import CardMaker, PTA_uchar, Texture, TransparencyAttrib

from . import shared as S
from .ui import BONE, CENTER, DIM, GREEN, INK, LEFT, LINE, RED, RIGHT, WHITE, Ring


def clamp(v, a=0.0, b=1.0): return a if v < a else b if v > b else v
def smooth(a, b, r, dt): return a + (b - a) * (1 - math.exp(-r * dt))


class Job:
    station = None                               # the console it runs on, if any
    def __init__(self, g): self.g = g; self.ui = g.ui; self.t = 0.0; self.over = False; self.np = g.hud.attachNewNode("job"); self.start()
    def label(self, *a, **k): return self.ui.label(*a, parent=self.np, **k)
    def rect(self, *a): return self.ui.rect(*a, parent=self.np)
    def keys(self, s): self.label(s, 0, -.93, .046, BONE, "text", CENTER, strip=True)
    def close(self): self.np.removeNode()
    def click(self): pass


class Arm(Job):
    station = "arm"
    def start(self):
        g = self.g; self.x, self.y, self.z, self.vx, self.vy = 0.0, 20.6, .2, 0.0, 0.0; self.grip = 0.0; self.hold = None; self.crush = 0.0; self.send = 0.0; self.sw = random.random() * 9; self.low = 0; self.servo = 0.0; a = .92
        self.rect(-1.52, -.44, -1.16, .30, INK); self.label("Grip", -1.34, .23, .05, BONE, "bold", CENTER); self.rect(-1.36, -.36, -1.32, .18, (1, 1, 1, .10)); self.zone = self.rect(-1.38, 0, -1.30, 0, GREEN[:3] + (.55,)); self.fill = self.rect(-1.36, -.36, -1.32, -.36, BONE); self.gl = self.label("", -1.34, -.42, .036, DIM, "text", CENTER); self.name = self.label("", 0, .80, .062, BONE, "bold", CENTER); self.info = self.label("", 0, .73, .046, DIM, "text", CENTER); self.dl = self.label("", 1.50, .22, .05, GREEN, "text", RIGHT)
        self.cross = [self.rect(-.03, -.002, -.012, .002, GREEN[:3] + (.5,)), self.rect(.012, -.002, .03, .002, GREEN[:3] + (.5,))]; self.keys("WASD moves the arm. Hold Space to lower it. Hold the left mouse button to close the claw. E to leave.")

    def near(self):
        b = min(self.g.st.spec.items(), key=lambda q: math.hypot(q[1]["x"] - self.x, q[1]["y"] - self.y), default=None)
        return b if b and math.hypot(b[1]["x"] - self.x, b[1]["y"] - self.y) < .42 else None

    def update(self, dt):
        g = self.g; self.t += dt; t = self.t + self.sw; k = g.held_key; up = g.st.up.get("grip", 0); sw = (.34 + .035 * g.st.night) * (1 - .35 * up); ax, ay = k("d") - k("a"), k("w") - k("s"); self.vx = smooth(self.vx, ax * 1.05, 2.6, dt); self.vy = smooth(self.vy, ay * 1.05, 2.6, dt)
        self.x = clamp(self.x + (.78 * g.current() + self.vx + sw * (math.sin(t * .83) * .6 + math.sin(t * 1.97) * .4)) * dt, -3.1, 3.1); self.y = clamp(self.y + (self.vy + sw * .7 * math.sin(t * 1.13 + 2)) * dt, 19.0, 23.8); down = k("space"); near = self.near(); floor = -2.02
        self.z = clamp(self.z + (-1.05 if down else .62 if not self.hold else .48) * dt, floor, .6); grip = g.mouse_down; self.grip = clamp(self.grip + (.42 if grip else -.55) * dt); sp = S.SPECIMENS[near[1]["k"]] if near else None
        if self.hold: d = S.SPECIMENS[self.hold[1]]; need = d[4]; sp = d; lo, hi = need - .11, need + .13
        elif near: need = sp[4]; lo, hi = need - .11, need + .13
        else: lo = hi = None
        low = self.z < floor + .12
        if self.hold is None and near and low and self.grip > lo: self.hold = (int(near[0]), near[1]["k"]); g.st.spec.pop(near[0], None); g.sfx("servo_loop" if 0 else "jar", None, .5)
        if self.hold:
            if self.grip > hi:
                self.crush += dt
                if self.crush > .75: self.fail("Too tight. It broke apart in the claw.")
            else: self.crush = max(0, self.crush - dt)
            if self.hold and self.grip < lo and not low: self.fail("Too loose. It slipped away.")
            if self.hold and self.z >= .55: g.send(dict(k="specimen", i=self.hold[0], ok=True)); g.sfx("jar", None, .8); self.hold = None; self.grip = .1; self.z = .5
        self.zone.box(-1.38, -.36 + .54 * (lo or 0), -1.30, -.36 + .54 * (hi or 0)) if lo is not None else self.zone.box(-1.38, -2, -1.30, -2); self.fill.box(-1.36, -.36, -1.32, -.36 + .54 * self.grip); self.fill.col(RED if hi and self.grip > hi else GREEN if lo is not None and self.grip > lo else BONE)
        self.name.set(("Holding: " if self.hold else "") + (sp[0] if sp else "")); self.info.set("Raise it. Keep the grip in the green." if self.hold else (sp[2] if sp else "")); self.dl.set(f"{clamp((.6 - self.z) / 2.62) * 100:.0f}% down" + ("\nCurrent to the " + ("right" if g.current() > 0 else "left") if abs(g.current()) > .1 else "")); self.gl.set("Too tight" if self.hold and hi and self.grip > hi else "", RED)
        mv = abs(self.vx) + abs(self.vy) + (.6 if down or self.z < .55 else 0); self.servo = smooth(self.servo, min(1, mv), 8, dt); g.audio.loop("servo", "servo_loop", None, .30 * self.servo, .85 + .25 * self.servo); g.st.arm_cmd = [self.x, self.y, self.z, self.grip]; g.view.arm = [self.x, self.y, self.z + .02 * math.sin(t * 3), self.grip, 0]; g.st.jaw = self.hold[1] if self.hold else 0; self.send -= dt
        if self.send < 0: self.send = .1; g.send(dict(k="arm", a=[self.x, self.y, self.z, self.grip, list(S.SPECIMENS).index(self.hold[1]) + 1 if self.hold else 0]))

    def fail(self, why): self.g.send(dict(k="specimen", i=self.hold[0], ok=False)); self.g.note(why); self.g.sfx("jar", None, .5, .7); self.hold = None; self.crush = 0; self.grip = 0

    def close(self):
        if self.hold: self.g.send(dict(k="specimen", i=self.hold[0], ok=False)); self.hold = None
        self.g.st.jaw = 0; super().close()


class Drill(Job):
    station = "drill"
    def start(self):
        self.p = 0.0; self.depth = 0.0; self.heat = 0.0; self.c = .45; self.tc = .45; self.lt = 0.0; self.jam = 0.0; self.rock = "Silt"; self.good = 0.0
        self.rect(-.62, -.86, .62, -.44, INK); self.label("Core drill", -.58, -.51, .046, BONE, "bold"); self.rl = self.label("", .58, -.51, .046, DIM, "text", RIGHT); y = -.60; self.label("Pressure", -.58, y, .044, DIM); self.rect(-.32, y, .58, y + .026, (1, 1, 1, .10)); self.band = self.rect(0, y, 0, y + .026, GREEN[:3] + (.5,)); self.pin = self.rect(0, y - .012, 0, y + .038, BONE)
        y = -.69; self.label("Heat", -.58, y, .044, DIM); self.rect(-.32, y, .58, y + .026, (1, 1, 1, .10)); self.hf = self.rect(-.32, y, -.32, y + .026, BONE); y = -.78; self.label("Depth", -.58, y, .044, DIM); self.rect(-.32, y, .58, y + .026, (1, 1, 1, .10)); self.df = self.rect(-.32, y, -.32, y + .026, BONE); self.keys("Hold the left mouse button to push down. Keep the marker in the green. E to leave.")

    def update(self, dt):
        g = self.g; self.t += dt; push = (g.mouse_down or g.held_key("space")) and self.jam <= 0; self.lt -= dt; self.jam = max(0, self.jam - dt)
        if self.lt < 0: self.lt = random.uniform(2.4, 5.0); self.rock, self.tc = random.choice([("Silt", .30), ("Clay", .42), ("Mudstone", .52), ("Basalt", .74), ("Iron crust", .64), ("Something hollow", .20)])
        self.c = smooth(self.c, self.tc, 1.5, dt); self.p = clamp(self.p + (.62 if push else -.75) * dt); w = .105; off = self.p - self.c; ok = abs(off) < w; self.good = smooth(self.good, float(ok), 6, dt)
        if ok: self.depth += dt / 24; self.heat = max(0, self.heat - dt * .05)
        elif off > 0: self.heat += dt * (.16 + .5 * off); self.depth += dt / 60
        else: self.heat = max(0, self.heat - dt * .12)
        if self.heat >= 1: self.heat = .55; self.jam = 2.6; self.p = 0; self.depth = max(0, self.depth - .12); g.note("The bit jammed. Ease off when it runs hot."); g.sfx("bash", None, .5, 1.3); g.shake(.4)
        X = lambda v: -.32 + .90 * v; y = -.60; self.band.box(X(clamp(self.c - w)), y, X(clamp(self.c + w)), y + .026); self.pin.box(X(self.p) - .004, y - .012, X(self.p) + .004, y + .038); self.hf.box(-.32, -.69, X(clamp(self.heat)), -.664).col(RED if self.heat > .7 else BONE); self.df.box(-.32, -.78, X(clamp(self.depth)), -.754); self.rl.set("Jammed" if self.jam > 0 else self.rock, RED if self.jam > 0 else DIM)
        g.shake(.012 + .05 * self.p * (1 if self.jam <= 0 else 0), True); g.audio.loop("drill_me", "drill_loop", (2.4, 9.9, 1.0), .30 + .5 * self.p, .80 + .35 * self.p - (.25 if self.heat > .7 else 0), 16)
        if self.depth >= 1: g.send(dict(k="core")); g.sfx("jar", None, .8); g.note("A clean core. It is on the rack beside you."); self.depth = 0; self.heat *= .4; self.p = 0


class Sonar(Job):
    """Turn to a green mark on the compass, move the frequency onto its mark, listen. What is on a tape stays on it."""
    station = "sonar"
    def start(self):
        g = self.g; self.b, self.f = g.st.tuned or (random.uniform(0, 360), .5); self.cur = None; self.s = 0.0; g.st.listening = True; self.vb = self.vf = 0.0; self.rect(-1.50, -.86, -.50, -.34, INK); self.rect(.62, -.86, 1.50, -.42, INK)
        self.label("Bearing", -1.46, -.41, .046, DIM); self.bl = self.label("", -.97, -.41, .050, BONE, "text", RIGHT); self.ring = Ring(self.ui, -1.215, -.645, .155, self.np); self.ring.arc("o", 0, 360, 1, LINE, 2); [self.ring.hand(f"t{a}", a, .88, 1, LINE, 2) for a in range(0, 360, 30)]
        self.label("Frequency", -.90, -.41, .046, DIM); self.rect(-.90, -.622, -.54, -.614, LINE); self.fz = self.rect(-.90, -.64, -.90, -.596, GREEN[:3] + (.75,)); self.fp = self.rect(-.90, -.675, -.894, -.561, BONE)
        self.label("Signal", .66, -.50, .046, DIM); self.sl = self.label("", 1.46, -.50, .05, GREEN, "text", RIGHT); self.bars = [self.rect(.66 + i * .040, -.62, .69 + i * .040, -.56, (1, 1, 1, .08)) for i in range(20)]
        self.tl = self.label("Tape", .66, -.72, .046, DIM); self.tp = self.label("", 1.46, -.72, .046, BONE, "text", RIGHT); self.rect(.66, -.79, 1.46, -.77, (1, 1, 1, .10)); self.tf = self.rect(.66, -.79, .66, -.77, BONE); self.msg = self.label("", 0, .78, .055, BONE, "bold", CENTER, strip=True); self.sub = self.label("", 0, .70, .046, BONE, "text", CENTER, strip=True)
        self.keys("A and D turn the hydrophone, W and S change the frequency, Shift is for fine tuning. E to leave.")

    def update(self, dt):
        g = self.g; st = g.st; self.t += dt; k = g.held_key; fine = .28 if k("shift") else 1.0; self.vb = smooth(self.vb, (k("d") - k("a")) * 62 * fine, 7, dt); self.vf = smooth(self.vf, (k("w") - k("s")) * .30 * fine, 7, dt); self.b = (self.b + self.vb * dt) % 360; self.f = clamp(self.f + self.vf * dt)
        w = 1 + .35 * st.up.get("filter", 0); wb, wf = 20 * w, .085 * w; wob = min(.03, .006 + .003 * st.night); best, bs, near, nd, nf = None, 0.0, None, 999.0, 0.0; cb = st.env.get("cb", {}); lst = []
        for i, c in st.contacts.items():
            tb = cb.get(str(i), c["b"]); c["b"] = c["b"] + ((tb - c["b"] + 180) % 360 - 180) * min(1, dt * 3); d = abs((c["b"] - self.b + 180) % 360 - 180); fs = c["f"] + wob * math.sin(self.t * .5 + float(i)); lst.append(dict(b=c["b"], f=fs)); s = math.exp(-(d / wb) ** 2) * math.exp(-((self.f - fs) / wf) ** 2)
            if s > bs: bs, best = s, i
            if d < nd: near, nd, nf = i, d, fs
            self.ring.arc(f"m{i}", c["b"] - 11, c["b"] + 11, 1.13, GREEN[:3] + (1.0 if d < wb else .6,), 7)
        for q in [q for q in self.ring.parts if q[0] == "m" and q[1:] not in {str(i) for i in st.contacts}]: self.ring.parts.pop(q)[1].removeNode()
        self.s = smooth(self.s, bs, 5, dt); g.view.waterfall(dt, lst, self.b, wb, self.f); self.cur = best if bs > .1 else self.cur if self.cur in st.contacts else None; c = st.contacts.get(self.cur); rec = c is not None and best == self.cur and self.s > .5
        if rec: st.tape[self.cur] = st.tape.get(self.cur, 0.0) + dt / 14
        show = near if nd < wb * 2 else self.cur; done = clamp(st.tape.get(show, 0.0))                  # every signal has its own tape, and it waits for you
        A = g.audio; A.loop("so_sea", "sea_loop", None, .50, 1, 8, 3); A.loop("so_static", "static_loop", None, .30 * (1 - self.s) ** 1.4 + .015, 1, 8, 6)
        if c: A.loop("so_sig", "sig_" + c["s"], None, .95 * self.s ** 1.3, 1, 8, 6)
        if rec: A.loop("so_tape", "tape_loop", None, .10)
        X = lambda v: -.90 + .36 * clamp(v); aim = near is not None and nd < wb * 2
        self.bl.set(f"{self.b:03.0f}°"); self.ring.hand("h", self.b, 0, .95, BONE, 4); self.fp.box(X(self.f) - .003, -.675, X(self.f) + .003, -.561); self.fz.box(X(nf - wf * .8), -.64, X(nf + wf * .8) if aim else X(nf - wf * .8), -.596)
        n = int(self.s * 20 + .5); self.sl.set("Good" if self.s > .5 else "Weak" if self.s > .15 else "Noise", GREEN if self.s > .5 else BONE if self.s > .15 else DIM)
        for i, b in enumerate(self.bars): b.col((GREEN if i >= 10 else BONE)[:3] + (.95,) if i < n else (1, 1, 1, .08))
        self.tf.box(.66, -.79, .66 + .80 * done, -.77); self.tl.set("Tape is recording" if rec else "Tape", GREEN if rec else DIM); self.tp.set(f"{done * 100:.0f}%" if done > 0 else "")
        self.msg.set((S.SIGNALS[c["s"]][0] if st.tape.get(self.cur, 0) > .35 else "Something is out there") if rec else "")
        if rec: self.sub.set(S.SIGNALS[c["s"]][2] if st.tape[self.cur] > .5 else "Stay on it until the tape is full.")
        elif near is None: self.sub.set("Nothing out there right now.")
        elif nd > wb * .8: self.sub.set("Turn to a green mark on the compass.")
        else: self.sub.set(f"Now the frequency: {'up with W' if nf > self.f else 'down with S'}, onto the green mark.")
        if c and st.tape.get(self.cur, 0) >= 1: g.send(dict(k="tape", i=int(self.cur))); g.sfx("switch", None, .8); g.note("Recorded. The tape is on the desk. Take it to the archive in the lab."); st.contacts.pop(self.cur, None); st.tape.pop(self.cur, None); self.cur = None

    def close(self): self.g.st.listening = False; self.g.st.tuned = (self.b, self.f); super().close()


class Water(Job):
    """The pressure runs away from the middle by itself. Hold it there while the bottle fills."""
    station = "sampler"
    def start(self):
        self.a = .25; self.v = 0.0; self.p = 0.0; self.gust = 0.0; self.gt = .8; self.rect(-.66, -.86, .66, -.34, INK); self.ring = Ring(self.ui, -.40, -.60, .19, self.np); self.ring.arc("o", -75, 75, 1, LINE, 3); self.ring.arc("z", -24, 24, 1, GREEN, 8); [self.ring.hand(f"t{i}", i * 25, .90, 1, LINE, 2) for i in range(-3, 4)]
        self.label("Water sampler", -.12, -.43, .050, BONE, "bold"); self.st = self.label("", -.12, -.52, .046, DIM); self.label("Bottle", -.12, -.66, .046, DIM); self.pc = self.label("", .60, -.66, .046, BONE, "text", RIGHT); self.rect(-.12, -.73, .60, -.71, (1, 1, 1, .10)); self.pf = self.rect(-.12, -.73, -.12, -.71, BONE)
        self.keys("A and D hold the pressure in the green. The bottle fills while it is there. E to leave.")

    def update(self, dt):
        g = self.g; self.t += dt; k = g.held_key; self.gt -= dt
        if self.gt < 0: self.gt = random.uniform(.9, 1.8); self.gust = random.uniform(-.75, .75) * (1 + .03 * g.st.night)
        self.v += (self.a * 1.5 + self.gust + (k("d") - k("a")) * 3.0) * dt; self.v *= math.exp(-1.3 * dt); self.a += self.v * dt; ok = abs(self.a) < .32; self.p += dt / 11 if ok else 0
        if abs(self.a) > 1: self.p = max(0, self.p - .25); self.a = .3 if self.a < 0 else -.3; self.v = 0; g.sfx("hiss", None, .7, 1.5); g.view.steam(-2.9, 12.4, 1.4, (.6, 0, .4), 10); g.note("The relief valve opened. Some of the water is gone.")
        self.ring.hand("h", self.a * 75, 0, .96, GREEN if ok else RED, 5); self.st.set("Filling" if ok else "Pressure too high" if self.a > 0 else "Pressure too low", GREEN if ok else RED); self.pf.box(-.12, -.73, -.12 + .72 * clamp(self.p), -.71); self.pc.set(f"{min(1, self.p) * 100:.0f}%")
        g.audio.loop("wa", "leak_loop", None, .22 if ok else .06, 1.2, 8, 8); g.audio.loop("wb", "bubble_loop", None, .30, 1.1); g.view.sampler = self.a
        if self.p >= 1: g.send(dict(k="water")); g.sfx("jar", None, .8); g.note("A full bottle. It is on the sampler. Take it to the freezer in the lab."); g.leave_job()


class Scope(Job):
    """Turn the knob until the picture is sharp, and stay with it: it drifts."""
    station = "scope"
    N = 144
    def start(self):
        g = self.g; it = g.st.items.get(g.me.item) or dict(k="core", s="core"); self.kind = it["s"]; self.slide = 0; self.f = random.choice((.12, .88)); self.p = 0.0; self.old = 1.0; self.tr = 0.0; self.rect(-.62, -.62, 1.24, .62, INK); self.tex = Texture("slide"); self.tex.setup2dTexture(self.N, self.N, Texture.T_unsigned_byte, Texture.F_rgba)
        c = CardMaker("slide"); c.setFrame(-.52, .52, -.52, .52); n = self.np.attachNewNode(c.generate()); n.setPos(-.04, 0, 0); n.setTexture(self.tex); n.setTransparency(TransparencyAttrib.MAlpha); x = .58
        self.label("Microscope", x, .44, .056, BONE, "bold"); self.sl = self.label("", x, .36, .046, DIM); self.hint = self.label("", x, .20, .050, BONE); self.label("Studied", x, -.02, .046, DIM); self.pc = self.label("", 1.16, -.02, .046, BONE, "text", RIGHT); self.rect(x, -.09, 1.16, -.07, (1, 1, 1, .10)); self.pf = self.rect(x, -.09, x, -.07, BONE)
        self.keys("A and D turn the focus. Shift is for fine tuning. Keep the picture sharp. E to leave."); self.new()

    def new(self):
        """Draws the next slide, and the same slide out of focus in twelve steps."""
        r = np.random.default_rng(); N = self.N; self.slide += 1; self.goal = random.uniform(.25, .75); self.ph = random.random() * 6; y, x = np.mgrid[0:N, 0:N] / N * 2 - 1; q = r.uniform(-1.15, 1.15, (46, 2)); d = np.sort(np.hypot(x[..., None] - q[:, 0], y[..., None] - q[:, 1]), -1); wall = np.clip((d[..., 1] - d[..., 0]) * 9, 0, 1); core = np.clip(1.4 - d[..., 0] * 13, 0, 1); near = np.argmin(np.hypot(x[..., None] - q[:, 0], y[..., None] - q[:, 1]), -1); tone = r.uniform(.55, 1, 46)[near]
        col = np.array({"core": (.75, .66, .50), "nodule": (.62, .52, .46), "tooth": (.80, .74, .55), "red": (.85, .32, .25), "film": (.55, .60, .30), "egg": (.42, .36, .45), "pearl": (.42, .44, .50), "glove": (.66, .46, .30)}.get(self.kind, (.45, .72, .62))); im = (wall * tone * (1 - .75 * core))[..., None] * col
        if self.kind in ("egg", "pearl", "glove", "red") and self.slide == 2: e = np.hypot(x * .75, y * 1.25); im = np.where((e < .46)[..., None], np.array((.55, .50, .30)) * (.35 + e[..., None] * 1.5), im); im = np.where(((np.abs(x) < .055 + .02 * np.cos(y * 6)) & (np.abs(y) < .33))[..., None], 0.01, im); self.eye = True
        im = im * np.clip(1.25 - np.hypot(x, y)[..., None] * .7, 0, 1); im = im[..., ::-1]; self.mask = np.clip((.985 - np.hypot(x, y)) * 40, 0, 1); self.im = []
        for i in range(12):
            self.im.append(im.astype(np.float32))
            for _ in range(1 + i // 3):
                for ax in (0, 1): im = (np.roll(im, 1, ax) + im + np.roll(im, -1, ax) + np.roll(im, 2, ax) + np.roll(im, -2, ax)) / 5

    def update(self, dt):
        g = self.g; self.t += dt; k = g.held_key; self.f = clamp(self.f + (k("d") - k("a")) * (.055 if k("shift") else .24) * dt); goal = self.goal + .045 * math.sin(self.t * .55 + self.ph); off = abs(self.f - goal); ok = off < .035; self.tr -= dt; mv = k("d") - k("a"); g.audio.loop("knob", "servo_loop", None, .10 * abs(mv), 1.7, 8, 10)
        if ok: self.p += dt / 5
        self.hint.set("Sharp. Hold it there." if ok else "Turn the focus with A and D." if not mv else "Better" if off < self.old - 1e-5 else "Worse, turn back" if off > self.old + 1e-5 else self.hint.s, GREEN if ok else BONE); self.old = off; self.sl.set(f"Slide {min(2, self.slide)} of 2"); q = (self.slide - 1 + clamp(self.p)) / 2; self.pf.box(.58, -.09, .58 + .58 * q, -.07); self.pc.set(f"{q * 100:.0f}%")
        if self.tr < 0:
            self.tr = .05; b = clamp(off * 26, 0, 10.99); i = int(b); im = self.im[i] * (1 - b + i) + self.im[i + 1] * (b - i); out = np.empty((self.N, self.N, 4), np.uint8); out[..., :3] = np.clip(im * 255 + np.random.default_rng().normal(0, 5, im.shape[:2] + (1,)), 0, 255); out[..., 3] = self.mask * 255; self.tex.setRamImage(PTA_uchar(out.tobytes()))
        if self.p >= 1:
            self.p = 0; g.sfx("click", None, .6)
            if self.slide < 2: self.new()
            else: g.send(dict(k="study")); g.leave_job()


class Leak(Job):
    """Every good turn makes the crack smaller, a slip makes it bigger. A broken window takes many turns, and the green does not hold still."""
    def __init__(self, g, i): self.i = i; self.win = i >= S.CRACKS; super().__init__(g)
    def start(self):
        self.ring = Ring(self.ui, 0, 0, .20, self.np); self.ring.arc("o", 0, 360, 1, LINE, 3); self.a = 0.0; self.wait = 0.0; self.top = S.WINDOW_FLOW if self.win else max(.4, self.g.st.leaks.get(self.i, 1)); self.new(); self.label("Seal the window" if self.win else "Patch the leak", 0, .27, .05, BONE, "bold", CENTER, strip=True)
        self.rect(-.215, -.315, .215, -.27, INK); self.rect(-.20, -.30, .20, -.285, (1, 1, 1, .12)); self.f = self.rect(-.20, -.30, -.20, -.285, BONE); self.keys("Click or press Space when the hand is in the green. E to let go."); self.win and self.label("The water pushes back when you stop. Two people are faster.", 0, -.39, .046, BONE, "text", CENTER, strip=True)

    def new(self): self.c = (self.a + random.uniform(120, 260)) % 360; self.w = S.hard("green", self.g.st.night) * (.85 if self.win else 1); self.d = random.choice((-1, 1)) * (38 if self.win else 0); self.zone()
    def zone(self): self.ring.arc("z", self.c - self.w, self.c + self.w, 1, GREEN, 9)

    def update(self, dt):
        self.t += dt; self.wait = max(0, self.wait - dt); self.a = (self.a + dt * S.hard("hand", self.g.st.night)) % 360; self.f.box(-.20, -.30, -.20 + .40 * clamp(1 - self.g.st.leaks.get(self.i, 0) / self.top), -.285)
        if self.d: self.c = (self.c + self.d * dt) % 360; self.zone()
        self.ring.hand("h", self.a, .72, 1.12, RED if self.wait > 0 else BONE, 5); x, y = S.LEAKS[self.i][:2]
        if self.i not in self.g.st.leaks or math.hypot(self.g.me.x - x, self.g.me.y - y) > 2.7: self.over = True

    def click(self):
        if self.wait > 0: return
        g = self.g; p = S.LEAKS[self.i][:3]
        if abs((self.a - self.c + 180) % 360 - 180) < self.w + 2: g.send(dict(k="leakfix", i=self.i)); g.sfx("wrench", p, 1.0); g.view.hands.reach = 1; self.new()
        else: g.send(dict(k="leakslip", i=self.i)); self.wait = .8; g.sfx("wrench", p, .7, .6); g.shake(.25); g.view.steam(p[0] * .95, p[1], p[2], (-p[0] * .5, 0, 0), 8)


class Hatch(Job):
    """The wheel turns by itself. Pull it back; nobody can do that for long without a rest. The same wheel shuts the hatch again when it stands open."""
    def start(self):
        self.st = 1.0; self.tired = False; self.st_t = 0.0; self.ring = Ring(self.ui, 0, .02, .20, self.np); self.ring.arc("o", 0, 360, 1, LINE, 3); [self.ring.hand(f"t{i}", i * 90, .88, 1, LINE, 3) for i in range(4)]; self.label("Wind the hatch shut" if self.g.st.env.get("ho") else "Hold the hatch shut", 0, .30, .05, BONE, "bold", CENTER, strip=True)
        self.rect(-.20, -.30, .20, -.285, (1, 1, 1, .12)); self.f = self.rect(-.20, -.30, .20, -.285, BONE); self.l = self.label("", 0, -.37, .046, DIM, "text", CENTER, strip=True); self.keys("Hold the left mouse button or Space to turn the wheel shut. Let go to rest. E to leave.")

    def update(self, dt):
        g = self.g; self.t += dt; ho = g.st.env.get("ho", 0); v = ho or g.st.env.get("hw", 0); pull = (g.mouse_down or bool(g.held_key("space"))) and not self.tired; self.st = clamp(self.st + (-dt / 6 if pull else dt / 3)); self.st_t -= dt
        if self.st <= 0: self.tired = True
        if self.tired and self.st > .4: self.tired = False
        if pull and self.st_t < 0: self.st_t = .15; g.send(dict(k="hold")); g.view.hands.reach = .6
        a = g.view.turn * 1080; [self.ring.hand(f"h{i}", (a + i * 120) % 360, 0, .97, RED if v > .7 else BONE, 5) for i in range(3)]; self.f.box(-.20, -.30, -.20 + .40 * self.st, -.285); self.l.set("Out of breath" if self.tired else "It gives way" if pull and not ho else "It is closing" if pull else "The water pushes it open" if ho else "It is opening", GREEN if pull else RED)
        if self.t > .6 and not v or math.hypot(g.me.x - S.HATCH[0], g.me.y - S.HATCH[1]) > 1.7: self.over = True


class Struggle(Job):
    def __init__(self, g, need): self.need = need; self.n = 0; self.last = ""; super().__init__(g)
    def start(self): self.l = self.label("A", -.16, -.40, .16, BONE, "bold", CENTER); self.r = self.label("D", .16, -.40, .16, BONE, "bold", CENTER); self.rect(-.30, -.50, .30, -.48, (1, 1, 1, .15)); self.f = self.rect(-.30, -.50, -.30, -.48, RED); self.label("Break free", 0, -.22, .06, RED, "bold", CENTER)
    def update(self, dt): self.t += dt; k = self.t % .3 < .15; self.l.set("A", BONE if self.last != "a" and k else BONE); self.r.set("D", BONE if self.last != "d" and k else BONE); self.f.box(-.30, -.50, -.30 + .60 * clamp(self.n / self.need), -.48)
    def press(self, k):
        if k != self.last: self.last = k; self.n += 1; self.g.send(dict(k="struggle")); self.g.shake(.12)
