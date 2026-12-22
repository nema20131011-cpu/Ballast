"""Models the submarine, its loose parts, the cave and the exterior. Writes assets/models/world.npz.
Usage: py -3 tools/build_sub.py"""
import os
import sys
import time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "..")]
from meshkit import *                                                                                   # noqa
from game import shared as S                                                                            # noqa

R, HZ = S.HULL_R, S.HULL_Z
CREAM, SEA, DARK, OLIVE, BLACK, GREY, RED, BRASS, WHITE = (.70, .67, .54), (.23, .35, .29), (.16, .17, .17), (.30, .32, .20), (.10, .10, .10), (.42, .43, .42), (.60, .08, .05), (.75, .55, .22), (.85, .85, .82)
PIPE_COLS = [(.50, .50, .46), (.33, .42, .36), (.55, .30, .12), (.62, .60, .50), (.20, .28, .36), (.52, .10, .07)]
rooms = [Mesh(i) for i in range(8)]
parts = {}


def hull_x(z): return np.sqrt(max(0, R * R - (z - HZ) ** 2))
def ang(z): return np.arcsin((z - HZ) / R)


def hull_panel(m, side, y0, y1, z0, z1, col, holes=(), mat=PAINT, dr=0.0, seg=7):
    """Piece of the curved pressure hull seen from inside, with round holes for the portholes."""
    a0, a1 = ang(z0), ang(z1); r = R - dr
    def P(y, a): return np.stack([side * r * np.cos(a), y, HZ + r * np.sin(a)], -1)
    for (hy, hz, hr) in holes:
        if y0 < hy < y1 and z0 < hz < z1:
            ha = ang(hz); t = np.linspace(0, 2 * np.pi, 49); cy, ca = np.cos(t), np.sin(t)
            k = np.minimum(np.where(cy > 0, (y1 - hy) / np.maximum(cy, 1e-6), (hy - y0) / np.maximum(-cy, 1e-6)), np.where(ca > 0, (a1 - ha) * r / np.maximum(ca, 1e-6), (ha - a0) * r / np.maximum(-ca, 1e-6)))
            q = np.linspace(0, 1, 5)[:, None]; d = hr + (k - hr) * q; G = P(hy + cy * d, ha + ca * d / r); uv = np.stack([hy + cy * d, ca * d], 2)
            m.grid(G, mat, col, uv, flip=side > 0); return
    y = np.linspace(y0, y1, 2); a = np.linspace(a0, a1, seg); Y, A = np.meshgrid(y, a, indexing="ij")
    m.grid(P(Y, A), mat, col, np.stack([Y, A * R], 2), flip=side > 0)


def arc_beam(m, y, z0, z1, side, w=.07, d=.10, col=SEA, mat=PAINT):
    a = np.linspace(ang(z0), ang(z1), 12); prof = [(-w, 0), (-w, .012), (-.012, .012), (-.012, d - .012), (-w * .8, d - .012), (-w * .8, d), (w * .8, d), (w * .8, d - .012), (.012, d - .012), (.012, .012), (w, .012), (w, 0)]
    for (p0, q0), (p1, q1) in zip(prof, prof[1:]):
        G = np.array([[[side * (R - q) * np.cos(t), y + p, HZ + (R - q) * np.sin(t)] for p, q in ((p0, q0), (p1, q1))] for t in a]); c = G[5].mean(0)
        n = np.cross(G[6, 0] - G[5, 0], G[5, 1] - G[5, 0]); mid = np.array([side * (R - d / 2) * np.cos(a[5]), y, HZ + (R - d / 2) * np.sin(a[5])])
        m.grid(G, mat, col, flip=np.dot(n, c - mid) < 0)
    for t in a[1:-1:2]:
        n = -np.array([side * np.cos(t), 0, np.sin(t)])
        for s in (-1, 1): m.rivet(np.array([side * R * np.cos(t), y + s * w * .7, HZ + R * np.sin(t)]) + n * .012, n, .011)


def rrect(w, h, r, n=6):
    """Rounded rectangle outline, centred on x, standing on z = 0."""
    o = []
    for cx, cz, a in ((w / 2 - r, r, -90), (w / 2 - r, h - r, 0), (-w / 2 + r, h - r, 90), (-w / 2 + r, r, 180)):
        for t in np.radians(np.linspace(a, a + 90, n)): o.append((cx + r * np.cos(t), cz + r * np.sin(t)))
    return np.array(o + [o[0]])


def sweep(m, path, prof, mat, col, **k):
    """Runs a small profile (out, depth) round a closed outline in the xz plane."""
    P = np.asarray(path); d = np.roll(P[:-1], -1, 0) - np.roll(P[:-1], 1, 0); n = unit(np.stack([d[:, 1], -d[:, 0]], 1)); n = np.vstack([n, n[:1]])
    for (a0, b0), (a1, b1) in zip(prof, prof[1:]):
        G = np.stack([np.stack([P[:, 0] + n[:, 0] * a, np.full(len(P), b), P[:, 1] + n[:, 1] * a], 1) for a, b in ((a0, b0), (a1, b1))], 1); m.grid(G, mat, col, **k)


def bulkhead(m, x0, x1, z0, z1, col_lo, col_hi, doors=(), thick=.0):
    """Flat wall in the local xz plane, facing -y. doors: centre positions along x."""
    s = x0; spans = []
    for d in sorted(doors):
        a, b = d - S.DOOR_W / 2, d + S.DOOR_W / 2; spans.append((s, a, z0, z1)); spans.append((a, b, S.DOOR_H, z1)); s = b
        o = rrect(S.DOOR_W, S.DOOR_H, .20); o[:, 0] += d; sq = []                 # fill the rounded corners of the hatch
        for px, pz in o:
            c = np.array([px - d, pz - S.DOOR_H / 2]); k = min(S.DOOR_W / 2 / max(abs(c[0]), 1e-6), S.DOOR_H / 2 / max(abs(c[1]), 1e-6)); sq.append((d + c[0] * k, S.DOOR_H / 2 + c[1] * k))
        G = np.stack([np.stack([o[:, 0], o[:, 0] * 0, o[:, 1]], 1), np.stack([np.array(sq)[:, 0], o[:, 0] * 0, np.array(sq)[:, 1]], 1)], 1); m.grid(G, PAINT, col_hi, uv=G[:, :, [0, 2]])
        sweep(m, o, [(.0, .10), (-.012, .09), (-.012, -.035), (.0, -.05), (.07, -.05), (.085, -.035), (.085, .0)], STEEL, (.62, .64, .60))
        for q in np.linspace(0, len(o) - 2, 20).astype(int): c = o[q] - [d, S.DOOR_H / 2]; c = unit(c) * .045; m.rivet([o[q][0] + c[0], -.05, o[q][1] + c[1]], [0, -1, 0], .011)
    spans.append((s, x1, z0, z1))
    for a, b, lo, hi in spans:
        if b - a < .01 or hi - lo < .01: continue
        for u, v, c in ((lo, min(hi, 1.12), col_lo), (max(lo, 1.12), hi, col_hi)):
            if v - u > .01: m.quad([a, 0, u], [b, 0, u], [b, 0, v], [a, 0, v], PAINT, c, (a, u))
        if lo < .1: m.box(a, -.012, 1.105, b, .004, 1.135, PAINT, (.28, .06, .04), .004); m.box(a, -.02, 0, b, .004, .10, RUBBER, (.5, .5, .5), .006)
        if b - a > .7 and lo < .1:
            for x in np.arange(a + .35, b - .2, .62): m.box(x - .02, -.05, .1, x + .02, .004, hi, PAINT, tuple(np.array(col_hi) * .8), .006)


def pipe_run(m, y0, y1, x, z, r, col, mat=PAINT, valve=None, every=1.6, rx=0):
    m.tube([[x, y0, z], [x, y1, z]], r, mat, col, 10, caps=False)
    for y in np.arange(y0 + .5 + (hash((round(x * 100), round(z * 100))) % 7) * .1, y1 - .2, every):
        m.cyl([x, y - .035, z], [x, y - .006, z], r * 1.55, STEEL, GREY, 12); m.cyl([x, y + .006, z], [x, y + .035, z], r * 1.55, STEEL, GREY, 12)
    if valve is not None:
        m.cyl([x, valve - .09, z], [x, valve + .09, z], r * 1.5, BARE, BRASS, 12); m.cyl([x, valve, z], [x, valve, z - r - .10], r * .5, BARE, (.6, .6, .55), 8)
        with m.at(x, valve, z - r - .10): m.wheel(.085, RED if valve > 0 else (.12, .25, .5), 5)


def cable(m, pts, r=.008, col=BLACK, sag=.05, n=8):
    P = []
    for a, b in zip(pts, pts[1:]):
        a, b = np.array(a, float), np.array(b, float); t = np.linspace(0, 1, n)[:, None]; q = a + (b - a) * t; q[:, 2] -= (4 * t * (1 - t))[:, 0] * sag; P += list(q[:-1])
    m.tube(P + [pts[-1]], r, RUBBER, col, 6, caps=False)


def lamp(m, x, y, z):
    """Caged bulkhead light hanging from the ceiling. The glass lights up with the room."""
    with m.at(x, y, z):
        m.cyl([0, 0, .06], [0, 0, .02], .10, STEEL, GREY, 16); m.ball(.075, RUBBER, (3.2, 2.9, 2.3), 14, top=0.05, sz=1.15, glow=2.0)
        for a in range(4):
            t = np.radians(a * 45); p = [[np.cos(t) * .094 * np.sin(b), np.sin(t) * .094 * np.sin(b), .02 - .115 * np.cos(b)] for b in np.linspace(-np.pi / 2, np.pi / 2, 9)]; m.tube(p, .0045, BARE, (.35, .35, .33), 5, caps=False)
        with m.at(0, 0, -.045): m.torus(.082, .0045, BARE, (.35, .35, .33), 16, 5)


def grille(m, x, y, z):
    with m.at(x, y, z):
        for a in range(4):
            with m.at(rz=90 * a): m.box(-.36, -.36, -.03, .36, -.30, 0, STEEL, (.6, .62, .6), .006)
        for t in np.linspace(-.26, .26, 9):
            with m.at(0, t, -.012, rx=32): m.box(-.31, -.026, -.003, .31, .026, .003, BARE, (.30, .30, .29), .001)
        for sx in (-.33, .33):
            for sy in (-.33, .33): m.rivet([sx, sy, -.03], [0, 0, -1], .013)


