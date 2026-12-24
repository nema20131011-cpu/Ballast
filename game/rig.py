# Ballast 1.6.0
"""Movement of the two bodies. Nothing here is a recorded animation: feet and hands take hold of the floor, walls or ceiling,
two-bone inverse kinematics bends the limbs, and every value passes through a smoothing filter, so no pose ever snaps."""
import math
import random

import numpy as np
from panda3d.core import Geom, LMatrix4f, LQuaternionf, LVecBase3f, LVector3f as V, OmniBoundingVolume

from . import monster as M
from . import shared as S
from .skeletons import CREW, CREW_ENDS, TENANT, TENANT_ENDS


def quat(ax, deg): q = LQuaternionf(); q.setFromAxisAngle(deg, ax); return q
def euler(p=0, y=0, r=0): return quat(V(1, 0, 0), p) * quat(V(0, 1, 0), r) * quat(V(0, 0, 1), y)


def between(a, b):
    """The smallest turn that takes direction a to direction b."""
    a = V(a); b = V(b); a.normalize(); b.normalize(); d = a.dot(b)
    if d < -.9999: return quat(V(0, 0, 1) if abs(a.z) < .9 else V(1, 0, 0), 180)
    c = a.cross(b); q = LQuaternionf(1 + d, c.x, c.y, c.z); q.normalize(); return q


def ease(t): t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)
def lerp(a, b, t): return a + (b - a) * t


class Body:
    def __init__(self, gfx, kind, bones, ends):
        self.gfx = gfx; self.np, self.mats, self.names = gfx.body(kind); self.idx = {n: i for i, n in enumerate(self.names)}; self.rest = {n: V(*bones[n][0]) for n in bones}; self.par = {n: bones[n][1] for n in bones}; self.ends = {n: V(*v[0]) for n, v in ends.items()}
        self.p, self.q = {}, {}; self.val = {}; self.root = LMatrix4f.identMat(); self.inv = LMatrix4f.identMat(); self.x = self.y = self.z = self.h = 0.0; self.t = 0.0; self.steps = {}; self.on_step = None; self.vx = self.vy = 0.0; self.flip = 0.0; self.tiltx = 0.0

    def s(self, key, target, rate, dt):
        """Smoothed value: slides towards its target."""
        v = self.val.get(key)
        vec = isinstance(target, LVecBase3f)
        if v is None: v = V(target) if vec else float(target)
        else: v = v + ((V(target) if vec else target) - v) * (1 - math.exp(-rate * dt))
        self.val[key] = v; return v

    def set_root(self, x, y, z, h, thin=1.0):
        m = LMatrix4f.scaleMat(thin, 1, 1)
        if abs(self.tiltx) > .01: m = m * LMatrix4f.rotateMat(self.tiltx, V(1, 0, 0))
        if self.flip > .001: m = m * LMatrix4f.rotateMat(180 * self.flip, V(0, 1, 0))
        self.root = m * LMatrix4f.rotateMat(h, V(0, 0, 1)) * LMatrix4f.translateMat(x, y, z); self.inv = LMatrix4f(self.root); self.inv.invertInPlace()

    def fk(self, n, q):
        """Places a bone after its parent, with its own extra turn."""
        a = self.par[n]
        if a: self.p[n] = self.p[a] + self.q[a].xform(self.rest[n] - self.rest[a]); self.q[n] = q * self.q[a] if q is not None else self.q[a]
        else: self.q[n] = q

    def limb(self, up, lo, end, target, pole, stretch=1.0):
        """Two-bone reach: shoulder to target, elbow towards the pole."""
        a = self.par[up]; self.p[up] = P = self.p[a] + self.q[a].xform(self.rest[up] - self.rest[a]); r1, r2 = self.rest[lo] - self.rest[up], self.rest[end] - self.rest[lo]; l1, l2 = r1.length(), r2.length(); d = target - P; L = d.length()
        if L < 1e-4: d = V(0, 0, -1); L = 1e-4
        m = (l1 + l2) * .998
        if L > m: target = P + d * (m / L); L = m
        L = max(L, abs(l1 - l2) + .02); d = (target - P); d.normalize(); c = max(-1, min(1, (l1 * l1 + L * L - l2 * l2) / (2 * l1 * L))); pl = pole - d * pole.dot(d)
        if pl.length() < 1e-4: pl = V(0, 1, 0) - d * d.y
        pl.normalize(); e = P + d * (l1 * c) + pl * (l1 * math.sqrt(max(0, 1 - c * c))); qa = self.q[a]; self.q[up] = qa * between(qa.xform(r1), e - P); self.p[lo] = e; q0 = self.q[up]; self.q[lo] = q0 * between(q0.xform(r2), target - e); self.p[end] = P + d * L

    def apply(self):
        r = self.root
        for n, i in self.idx.items():
            m = LMatrix4f(); self.q[n].extractToMatrix(m); m.setRow(3, self.p[n] - self.q[n].xform(self.rest[n])); self.mats[i] = m * r
        self.np.setShaderInput("bones", self.mats)

    def world(self, n, off=V(0, 0, 0)): return self.root.xformPoint(self.p[n] + self.q[n].xform(off))

    def plant(self, key, home, dt, stride, dur, lift, others=(), floor=None, vel=None):
        """A hand or foot that holds on to one spot until the body has moved too far away, then swings to the next one."""
        s = self.steps.get(key); hw = V(self.root.xformPoint(home)); vel = vel or V(self.vx, self.vy, 0)
        if s is None or (s["p"] - hw).length() > 2.4: s = self.steps[key] = dict(p=V(hw), a=V(hw), b=V(hw), t=1.0, d=dur)
        if s["t"] >= 1:
            s["p"] = s["b"]; sp = vel.length(); lead = hw + vel * (dur * .5 + min(.30, stride * .55 / max(sp, .4)) * (sp > .1))
            busy = any(self.steps[o]["t"] < .75 for o in others if o in self.steps); far = (s["p"] - hw).length()
            if (far > stride and not busy) or far > stride * 1.9: s["a"] = V(s["p"]); s["b"] = lead; s["t"] = 0.0; s["d"] = dur
        else:
            s["t"] += dt / s["d"]; k = ease(s["t"]); up = self.root.xformVec(V(0, 0, 1)); s["p"] = s["a"] + (s["b"] - s["a"]) * k + up * (math.sin(math.pi * min(1, s["t"])) * lift)
            if s["t"] >= 1:
                s["p"] = V(s["b"])
                if self.on_step: self.on_step(key, s["p"])
        return V(self.inv.xformPoint(s["p"]))

    def remove(self): self.np.removeNode()


