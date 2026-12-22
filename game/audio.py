# Ballast 1.3.0
"""Sound. Every noise in the boat has a place: it travels through the open doors to reach you, and a shut door muffles it."""
import json
import math
import os
import random

from panda3d.core import AudioManager, AudioSound, Filename

from . import shared as S
from .gfx import ASSETS


def smooth(a, b, rate, dt): return a + (b - a) * (1 - math.exp(-rate * dt))


class Loop:
    def __init__(self, a, name, pos, vol, pitch, reach):
        self.a, self.name, self.pos, self.vol, self.pitch, self.reach = a, name, pos, vol, pitch, reach; self.s = a.get(name, pos is not None); self.m = a.get(name + "_m", True) if pos is not None and name + "_m" in a.names else None; self.v = 0.0; self.mv = 0.0; self.p = pitch; self.dead = False; self.rate = 5.0
        for s in (self.s, self.m):
            if s: s.setLoop(True); s.setVolume(0); s.play(); s.setTime(random.random() * s.length()) if s.length() > 2 else None

    def stop(self, rate=5.0): self.vol = 0.0; self.dead = True; self.rate = rate


class Audio:
    def __init__(self, progress=lambda t: None):
        self.dir = os.path.join(ASSETS, "sounds"); self.info = json.load(open(os.path.join(self.dir, "sounds.json"))); self.names = {f[:-4] for f in os.listdir(self.dir) if f.endswith(".ogg")}
        self.am = AudioManager.createAudioManager(); self.ok = self.am.isValid(); self.am.setConcurrentSoundLimit(0); self.am.audio3dSetDropOffFactor(0.0); self.mm = AudioManager.createAudioManager(); self.fx, self.mus = .9, .7; self.cache = {}; self.loops = {}; self.live = []; self.last = {}; self.music = {}; self.ear = (0, 0, 1.6); self.room = S.CORRIDOR; self.head = 0.0; self.doors = [1.0] * 9; self.duck = 1.0; self.dull = 0.0; self.route = {}; self.groups = {}
        for n in self.names:
            b = n.rstrip("0123456789")
            if b != n and not n.startswith("sig_"): self.groups.setdefault(b, []).append(n)
        for i, n in enumerate(sorted(self.names)):
            if self.info.get(n.removesuffix("_m"), [9])[0] < 12: self.get(n, True)
            if i % 40 == 0: progress(f"Tuning the hydrophones  {i * 100 // len(self.names)}%")

    def get(self, name, positional):
        f = self.cache.get(name)
        if f is None: f = self.cache[name] = Filename.fromOsSpecific(os.path.join(self.dir, name + ".ogg"))
        return self.am.getSound(f, positional)

    def pick(self, name):
        """A name without a number means: any of its variations, but never the same one twice."""
        g = self.groups.get(name)
        if not g or name in self.names and name not in self.groups: return name
        c = [n for n in g if n != self.last.get(name)] or g; n = random.choice(c); self.last[name] = n; return n

    def hear(self, pos, reach):
        """(volume, muffled 0..1, direction) of a sound at pos for the listener."""
        x, y, z = pos; ex, ey, ez = self.ear; r = S.room_at(x, y) if abs(x) < 3.35 and -17.1 < y < 16.65 and z > -1 else S.OUTSIDE; muf = 0.0
        if r == self.room: vx, vy, vz = x, y, z; d = math.dist(pos, self.ear)
        elif r == S.OUTSIDE or self.room == S.OUTSIDE: vx, vy, vz = x, y, z; d = math.dist(pos, self.ear) * 1.1; muf = .75 if r == S.OUTSIDE else .9
        else:
            k = (self.room, r); q = self.route.get(k)
            if q is None: q = self.route[k] = S.room_route(self.room, r, self.doors)
            ds, shut = q
            if ds is None: return 0, 1, (0, 1, 0)
            px, py = ex, ey; d = 0
            for i in ds: d += math.hypot(S.DOORS[i][0] - px, S.DOORS[i][1] - py); px, py = S.DOORS[i][:2]
            d += math.hypot(x - px, y - py); vx, vy, vz = S.DOORS[ds[0]][0], S.DOORS[ds[0]][1], 1.2; near = math.hypot(vx - ex, vy - ey)
            if near < 1: w = 1 - near; vx, vy = vx * (1 - w) + x * w, vy * (1 - w) + y * w
            muf = min(1, .55 * shut + .16 * (len(ds) - (0 if near > 1 else near and (1 - near)))); d *= 1 + .35 * shut
        v = 1 / (1 + (max(0, d - .7) / (reach * .28)) ** 1.6) * max(0, 1 - d / (reach * 3.2)); return v * (1 - .45 * muf), max(muf, self.dull), (vx - ex, vy - ey, vz - ez)

    def place(self, s, dr):
        d = math.sqrt(sum(c * c for c in dr)) or 1; k = 1 / max(d, .6); s.set3dAttributes(dr[0] * k, dr[1] * k, dr[2] * k, 0, 0, 0)

    def play(self, name, pos=None, vol=1.0, pitch=1.0, reach=10.0, vary=.05):
        """One shot. pos None: inside your own head."""
        n = self.pick(name)
        if n not in self.names or not self.ok: return None
        pitch *= random.uniform(1 - vary, 1 + vary)
        if pos is None: s = self.get(n, False); s.setVolume(vol * self.fx * self.duck); s.setPlayRate(pitch); s.play(); return s
        v, m, d = self.hear(pos, reach); v *= vol * self.fx * self.duck
        if v < .004: return None
        out = None
        for q, k in ((n, 1 - m), (n + "_m", m)):
            if k < .12 or q not in self.names: continue
            s = self.get(q, True); s.setVolume(v * math.sqrt(k)); s.setPlayRate(pitch); self.place(s, d); s.play(); self.live.append((s, pos)); out = s
        return out

    def loop(self, key, name, pos=None, vol=1.0, pitch=1.0, reach=8.0, rate=5.0):
        """Keeps a loop going. Call it every frame; loops that are not asked for fade out."""
        l = self.loops.get(key)
        if l and l.name != name: l.stop(); self.loops[key, random.random()] = l; l = None
        if l is None:
            if vol <= 0.001: return
            l = self.loops[key] = Loop(self, name, pos, vol, pitch, reach)
        l.pos, l.vol, l.pitch, l.reach, l.keep, l.dead, l.rate = pos, vol, pitch, reach, True, False, rate

    def update(self, dt, ear, heading, room, doors, dull=0.0):
        self.ear = ear; self.room = room; self.dull = dull; key = tuple(d > .35 for d in doors)
        if key != getattr(self, "dk", None): self.dk = key; self.route = {}
        self.doors = doors; a = math.radians(heading); self.am.audio3dSetListenerAttributes(0, 0, 0, 0, 0, 0, -math.sin(a), math.cos(a), 0, 0, 0, 1)
        for k, l in list(self.loops.items()):
            if not getattr(l, "keep", False): l.vol = 0.0; l.dead = True
            l.keep = False
            if l.pos is not None: v, m, d = self.hear(l.pos, l.reach); self.place(l.s, d); l.m and self.place(l.m, d)
            else: v, m = 1.0, 0.0
            if not l.m: m = 0
            tv = v * l.vol * self.fx * self.duck; l.v = smooth(l.v, tv * math.sqrt(1 - m), l.rate, dt); l.mv = smooth(l.mv, tv * math.sqrt(m), l.rate, dt); l.p = smooth(l.p, l.pitch, 4, dt); l.s.setVolume(l.v); l.s.setPlayRate(l.p)
            if l.m: l.m.setVolume(l.mv); l.m.setPlayRate(l.p)
            if l.dead and l.v + l.mv < .003: l.s.stop(); l.m and l.m.stop(); del self.loops[k]
        self.live = [q for q in self.live if q[0].status() == AudioSound.PLAYING]
        for s, p in self.live: self.place(s, self.hear(p, 10)[2])
        for n, m in self.music.items():
            if abs(m[1] - m[2]) > .001: m[1] = m[1] + max(-dt * m[3], min(dt * m[3], m[2] - m[1]))
            m[0].setVolume(m[1] * self.mus)
            if m[1] <= .001 and m[2] == 0 and m[0].status() == AudioSound.PLAYING: m[0].stop()
        self.am.update(); self.mm.update()

    def song(self, name, vol=1.0, fade=.4, loop=True):
        """Fades a music layer to this volume."""
        m = self.music.get(name)
        if m is None:
            f = os.path.join(ASSETS, "music", name + ".ogg")
            if not os.path.exists(f): return
            m = self.music[name] = [self.mm.getSound(Filename.fromOsSpecific(f), False), 0.0, 0.0, fade]
        m[2], m[3] = vol, fade; m[0].setLoop(loop)
        if vol > 0 and m[0].status() != AudioSound.PLAYING: m[0].setVolume(m[1] * self.mus); m[0].setTime(0); m[0].play()

    def only(self, *keep, fade=.4):
        for n in self.music:
            if n not in keep: self.song(n, 0, fade)

    def stop_all(self):
        for l in self.loops.values(): l.s.stop(); l.m and l.m.stop()
        self.loops = {}; [s.stop() for s, _ in self.live]; self.live = []