# ------------------------------------------------------------------------------- rooms
def build_shell():
    win = (0.0, 1.85, .72)
    for i, (x0, y0, x1, y1, h) in enumerate(S.ROOMS):
        m = rooms[i]; full = i in (S.ENGINE, S.BAY); hz = [p for p in S.PORTHOLES if p[3] == i]
        # floor
        for y in np.arange(y0 - .1, y1 + .1, 1.0):
            e = min(y + 1.0, y1 + .1); w0, w1 = (-hull_x(0), hull_x(0)) if full else (x0 - .25 if x0 < -2 else x0 - .02, x1 + .25 if x1 > 2 else x1 + .02)
            px, py, ph = S.POOL
            if i == S.BAY and y < py + ph and e > py - ph:
                for a, b, c, d in ((w0, y, px - ph, e), (px + ph, y, w1, e), (px - ph, y, px + ph, min(e, py - ph)), (px - ph, max(y, py + ph), px + ph, e)):
                    if c - a > .01 and d - b > .01: m.quad([a, b, 0], [c, b, 0], [c, d, 0], [a, d, 0], FLOOR, (.95, .94, .90), (a, b))
            else: m.quad([w0, y, 0], [w1, y, 0], [w1, e, 0], [w0, e, 0], FLOOR, (.95, .94, .90), (w0, y))
        # ceiling
        for y in np.arange(y0 - .1, y1 + .1, 1.0):
            e = min(y + 1.0, y1 + .1); w0, w1 = (-hull_x(h), hull_x(h)) if full else (x0 - .25 if x0 < -2 else x0 - .02, x1 + .25 if x1 > 2 else x1 + .02)
            m.quad([w1, y, h], [w0, y, h], [w0, e, h], [w1, e, h], PAINT, tuple(np.array(CREAM) * .72), (w0, y))
            m.box(w0, y - .03, h - .07, w1, y + .03, h, PAINT, tuple(np.array(CREAM) * .6), .006)
        # curved hull
        for side in ([-1, 1] if full else [-1] if x0 < -2 else [1] if x1 > 2 else []):
            hs = [(p[1], p[2], .19) for p in hz if p[0] == side]; ys = list(np.arange(np.ceil(y0), y1, 1.0)); ys = [y0 - .1] + [v for v in ys if v > y0 + .15 and v < y1 - .15] + [y1 + .1]
            for a, b in zip(ys, ys[1:]):
                near = [q for q in hs if a <= q[0] <= b]
                if near and not (near[0][0] - a > .25 and b - near[0][0] > .25): near = []
                hull_panel(m, side, a, b, 0, 1.12, SEA); hull_panel(m, side, a, b, 1.12, h, CREAM, near)
            for v in ys[1:-1]: arc_beam(m, v, 0, h, side, col=tuple(np.array(SEA) * .85))
            arcz = ang(1.12); y = np.linspace(y0, y1, 2); m.box(*sorted((side * (R * np.cos(arcz) - .012), side * R * np.cos(arcz)))[:1], y0, 1.10, max(side * (R * np.cos(arcz) - .012), side * R * np.cos(arcz)), y1, 1.135, PAINT, (.28, .06, .04), .003)
            for p in hz:
                if p[0] != side: continue
                a = ang(p[2]); d = np.degrees(a)
                with m.at(side * R * np.cos(a), p[1], HZ + R * np.sin(a), rz=0, ry=-side * (90 + d) if side > 0 else 90 + d):
                    m.torus(.215, .035, BARE, (.52, .42, .25), 30, 8); m.torus(.262, .02, STEEL, GREY, 30, 6); m.bolts([0, 0, .012], [0, 0, 1], .24, 10, .015, col=(.55, .5, .4)); m.lathe([(.19, -.16), (.19, 0)], RUST, (.5, .5, .5), 24)
        # flat walls. each is seen from inside its own room
        dy = [(d[0], d[1], d[3], d[4]) for d in S.DOORS if d[2] == "y"]; dx = [(d[0], d[1], d[3], d[4]) for d in S.DOORS if d[2] == "x"]
        W = hull_x(1.0) + .02
        for yy, sg in ((y0, 1), (y1, -1)):                                                       # stern and bow walls
            if i == S.ENGINE and yy == y0 or i == S.BAY and yy == y1: continue
            ds = [d[0] for d in dy if i in d[2:] and abs(d[1] - yy) < .2]; a, b = (-W, W) if full else (x0 - .32 if x0 < -2 else x0 - .02, x1 + .32 if x1 > 2 else x1 + .02)
            with m.at(0, yy, 0, rz=180 if sg > 0 else 0): bulkhead(m, *((-b, -a) if sg > 0 else (a, b)), 0, h, SEA, CREAM, [(-d if sg > 0 else d) for d in ds])
        if not full:
            for xx, sg in ((x0, 1), (x1, -1)):
                if abs(xx) > 2: continue
                ds = [d[1] for d in dx if i in d[2:] and abs(d[0] - xx) < .12]
                with m.at(xx, 0, 0, rz=90 if sg > 0 else -90): bulkhead(m, *((y0, y1) if sg > 0 else (-y1, -y0)), 0, h, SEA, CREAM, [(d if sg > 0 else -d) for d in ds])
    # stern wall of the engine room, bow wall with the big window
    m = rooms[S.ENGINE]
    with m.at(0, -17.0, 0, rz=180): bulkhead(m, -3.62, 3.62, 0, 2.95, SEA, CREAM)
    with m.at(0, -17.0, .75, rx=-90): m.lathe([(.55, -.02), (.55, .10), (.42, .16), (.30, .18), (.16, .20), (.16, .5)], STEEL, GREY, 26); m.bolts([0, 0, .10], [0, 0, 1], .49, 14, .02)
    m = rooms[S.BAY]; t = np.linspace(0, 2 * np.pi, 97); cx, cz = np.cos(t), np.sin(t); out = []
    for c, s in zip(cx, cz):
        lo, hi = win[2], 6.0
        for _ in range(26):
            k = (lo + hi) / 2; px, pz = win[0] + c * k, win[1] + s * k; ok = 0 <= pz <= 2.95 and abs(px) < hull_x(pz) + .02; lo, hi = (k, hi) if ok else (lo, k)
        out.append(lo)
    q = np.linspace(0, 1, 5)[:, None]; d = win[2] + (np.array(out) - win[2]) * q; X, Z = win[0] + cx * d, win[1] + cz * d
    col = np.where((Z < 1.12)[..., None], np.array(SEA), np.array(CREAM)); m.grid(np.stack([X, X * 0 + 16.6, Z], 2), PAINT, col, np.stack([X, Z], 2), flip=False)
    with m.at(0, 16.6, win[1], rx=90):
        m.torus(win[2] + .04, .055, BARE, (.50, .41, .26), 56, 10); m.torus(win[2] + .15, .03, STEEL, GREY, 56, 6); m.bolts([0, 0, .03], [0, 0, 1], win[2] + .10, 28, .018, col=(.55, .5, .4)); m.lathe([(win[2], -.35), (win[2], 0)], RUST, (.45, .45, .45), 56)


def build_pipes():
    r = np.random.default_rng(11); m = rooms[S.CORRIDOR]
    for j, (x, z, rad) in enumerate(((-.76, 2.16, .055), (-.62, 2.20, .035), (-.50, 2.17, .045), (.52, 2.19, .04), (.66, 2.15, .06), (.80, 2.20, .03), (-.82, 1.98, .03))):
        pipe_run(m, -8, 8, x, z, rad, PIPE_COLS[j % 6], valve=[-6.6, None, 4.6, None, 1.1, None, -1.7][j] if j != 6 else None, every=1.9)
    for y in np.arange(-7.4, 8, 1.55): m.box(-.88, y - .02, 2.235, .88, y + .02, 2.26, STEEL, GREY, .004)
    cable(m, [[.34, y, 2.24] for y in np.arange(-7.4, 8, 1.55)], .011, sag=.06); cable(m, [[.29, y, 2.24] for y in np.arange(-7.4, 8, 1.55)], .008, (.25, .05, .04), .08); cable(m, [[-.3, y, 2.24] for y in np.arange(-7.4, 8, 1.55)], .009, sag=.05)
    m.box(-.36, -8, .002, .36, 8, .014, RUBBER, (.85, .85, .85), .005)
    for s in (-1, 1):
        for a, b in ((-7.6, -6.3), (-4.8, -3.4), (-1.6, 1.8), (3.6, 4.7), (6.3, 7.6)):
            x = s * .83; m.tube([[s * .9, a, .98], [x, a, .98], [x, b, .98], [s * .9, b, .98]], .016, BARE, (.55, .55, .5), 8, caps=False)
    for y, s in ((-7.0, 1), (6.9, -1)):                                                                 # fire extinguishers
        with m.at(s * .79, y, .28): m.cyl([0, 0, 0], [0, 0, .44], .068, PAINT, RED, 16, .03); m.cyl([0, 0, .44], [0, 0, .50], .02, BARE, BRASS, 8); m.tube([[0, 0, .49], [0, .07, .47], [0, .08, .25]], .009, RUBBER, BLACK, 6); m.box(-.075, -.075, .18, .075, .075, .21, STEEL, GREY, .004)
    for y, s in ((-1.0, -1), (4.7, 1), (.9, 1)):                                                         # junction boxes
        with m.at(s * .885, y, 1.55, rz=90 if s < 0 else -90): m.box(-.13, -.07, -.17, .13, .01, .17, PAINT, OLIVE); m.bolts([0, -.07, 0], [0, -1, 0], .13, 4, .01); [m.tube([[x, -.03, .17], [x, -.03, .62]], .014, BARE, (.4, .4, .38), 8, caps=False) for x in (-.06, .05)]
    for i in (S.ENGINE, S.BAY):
        m = rooms[i]; y0, y1 = S.ROOMS[i][1], S.ROOMS[i][3]
        for j, (x, z, rad) in enumerate(((-2.75, 2.72, .08), (-2.52, 2.80, .045), (-2.35, 2.76, .05), (2.78, 2.70, .07), (2.55, 2.80, .05), (1.5, 2.82, .06), (-1.3, 2.84, .04), (-3.32, .42, .07), (3.32, .42, .06))): pipe_run(m, y0, y1, x, z, rad, PIPE_COLS[(j + i) % 6], valve=y0 + 2.6 + j * .7 if j in (0, 3) else None, every=2.1)
        cable(m, [[.55, y, 2.88] for y in np.arange(y0 + .1, y1, 1.0)], .012, sag=.09); cable(m, [[.62, y, 2.88] for y in np.arange(y0 + .1, y1, 1.0)], .01, (.3, .06, .04), .12)
    for i in (S.QUARTERS, S.LISTEN, S.LAB, S.CONTROL):
        m = rooms[i]; x0, y0, x1, y1, h = S.ROOMS[i]; s = -1 if x0 < 0 else 1
        for j, (dx, z, rad) in enumerate(((.32, h - .16, .06), (.50, h - .12, .035), (.62, h - .13, .045), (2.05, h - .13, .05))): pipe_run(m, y0, y1, s * (3.32 - dx + .05), z, rad, PIPE_COLS[(j * 2 + i) % 6], every=2.3, valve=y0 + 3.1 if j == 0 else None)
        pipe_run(m, y0, y1, s * 3.40, .16, .045, PIPE_COLS[(i + 3) % 6]); cable(m, [[s * 1.5, y, h - .05] for y in np.arange(y0 + .1, y1, 1.0)], .01, sag=.07)
    for x, y, i in S.VENTS: grille(rooms[i], x, y, S.ROOMS[i][4] + .004)
    for x, y, z, i in LAMPS: lamp(rooms[i], x, y, z)
    for i, c in enumerate(S.CAMS):                                                                      # the cameras themselves
        m = rooms[c[5]]
        with m.at(c[0], c[1], c[2], rz=c[3], rx=c[4]): m.box(-.045, -.17, -.02, .045, .0, .06, PAINT, (.55, .55, .52)); m.cyl([0, 0, .02], [0, .035, .02], .026, RUBBER, BLACK, 12); m.at(.03, .003, .045); m.lampdot((4, .1, .05), .006, 1); m.__exit__(); m.box(-.012, -.12, .06, .012, -.09, .25, STEEL, GREY, .003)


LAMPS = S.LAMPS


