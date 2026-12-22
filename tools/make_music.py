"""Writes the music from nothing but numpy. Every loop is rendered on a circle, so the end runs into the beginning without a seam.
py -3 tools/make_music.py [names]"""
import os
import sys

import numpy as np
import soundfile as sf

SR = 44100; OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "music"); A = lambda n: 440 * 2 ** ((n - 69) / 12)


class Song:
    def __init__(s, sec, seed): s.n = int(sec * SR); s.b = np.zeros((2, s.n)); s.w = np.zeros((2, s.n)); s.r = np.random.default_rng(seed); s.sec = sec
    def add(s, x, t, vol=1.0, pan=0.0, wet=.5):
        """Mixes a mono note in at time t; whatever runs past the end wraps to the start."""
        i = (int(t * SR) + np.arange(len(x))) % s.n; l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        for c, g in ((0, l), (1, r)): np.add.at(s.b[c], i, x * vol * g * (1 - wet)); np.add.at(s.w[c], i, x * vol * g * wet)
    def env(s, d, a, r): n = int(d * SR); t = np.arange(n) / SR; return t, np.clip(t / a, 0, 1) ** 1.5 * np.clip((d - t) / r, 0, 1) ** 1.5
    def noise(s, n, lo, hi, tilt=0.0): f = np.fft.rfftfreq(n, 1 / SR); F = np.fft.rfft(s.r.standard_normal(n)); F *= 1 / (1 + (lo / np.maximum(f, 1)) ** 6) / (1 + (f / hi) ** 6) * np.maximum(f, 20) ** -tilt; x = np.fft.irfft(F, n); return x / (np.abs(x).max() + 1e-9)
    def strings(s, note, t, d, vol, pan=0, a=2.0, r=3.0, bright=6, trem=0.0, wet=.6):
        """A small section of detuned bowed strings."""
        q, e = s.env(d, a, r); x = np.zeros(len(q))
        for v in range(5):
            f = A(note) * 2 ** (s.r.normal(0, 6) / 1200); vib = np.cumsum(1 + .0025 * np.sin(2 * np.pi * (4.6 + .5 * s.r.random()) * q + s.r.random() * 6)) / SR; ph = 2 * np.pi * f * vib + s.r.random() * 6
            for h in range(1, int(min(26, 9000 / f)) + 1): x += np.sin(ph * h + s.r.random() * 6) / h * np.exp(-h / bright)
        if trem: x *= 1 - trem * (.5 + .5 * np.sin(2 * np.pi * (11 + s.r.random()) * q))
        s.add(x * e / 5, t, vol, pan, wet)
    def bell(s, note, t, vol, pan=0, d=6.0, wet=.75):
        q = np.arange(int(d * SR)) / SR; f = A(note); x = sum(g * np.sin(2 * np.pi * f * k * q + p) * np.exp(-q * z) for k, g, z, p in ((1, 1, .9, 0), (2.003, .45, 1.5, 1), (3.01, .22, 2.6, 2), (4.17, .12, 4, .3), (5.43, .08, 6, 1))) * np.clip(q / .004, 0, 1) * np.clip((d - q) / 1.0, 0, 1); s.add(x, t, vol, pan, wet)
    def drum(s, t, vol, f=52, d=1.1, pan=0, snap=.4, wet=.35):
        q = np.arange(int(d * SR)) / SR; x = np.sin(2 * np.pi * (f * q + f * 1.6 * (1 - np.exp(-q * 26)) / 26 * 3)) * np.exp(-q * 5.5) + snap * s.noise(len(q), 200, 2400) * np.exp(-q * 34); s.add(np.tanh(x * 1.8), t, vol, pan, wet)
    def drone(s, notes, vol, swell=.35):
        t = np.arange(s.n) / SR
        for i, n in enumerate(notes):
            for c in (0, 1):
                k = np.round(A(n) * (1 + s.r.normal(0, .0015)) * s.sec) / s.sec; x = sum(np.sin(2 * np.pi * k * h * t + s.r.random() * 6) / h ** 1.5 for h in range(1, 7)); w = 1 - swell + swell * np.sin(2 * np.pi * (s.r.integers(2, 6) / s.sec) * t + s.r.random() * 6); s.b[c] += x * w * vol * .6; s.w[c] += x * w * vol * .4
    def bed(s, vol, lo, hi, moves=3):
        t = np.arange(s.n) / SR
        for c in (0, 1): x = s.noise(s.n, lo, hi, .4) * (.55 + .45 * np.sin(2 * np.pi * moves / s.sec * t + c * 1.7)); s.w[c] += x * vol
    def finish(s, name, rt=4.5, wet=1.0, peak=.80, loop=True, cut=9000):
        m = max(s.n, int((rt + 1) * SR)) if not loop else s.n; y = np.zeros((2, m))
        for c in (0, 1):
            k = int(min(rt * SR, m)); t = np.arange(k) / SR; ir = s.r.standard_normal(k) * np.exp(-6.9 * t / rt) * np.clip(t / .02, 0, 1); I = np.fft.rfft(ir, m); f = np.fft.rfftfreq(m, 1 / SR); I *= 1 / (1 + (f / 3600) ** 2) * f / (f + 120); I /= np.sqrt((ir ** 2).sum()); x = np.zeros(m); x[:s.n] = s.w[c]; q = np.zeros(m); q[:s.n] = s.b[c]; Y = np.fft.rfft(x) * I * wet + np.fft.rfft(q); f = np.fft.rfftfreq(m, 1 / SR); y[c] = np.fft.irfft(Y * f ** 2 / (f ** 2 + 24 ** 2) / (1 + (f / cut) ** 4), m)
        y = np.tanh(y / np.abs(y).max() * 1.35); y *= peak / np.abs(y).max()
        if not loop: y *= np.clip((m / SR - np.arange(m) / SR) / 2.5, 0, 1)
        os.makedirs(OUT, exist_ok=True); f = os.path.join(OUT, name + ".ogg"); z = y.T.astype(np.float32)
        with sf.SoundFile(f, "w", SR, 2, format="OGG", subtype="VORBIS") as h: [h.write(z[i:i + 8192]) for i in range(0, len(z), 8192)]      # libsndfile crashes on one long block
        q, _ = sf.read(f); j = np.abs(q[0] - q[-1]).max(); print(f"{name}: {len(q) / SR:.1f} s, peak {np.abs(q).max():.2f}, rms {20 * np.log10(np.sqrt((q ** 2).mean())):.1f} dB, seam {j:.3f}, {os.path.getsize(f) // 1024} KB")