# ------------------------------------------------------------------------------------------------ the creature
class Tenant(Body):
    def __init__(self, gfx):
        super().__init__(gfx, "tenant", TENANT, TENANT_ENDS); self.mode = M.HIDDEN; self.mt = 0.0; self.seed = random.random() * 9; self.look_at = None; self.first = True; self.make_strands(gfx); self.open = 0.0; self.speed = 0.0

    # kelp-like strands that hang from its neck and trail behind it
    def make_strands(self, gfx):
        from .gfx import BODY, geom_node
        r = random.Random(4); self.anch = [("neck2", V(r.uniform(-.06, .06), -.05 - r.random() * .03, r.uniform(-.04, .10)), r.uniform(.45, .85)) for _ in range(8)] + [("chest", V(sg * r.uniform(.05, .20), -.11, r.uniform(.02, .14)), r.uniform(.5, 1.0)) for sg in (-1, 1) for _ in range(4)]
        self.sn = len(self.anch); self.sk = 8; n = self.sn * self.sk; self.sp = np.zeros((self.sn, self.sk, 3)); self.so = self.sp.copy(); self.sl = np.array([a[2] / (self.sk - 1) for a in self.anch])[:, None]; k = 5
        v = np.zeros((n * k, 23), np.float32); v[:, 8:11] = 1; v[:, 19] = 1; self.sv = v; ang = np.arange(k) * 2 * np.pi / k; self.sc = np.stack([np.cos(ang), np.sin(ang)], 1); v[:, 6:8] = np.tile(self.sc, (n, 1)); rp = np.random.default_rng(1).uniform(0, 5, (n * k, 3)); t = []
        for s in range(self.sn):
            for j in range(self.sk - 1):
                for c in range(k): a, b = (s * self.sk + j) * k + c, (s * self.sk + j) * k + (c + 1) % k; t += [[a, b, b + k], [a, b + k, a + k]]
        self.sr = np.linspace(.017, .003, self.sk)[None, :, None] * np.random.default_rng(2).uniform(.6, 1.2, (self.sn, 1, 1)); nd = geom_node("strands", v, np.array(t), BODY, True); nd.setBounds(OmniBoundingVolume()); nd.setFinal(True); self.snode = nd; self.snp = gfx.render.attachNewNode(nd); self.snp.setShader(gfx.sh_tenant); self.snp.setTag("k", "b"); self.snp.setTwoSided(True)
        from panda3d.core import PTA_LMatrix4f
        m = PTA_LMatrix4f.emptyArray(41)
        for i in range(41): m[i] = LMatrix4f.identMat()
        self.snp.setShaderInput("bones", m); self.snp.setShaderInput("look", (1, .9, 0, 0)); self.wet = 0

    def strands(self, dt):
        top = np.array([list(self.world(n, o)) for n, o, _ in self.anch]); P, O = self.sp, self.so
        if self.first or np.abs(P[:, 0] - top).max() > 1.2: P[:] = top[:, None] + np.arange(self.sk)[None, :, None] * self.sl[:, :, None] * np.array([0, 0, -1.]); O[:] = P; self.first = False
        dt = min(dt, .033); sea = abs(self.x) > 3.7; vel = P - O; sp = np.linalg.norm(vel, axis=2, keepdims=True); vel = vel * np.minimum(1, .045 / (sp + 1e-9)) * (.88 if sea else .92); O[:] = P; g = -.6 if sea else -9.0; P += vel; P[:, :, 2] += g * dt * dt; j = np.arange(self.sk)[None, :]; tt = self.t
        P[:, :, 0] += np.sin(tt * 1.3 + j * .7 + np.arange(self.sn)[:, None]) * dt * dt * (1.6 if sea else .5); P[:, 0] = top; body = np.array(list(self.world("spine2", V(0, 0, .1))))
        P[:, 1:-1] += ((P[:, :-2] + P[:, 2:]) * .5 - P[:, 1:-1]) * .22
        for _ in range(8):
            d = P[:, 1:] - P[:, :-1]; L = np.linalg.norm(d, axis=2, keepdims=True) + 1e-9; c = d * (1 - self.sl[:, :, None] / L) * .5; P[:, 1:] -= c; P[:, :-1] += c; P[:, 0] = top
        away = P - body; dd = np.linalg.norm(away, axis=2, keepdims=True); P += np.where(dd < .19, away / (dd + 1e-9) * (.19 - dd), 0) * .5
        if not sea and self.z > -1: P[:, :, 2] = np.maximum(P[:, :, 2], .015)
        T = np.gradient(P, axis=1); T /= np.linalg.norm(T, axis=2, keepdims=True) + 1e-9; X = np.cross(T, [.3, .9, .2]); X /= np.linalg.norm(X, axis=2, keepdims=True) + 1e-9; Y = np.cross(T, X); N = X[:, :, None] * self.sc[None, None, :, :1] + Y[:, :, None] * self.sc[None, None, :, 1:]; v = self.sv; v[:, 0:3] = (P[:, :, None] + N * self.sr[..., None]).reshape(-1, 3); v[:, 3:6] = N.reshape(-1, 3); self.snode.modifyGeom(0).modifyVertexData().modifyArray(0).modifyHandle().copyDataFrom(v.tobytes())

    def show(self, on):
        if on: self.np.show(); self.snp.show()
        else: self.np.hide(); self.snp.hide(); self.first = True; self.steps = {}; self.val = {}

    def update(self, dt, x, y, z, h, mode, mt, look=None, ceiling=2.95, rage=False):
        """mode: what the brain is doing, mt: seconds since it started, look: point it stares at."""
        self.t += dt; t = self.t + self.seed; s = lambda k, v, r=9.0: self.s(k, v, r, dt); swap = mode != self.mode
        if swap: self.mode = mode
        dtm = max(dt, 1e-3); self.vx += ((x - self.x) / dtm - self.vx) * min(1, dt * 10); self.vy += ((y - self.y) / dtm - self.vy) * min(1, dt * 10)
        if abs(x - self.x) + abs(y - self.y) > 1.5: self.vx = self.vy = 0; self.steps = {}
        self.x, self.y, self.z, self.h = x, y, z, h; sp = math.hypot(self.vx, self.vy); quad = mode in (M.CHASE, M.FLEE, M.CLING); cling = mode == M.CLING; corr = 1 - ease((ceiling - 2.35) / .5)
        self.flip = s("flip", 1.0 if cling else 0.0, 7); rz = z
        if mode == M.PORTHOLE: rz = z - 2.42
        elif mode == M.VENTARM: self.flip = self.val["flip"] = 1.0; rz = ceiling + 2.16 - 1.0 * ease(mt / .5) * (1 - ease((mt - 1.7) / .6)) + .75
        elif cling: rz = ceiling
        elif mode == M.WINDOW: rz = z - 2.42
        self.tiltx = 0.0; rx, ry, rh, thin = x, y, h, 1 - .45 * (1 - ease((mt - 1.9) / .7)) if mode == M.THROUGH else 1.0
        if mode == M.LOWER:                                        # head first through the hatch, then its legs swing down along the corridor, and it turns round
            k = ease((mt - 2.45) / .75); u = math.pi * (1 - k); self.tiltx = -math.degrees(u); self.flip = self.val["flip"] = 0.0; c = lerp(lerp(ceiling + 1.35, ceiling - .10, ease(mt / 1.9)), 1.2, k); rh = h + 180 * (1 - ease((mt - 3.35) / .7)); a = math.radians(rh)
            rx, ry, rz = x + math.sin(a) * math.sin(u) * 1.2, y - math.cos(a) * math.sin(u) * 1.2, c - math.cos(u) * 1.2; self.val["rz"] = rz
        self.set_root(rx, ry, s("rz", rz, 30 if mode in (M.CLIMB, M.EXIT_POOL, M.EXIT_VENT, M.DROP, M.RISE, M.WINDOW, M.THROUGH) else 12), rh, thin); br = math.sin(t * 1.5)
        # overall posture
        hunch = corr * .85 + .15; hz, pit, neck, yaw, roll, fwd = 1.30 - .27 * hunch, 6 + 34 * hunch, -4 - 12 * hunch, 0.0, 0.0, -.04 - .16 * hunch; op = 0.0; arms = None; feet = True; rate = 8.0; hdp = -12.0; grab = None; flat = 0.0
        bob = math.sin(t * sp * 3.3) * min(.03, sp * .012)
        if mode == M.CREEP: hz -= .16; pit += 18; neck -= 14; arms = (V(-.34, .52, 1.22 + .05 * br), V(.34, .60, 1.34 - .05 * br))
        elif mode in (M.CHASE, M.FLEE): hz, pit, neck, fwd, rate = .88 + .05 * math.sin(t * 13), 66 + 6 * math.sin(t * 13 + 1.2), -38, -.42, 11; op = .38 + .2 * math.sin(t * 9); hdp = -26; yaw = 7 * math.sin(t * 6.5)
        elif mode == M.CLING: hz, pit, neck, fwd, op, hdp = .55, 78, -62, -.40, .12, -40
        elif mode == M.SCREAM: k = ease(mt / .25) * (1 - ease((mt - .8) / .25)); hz += .02; pit += 10 - 30 * k; neck -= 18 * k; op = k * (1.0 + .10 * math.sin(t * 60)); arms = (V(-.72, .30, 1.10 + .1 * k), V(.72, .30, 1.10 + .1 * k)); hdp = -20 * k; roll = 4 * math.sin(t * 38) * k; rate = 14
        elif mode == M.BASH:
            ph = (mt - .15) % 1.7 / 1.7; hit = lambda u: ease(u / .38) if u < .38 else 1 - ease((u - .38) / .10) if u < .48 else 0; a, b = hit(ph), hit((ph + .5) % 1); mk = lambda sg, k: V(sg * (.20 + .18 * k), .74 - .62 * k, 1.42 + .62 * k); arms = (mk(-1, a), mk(1, b)); pit += 6 - 12 * max(a, b); yaw = (a - b) * 22; rate = 20; op = .3
        elif mode == M.SWIPE:
            if mt < .42: k = ease(mt / .34); arms = (V(-.40, .45, 1.15), V(.66, -.30 * k + .2, 1.45 + .62 * k)); yaw = -38 * k; pit -= 8 * k
            else: k = ease((mt - .42) / .14); u = ease((mt - .75) / .6); arms = (V(-.45, .25, 1.15), V(lerp(lerp(.66, -.52, k), .5, u), lerp(-.1 + 1.05 * math.sin(k * math.pi * .72), .3, u), lerp(lerp(2.07, .95, k), 1.05, u))); yaw = lerp(-38, 42, k) * (1 - u); pit += 20 * k * (1 - u)
            op = .75 * (1 - ease((mt - 1.0) / .5)); rate = 22
        elif mode in (M.KILL, M.GRAB):
            k = ease(mt / .35); lift = ease((mt - .3) / .9); sh = math.sin(t * 27) * .015 * (mode == M.GRAB or 1.6 < mt < 3.2); z0 = lerp(1.15, 1.50, lift); arms = (V(-.17, .74 + sh, z0), V(.17, .74 - sh, z0 + .03)); hz = 1.20; pit = 16; neck = -2; op = ease((mt - .7) / .6) * (1 - ease((mt - 3.3) / .6)) if mode == M.KILL else .55 + .2 * math.sin(t * 8); hdp = 8; fwd = -.10; rate = 13; grab = True
            if mode == M.KILL and mt > 1.5: fwd += .14 * ease((mt - 1.5) / .25)
        elif mode == M.SHIELD: arms = (V(-.34, .42, 1.30), V(-.02, .52, 2.02 - .42 * hunch)); pit -= 8; yaw = 24; neck += 26; op = .1; rate = 12
        elif mode == M.SEARCH: hz -= .10; pit += 14; neck -= 10; arms = (V(-.36, .66, 1.58), V(.36, .66, 1.52)); yaw = 10 * math.sin(t * 1.1); hdp += 5 * math.sin(t * 7); op = .10 + .08 * math.sin(t * 7)
        elif mode == M.LOOK: yaw = 14 * math.sin(t * .5)
        elif mode == M.DROP: k = 1 - ease((mt - .7) / 1.0); hz -= .45 * k; pit += 40 * k; neck -= 25 * k; arms = (V(-.42, .5, lerp(1.1, .10, k)), V(.42, .5, lerp(1.1, .10, k))) if k > .05 else None; feet = mt > .5
        elif mode == M.PORTHOLE: hz, pit, neck, fwd = 1.34, 6, -6 + 4 * math.sin(t * .7), 0; arms = (V(-.42, .52, 2.30 + .03 * br), V(.40, .52, 2.52 - .03 * br)); feet = False; yaw = 5 * math.sin(t * .43); roll = 7 * math.sin(t * .31); hdp = 0; op = .5 * ease((mt - 5.5) / 1.5)
        elif mode == M.WINDOW:
            u = ((mt - 1.8) / 2.2) % 1 if mt > 1.8 else mt / 1.8 * .5 + .5; w = ease((u - .55) / .30) * (1 - ease((u - .945) / .05)); hit = u < .22; hz, fwd = 1.34, .10 * hit - .16 * w; pit, neck, hdp = 6 - 10 * w + 6 * hit, -6, 0; feet = False; yaw = -26 * w + 8 * hit; rate = 24; op = .25 + .55 * w
            arms = (V(-.20, .40, 2.30 + .03 * br), V(lerp(.08, .46, w), lerp(.47, -.14, w), lerp(2.42, 2.80, w)))
        elif mode == M.THROUGH:                                    # flat as a plank through the hole, down the wall on its hands, and only then upright
            k = ease((mt - 2.7) / 1.5); d = ease((mt - 1.75) / .9); hz = lerp(lerp(1.50, .72, d), hz, k); pit = lerp(lerp(88, 100, d), pit, k); up = ease((mt - 1.45) / .5); neck = lerp(12 - 58 * up, neck, k); hdp = lerp(-30 * up, hdp, k); fwd *= k; feet = mt > 2.75; rate = 18; op = .75 * ease((mt - 1.55) / .35) * (1 - k); flat = 1 - d; wx = math.copysign(3.42, x); roll = 9 * math.sin(t * 9) * (1 - d)
            if mt < 1.7: arms = tuple(V(sg * .15, self.inv.xformPoint(V(wx, y, 1.5)).y, 1.50 + .05 * sg) for sg in (-1, 1))
            elif k < .8: arms = (V(-.34, .86 - .3 * k, lerp(.95, .06, d) + .5 * k), V(.34, .98 - .4 * k, lerp(1.05, .06, d) + .5 * k))
        elif mode == M.RISE: k = ease((mt - 3.0) / 1.0); neck = lerp(36, neck, k); pit = lerp(4, pit, k); hdp = lerp(30, hdp, k); hz = lerp(1.32, hz, k); arms = (V(-.27, .04, .62 + .3 * k), V(.27, .04, .62 + .3 * k)) if k < .9 else None; feet = z > -.12; rate = 10
        elif mode == M.LOWER:
            k = ease((mt - 2.5) / .7); land = ease((mt - 3.05) / .12) * (1 - ease((mt - 3.2) / .5)); hz = 1.34 - .42 * land; pit = 4 + 30 * land; neck = -4 - 20 * land; fwd = 0; yaw = 46 * math.sin((mt - .6) * 2.4) * ease((mt - .7) / .4) * (1 - k); feet = mt > 3.05; rate = 16; op = .7 * ease((mt - 1.3) / .3) * (1 - ease((mt - 2.2) / .4))
            arms = (V(-.34, .10, 2.55 - .2 * math.sin(t * 2)), V(.34, .16, 2.70 + .1 * math.sin(t * 2.3))) if k < .5 else (V(-.42, .5, 1.1 - .9 * land), V(.42, .5, 1.1 - .9 * land))
        elif mode == M.VENTARM: arms = (V(-.3, .1, 1.7), V(.10, .12, 3.10 + .06 * math.sin(t * 14))); feet = False; pit = 0
        elif mode in (M.CLIMB, M.EXIT_POOL):
            k = ease((mt - 2.2) / 1.4) if mode == M.CLIMB else 1 - ease(mt / .7); hz = lerp(1.05, hz, k); pit = lerp(46, pit, k); neck = lerp(-34, neck, k); feet = z > -.35
            if mode == M.CLIMB and mt < 2.9: arms = tuple(self.inv.xformPoint(V(S.POOL[0] + sg * lerp(.75, .48, ease((mt - u) / .4)), S.POOL[1] - .98, lerp(-.5, .20, ease((mt - u) / .35)))) for sg, u in ((1, .15), (-1, .55))); arms = arms if self.h % 360 > 90 else arms[::-1]
            rate = 14
        elif mode == M.EXIT_VENT: k = ease(mt / .7); arms = (V(-.20, .12, lerp(1.4, 3.05, k)), V(.20, .12, lerp(1.4, 3.15, ease((mt - .15) / .7)))); pit *= 1 - k; neck *= 1 - k; hz = lerp(hz, 1.34, k); feet = z < .3; rate = 12
        hz = s("hz", hz + bob, rate); pit = s("pit", pit + 1.6 * br, rate); neck = s("neck", neck, rate); yaw = s("yaw", yaw, rate); roll = s("roll", roll, rate); fwd = s("fwd", fwd, rate); self.open = s("open", max(0, op), 16 if mode in (M.SCREAM, M.SWIPE) else 9)
        p, q = self.p, self.q; p["hips"] = V(0, fwd, hz); b = 1 - s("flat", flat, 14); self.fk("hips", euler(-pit * (1 - .70 * b), yaw * .15, roll * .3)); self.fk("spine1", euler(-pit * .22 * b, yaw * .2)); self.fk("spine2", euler(-pit * .24 * b, yaw * .3, roll * .4)); self.fk("chest", euler(-pit * .24 * b + br * 1.2, yaw * .35)); self.fk("neck", euler(-neck * .9 - 12, 0, roll))
        # the head finds you on its own, a little later than the body
        ly = lp = 0.0
        if look is not None and mode not in (M.CLIMB, M.EXIT_POOL, M.EXIT_VENT, M.VENTARM, M.LOWER, M.THROUGH) and not (mode == M.RISE and mt < 3.0):
            l = self.inv.xformPoint(V(*look)) - V(0, .3 + fwd, hz + .8); ly = max(-75, min(75, math.degrees(math.atan2(-l.x, l.y)))); lp = max(-50, min(40, math.degrees(math.atan2(l.z, math.hypot(l.x, l.y)))))
        elif mode in (M.LOOK, M.WALK): u = t * .37; ly = 55 * math.sin(u * 2.1) * ease(abs(math.sin(u)) * 1.6); lp = 8 * math.sin(u * 3.3)
        ly = s("ly", ly, 6); lp = s("lp", lp, 6); tw = math.sin(t * 23) * 1.5 * (math.sin(t * .9) > .86); self.fk("neck2", euler(-neck * .55 + (pit * .30 if not grab else 0), ly * .45, tw)); hq = euler(hdp + lp, ly + tw * 2, s("tilt", 14 * math.sin(t * .23) * (mode in (M.LOOK, M.CREEP, M.SEARCH, M.PORTHOLE)), 3))
        a = self.par["head"]; self.p["head"] = p[a] + q[a].xform(self.rest["head"] - self.rest[a]); q["head"] = hq * quat(V(0, 0, 1), yaw * .3); lag = s("hq", V(hdp + lp, ly, 0), 12); d = V(0, 1, 0); o = self.open * 58
        for n, sx, sz in (("petalUL", -1, 1), ("petalUR", 1, 1), ("petalDL", -1, -1), ("petalDR", 1, -1)): self.fk(n, quat(V(sz * .75, 0, -sx * .75).normalized(), o * (1.0 if sz > 0 else 1.15) + .8 * math.sin(t * 2.2 + sx)))
        # it does not fit under this ceiling: sink until the head does
        if not cling and mode not in (M.PORTHOLE, M.VENTARM, M.EXIT_VENT, M.CLIMB, M.EXIT_POOL, M.WINDOW, M.THROUGH, M.RISE, M.LOWER):
            over = s("over", max(0.0, p["head"].z + .17 + .16 * self.open - (ceiling - z)), 20)
            for n in ("hips", "spine1", "spine2", "chest", "neck", "neck2", "head", "petalUL", "petalUR", "petalDL", "petalDR"): p[n] = p[n] - V(0, 0, over)
        # arms
        self.fk("clavL", None); self.fk("clavR", None)
        for sg, sd in ((-1, "L"), (1, "R")):
            if quad: tg = self.plant("h" + sd, V(sg * (.30 if not cling else .52), .62 + (.12 if sg > 0 else 0), .05), dt, .52 if not cling else .25, .15 if not cling else .4, .16, ("hR" if sd == "L" else "hL",)); pole = V(sg * .8, -.6, .5); curl = -14
            elif arms is not None: tg = V(arms[0] if sg < 0 else arms[1]); pole = V(sg * .75, -.35, -.8); curl = 26 if not grab else 38; self.steps.pop("h" + sd, None)
            elif corr > .5 and mode in (M.WALK, M.CREEP, M.LOOK, M.SEARCH) and abs(x) < .95: wx = math.copysign(.84, sg * math.cos(math.radians(h))); wl = self.inv.xformPoint(V(wx, y, 0)); tg = self.plant("w" + sd, V(wl.x, .46, 1.36 + .12 * sg), dt, .46, .42, .10, ("wR" if sd == "L" else "wL",)); pole = V(sg * .5, -.7, -.6); curl = 8
            else: k = math.sin(t * max(.9, sp * 2.4) + (0 if sg < 0 else math.pi)) * min(1, .18 + sp * .4); tg = V(sg * (.40 + .03 * br), .10 + .30 * k + fwd * .4, .93 - .22 * hunch + .05 * abs(k)); pole = V(sg * .6, -1, 0); curl = 14 + 6 * br; self.steps.pop("w" + sd, None)
            tg = s("t" + sd, tg, 26 if quad else 14 if mode in (M.SWIPE, M.BASH) else 9); self.limb("arm" + sd, "fore" + sd, "hand" + sd, tg, s("pole" + sd, pole, 8)); curl = s("curl" + sd, curl, 10); q["hand" + sd] = quat(V(1, 0, 0), 62 if quad else -8) * q["fore" + sd]
            for i, f in enumerate("123"): w = curl * (1 + .15 * i) + 7 * math.sin(t * 1.9 + i * 1.3 + sg); self.fk("f" + f + sd, euler(w, 0, sg * (i - 1) * 9)); self.fk("g" + f + sd, euler(w * 1.3 + 6, 0, 0))
            self.fk("th" + sd, euler(curl * .5, 0, sg * 8))
            # legs
            if feet and not (mode in (M.CLIMB, M.EXIT_POOL) and z < -.2): tf = self.plant("f" + sd, V(sg * (.15 if not quad else .24), (-.02 if sg < 0 else .06) + (-.62 if quad else 0) + fwd * .5, .22), dt, .52 if quad else .30 + min(.2, sp * .1), .15 if quad else max(.24, .46 - sp * .08), .17, ("fR" if sd == "L" else "fL",))
            elif mode == M.THROUGH: q0 = self.inv.xformPoint(V(math.copysign(3.55, x), y, 1.52)); tf = V(sg * .07, min(-.35, max(-1.15, q0.y)), lerp(1.50, .5, ease((mt - 2.2) / .5))); self.steps.pop("f" + sd, None)
            else: tf = V(sg * .16, -.15 + .12 * math.sin(t * 2.4 + sg), hz - 1.05 + .06 * math.sin(t * 3 + sg)); self.steps.pop("f" + sd, None)
            tf = s("k" + sd, tf, 30); self.limb("leg" + sd, "shin" + sd, "foot" + sd, tf, V(sg * (.18 if not quad else .7), 1, 0)); st = self.steps.get("f" + sd); k = math.sin(math.pi * st["t"]) if st and st["t"] < 1 else 0; q["foot" + sd] = euler(-38 * k if feet else -50, 0, 0); self.p["toe" + sd] = p["foot" + sd] + q["foot" + sd].xform(self.rest["toe" + sd] - self.rest["foot" + sd]); q["toe" + sd] = euler(20 * k, 0, 0)
        self.apply(); self.strands(dt); g = .02 + (.35 if mode in (M.SCREAM, M.KILL) else .20 if mode == M.WINDOW else .05 if mode in M.SEA else 0) + (.12 if rage else 0); self.np.setShaderInput("look", (min(1, self.open * 2.5), s("wet", 1.0 if mode in (M.CLIMB, M.PORTHOLE, M.WINDOW, M.THROUGH, M.RISE) else .45, .06), s("eye", g, 5), float(rage)))