# ------------------------------------------------------------------------------- furniture
def panel(m, w, h, seed, dense=1.0, col=(.30, .33, .30)):
    """Instrument panel in the local xz plane, facing -y, lower left corner at the origin."""
    r = np.random.default_rng(seed); m.box(0, -.02, 0, w, .02, h, PAINT, col, .008); used = []
    for x in (.03, w - .03):
        for z in (.03, h - .03): m.rivet([x, -.02, z], [0, -1, 0], .009)
    for _ in range(int(60 * dense)):
        k = r.choice(["gauge", "knobs", "lights", "switches", "plate", "slider"], p=[.28, .2, .18, .18, .06, .10]); sz = dict(gauge=(.15, .15), knobs=(.20, .07), lights=(.18, .05), switches=(.20, .08), plate=(.14, .05), slider=(.07, .15))[k]
        if k == "gauge" and r.random() < .35: sz = (.21, .21)
        x, z = r.uniform(.04, max(.05, w - sz[0] - .04)), r.uniform(.04, max(.05, h - sz[1] - .04))
        if x + sz[0] > w - .03 or z + sz[1] > h - .03 or any(x < a + c + .015 and x + sz[0] > a - .015 and z < b + d + .015 and z + sz[1] > b - .015 for a, b, c, d in used): continue
        used.append((x, z, *sz)); cx, cz = x + sz[0] / 2, z + sz[1] / 2
        if k == "gauge":
            with m.at(cx, -.024, cz, rx=90): m.gauge(sz[0] * .42)
        elif k == "knobs":
            for t in (0, 1, 2):
                with m.at(x + .035 + t * .065, -.02, cz, rx=90, rz=0): m.at(rz=r.uniform(-120, 120)); m.knob(.021); m.__exit__()
        elif k == "lights":
            for t in range(4):
                c = [(3.2, .25, .1), (.3, 3, .4), (3, 1.9, .2), (.3, .32, .3)][r.choice(4, p=[.15, .3, .2, .35])]
                with m.at(x + .025 + t * .042, -.02, cz, rx=90): m.cyl([0, 0, -.002], [0, 0, .006], .015, BARE, (.4, .4, .38), 10); m.at(0, 0, .005); m.lampdot(c, .010, 1.0 if max(c) > 1 else 0); m.__exit__()
        elif k == "switches":
            for t in range(4): m.box(x + .012 + t * .05, -.026, cz - .025, x + .036 + t * .05, -.018, cz + .025, BARE, (.35, .35, .33), .002); m.tube([[x + .024 + t * .05, -.02, cz], [x + .024 + t * .05, -.052, cz + r.choice((-.018, .018))]], [.006, .004], BARE, (.8, .8, .76), 6)
        elif k == "plate": m.box(x, -.024, cz - .02, x + sz[0], -.018, cz + .02, BARE, BRASS, .002)
        else: m.box(cx - .008, -.022, z, cx + .008, -.017, z + sz[1], RUBBER, (.05, .05, .05), .001); q = z + r.uniform(.03, .12); m.box(cx - .024, -.045, q - .01, cx + .024, -.018, q + .01, RUBBER, RED, .004)


def locker(m, x0, y0, x1, y1, h, face):
    """Tall steel locker without its door. face: +1 opens towards +x."""
    m.box(x0, y0, 0, x1, y0 + .02, h, PAINT, OLIVE, .004); m.box(x0, y1 - .02, 0, x1, y1, h, PAINT, OLIVE, .004); m.box(x0, y0, h - .02, x1, y1, h, PAINT, OLIVE, .004); m.box(x0, y0, 0, x1, y1, .05, PAINT, OLIVE, .004)
    b = (x0, x0 + .02) if face > 0 else (x1 - .02, x1); m.box(b[0], y0, 0, b[1], y1, h, PAINT, tuple(np.array(OLIVE) * .6), .003)
    m.box(x0 + .03, y0 + .03, h - .27, x1 - .03, y1 - .03, h - .25, PAINT, OLIVE, .003)


def cabinet(m, x0, y0, z0, x1, y1, z1, col=OLIVE, mat=PAINT): m.box(x0, y0, z0, x1, y1, z1, mat, col, .014)