def menu():
    s = Song(96, 1); s.drone([26, 38], .10); s.bed(.05, 90, 500)                                     # D minor, slow, almost a lullaby
    for i, (ch, top) in enumerate((((50, 57, 65), 74), ((46, 53, 62), 73), ((43, 55, 62), 70), ((45, 52, 61), 69), ((50, 57, 65), 77), ((46, 53, 65), 74), ((41, 53, 60), 72), ((45, 57, 61), 69))):
        t = i * 12; [s.strings(n, t, 14.5, .13, (j - 1) * .5, 3.5, 4.5, 4) for j, n in enumerate(ch)]
        for k, (o, d) in enumerate(((0, 0), (3, -5), (6, -9 if i % 2 else -7), (9, -12))): s.bell(top + d, t + o + s.r.normal(0, .03), .085 if k == 0 else .055, s.r.uniform(-.5, .5))
    for t in (7.2, 31.2, 55.2, 79.2): q = np.arange(int(3.5 * SR)) / SR; s.add(np.sin(2 * np.pi * 1180 * q) * np.exp(-q * 2.2) * np.clip(q / .006, 0, 1), t, .028, .6, .92)
    s.finish("menu", 6.0, 1.1, .72)


def dread():
    s = Song(80, 2); s.drone([22, 29], .12, .5); s.bed(.10, 40, 260, 4); s.bed(.02, 900, 2600, 5)
    for i in range(9): n = s.r.choice([53, 54, 58, 60, 65, 66]); t = i * 8.9 + s.r.uniform(-1, 1); s.strings(n, t, 11, .045, s.r.uniform(-.8, .8), 5, 5, 3, 0, .85); i % 2 and s.strings(n + 1, t + 2, 9, .034, s.r.uniform(-.8, .8), 4, 4.5, 3, 0, .9)
    for i in range(7): s.bell(s.r.choice([34, 41, 46, 47]) - 3, s.r.uniform(0, 78), .07, s.r.uniform(-.7, .7), 7, .9)
    s.finish("dread", 7.0, 1.2, .66)