# ------------------------------------------------------------------------------------------------ the crew
class Crew(Body):
    def __init__(self, gfx, col): super().__init__(gfx, "crew", CREW, CREW_ENDS); self.np.setShaderInput("team", V(*col)); self.dead = 0.0; self.hold = None

    def update(self, dt, x, y, h, pitch, crouch, light, item, using, alive, held=0.0, water=0.0):
        self.t += dt; t = self.t; s = lambda k, v, r=10.0: self.s(k, v, r, dt); dtm = max(dt, 1e-3); self.vx += ((x - self.x) / dtm - self.vx) * min(1, dt * 10); self.vy += ((y - self.y) / dtm - self.vy) * min(1, dt * 10)
        if abs(x - self.x) + abs(y - self.y) > 1.5: self.vx = self.vy = 0; self.steps = {}
        self.x, self.y, self.h = x, y, h; sp = math.hypot(self.vx, self.vy); br = math.sin(t * 1.9); dead = s("dead", 0.0 if alive else 1.0, 5 if not alive else 99); lift = s("lift", held, 6); self.tiltx = -86 * ease(dead); swim = s("swim", water, 4); z = lerp(lift * .55 + swim, .13, ease(dead)); bh = s("bh", h, 14); self.set_root(x, y, z, bh); loose = lift > .1 or dead > .05 or swim > .05
        hz = s("hz", .95 - (.30 if crouch else 0) - (.02 if using else 0) - min(.06, sp * .014) + .018 * math.sin(t * sp * 5.0) * min(1, sp), 11); lean = s("lean", (24 if crouch else 3 + sp * 3.2) if not loose else -6, 8); p, q = self.p, self.q; pit = s("pit", max(-60, min(60, pitch)), 14); sw = math.sin(t * max(1.0, sp * 4.4)) * min(1, sp * .5)
        p["hips"] = V(.012 * math.sin(t * .8), -.05 if crouch else 0, hz); self.fk("hips", euler(-lean * .35, sw * 5)); self.fk("spine", euler(-lean * .4, -sw * 5)); self.fk("chest", euler(-lean * .25 + br * .9 + pit * .18, -sw * 5)); self.fk("neck", euler(lean * .5 + pit * .3, sw * 4)); a = self.par["head"]; p["head"] = p[a] + q[a].xform(self.rest["head"] - self.rest[a]); q["head"] = euler(pit * .75 + (28 * math.sin(t * 9) * (lift > .4)), 0, 3 * math.sin(t * .6))
        self.fk("clavL", None); self.fk("clavR", None); c = p["chest"]
        for sg, sd in ((-1, "L"), (1, "R")):
            if loose: tg = V(sg * .15, .34 + .05 * math.sin(t * 11 + sg), c.z + .10 + .05 * math.sin(t * 9 + sg * 2)) if lift > .3 else V(sg * .34, .16, c.z - .12); pole = V(sg, -.2, -.8)      # held: both hands claw at its fingers
            elif using: tg = V(sg * .20, .46 + .02 * math.sin(t * 5 + sg * 2), 1.02 + .02 * math.sin(t * 7 + sg)); pole = V(sg, -.4, -.7)
            elif sg > 0 and light: r = math.radians(pit); tg = c + V(.21, .36 * math.cos(r), -.13 + .36 * math.sin(r)); pole = V(.7, -.5, -.9)
            elif sg < 0 and item: tg = c + V(-.10, .34, -.20); pole = V(-.9, -.3, -.7)
            else: k = -sg * math.sin(t * max(1.0, sp * 4.4)) * min(1, sp * .42); tg = V(sg * (.27 + .01 * br), .06 + .30 * k + lean * .004, hz - .06 + .10 * abs(k) * min(1, sp * .4)); pole = V(sg * .3, -1, 0)
            self.limb("arm" + sd, "fore" + sd, "hand" + sd, s("t" + sd, tg, 13), pole); q["hand" + sd] = q["fore" + sd]
            if loose: tf = V(sg * .13, -.02 + .10 * math.sin(t * (10 if lift > .4 else 5) + sg * 2) * (lift > .4 or swim > .05), .12 + hz - .95)
            else: tf = self.plant("f" + sd, V(sg * .11, -.02 + (.10 if crouch and sg < 0 else 0), .09), dt, .20 + min(.22, sp * .09), max(.17, .36 - sp * .05), .09 + sp * .02, ("fR" if sd == "L" else "fL",))
            self.limb("leg" + sd, "shin" + sd, "foot" + sd, s("k" + sd, tf, 34), V(sg * .12, 1, 0)); st = self.steps.get("f" + sd); k = math.sin(math.pi * st["t"]) if st and st["t"] < 1 else 0; q["foot" + sd] = euler(-30 * k, 0, 0) if not loose else euler(-35, 0, 0); p["toe" + sd] = p["foot" + sd] + q["foot" + sd].xform(self.rest["toe" + sd] - self.rest["foot" + sd]); q["toe" + sd] = euler(14 * k, 0, 0) * q["foot" + sd]
        self.apply(); self.np.setShaderInput("blood", s("blood", 0.0 if alive else 1.0, 3))