def build_props():
    for (x0, y0, x1, y1, h, k) in S.PROPS:
        i = S.room_at((x0 + x1) / 2, (y0 + y1) / 2); m = rooms[i]; w, d = x1 - x0, y1 - y0; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; face = 1 if cx < (S.ROOMS[i][0] + S.ROOMS[i][2]) / 2 else -1; sd = -1 if cx < 0 else 1
        if k.startswith("locker"): locker(m, x0, y0, x1, y1, h, face)
        elif k == "generator":
            with m.at(x0, y0, 0):
                m.box(0, 0, 0, w, d, .14, STEEL, GREY); m.box(.12, .18, .14, w - .55, d - .12, .72, PAINT, (.22, .30, .26), .03)
                for t in range(5):
                    y = .38 + t * .29
                    for s in (.34, .92): m.box(s - .11, y - .11, .72, s + .11, y + .11, 1.02, PAINT, (.34, .36, .33), .02); m.cyl([s, y, 1.02], [s, y, 1.10], .05, BARE, (.6, .6, .57), 10); m.tube([[s, y, 1.08], [s, y, 1.17], [.63, y, 1.24]], .022, RUST, (.6, .55, .5), 7, caps=False)
                m.tube([[.63, .2, 1.24], [.63, d - .15, 1.24], [.63, d + .05, 1.5], [.63, d + .05, 2.95]], .075, RUST, (.75, .7, .66), 14); m.cyl([w - .30, .35, .55], [w - .30, d - .35, .55], .36, PAINT, (.36, .38, .30), 26, .03)
                for y in np.arange(.5, d - .4, .13): m.at(w - .30, y, .55, rx=90); m.torus(.36, .012, STEEL, GREY, 26, 5); m.__exit__()
                m.box(w - .52, .5, .92, w - .08, 1.1, 1.18, PAINT, OLIVE, .01); m.at(w - .075, .56, .94, rz=90); panel(m, .48, .22, 3, .6); m.__exit__()
                for s, c in ((.2, RED), (.42, (.1, .4, .12))): m.at(w - .07, .56 + s, 1.27, ry=90); m.cyl([0, 0, 0], [0, 0, .03], .035, RUBBER, np.array(c) * 2, 14); m.__exit__()
                m.box(w - .10, .58, 1.20, w - .06, 1.0, 1.34, PAINT, (.5, .48, .1), .006); m.at(.3, 0, .45, rx=90); m.cyl([0, 0, 0], [0, 0, .06], .22, BARE, (.4, .4, .38), 22); m.torus(.17, .02, RUBBER, BLACK, 22, 6); m.__exit__()
        elif k == "batteries":
            m.box(x0, y0, 0, x1, y1, .10, STEEL, GREY)
            for a in range(3):
                for b in range(4):
                    for z in (0, 1):
                        px, py, pz = x0 + .06 + a * .48, y0 + .07 + b * .48, .10 + z * .56; m.box(px, py, pz, px + .42, py + .42, pz + .44, RUBBER, (.75, .75, .75), .02)
                        for t in (.10, .32): m.cyl([px + t, py + .21, pz + .44], [px + t, py + .21, pz + .475], .022, BARE, BRASS if t < .2 else (.6, .6, .6), 8)
                        if b < 3: cable(m, [[px + .10, py + .21, pz + .48], [px + .10, py + .69, pz + .48]], .012, (.7, .08, .05) if a % 2 else BLACK, -.04)
            for a in (x0, x1 - .04): m.box(a, y0, 0, a + .04, y0 + .04, h, STEEL, GREY); m.box(a, y1 - .04, 0, a + .04, y1, h, STEEL, GREY)
            m.box(x0 + .1, y1 - .0, .75, x0 + .5, y1 + .06, 1.18, PAINT, (.5, .46, .12)); m.at(x0 + .14, y1 + .062, .80, rz=180); m.at(-.32, 0, 0); panel(m, .32, .33, 8, .6); m.__exit__(); m.__exit__()
        elif k == "breakers":
            cabinet(m, x0, y0, .35, x1, y1, h, (.38, .40, .36)); m.box(x0 - .015, y0 + .05, .42, x0 + .01, y1 - .05, h - .05, PAINT, (.22, .24, .22), .006)
            for a in range(3): m.tube([[x0 + .3, y0 + .3 + a * .4, h], [x0 + .3, y0 + .3 + a * .4, 2.95]], .035, BARE, (.4, .4, .38), 8, caps=False)
            m.box(x0 - .02, y0 + .3, h - .02, x0 + .02, y1 - .3, h + .09, HAZARD)
        elif k == "scrubber":
            for a in (.34, .86): m.at(x1 - .38, y0 + a, 0); m.lathe([(.0, .12), (.24, .12), (.25, .2), (.25, 1.35), (.2, 1.5), (.08, 1.58), (.06, 1.75)], PAINT, (.62, .64, .60), 24); m.__exit__(); [(m.at(x1 - .38, y0 + a, z), m.torus(.252, .012, STEEL, GREY, 24, 5), m.__exit__()) for z in (.35, .8, 1.25)]
            m.box(x0, y0, 0, x1, y1, .13, STEEL, GREY); m.box(x0, y0 + .12, .55, x0 + .28, y1 - .12, 1.12, PAINT, OLIVE); m.tube([[x1 - .38, y0 + .34, 1.7], [x1 - .38, y0 + .34, 1.88], [x1 - .38, y0 + .86, 1.88], [x1 - .38, y0 + .86, 1.7]], .06, PAINT, WHITE, 12)
            m.tube([[x1 - .38, y0 + .6, 1.88], [x1 - .38, y0 + .6, 2.95]], .10, PAINT, (.6, .6, .55), 14); m.at(x0 - .005, y1 - .16, .6, rz=-90); panel(m, .3, .46, 12, .5); m.__exit__()
        elif k == "pump":
            m.box(x0, y0, 0, x1, y1, .10, STEEL, GREY); m.cyl([cx, y0 + .1, .42], [cx, y0 + .75, .42], .26, PAINT, (.18, .28, .40), 22, .03); m.cyl([cx, y0 + .75, .42], [cx, y1 - .12, .42], .17, RUST, (.7, .7, .7), 18); m.tube([[cx, y0 + .42, .66], [cx, y0 + .42, 1.4], [x0 + .1, y0 + .42, 1.7], [x0 + .1, y0 + .42, 2.7]], .06, PAINT, PIPE_COLS[1], 12)
            m.box(x1 - .22, y0 + .5, .1, x1, y0 + .9, 1.05, PAINT, OLIVE); m.at(x1 + .01, y0 + .52, .62, rz=90); panel(m, .36, .4, 21, .5); m.__exit__(); m.at(cx, y0 + .42, 1.12, ry=90); m.at(0, 0, .1); m.wheel(.13, (.1, .25, .5)); m.__exit__(); m.__exit__()
        elif k == "bunk":
            for z in (.62, 1.42):
                m.box(x0 + .02, y0, z - .07, x1, y1, z - .02, STEEL, GREY); m.box(x0 + .05, y0 + .05, z - .02, x1 - .04, y1 - .05, z + .11, FABRIC, (.62, .62, .55), .04); m.box(x0 + .12, y1 - .42, z + .10, x1 - .12, y1 - .08, z + .20, FABRIC, (.95, .93, .84), .045)
                m.box(x0 + .04, y0 + .06, z + .095, x1 - .02, y0 + .95, z + .135, FABRIC, (.26, .30, .24) if z < 1 else (.34, .22, .18), .03); m.box(x1 - .03, y0, z - .07, x1, y1, z + .06, PAINT, SEA, .006)
            for y in (y0 + .02, y1 - .06): m.box(x1 - .05, y, 0, x1 - .01, y + .04, h, STEEL, GREY); m.box(x0 + .02, y, 0, x0 + .06, y + .04, h, STEEL, GREY)
            m.box(x1 - .3, y0 + .2, 0, x1 - .02, y0 + .55, .28, LEATHER, (.9, .55, .32), .03)
        elif k == "table":
            m.box(x0, y0, .72, x1, y1, .76, PAINT, (.45, .42, .34)); m.box(x1 - .08, cy - .04, 0, x1 - .02, cy + .04, .72, STEEL, GREY); m.at(x0 + .22, cy + .1, .76); m.lathe([(0, .004), (.036, 0), (.04, .01), (.04, .09), (.036, .09), (.034, .02), (0, .018)], PAINT, WHITE, 16); m.__exit__()
            for q in range(4): m.at(x0 + .33, y0 + .22 + q * .012, .762 + q * .003, rz=q * 9 - 12); m.box(-.03, -.045, 0, .03, .045, .001, PAINT, WHITE, 0); m.__exit__()
        elif k in ("sonar", "helm", "arm", "cctv", "archive"):
            q = {"sonar": 90, "helm": -90, "cctv": -90, "archive": -90, "arm": 0}[k]; W, D = (w, d) if k == "arm" else (d, w); m.at(cx, cy, 0, rz=q)
            m.box(-W / 2, -D / 2 + .22, 0, W / 2, D / 2, .72, PAINT, (.28, .31, .28), .015); m.box(-W / 2 - .02, -D / 2, .72, W / 2 + .02, D / 2, .78, PAINT, (.20, .21, .20), .015); m.box(-W / 2, -D / 2 + .24, .06, W / 2, -D / 2 + .26, .16, RUBBER, BLACK, .004)
            top = {"arm": 1.12, "sonar": 1.42, "helm": 1.42, "archive": 1.35, "cctv": 1.95}[k]; m.box(-W / 2, D / 2 - .32, .78, W / 2, D / 2, top, PAINT, (.26, .29, .26), .015); f = D / 2 - .335
            for s in np.linspace(-W / 2 + .06, W / 2 - .06, int(W / .13)): m.at(s, -D / 2 + .08, .78); m.box(-.02, -.015, 0, .02, .015, .012, RUBBER, [(.9, .9, .85), (.8, .1, .06), (.1, .1, .1)][int(abs(s * 97)) % 3], .004); m.__exit__()
            if k == "arm":
                for s in (-.32, .32): m.at(s, -D / 2 + .22, .78); m.cyl([0, 0, 0], [0, 0, .02], .05, RUBBER, BLACK, 14); m.tube([[0, 0, .02], [0, -.01, .16]], .011, BARE, (.7, .7, .7), 8); m.at(0, -.01, .17); m.ball(.026, RUBBER, RED, 12); m.__exit__(); m.__exit__()
                m.at(-W / 2 + .05, f, .82); panel(m, .55, .28, 31, .7); m.__exit__(); m.at(W / 2 - .60, f, .82); panel(m, .55, .28, 32, .7); m.__exit__(); m.box(-.30, f - .03, .80, .30, f + .02, 1.11, RUBBER, (.3, .3, .3), .02)
            elif k == "sonar":
                m.at(-W / 2 + .04, f, .84); panel(m, .62, .52, 41, 1.0); m.__exit__(); m.at(W / 2 - .56, f, .84); panel(m, .52, .52, 42, .8); m.__exit__()
                m.box(-.36, f - .05, .82, .44, f + .02, 1.40, RUBBER, (.35, .36, .34), .02)
                for s in (.62, .92): m.at(s, -.02, .785); m.cyl([0, 0, 0], [0, 0, .008], .125, BARE, (.7, .7, .68), 28); m.cyl([0, 0, .008], [0, 0, .02], .10, RUBBER, (.6, .28, .14), 28); m.cyl([0, 0, .02], [0, 0, .035], .03, BARE, (.8, .8, .8), 12); m.__exit__()
                m.at(-.72, -.10, .80, rx=90); m.torus(.075, .012, RUBBER, BLACK, 20, 6); m.__exit__(); [(m.at(-.72 + s, -.10, .81, ry=90), m.cyl([0, 0, -.02], [0, 0, .02], .042, RUBBER, (.3, .3, .3), 16), m.__exit__()) for s in (-.075, .075)]
            elif k == "helm":
                m.at(-W / 2 + .04, f, .84); panel(m, .74, .52, 51, 1.1); m.__exit__(); m.at(W / 2 - .78, f, .84); panel(m, .74, .52, 52, 1.1); m.__exit__(); m.box(-.24, f - .05, .82, .24, f + .02, 1.38, RUBBER, (.35, .36, .34), .02)
                for s in (-.55, .5): m.at(s, -.05, .80, rx=20); m.wheel(.12, (.14, .14, .14), 3, .012); m.__exit__()
                m.box(.62, -.16, .78, .92, .04, .84, HAZARD); m.at(.77, -.06, .84); m.cyl([0, 0, 0], [0, 0, .035], .05, RUBBER, (1.6, .12, .08), 20); m.__exit__()
            elif k == "cctv":
                for a in (0, 1):
                    for b in (0, 1): px, pz = -W / 2 + .06 + a * .95, .86 + b * .54; m.box(px, f - .10, pz, px + .90, f + .02, pz + .50, PAINT, (.18, .19, .18), .02)
                m.at(-W / 2 + .3, -D / 2 + .16, .78); m.box(0, 0, 0, .42, .16, .025, RUBBER, (.5, .5, .47), .008); [m.box(.02 + c * .032, .02 + r * .032, .025, .046 + c * .032, .046 + r * .032, .036, RUBBER, (1.4, 1.35, 1.2), .004) for c in range(12) for r in range(4)]; m.__exit__()
            else:
                m.at(-W / 2 + .04, f, .84); panel(m, .4, .44, 61, .7); m.__exit__(); m.at(W / 2 - .44, f, .84); panel(m, .4, .44, 62, .7); m.__exit__(); m.box(-.15, f - .03, .9, .15, f + .02, 1.05, RUBBER, (.1, .1, .1), .01)
                for s in (-.32, .32): m.at(s, -.03, .785); m.cyl([0, 0, 0], [0, 0, .012], .16, BARE, (.7, .7, .68), 30); m.cyl([0, 0, .012], [0, 0, .028], .12, RUBBER, (.5, .24, .12), 30); m.__exit__()
            m.__exit__()
            if k in ("sonar", "helm", "arm"):                                                            # stool
                sx, sy = {"sonar": (x1 + .32, cy - .7), "helm": (x0 - .30, cy + .55), "arm": (.75, y0 - .22)}[k]; m.at(sx, sy, 0); m.lathe([(.17, 0), (.17, .02), (.03, .04), (.03, .44), (.15, .46), (.17, .50), (.14, .53), (0, .535)], LEATHER, (.55, .5, .45), 22); m.__exit__()
        elif k == "tapeshelf" or k == "supplies":
            q = 90 if k == "tapeshelf" else 180; W, D = (d, w) if k == "tapeshelf" else (w, d); m.at(cx, cy, 0, rz=q); r = np.random.default_rng(7)
            for s in (-W / 2, W / 2 - .03): m.box(s, -D / 2, 0, s + .03, D / 2, h, STEEL, GREY, .005)
            for z in np.linspace(.12, h - .03, 5): m.box(-W / 2, -D / 2, z, W / 2, D / 2, z + .025, STEEL, GREY, .005); m.box(-W / 2, -D / 2, z + .025, W / 2, -D / 2 + .015, z + .06, STEEL, GREY, .003)
            for z in np.linspace(.12, h - .03, 5)[:-1]:
                x = -W / 2 + .05
                while x < W / 2 - .16:
                    if k == "tapeshelf": t = r.uniform(.03, .05); c = [(.62, .55, .4), (.3, .33, .3), (.5, .2, .12), (.7, .68, .6)][r.integers(4)]; m.box(x, -D / 2 + .06, z + .027, x + t, D / 2 - .08, z + .027 + .30, PAINT, c, .004); m.box(x + .006, -D / 2 + .057, z + .10, x + t - .006, -D / 2 + .061, z + .22, PAINT, WHITE, 0); x += t + .006 + (.1 if r.random() < .12 else 0)
                    else: t = r.uniform(.14, .26); hh = r.uniform(.14, .32); m.box(x, -D / 2 + .08, z + .027, x + t, D / 2 - .06, z + .027 + hh, PAINT, [(.42, .44, .30), (.55, .52, .42), (.36, .20, .14), (.6, .6, .56)][r.integers(4)], .01); x += t + r.uniform(.02, .06)
            m.__exit__()
        elif k == "freezer":
            m.box(x0, y0, 0, x1, y1, h, PAINT, (.74, .77, .76), .03); m.box(x0 - .03, y0 + .05, .12, x0 + .01, y1 - .05, 1.80, PAINT, (.66, .70, .70), .02); m.box(x0 - .045, y0 + .18, .95, x0 - .02, y1 - .30, 1.66, RUBBER, (.4, .5, .55), .02); m.tube([[x0 - .03, y1 - .14, .75], [x0 - .09, y1 - .14, .78], [x0 - .09, y1 - .14, 1.32], [x0 - .03, y1 - .14, 1.35]], .014, BARE, (.7, .7, .68), 8); m.box(x0 - .035, y0 + .14, 1.70, x0, y0 + .5, 1.77, BARE, BRASS, .003); m.at(x0 - .035, y1 - .2, 1.735, ry=-90); m.lampdot((.3, 3, .5), .012); m.__exit__()
        elif k == "sampler":
            m.box(x0, y0 + .04, 0, x1 - .04, y1 - .04, .10, STEEL, GREY); m.box(x0, y0, .10, x1 - .02, y1, .82, PAINT, (.24, .36, .40), .016); m.box(x0, y0, .82, x0 + .20, y1, h, PAINT, (.24, .36, .40), .014); m.box(x0 + .18, y0 - .01, .82, x1, y1 + .01, .845, BARE, (.62, .63, .60), .006)
            for q in range(3): m.at(x0 + .36, y0 + .17 + q * .15, .845); m.lathe([(0, 0), (.040, 0), (.044, .02), (.044, .14), (.018, .18), (.018, .21), (0, .21)], RUBBER, [(.10, .22, .24), (.08, .14, .12), (.24, .07, .05)][q], 18); m.lathe([(.020, .205), (.022, .235), (0, .235)], BARE, BRASS, 14); m.__exit__()
            m.at(x0 + .205, y1 - .20, 1.03, rz=90, rx=0); m.__exit__(); m.at(x0 + .21, y1 - .19, 1.04, ry=90); m.gauge(.085); m.__exit__(); m.tube([[x0 + .10, y0 + .15, h], [x0 + .10, y0 + .15, h + .30], [x0 - .14, y0 + .15, h + .36]], .030, BARE, BRASS, 12); m.at(x0 + .10, y0 + .15, h + .12, rz=0); m.wheel(.07); m.__exit__()
            for q in (.22, .50): m.box(x1 - .025, y0 + .08, q, x1 - .012, y1 - .08, q + .20, PAINT, (.20, .30, .34), .006); m.box(x1 - .012, cy - .06, q + .12, x1 + .006, cy + .06, q + .135, BARE, (.6, .6, .56), .003)
        elif k == "bench":
            m.box(x0, y0, .86, x1, y1, .92, BARE, (.72, .74, .74)); [m.box(x, y, 0, x + .05, y + .05, .86, STEEL, GREY) for x in (x0 + .02, x1 - .07) for y in (y0 + .02, y1 - .07)]; m.box(x0 + .02, y0 + .05, .30, x1, y1 - .05, .33, STEEL, GREY)
            with m.at(cx - .02, y0 + .45, .92, rz=70):                                         # the microscope, eyepiece towards -y
                m.box(-.075, -.085, 0, .075, .115, .022, PAINT, (.16, .17, .17), .008); m.tube([[0, .085, .02], [0, .105, .10], [0, .095, .20], [0, .045, .27]], [.022, .020, .019, .022], PAINT, (.74, .75, .70), 12); m.box(-.055, -.050, .105, .055, .080, .115, BARE, (.45, .45, .43), .003); m.box(-.030, -.012, .1155, .030, .012, .1175, RUBBER, (.55, .70, .68), 0)
                m.cyl([0, .015, .135], [0, .015, .225], .013, BARE, BRASS, 14); m.cyl([0, .015, .220], [0, .015, .275], .030, PAINT, (.74, .75, .70), 18); m.cyl([0, .02, .262], [0, -.085, .350], .021, PAINT, (.16, .17, .17), 16); m.cyl([0, -.078, .344], [0, -.105, .367], .025, RUBBER, (.05, .05, .05), 16); m.cyl([0, .015, .022], [0, .015, .040], .026, RUBBER, (1.4, 1.2, .8), 16, glow=.5)
                for sx in (-1, 1): m.cyl([sx * .020, .100, .125], [sx * .050, .100, .125], .022, BARE, (.60, .60, .56), 16); m.cyl([sx * .050, .100, .125], [sx * .060, .100, .125], .013, BARE, BRASS, 12)
            for q, c in enumerate(((.5, .7, .6), (.6, .5, .3), (.3, .4, .5), (.6, .62, .6))): m.at(x1 - .2 - (q % 2) * .16, y0 + .95 + q * .13, .92); m.lathe([(0, 0), (.045, 0), (.05, .02), (.05, .13), (.035, .15), (.04, .16), (.04, .19), (0, .19)], RUBBER, np.array(c) * 1.6, 16); m.__exit__()
            for q in range(3): m.at(x0 + .25, y1 - .45, .922 + q * .002, rz=q * 13); m.box(-.11, -.15, 0, .11, .15, .0015, PAINT, WHITE, 0); m.__exit__()
        elif k == "drill":
            m.box(x0 + .1, y0 + .15, 0, x1, y1 - .15, .16, STEEL, GREY); m.box(x1 - .42, y0 + .3, .16, x1 - .1, y1 - .3, h, PAINT, (.55, .42, .10), .02); m.at(x1 - .43, y1 - .34, .72, rz=-90); panel(m, .72, .62, 71, 1.1); m.__exit__(); m.at(x0 + .30, cy, .98); m.wheel(.17, RED, 5); m.cyl([0, 0, -.82], [0, 0, 0], .035, BARE, (.6, .6, .6), 12); m.__exit__()
            m.tube([[x1 - .26, cy, h], [x1 - .26, cy, 2.62], [.5, 11.0, 2.66], [.0, 11.4, 2.66]], .05, PAINT, (.55, .42, .10), 12)
        elif k == "crates":
            r = np.random.default_rng(int(x0 * 10) + 90); m.box(x0 + .04, y0 + .04, 0, x1 - .05, y0 + .74, .58, PAINT, OLIVE, .012); m.box(x0 + .1, y0 + .1, .58, x1 - .2, y0 + .66, 1.08, PAINT, (.36, .30, .20), .012); m.box(x0 + .06, y0 + .80, 0, x1 - .1, y1 - .03, .50, PAINT, (.40, .16, .10), .012)
            for a, b in ((x0 + .04, .58), (x0 + .06, .50)): [m.box(a + t, y0 + .03, .02, a + t + .04, y0 + .045, b - .02, STEEL, GREY, .003) for t in (.1, .6)]