def near():
    s = Song(32, 3); s.drone([25, 26], .10, .5)
    for i in range(8): [s.strings(n, i * 4 + j * .4, 5.6, .055, s.r.uniform(-.9, .9), 1.4, 1.8, 7, .75, .5) for j, n in enumerate((73, 74, 79, 80))]
    for i in range(16): s.drum(i * 2, .42, 40, 1.4, 0, .08, .4); s.drum(i * 2 + .34, .26, 38, 1.2, 0, .05, .4)
    s.finish("near", 3.5, .9, .66)


def chase():
    b = 60 / 152; s = Song(64 * b, 4); s.drone([26], .07, .2)
    for i in range(128):
        t = i * b / 2; bar = i // 8 % 4; n = (38, 38, 39, 38, 44, 38, 39, 41)[i % 8] + (0, 0, 1, -1)[bar]; q, e = s.env(b * .46, .006, .07); f = A(n); x = sum(np.sin(2 * np.pi * f * h * q + h) / h * np.exp(-h / 9) for h in range(1, 22)); s.add(np.tanh(x * 1.6) * e, t, .22 if i % 4 else .30, -.35, .25); s.add(np.tanh(x * 1.6) * e, t + .012, .16, .45, .3)
    for i in range(64):
        t = i * b; s.drum(t, .85 if i % 4 in (0, 3) else .45, 50, .8, 0, .5, .22)
        if i % 8 in (2, 5): s.drum(t + b / 2, .55, 62, .6, .4, .6, .25)
        if i % 16 > 12: s.drum(t + b / 4, .4, 74, .5, -.4, .7, .25); s.drum(t + b * .75, .4, 74, .5, .4, .7, .25)
    for i in range(8): [s.strings(n + (0, 1, 0, -1)[i % 4], i * 8 * b, 8 * b + .6, .075, (j - 1.5) * .5, .12, .8, 9, .55, .35) for j, n in enumerate((62, 63, 68, 74))]; [s.strings(n, i * 8 * b + 6 * b, 2 * b, .16, 0, .25, .12, 10, 0, .4) for n in (45, 46, 51)]
    s.finish("chase", 1.6, .7, .82, cut=12000)


def win():
    s = Song(13, 5)
    for t, ch in ((0, (38, 50, 57, 62)), (3.2, (43, 50, 59, 66)), (6.4, (45, 52, 61, 69)), (9.4, (38, 50, 57, 66, 74))): [s.strings(n, t, 5.0, .14, (j - 1.5) * .4, 1.2, 2.2, 7) for j, n in enumerate(ch)]
    for t, n in ((0, 74), (1.6, 69), (3.2, 71), (4.8, 74), (6.4, 76), (8, 73), (9.4, 78)): s.bell(n, t, .12, .2)
    s.finish("win", 5, 1, .75, False)


def lose():
    s = Song(13, 6); s.drum(0, .9, 34, 3, 0, .2, .7); s.drum(5.5, .6, 31, 3, 0, .1, .8)
    for t, ch in ((0, (38, 45, 53, 56)), (5.5, (37, 44, 52, 55))): [s.strings(n, t, 7.4, .13, (j - 1.5) * .5, 1.8, 3.6, 5) for j, n in enumerate(ch)]
    for t, n in ((1.5, 68), (3.6, 65), (6.6, 64), (9.4, 61)): s.bell(n, t, .10, -.2)
    s.finish("lose", 7, 1.1, .75, False)


if __name__ == "__main__": [globals()[n]() for n in (sys.argv[1:] or ["menu", "dread", "near", "chase", "win", "lose"])]
