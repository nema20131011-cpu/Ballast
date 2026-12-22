"""Small mesh toolkit: everything in the game is modelled with this.
Each vertex carries position, normal, uv, tint and (texture layer, room, glow, gloss)."""
import numpy as np

PAINT, GREEN, FLOOR, STEEL, RUST, GRATE, BARE, HAZARD, RUBBER, FABRIC, LEATHER, ROCK, ROCK2, RUSTMIX = range(14)
SCALE = {PAINT: 1.3, GREEN: 1.3, FLOOR: 1.0, STEEL: 1.6, RUST: 1.2, GRATE: .55, BARE: .9, HAZARD: .8, RUBBER: .5, FABRIC: .5,
         LEATHER: .5, ROCK: 2.6, ROCK2: 2.2, RUSTMIX: 1.4}


def unit(v):
    v = np.asarray(v, float); return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


def rotz(a): a = np.radians(a); c, s = np.cos(a), np.sin(a); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.]])
def rotx(a): a = np.radians(a); c, s = np.cos(a), np.sin(a); return np.array([[1., 0, 0], [0, c, -s], [0, s, c]])
def roty(a): a = np.radians(a); c, s = np.cos(a), np.sin(a); return np.array([[c, 0, s], [0, 1., 0], [-s, 0, c]])