def build_bay():
    m = rooms[S.BAY]; px, py, h = S.POOL
    for a in range(4):
        with m.at(px, py, 0, rz=90 * a):
            m.box(-h - .13, -h - .13, 0, h + .13, -h, .16, HAZARD, (1, 1, 1), .012); m.quad([-h, -h, -1.5], [h, -h, -1.5], [h, -h, .1], [-h, -h, .1][:3], RUSTMIX, (.55, .6, .58)) if False else m.quad([h, -h, -1.5], [-h, -h, -1.5], [-h, -h, .1], [h, -h, .1], RUSTMIX, (.55, .6, .58))
            m.box(h - .02, -h - .10, .16, h + .10, h + .1, .185, BARE, (.4, .4, .4), .004) if a % 2 == 0 else None
    with m.at(1.45, 12.75, 0): m.lathe([(.10, 0), (.10, .03), (.045, .05), (.045, .95)], STEEL, GREY, 14); m.box(-.16, -.13, .95, .16, .13, 1.12, PAINT, (.5, .46, .12), .02); m.at(-.07, -.135, 1.03, rx=90); m.cyl([0, 0, 0], [0, 0, .02], .035, RUBBER, (.2, 1.6, .3), 14); m.__exit__(); m.at(.07, -.135, 1.03, rx=90); m.cyl([0, 0, 0], [0, 0, .02], .035, RUBBER, (1.8, .15, .1), 14); m.__exit__()
    for s in (-1, 1): m.tube([[px + s * 1.12, py - 1.1, 0], [px + s * 1.12, py - 1.1, .95], [px + s * 1.12, py - .55, .95], [px + s * 1.12, py - .55, 0]], .02, PAINT, (.62, .52, .10), 9)
    m.box(1.05, 15.05, 0, 1.75, 15.65, .12, STEEL, GREY); m.box(1.10, 15.25, .12, 1.72, 15.62, .90, PAINT, (.40, .43, .40), .02); m.at(1.41, 15.24, .55, rx=90); m.torus(.20, .025, BARE, BRASS, 28, 8); m.cyl([0, 0, -.02], [0, 0, .01], .19, BARE, (.35, .36, .35), 28); m.bolts([0, 0, .01], [0, 0, 1], .15, 8, .014); m.__exit__(); m.tube([[1.41, 15.5, .9], [1.41, 15.5, 1.35], [1.41, 16.6, 1.35]], .13, PAINT, (.45, .48, .45), 16)
    m.box(1.12, 15.02, .30, 1.70, 15.26, .325, BARE, (.6, .6, .58), .004)
    for x, y in ((-1.7, 9.2), (1.5, 8.7)):                                                                # old diving suits on hooks
        with m.at(x, 8.32 if x < 0 else 8.32, 0): m.tube([[0, -.1, 1.98], [0, .02, 1.98]], .012, BARE, (.6, .6, .6), 6); m.tube([[0, .10, 1.86], [0, .11, 1.62], [0, .11, 1.25], [0, .1, 1.05]], [.09, .20, .17, .16], FABRIC, (.42, .30, .14), 16); [m.tube([[s * .15, .10, 1.62], [s * .24, .12, 1.35], [s * .25, .16, .98]], [.075, .065, .05], FABRIC, (.42, .30, .14), 10) for s in (-1, 1)]; [m.tube([[s * .09, .1, 1.1], [s * .10, .11, .70], [s * .10, .12, .34]], [.10, .085, .07], FABRIC, (.42, .30, .14), 10) for s in (-1, 1)]; [m.box(s * .10 - .06, .04, .20, s * .10 + .06, .30, .36, RUBBER, BLACK, .03) for s in (-1, 1)]
        if x < 0: m.at(x, 8.42, 2.05); m.ball(.17, BARE, BRASS, 20); m.at(0, .13, 0, rx=-90); m.torus(.085, .02, BARE, BRASS, 18, 6); m.cyl([0, 0, 0], [0, 0, .015], .08, RUBBER, (.1, .12, .12), 18); m.__exit__(); m.__exit__()


def build_details():
    """Things that make it look lived in."""
    m = rooms[S.QUARTERS]
    m.box(-1.04, -4.3, 1.35, -1.015, -3.7, 1.75, PAINT, WHITE, .004); m.box(-1.045, -3.5, 1.42, -1.015, -3.2, 1.72, PAINT, (.3, .4, .5), .004); m.box(-1.045, -3.1, 1.30, -1.015, -2.86, 1.62, PAINT, (.55, .45, .3), .004)
    for y in (-4.9, -4.7): m.at(-1.03, y, 1.72, ry=-90); m.cyl([0, 0, 0], [0, 0, .06], .012, BARE, BRASS, 8); m.__exit__()
    m.tube([[-1.10, -4.9, 1.70], [-1.12, -4.9, 1.45], [-1.13, -4.9, 1.05]], [.05, .13, .15], FABRIC, (.28, .32, .36), 10)
    m = rooms[S.ENGINE]
    for a in range(3): m.at(-1.1 + a * .0, -9.0 - a * .02, 0); m.__exit__()
    m.at(2.95, -9.0, 0); m.lathe([(0, 0), (.24, 0), (.25, .02), (.25, .42), (.262, .43), (.25, .44), (.25, .84), (.24, .87), (.2, .86), (0, .86)], PAINT, (.14, .30, .42), 26); m.__exit__(); m.at(2.92, -9.62 + .1, 0); m.lathe([(0, 0), (.2, 0), (.2, .62), (0, .62)], RUST, (.9, .85, .8), 22); m.__exit__()
    m.box(-3.2, -14.6, .0, -2.7, -12.2, .8, PAINT, (.34, .30, .22), .02); m.box(-3.25, -14.7, .8, -2.62, -12.1, .85, STEEL, GREY, .01); m.at(-2.95, -13.8, .85, rz=20); m.box(-.12, -.06, 0, .12, .06, .10, PAINT, RED, .01); m.__exit__(); m.at(-2.9, -13.0, .86, rz=70); m.tube([[-.14, 0, .01], [.12, 0, .01]], .011, BARE, (.7, .7, .7), 8); m.box(.10, -.03, 0, .17, .03, .02, BARE, (.7, .7, .7), .005); m.__exit__()
    m = rooms[S.CONTROL]
    m.box(1.02, 3.95, 1.05, 1.06, 4.75, 1.72, PAINT, (.55, .1, .07), .01); m.box(1.05, 4.25, 1.12, 1.075, 4.45, 1.62, RUBBER, (.12, .12, .12), .004); m.box(1.02, 1.0, 1.3, 1.035, 1.75, 1.85, PAINT, (.78, .74, .60), .003); m.box(1.02, 2.1, 1.35, 1.035, 2.7, 1.8, PAINT, (.4, .5, .55), .003)
    m = rooms[S.LAB]
    m.box(1.02, -6.3, 1.25, 1.035, -5.5, 1.85, PAINT, WHITE, .003); m.box(1.02, -5.2, 1.4, 1.035, -4.8, 1.8, PAINT, (.6, .55, .4), .003); m.box(1.02, -4.6, 1.35, 1.035, -4.1, 1.8, PAINT, WHITE, .003)
    m = rooms[S.LISTEN]
    for a, b in ((.5, 1.1), (4.0, 4.7), (4.8, 5.3)): m.box(-1.035, a, 1.3, -1.02, b, 1.85, PAINT, [(.75, .72, .6), WHITE, (.45, .5, .55)][int(a) % 3], .003)


# ------------------------------------------------------------------------------- loose parts, each its own model
def part(name, fn): m = Mesh(7); fn(m); parts[name] = m


def p_door(m):
    """Door leaf. Hinge on the z axis, leaf towards +x, closed in the xz plane."""
    m.at(S.DOOR_W / 2, 0, 0); o = rrect(S.DOOR_W - .03, S.DOOR_H - .03, .19); o[:, 1] += .015
    for y, f in ((-.028, False), (.028, True)):
        c = np.array([0, S.DOOR_H / 2]); G = np.stack([np.stack([c[0] + (o[:, 0] - c[0]) * k, o[:, 0] * 0 + y, c[1] + (o[:, 1] - c[1]) * k], 1) for k in (0, .55, 1)], 1); m.grid(G, PAINT, (.42, .47, .42), G[:, :, [0, 2]], flip=not f)
        s = -1 if y < 0 else 1
        for z in (.42, 1.02, 1.60): m.box(-.36, min(y, y + s * .018), z - .02, .36, max(y, y + s * .018), z + .02, PAINT, (.36, .41, .36), .006)
        sweep(m, o, [(-.0, y), (-.0, y + s * .014), (-.05, y + s * .014), (-.05, y)], STEEL, GREY)
        with m.at(0, y + s * .06, 1.24, rx=-90 * s): m.wheel(.15, (.5, .5, .46), 5, .014); m.cyl([0, 0, -.05], [0, 0, 0], .03, BARE, (.5, .5, .5), 10)
    sweep(m, o, [(0, .028), (0, -.028)], STEEL, GREY)
    for z in (.4, 1.6): m.cyl([-S.DOOR_W / 2, -.05, z - .09], [-S.DOOR_W / 2, -.05, z + .09], .028, BARE, (.4, .4, .38), 12)
    m.__exit__()


def p_locker(m):
    """Locker door 0.9 wide, hinge on the z axis, facing -y."""
    w, h = .96, 1.80; m.box(0, -.012, 0, w, .012, h, PAINT, OLIVE, .005)
    for z in list(np.arange(1.30, 1.62, .045)) + list(np.arange(.15, .36, .045)): m.at(w / 2, -.012, z, rx=35); m.box(-.24, -.013, -.002, .24, .013, .002, RUBBER, (.03, .03, .03), 0); m.__exit__()
    m.box(w - .11, -.04, .88, w - .06, -.01, 1.04, BARE, (.6, .6, .58), .006)


def p_slats(m):
    """The same locker door for whoever hides behind it: with a real opening and real slats. Seen from +y."""
    w, h = .96, 1.80; a, b, z0, z1 = .13, .83, 1.185, 1.635; c = tuple(np.array(OLIVE) * .8)
    m.box(0, -.012, 0, w, .012, z0, PAINT, c, .004); m.box(0, -.012, z1, w, .012, h, PAINT, c, .004); m.box(0, -.012, z0, a, .012, z1, PAINT, c, .004); m.box(b, -.012, z0, w, .012, z1, PAINT, c, .004)
    for z in np.arange(z0 + .025, z1, .050): m.at((a + b) / 2, 0, z, rx=-32); m.box(-(b - a) / 2 - .004, -.018, -.0022, (b - a) / 2 + .004, .018, .0022, PAINT, OLIVE, .0012); m.box(-(b - a) / 2 - .004, .015, -.0022, (b - a) / 2 + .004, .019, .0042, BARE, (.62, .62, .58), .0014); m.__exit__()
    for x0, x1, y0, y1 in ((a - .022, a, z0 - .022, z1 + .022), (b, b + .022, z0 - .022, z1 + .022), (a, b, z0 - .022, z0), (a, b, z1, z1 + .022)): m.box(x0, .010, y0, x1, .020, y1, BARE, (.40, .40, .37), .003)      # the frame, riveted on from the inside
    for z in np.linspace(z0, z1, 5): [m.rivet([x, .020, z], [0, 1, 0], .0055) for x in (a - .011, b + .011)]
    for x in np.linspace(a + .06, b - .06, 5): [m.rivet([x, .020, z], [0, 1, 0], .0055) for z in (z0 - .011, z1 + .011)]
    m.cyl([w - .055, .030, .06], [w - .055, .030, h - .06], .007, BARE, (.55, .55, .52), 10); m.box(w - .095, .012, .90, w - .025, .042, 1.02, BARE, (.5, .5, .47), .005)


def p_cover(m):
    h = S.POOL[2]; m.box(0, -h - .06, 0, h + .07, h + .06, .05, STEEL, (.8, .82, .8), .01); m.box(0, -h - .06, .05, .10, h + .06, .062, HAZARD, (1, 1, 1), .004)
    for y in (-.5, 0, .5): m.box(.14, y - .03, .05, h, y + .03, .085, STEEL, GREY, .008)
    m.tube([[.5, -.18, .05], [.5, -.18, .13], [.5, .18, .13], [.5, .18, .05]], .013, BARE, (.6, .6, .58), 8)


def p_breaker(m): m.box(-.028, -.035, -.045, .028, 0, .045, RUBBER, (.3, .3, .3), .006); m.box(-.018, -.075, -.012, .018, -.03, .022, RUBBER, (.9, .12, .06), .005)
def p_lever(m): m.cyl([-.05, 0, 0], [.05, 0, 0], .03, BARE, (.5, .5, .48), 14); m.tube([[0, 0, 0], [0, -.05, .30]], [.016, .012], BARE, (.65, .65, .62), 8); m.at(0, -.055, .33); m.ball(.035, RUBBER, (1.6, .14, .08), 14); m.__exit__()


def p_jar(m): m.lathe([(0, 0), (.062, 0), (.066, .008), (.066, .02)], BARE, (.5, .5, .48), 22); m.lathe([(.066, .17), (.07, .175), (.07, .205), (.05, .215), (0, .215)], BARE, (.5, .5, .48), 22); m.at(0, 0, .2); m.torus(.071, .004, RUBBER, RED, 22, 5); m.__exit__()
def p_glass(m): m.lathe([(.064, .018), (.064, .176)], RUBBER, (1, 1, 1), 24)
def p_plate(m): m.box(-.5, -.003, -.05, .5, .003, .05, RUBBER, (.35, .35, .34), .002)
def p_core(m): m.cyl([0, 0, .02], [0, 0, .34], .036, ROCK2, (1.1, 1.0, .9), 16); m.lathe([(0, 0), (.046, 0), (.046, .04), (0, .04)], BARE, (.45, .45, .44), 16); m.lathe([(0, .32), (.046, .32), (.046, .37), (0, .37)], BARE, (.45, .45, .44), 16); [m.cyl([0, 0, z], [0, 0, z + .025], .0372, RUSTMIX, (.7, .5, .4), 16) for z in (.10, .19, .25)]


def p_tape(m):
    m.cyl([0, 0, 0], [0, 0, .004], .09, BARE, (.75, .75, .73), 30); m.cyl([0, 0, .016], [0, 0, .02], .09, BARE, (.75, .75, .73), 30); m.cyl([0, 0, .004], [0, 0, .016], .074, RUBBER, (.55, .26, .13), 30); m.cyl([0, 0, .0], [0, 0, .022], .025, BARE, (.85, .85, .85), 14); m.box(-.04, .035, .0201, .04, .065, .0212, PAINT, WHITE, 0)


def p_filter(m): m.cyl([0, 0, 0], [0, 0, .24], .075, PAINT, (.72, .74, .70), 22); m.at(0, 0, .12); m.cyl([0, 0, -.06], [0, 0, .06], .0765, PAINT, (.16, .34, .5), 22); m.__exit__(); m.cyl([0, 0, .24], [0, 0, .27], .05, BARE, (.5, .5, .5), 16)
def p_flare(m): m.cyl([0, 0, 0], [0, 0, .20], .016, PAINT, (.75, .10, .05), 12); m.cyl([0, 0, .20], [0, 0, .225], .018, BARE, (.7, .7, .6), 12)
def p_medkit(m): m.box(-.06, -.03, 0, .06, .03, .07, FABRIC, (.95, .94, .88), .018); m.box(-.02, -.032, .028, .02, -.029, .042, PAINT, (.8, .05, .04), 0); m.box(-.007, -.032, .015, .007, -.029, .055, PAINT, (.8, .05, .04), 0)


def p_vial(m):
    """A bottle from the water sampler."""
    m.lathe([(0, 0), (.046, 0), (.050, .02), (.050, .17), (.020, .215), (.020, .245), (0, .245)], RUBBER, (.10, .20, .22), 20); m.lathe([(.023, .24), (.025, .275), (0, .275)], BARE, BRASS, 16); m.lathe([(.0512, .06), (.0512, .13)], FABRIC, (.80, .77, .66), 20)


def p_lure(m):
    """An old alarm clock with two bells, taped to a weight."""
    m.at(0, 0, .085, rx=90); m.cyl([0, 0, -.032], [0, 0, .032], .062, PAINT, (.55, .10, .06), 26); m.cyl([0, 0, .030], [0, 0, .036], .054, PAINT, (.86, .84, .74), 26); m.box(-.003, -.004, .036, .003, .040, .039, RUBBER, (.05, .05, .05), 0); m.box(-.004, -.003, .036, .028, .003, .039, RUBBER, (.05, .05, .05), 0); m.__exit__()
    for s in (-1, 1): m.at(s * .036, 0, .150, ry=s * 24); m.lathe([(.030, 0), (.027, .014), (.014, .024), (0, .027)], BARE, BRASS, 18); m.__exit__(); m.cyl([s * .035, 0, .03], [s * .050, 0, 0], .006, BARE, (.6, .6, .56), 8)
    m.tube([[-.03, 0, .185], [0, 0, .205], [.03, 0, .185]], .004, BARE, (.6, .6, .56), 6); m.box(-.066, -.036, .06, .066, .036, .085, FABRIC, (.42, .42, .40), .004)


def p_wedge(m):
    P = np.array([[-.05, 0, 0], [.05, 0, 0], [.05, .22, 0], [-.05, .22, 0], [-.05, 0, .055], [.05, 0, .055]], float); m.quad(P[0], P[1], P[5], P[4], PAINT, (.52, .36, .16)); m.quad(P[4], P[5], P[2], P[3], PAINT, (.60, .42, .19))
    for a, b, c in ((1, 2, 5), (0, 4, 3)): m.quad(P[a], P[b], P[c], P[c], PAINT, (.46, .31, .14))


def p_tracker(m):
    """Handheld motion tracker. The screen looks at -y."""
    m.box(-.075, -.018, -.055, .075, .022, .075, PAINT, (.22, .25, .20), .008); m.box(-.063, -.021, -.040, .063, -.016, .066, RUBBER, (.04, .05, .05), .002); m.box(-.022, -.012, -.17, .022, .018, -.05, RUBBER, (.09, .09, .09), .008); m.cyl([.055, .004, .07], [.055, .004, .15], .006, RUBBER, (.06, .06, .06), 8); m.at(-.052, -.02, -.048, rx=90); m.lampdot((.9, .12, .05), .005, 1.5); m.__exit__()


def p_harpoon(m):
    """Harpoon gun, points to +y, the grip is at the origin."""
    m.box(-.016, -.03, -.10, .016, .02, .02, FABRIC, (.20, .13, .08), .007); m.box(-.022, -.20, .00, .022, .30, .050, PAINT, (.30, .22, .10), .008); m.cyl([0, -.22, .07], [0, .42, .07], .021, BARE, (.50, .50, .47), 16); m.box(-.018, -.34, -.03, .018, -.19, .045, FABRIC, (.20, .13, .08), .010); m.torus(.0, .0, BARE) if False else None
    for y in (-.12, .10, .32): m.at(0, y, .07, rx=90); m.torus(.023, .005, BARE, BRASS, 18, 6); m.__exit__()
    m.tube([[0, .02, -.005], [0, .05, -.035], [0, .02, -.05]], .004, BARE, (.5, .5, .5), 6)