class Mesh:
    def __init__(s, room=7):
        s.P, s.N, s.U, s.C, s.M, s.I = [], [], [], [], [], []
        s.n = 0; s.room = room; s.xf = [(np.eye(3), np.zeros(3))]; s.rng = np.random.default_rng(5)

    def at(s, x=0, y=0, z=0, rz=0, rx=0, ry=0, sc=1.0):
        """with m.at(...): everything inside is moved and turned."""
        R = rotz(rz) @ rotx(rx) @ roty(ry) * sc; A, t = s.xf[-1]
        s.xf.append((A @ R, A @ np.array([x, y, z], float) + t)); return s

    def __enter__(s): return s
    def __exit__(s, *a): s.xf.pop()

    def add(s, P, N, U, I, mat, col=(1, 1, 1), glow=0, gloss=1.0):
        A, t = s.xf[-1]; P = np.asarray(P, float).reshape(-1, 3); N = np.asarray(N, float).reshape(-1, 3); k = len(P)
        s.P.append(P @ A.T + t); s.N.append(unit(N @ A.T)); s.U.append(np.asarray(U, float).reshape(-1, 2) / SCALE.get(mat, 1))
        c = np.asarray(col, float); s.C.append(np.broadcast_to(c, (k, 3)).copy() if c.ndim == 1 else c)
        s.M.append(np.tile([mat, s.room, glow, gloss], (k, 1)).astype(float))
        s.I.append(np.asarray(I, int).reshape(-1, 3) + s.n); s.n += k

    def arrays(s):
        if not s.n: return [np.zeros((0, k)) for k in (3, 3, 2, 3, 4, 3)]
        return [np.concatenate(a) for a in (s.P, s.N, s.U, s.C, s.M, s.I)]

    # ---- shapes
    def grid(s, P, mat, col=(1, 1, 1), uv=None, flip=False, **k):
        """Smooth surface through an (a, b, 3) array of points."""
        P = np.asarray(P, float); a, b = P.shape[:2]
        N = unit(np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1))); N = -N if flip else N
        if uv is None:
            u = np.concatenate([np.zeros((1, b)), np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=2), 0)])
            v = np.concatenate([np.zeros((a, 1)), np.cumsum(np.linalg.norm(np.diff(P, axis=1), axis=2), 1)], 1); uv = np.stack([u, v], 2)
        i = np.arange(a * b).reshape(a, b); q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
        T = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]); T = T[:, ::-1] if flip else T
        c = np.asarray(col, float); s.add(P.reshape(-1, 3), N.reshape(-1, 3), uv.reshape(-1, 2), T, mat, c.reshape(-1, 3) if c.ndim == 3 else c, **k)

    def quad(s, a, b, c, d, mat, col=(1, 1, 1), uvo=(0, 0), **k):
        a, b, c, d = (np.asarray(v, float) for v in (a, b, c, d)); n = unit(np.cross(b - a, d - a)); w, h = np.linalg.norm(b - a), np.linalg.norm(d - a)
        s.add([a, b, c, d], [n] * 4, np.array([[0, 0], [w, 0], [w, h], [0, h]]) + np.array(uvo), [[0, 1, 2], [0, 2, 3]], mat, col, **k)

    def box(s, x0, y0, z0, x1, y1, z1, mat, col=(1, 1, 1), bev=.012, skip="", **k):
        """Box with bevelled edges, which is what makes metal catch the light."""
        L, H = np.array([x0, y0, z0], float), np.array([x1, y1, z1], float); b = min(bev, (H - L).min() * .35); o = s.rng.uniform(0, 3, 2)
        for nm, (ax, sd) in {"x-": (0, 0), "x+": (0, 1), "y-": (1, 0), "y+": (1, 1), "z-": (2, 0), "z+": (2, 1)}.items():
            if nm in skip.split(): continue
            u, v = (1, 2) if ax == 0 else (2, 0) if ax == 1 else (0, 1); q = []
            for du, dv in ((0, 0), (1, 0), (1, 1), (0, 1)):
                p = np.zeros(3); p[ax] = H[ax] if sd else L[ax]; p[u] = H[u] - b if du else L[u] + b; p[v] = H[v] - b if dv else L[v] + b; q.append(p)
            n = np.zeros(3); n[ax] = 1 if sd else -1; r = q if sd else q[::-1]; w = {0: (1, 2), 1: (0, 2), 2: (0, 1)}[ax]
            s.add(r, [n] * 4, np.array([[p[w[0]], p[w[1]]] for p in r]) + o, [[0, 1, 2], [0, 2, 3]], mat, col, **k)
        if b > 0 and not skip:
            for e in range(3):
                u, v = (e + 1) % 3, (e + 2) % 3
                for su in (0, 1):
                    for sv in (0, 1):
                        p = []
                        for t in (0, 1):
                            for w in (0, 1):
                                a = np.zeros(3); a[e] = H[e] - b if t else L[e] + b
                                a[u] = (H[u] if su else L[u]) + (0 if w else (-b if su else b)); a[v] = (H[v] if sv else L[v]) + ((-b if sv else b) if w else 0); p.append(a)
                        n = np.zeros(3); n[u] = 1 if su else -1; n[v] = 1 if sv else -1; q = [p[0], p[1], p[3], p[2]]
                        if np.dot(np.cross(q[1] - q[0], q[2] - q[0]), n) < 0: q = q[::-1]
                        s.add(q, [n] * 4, [[0, 0], [b, 0], [b, 1], [0, 1]], [[0, 1, 2], [0, 2, 3]], mat, np.minimum(np.asarray(col) * 1.12, 1.2), **k)

    def tube(s, pts, r, mat, col=(1, 1, 1), n=10, caps=True, **k):
        """Pipe along a list of points. r may be one radius or one per point."""
        P = np.asarray(pts, float); m = len(P); r = np.broadcast_to(np.asarray(r, float), (m,)); T = unit(np.gradient(P, axis=0))
        up = np.array([0, 0, 1.]) if abs(T[0][2]) < .9 else np.array([1., 0, 0]); x = unit(np.cross(up, T[0])); X = []
        for t in T: x = unit(x - t * np.dot(x, t)); X.append(x)
        X = np.array(X); Y = np.cross(T, X); a = np.linspace(0, 2 * np.pi, n + 1)
        D = X[:, None] * np.cos(a)[None, :, None] + Y[:, None] * np.sin(a)[None, :, None]; G = P[:, None] + D * r[:, None, None]
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]); uv = np.stack(np.broadcast_arrays((a * max(r.max(), .02))[None], L[:, None]), 2)
        i = np.arange(m * (n + 1)).reshape(m, n + 1); q = np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]], -1).reshape(-1, 4)
        s.add(G, D, uv, np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]), mat, col, **k)
        if caps:
            for e, sg in ((0, -1), (m - 1, 1)):
                if r[e] > .004:
                    V = np.vstack([P[e], G[e]]); t = np.array([[0, j, j + 1] for j in range(1, n + 1)])
                    s.add(V, [T[e] * sg] * len(V), np.vstack([[0, 0], np.stack([np.cos(a), np.sin(a)], 1) * r[e]]), t if sg > 0 else t[:, ::-1], mat, col, **k)

    def cyl(s, a, b, r, mat, col=(1, 1, 1), n=14, bev=None, **k):
        a, b = np.asarray(a, float), np.asarray(b, float); d = unit(b - a); L = np.linalg.norm(b - a); e = min(.012 if bev is None else bev, L * .3, r * .3)
        s.tube([a, a + d * 1e-4, a + d * e, b - d * e, b - d * 1e-4, b], [r - e, r - e, r, r, r - e, r - e], mat, col, n, **k)

    def lathe(s, prof, mat, col=(1, 1, 1), n=20, **k):
        """Turns a list of (radius, height), from bottom to top, around the z axis."""
        p = np.asarray(prof, float); a = np.linspace(0, 2 * np.pi, n + 1)
        s.grid(np.stack([p[:, 0, None] * np.cos(a), p[:, 0, None] * np.sin(a), np.repeat(p[:, 1, None], n + 1, 1)], 2), mat, col, flip=True, **k)

    def torus(s, R, r, mat, col=(1, 1, 1), n=24, m=8, **k):
        a = np.linspace(0, 2 * np.pi, n + 1); b = np.linspace(0, 2 * np.pi, m + 1); c = R + r * np.cos(b)
        s.grid(np.stack([np.outer(np.cos(a), c), np.outer(np.sin(a), c), np.repeat((r * np.sin(b))[None], n + 1, 0)], 2), mat, col, **k)

    def ball(s, r, mat, col=(1, 1, 1), n=14, top=1.0, bot=-1.0, sz=1.0, **k):
        t = np.linspace(np.arcsin(bot), np.arcsin(top), n // 2 + 2); s.lathe(np.stack([np.cos(t) * r, np.sin(t) * r * sz], 1), mat, col, n, **k)

    # ---- fittings
    def rivet(s, p, n, r=.012, mat=BARE, col=(.5, .5, .48)):
        p = np.asarray(p, float); n = unit(n); u = unit(np.cross(n, [0.3, .8, .52])); v = np.cross(n, u); a = np.arange(6) * np.pi / 3
        ring = p + (u[None] * np.cos(a)[:, None] + v[None] * np.sin(a)[:, None]) * r
        s.add(np.vstack([ring, p + n * r * .7]), np.vstack([unit((ring - p) / r + n * .4), n]), np.zeros((7, 2)), [[i, (i + 1) % 6, 6] for i in range(6)], mat, col)

    def bolts(s, c, n, R, k=8, r=.014, **kw):
        n = unit(n); u = unit(np.cross(n, [0.3, .8, .52])); v = np.cross(n, u)
        for a in np.arange(k) * 2 * np.pi / k: s.rivet(np.asarray(c) + (u * np.cos(a) + v * np.sin(a)) * R, n, r, **kw)

    def wheel(s, R=.12, col=(.62, .08, .05), spokes=4, r=None):
        """Valve wheel in the xy plane."""
        r = r or R * .11; s.torus(R, r, PAINT, col, 22, 7)
        for a in np.arange(spokes) * 2 * np.pi / spokes: s.tube([[0, 0, 0], [np.cos(a) * R, np.sin(a) * R, 0]], r * .75, PAINT, col, 6, caps=False)
        s.cyl([0, 0, -R * .3], [0, 0, R * .16], R * .2, BARE, (.6, .6, .58), 10)

    def gauge(s, R=.07, face=(.86, .84, .74)):
        """Dial in the xy plane, facing +z."""
        s.cyl([0, 0, -.03], [0, 0, 0.004], R * 1.16, BARE, (.28, .27, .25), 18); s.torus(R * 1.08, R * .1, BARE, (.5, .47, .4), 20, 6)
        a = np.linspace(0, 2 * np.pi, 19); V = np.vstack([[0, 0, .006], np.stack([np.cos(a) * R, np.sin(a) * R, a * 0 + .006], 1)])
        s.add(V, [[0, 0, 1]] * len(V), V[:, :2], [[0, j, j + 1] for j in range(1, 19)], RUBBER, np.array(face) * 3.4, gloss=.3)
        for t in np.radians(np.linspace(-45, 225, 10)):
            c, q = np.cos(t), np.sin(t); w = np.array([-q, c, 0]) * R * .025; i, o = np.array([c * R * .74, q * R * .74, .008]), np.array([c * R * .93, q * R * .93, .008])
            s.quad(i + w, i - w, o - w, o + w, RUBBER, (.1, .1, .1))
        t = np.radians(s.rng.uniform(20, 170)); c, q = np.cos(t), np.sin(t); w = np.array([-q, c, 0]) * R * .035
        o = np.array([c * R * .8, q * R * .8, .011]); i = np.array([-c * R * .2, -q * R * .2, .011]); s.quad(i + w, i - w, o - w * .3, o + w * .3, PAINT, (.8, .06, .03))

    def knob(s, r=.02, h=.025, col=(.12, .12, .12)):
        s.cyl([0, 0, 0], [0, 0, h], r, RUBBER, col, 10); s.box(-r * .12, 0, h, r * .12, r * .9, h + .003, PAINT, (1, 1, 1), 0)

    def lampdot(s, col, r=.011, glow=1.0): s.ball(r, RUBBER, col, 8, bot=0, glow=glow)


def noise3(P, f=1.0, seed=0):
    """Smooth value noise in [-1, 1] at points P."""
    r = np.random.default_rng(seed); T = r.uniform(-1, 1, (32, 32, 32)); Q = np.asarray(P, float) * f; i = np.floor(Q).astype(int); t = Q - i
    t = t * t * (3 - 2 * t); i &= 31; j = (i + 1) & 31; o = 0
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1):
                o = o + T[(j if a else i)[..., 0], (j if b else i)[..., 1], (j if c else i)[..., 2]] * (t[..., 0] if a else 1 - t[..., 0]) * (t[..., 1] if b else 1 - t[..., 1]) * (t[..., 2] if c else 1 - t[..., 2])
    return o


def fbm(P, f=1.0, seed=0, oct=4): return sum(noise3(P, f * 2 ** i, seed + i) * .5 ** i for i in range(oct))