def p_spear(m):
    m.cyl([0, -.10, .07], [0, .62, .07], .008, BARE, (.72, .72, .70), 10); m.at(0, .62, .07, rx=-90); m.lathe([(.020, 0), (.012, .04), (0, .13)], BARE, (.80, .80, .78), 10); m.__exit__()
    for s in (-1, 1): m.tube([[s * .008, .62, .07], [s * .030, .55, .07]], [.006, .002], BARE, (.72, .72, .70), 6)


def cracks(m, n, reach, seed):
    """Thin splinters of light in the glass, in the xy plane."""
    r = np.random.default_rng(seed); c = np.array([.045, -.03])
    def line(p, q, w0, w1):
        d = q - p; k = np.array([-d[1], d[0]]) / (np.linalg.norm(d) + 1e-9); z = r.uniform(0, .002); m.quad([*(p - k * w0), z], [*(q - k * w1), z], [*(q + k * w1), z], [*(p + k * w0), z], BARE, (.80, .92, .90), glow=.10)
    ends = []
    for i in range(n):
        a = i * 2 * np.pi / n + r.uniform(-.25, .25); p = c.copy(); w = .0034; row = []
        for j in range(5):
            a += r.uniform(-.38, .38); q = p + np.array([np.cos(a), np.sin(a)]) * reach / 5 * r.uniform(.7, 1.25)
            if np.linalg.norm(q) > .232: q *= .232 / np.linalg.norm(q)
            line(p, q, w, w * .72); w *= .72; p = q; row.append(q)
        ends.append(row)
    for j in ((1, 3) if reach > .2 else (1,)):
        for i in range(n):
            if r.random() < .75: line(ends[i][j], ends[(i + 1) % n][j], .0016, .0012)


def p_crack1(m): cracks(m, 6, .12, 3)
def p_crack2(m): cracks(m, 9, .22, 4)
def p_crack3(m): cracks(m, 14, .34, 5); cracks(m, 9, .20, 8)


def p_shutter(m):
    """Storm cover that falls over a broken window, facing +z."""
    m.cyl([0, 0, -.015], [0, 0, .015], .262, PAINT, (.13, .14, .135), 28); m.torus(.225, .012, STEEL, GREY, 28, 6)
    for a in (0, 90):
        with m.at(0, 0, .015, rz=a + 20): m.box(-.24, -.028, 0, .24, .028, .022, STEEL, (.55, .55, .52), .004)
    m.cyl([0, 0, .03], [0, 0, .062], .034, BARE, BRASS, 16)


def p_hatch(m):
    """Collar of the escape hatch, hanging from the ceiling, open side down at z = 0. Black inside."""
    m.lathe([(.36, .004), (.385, 0), (.43, .0), (.44, .012), (.44, .20)], PAINT, (.36, .10, .07), 32); m.cyl([0, 0, .010], [0, 0, .014], .372, RUBBER, (.004, .004, .005), 28)
    for a in np.arange(0, 360, 45): t = np.radians(a); m.cyl([np.cos(t) * .41, np.sin(t) * .41, -.012], [np.cos(t) * .41, np.sin(t) * .41, .004], .012, BARE, GREY, 8)


def p_hatchlid(m):
    """Hinge at the origin, the lid reaches along +x."""
    m.cyl([.37, 0, -.030], [.37, 0, .006], .352, PAINT, (.50, .49, .44), 30); m.cyl([0, -.09, -.012], [0, .09, -.012], .020, STEEL, GREY, 10)
    for a in (0, 60, 120):
        with m.at(.37, 0, -.030, rz=a): m.box(-.33, -.022, -.018, .33, .022, 0, STEEL, (.50, .50, .47), .004)


def p_hatchwheel(m):
    """Hand wheel under the lid, turns around z."""
    with m.at(0, 0, -.105): m.torus(.165, .0135, PAINT, (.62, .09, .06), 28, 8)
    for a in (0, 120, 240): t = np.radians(a); m.tube([[0, 0, -.085], [np.cos(t) * .08, np.sin(t) * .08, -.100], [np.cos(t) * .165, np.sin(t) * .165, -.105]], .009, PAINT, (.62, .09, .06), 8)
    m.cyl([0, 0, -.115], [0, 0, -.02], .024, BARE, BRASS, 14)


def p_rack(m):
    """Wall rack for the harpoon gun, the wall is at x = 0."""
    m.box(0, -.42, -.16, .022, .48, .16, PAINT, (.36, .10, .07), .006)
    for y in (-.20, .26): m.box(.02, y - .02, -.05, .10, y + .02, -.03, BARE, (.55, .55, .52), .004); m.box(.09, y - .02, -.05, .10, y + .02, .02, BARE, (.55, .55, .52), .004)


def p_torch(m):
    """Flashlight in the hand, pointing to +y."""
    m.cyl([0, -.10, 0], [0, .09, 0], .019, RUBBER, (.35, .36, .34), 16); m.at(0, .09, 0, rx=-90); m.lathe([(.019, 0), (.024, .012), (.034, .04), (.036, .07), (.036, .085), (.031, .085)], BARE, (.32, .32, .31), 20); m.__exit__()
    for y in (-.08, -.05, -.02, .01, .04): m.at(0, y, 0, rx=90); m.torus(.0195, .002, RUBBER, (.2, .2, .2), 16, 5); m.__exit__()
    m.box(-.006, .05, .018, .006, .072, .024, RUBBER, (1.2, .15, .1), .002); m.at(0, .172, 0, rx=-90); m.cyl([0, 0, 0], [0, 0, .002], .031, RUBBER, (6, 5.6, 4.6), 20, glow=1.5); m.__exit__()


# claw arm: base joint, two links, claw fingers. Links run along +y
def p_link(m): m.box(-.07, 0, -.08, .07, 1.0, .08, PAINT, (.26, .20, .06), .02); m.cyl([-.12, 0, 0], [.12, 0, 0], .12, STEEL, GREY, 20); m.tube([[.10, .08, .06], [.10, .9, .05]], .022, BARE, (.75, .75, .72), 10); cable(m, [[-.09, .05, .08], [-.09, .5, .08], [-.09, .95, .06]], .012, sag=.05)
def p_string(m): m.cyl([0, 0, 0], [0, 0, 5.4], .055, BARE, (.55, .54, .50), 16); [m.cyl([0, 0, z], [0, 0, z + .16], .075, STEEL, GREY, 16) for z in (.9, 1.8, 2.7, 3.6, 4.5)]; m.lathe([(0, -.22), (.05, -.16), (.10, -.02), (.10, .06), (.055, .12)], RUST, (.8, .75, .7), 16)
def p_wrist(m): m.cyl([0, 0, .0], [0, 0, -.16], .07, STEEL, GREY, 18); m.cyl([0, 0, -.16], [0, 0, -.22], .10, PAINT, (.62, .47, .08), 20); m.bolts([0, 0, -.22], [0, 0, -1], .07, 6, .012)
def p_finger(m): m.tube([[0, .07, 0], [0, .17, -.07], [0, .18, -.20], [0, .08, -.33], [0, .02, -.37]], [.022, .022, .02, .016, .007], BARE, (.55, .55, .52), 8); m.cyl([-.03, .07, 0], [.03, .07, 0], .026, STEEL, GREY, 10)


def organic(m, f, r, mat, col, seed, amp=.25, freq=6, n=20, sz=1.0, glow=0, gloss=1.0):
    t = np.linspace(-np.pi / 2, np.pi / 2, n); a = np.linspace(0, 2 * np.pi, n * 2 + 1); T, A = np.meshgrid(t, a, indexing="ij"); D = np.stack([np.cos(T) * np.cos(A), np.cos(T) * np.sin(A), np.sin(T) * sz], 2)
    k = 1 + amp * fbm(D + 9, freq / 3, seed, 3); P = D * (r * k)[..., None]; P[:, -1] = P[:, 0]; m.grid(P + np.array(f), mat, col, flip=True, glow=glow, gloss=gloss)


def s_nodule(m): [organic(m, p, r, ROCK, (.35, .28, .24), i, .35, 7) for i, (p, r) in enumerate((([0, 0, .06], .085), ([.09, .03, .04], .05), ([-.06, -.07, .04], .055)))]
def s_coral(m):
    r = np.random.default_rng(3)
    def br(p, d, l, w, k):
        q = np.asarray(p) + np.asarray(d) * l; m.tube([p, (np.asarray(p) + q) / 2 + r.normal(0, .008, 3), q], [w, w * .85, w * .7], ROCK2, (3.4, 3.2, 3.0), 7, gloss=.6)
        if k: [br(q, unit(np.asarray(d) + r.normal(0, .55, 3) + [0, 0, .25]), l * .78, w * .72, k - 1) for _ in range(2 + (r.random() < .4))]
    [br([0, 0, 0], unit([np.cos(a), np.sin(a), 1.8]), .075, .017, 3) for a in (0, 2, 4)]
def s_worm(m):
    r = np.random.default_rng(4)
    for _ in range(13): x, y = r.normal(0, .045, 2); h = r.uniform(.10, .24); q = r.normal(0, .025, 2); m.tube([[x, y, 0], [x + q[0], y + q[1], h * .6], [x + q[0] * 1.5, y + q[1] * 1.5, h]], [.013, .012, .012], RUBBER, (2.2, 2.0, 1.6), 8, gloss=.5); m.at(x + q[0] * 1.5, y + q[1] * 1.5, h); m.lathe([(.006, 0), (.012, .015), (.019, .035), (.012, .055), (0, .06)], RUBBER, (3.0, .22, .12), 9, glow=.03); m.__exit__()
def s_sponge(m):
    for z in np.linspace(0, .26, 14): R0 = .045 + .035 * np.sin(z * 9); m.at(0, 0, z); m.torus(R0, .0035, RUBBER, (4, 4.4, 4.6), 20, 5, glow=.05); m.__exit__()
    for a in np.linspace(0, 2 * np.pi, 15)[:-1]:
        for s in (-1, 1): m.tube([[np.cos(a + s * z * 5) * (.045 + .035 * np.sin(z * 9)), np.sin(a + s * z * 5) * (.045 + .035 * np.sin(z * 9)), z] for z in np.linspace(0, .26, 12)], .0025, RUBBER, (4, 4.4, 4.6), 5, caps=False, glow=.05)
def s_tooth(m): m.tube([[0, 0, .02], [.03, 0, .05], [.09, 0, .07], [.16, 0, .06], [.20, 0, .03]], [.058, .055, .042, .022, .003], ROCK2, (2.0, 1.7, 1.2), 14); organic(m, [-.01, 0, .03], .06, ROCK, (1.2, .9, .7), 8, .2, 5)
def s_buckle(m): m.cyl([0, 0, .0], [0, 0, .05], .07, BARE, BRASS, 24); m.at(0, 0, .055); m.torus(.055, .01, BARE, BRASS, 24, 7); m.__exit__(); m.cyl([0, 0, .05], [0, 0, .10], .025, BARE, BRASS, 14); m.bolts([0, 0, .05], [0, 0, 1], .06, 6, .008); m.at(0, 0, .10); m.wheel(.045, BRASS, 3); m.__exit__(); organic(m, [.05, .04, .01], .035, ROCK, (.6, .7, .5), 3)
def s_bottle(m): m.at(0, -.07, .045, rx=-82); m.lathe([(0, 0), (.040, 0), (.044, .02), (.044, .13), (.017, .18), (.017, .23), (0, .23)], RUBBER, (.10, .22, .13), 18, gloss=1.6); m.lathe([(.015, .22), (.016, .25), (0, .25)], FABRIC, (.45, .32, .18), 12); m.lathe([(.0445, .05), (.0445, .10)], FABRIC, (.72, .66, .50), 18); m.__exit__()
def s_glove(m):
    c = (.34, .22, .12); organic(m, [0, 0, .045], .062, LEATHER, c, 21, .10, 6, 18, .72)
    for i, a in enumerate((-34, -14, 6, 26)): q = np.radians(a); d = np.array([np.sin(q), np.cos(q)]); L = (.075, .092, .088, .070)[i]; m.tube([[d[0] * .035, d[1] * .035, .045], [d[0] * (.05 + L * .5), d[1] * (.05 + L * .5), .062], [d[0] * (.045 + L), d[1] * (.045 + L), .022]], [.019, .018, .012], LEATHER, c, 9)
    m.tube([[-.04, -.01, .04], [-.085, .025, .045], [-.10, .06, .025]], [.020, .018, .012], LEATHER, c, 9); m.at(0, -.045, .045, rx=90); m.lathe([(.044, 0), (.056, .05), (.060, .055), (.056, .065), (.030, .064), (0, .055)], BARE, BRASS, 22); m.__exit__()
def s_pearl(m): m.at(0, 0, .062); m.ball(.060, RUBBER, (.035, .035, .045), 30, gloss=2.6); m.__exit__(); m.at(0, -.0, .062, rx=52); m.lathe([(.030, .0522), (.020, .0572), (0, .0605)], RUBBER, (.42, .40, .30), 24, gloss=2.2); m.__exit__(); m.at(0, 0, .0625, rx=52); m.lathe([(.011, .0596), (0, .0612)], RUBBER, (.004, .004, .004), 18); m.__exit__(); [organic(m, p, r, ROCK, (.30, .27, .25), 30 + i, .3, 7) for i, (p, r) in enumerate((([.05, .03, .02], .035), ([-.05, .02, .018], .030), ([0, -.055, .014], .026)))]
def s_egg(m): organic(m, [0, 0, .11], .085, LEATHER, (.35, .33, .38), 5, .06, 9, 26, 1.35, gloss=2.2); [m.tube([[np.cos(a) * .10, np.sin(a) * .10, 0], [np.cos(a + .5) * .092, np.sin(a + .5) * .092, .05], [np.cos(a + .9) * .06, np.sin(a + .9) * .06, .13]], [.012, .008, .003], LEATHER, (.4, .3, .35), 6, gloss=2) for a in np.arange(6) * 1.05]


# ------------------------------------------------------------------------------- outside
def build_cave():
    m = rooms[7]; y = np.linspace(-26, 40, 150); a = np.linspace(0, 2 * np.pi, 121); Y, A = np.meshgrid(y, a, indexing="ij"); C, Sn = np.cos(A), np.sin(A)
    base = 7.2 + 2.2 * np.clip((Y - 14) / 8, 0, 1) - 3.5 * np.clip((Y - 30) / 10, 0, 1) - 2 * np.clip((-Y - 18) / 8, 0, 1); D = np.stack([C, Y / 7.0, Sn], 2); n = fbm(D * 1.0 + 5, 1.5, 21, 5); ridge = 1 - np.abs(noise3(D + 3, 2.6, 60))
    r = (base * (1 + .26 * n) + .9 * (ridge - .5)) * np.sqrt(np.clip(1 - np.abs((Y - 7) / 33.01) ** 14, 0, 1)); X, Z = C * r, 1 + Sn * r; f = -2.35 + .28 * fbm(np.stack([X * .35, Y * .35, X * 0], 2), 1.6, 33, 4) + .05 * np.abs(X); k = np.clip((f - Z) / 1.0 + .5, 0, 1); Z = Z * (1 - k) + f * k; X[:, -1], Z[:, -1] = X[:, 0], Z[:, 0]
    sh = np.clip(.75 + .5 * n + .3 * (ridge - .5), .3, 1.3)[..., None] * np.array([.52, .56, .60]); m.grid(np.stack([X, Y, Z], 2), ROCK, sh, np.stack([A * 7, Y], 2), flip=True)
    r = np.random.default_rng(9)
    for i in range(46):
        x, yy = r.uniform(-6, 6), r.uniform(17.5, 34); s = r.uniform(.12, .5)
        if abs(x) < 3.5 and 18.8 < yy < 24: s *= .45
        organic(m, [x, yy, -2.32 + s * .2], s, ROCK if i % 3 else ROCK2, (.5, .52, .54), 100 + i, .6, 5, 14, .7)
    for i in range(34):
        x, yy = r.uniform(-6, 6), r.uniform(18, 37); L = r.uniform(.8, 3.4); top = 7.6; w = r.uniform(.12, .34); q = np.linspace(0, 1, 9)[:, None]; P = np.array([x, yy, top]) + q * np.array([r.normal(0, .15), r.normal(0, .15), -L - 1.4]); P[:, :2] += r.normal(0, .03, (9, 2)); m.tube(P, w * (1 - q[:, 0]) ** .8 * (1 + .2 * np.sin(q[:, 0] * 19)) + .01, ROCK, (.5, .54, .56), 9)
    for s, yy in ((-4.9, 27), (4.4, 29.5), (-1.6, 33)):
        q = np.linspace(0, 1, 16); P = np.stack([s + .4 * np.sin(q * 5), yy + .3 * np.cos(q * 4), -2.6 + q * 11], 1); m.tube(P, .55 + .55 * np.abs(q - .5) * 2 + .1 * np.sin(q * 23), ROCK, (.48, .52, .56), 14)
    for s in (-1, 1): m.cyl([s * 2.2, 17.05, 2.9], [s * 2.2, 17.35, 2.8], .16, STEEL, GREY, 16); m.at(s * 2.2, 17.35, 2.8, rx=-95); m.cyl([0, 0, 0], [0, 0, .01], .14, RUBBER, (7, 7, 6), 18, glow=2); m.__exit__()


def build_exterior():
    """The whole boat from outside, for the descent."""
    m = Mesh(7); y = np.linspace(-24, 21, 70); t = (y + 24) / 45; r = 3.75 * np.clip(np.sin(np.clip(t * 1.9, 0, np.pi / 2)) ** .55, 0, 1) * np.clip(np.sin(np.clip((1 - t) * 6.5, 0, np.pi / 2)) ** .6, 0, 1); a = np.linspace(0, 2 * np.pi, 49)
    Y, A = np.meshgrid(y, a, indexing="ij"); G = np.stack([np.cos(A) * r[:, None], Y, 1 + np.sin(A) * r[:, None]], 2); c = np.where((np.sin(A) < -.1)[..., None], np.array([.42, .12, .08]), np.array([.24, .27, .27])); m.grid(G, PAINT, c, np.stack([A * 3.7, Y], 2) * .37, flip=False)
    for q in np.arange(-15, 18, 1.5):
        k = np.interp(q, y, r); m.at(0, q, 1, rx=90); m.torus(k + .01, .03, STEEL, GREY, 48, 5); m.__exit__()
    for z, k in ((4.2, 1.0),):
        q = np.linspace(0, 2 * np.pi, 41); prof = [(1.0, 4.2), (1.0, 6.4), (.93, 6.6), (.05, 6.62)]; G = np.array([[[np.sign(np.cos(v)) * abs(np.cos(v)) ** 1.0 * .85 * s, 2 + np.sin(v) * 2.7 * s, h] for v in q] for s, h in prof]); m.grid(G, PAINT, (.24, .27, .27), flip=True)
    for x, yy, h in ((0, 2.6, 8.6), (.25, 1.6, 7.9), (-.2, .9, 9.4)): m.cyl([x, yy, 6.5], [x, yy, h], .06, BARE, (.5, .5, .5), 10)
    for s in (-1, 1): m.box(min(0, s * 3.6), -21.5, .9, max(0, s * 3.6), -19.8, 1.1, PAINT, (.24, .27, .27), .05); m.box(min(s * .8, s * 2.6), 1.5, 5.4, max(s * .8, s * 2.6), 2.9, 5.5, PAINT, (.24, .27, .27), .04); m.box(-.1, -21.5, min(1, 1 + s * 3.8), .1, -19.8, max(1, 1 + s * 3.8), PAINT, (.24, .27, .27), .05); m.tube([[s * .5, 4.8, 4.8], [s * .2, 14, 4.7], [0, 19, 3.0]], .015, BARE, (.4, .4, .4), 5)
    for s in (-1, 1):
        for p in S.PORTHOLES:
            if p[0] == s: a0 = ang(p[2]); m.at(s * 3.78 * np.cos(a0), p[1], 1 + 3.78 * np.sin(a0), ry=s * (90 - np.degrees(a0))); m.torus(.24, .05, BARE, BRASS, 24, 6); m.cyl([0, 0, -.05], [0, 0, 0], .22, RUBBER, (5, 3.9, 2.1), 20, glow=1.6); m.__exit__()
    m.at(0, 19.4, 1.6, rx=-82); m.torus(.78, .08, BARE, BRASS, 40, 8); m.cyl([0, 0, -.1], [0, 0, 0], .74, RUBBER, (4.5, 3.6, 2.2), 36, glow=1.4); m.__exit__()
    for s in (-1, 1): m.at(s * 1.9, 18.2, 3.4, rx=-96); m.lathe([(.1, -.3), (.24, 0), (.26, .02), (.22, .02)], STEEL, GREY, 20); m.cyl([0, 0, 0], [0, 0, .01], .21, RUBBER, (9, 9, 8), 20, glow=3); m.__exit__()
    parts["exterior"] = m; p = Mesh(7)
    for k in range(5):
        p.at(ry=72 * k); q = np.linspace(0, 1, 9); G = np.array([[[w * (.34 * np.sin(np.pi * (v * .85 + .12))), w * .34 * np.sin(np.pi * (v * .85 + .12)) * .8, .15 + v * 1.45] for w in (-1, 1)] for v in q]); p.grid(G, BARE, (.7, .52, .22)); p.grid(G, BARE, (.7, .52, .22), flip=True); p.__exit__()
    p.cyl([0, -.4, 0], [0, .3, 0], .26, BARE, (.7, .52, .22), 18); parts["propeller"] = p


if __name__ == "__main__":
    t = time.time(); build_shell(); build_pipes(); build_props(); build_bay(); build_details(); build_cave(); build_exterior()
    for n, f in list(globals().items()):
        if callable(f) and n[:2] in ("p_", "s_"): part(n if n[0] == "s" else n[2:], f)
    out = {}; tot = 0
    for name, m in [(f"room{i}", m) for i, m in enumerate(rooms)] + list(parts.items()):
        P, N, U, C, M, I = m.arrays(); I = I.astype(int)
        nf = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]]); d = (nf * N[I].sum(1)).sum(1); I[d < 0] = I[d < 0][:, ::-1]          # every triangle faces the way its normals point
        ok = np.linalg.norm(nf, axis=1) > 1e-10; I = I[ok]; tot += len(I)
        out[name + ".v"] = np.concatenate([P, N, U, C, M], 1).astype(np.float32); out[name + ".i"] = I.astype(np.uint32)
        assert np.isfinite(out[name + ".v"]).all(), name
    os.makedirs(os.path.join(HERE, "..", "assets", "models"), exist_ok=True); f = os.path.join(HERE, "..", "assets", "models", "world.npz"); np.savez_compressed(f, **out)
    print({k[:-2]: len(v) for k, v in out.items() if k.endswith(".i")}); print(tot, "triangles", os.path.getsize(f) // 1024, "KB", round(time.time() - t, 1), "s")
