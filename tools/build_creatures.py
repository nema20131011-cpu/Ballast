"""Sculpts the creature and the crew from smooth distance fields, then attaches them to their skeletons. Writes assets/models/bodies.npz."""
import os, sys, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "..")]
from meshkit import *
from game.skeletons import TENANT, TENANT_ENDS, CREW, CREW_ENDS


def surface(F, lo, vox):
    """Naive surface nets: turns a 3D field (negative inside) into a smooth mesh."""
    s = F < 0; c = np.zeros(tuple(n - 1 for n in F.shape), int)
    for a in (0, 1):
        for b in (0, 1):
            for d in (0, 1): c += s[a:F.shape[0] - 1 + a, b:F.shape[1] - 1 + b, d:F.shape[2] - 1 + d]
    cell = np.argwhere((c > 0) & (c < 8)); ids = -np.ones(c.shape, int); ids[tuple(cell.T)] = np.arange(len(cell)); acc = np.zeros((len(cell), 3)); cnt = np.zeros(len(cell))
    cor = np.array([[a, b, d] for a in (0, 1) for b in (0, 1) for d in (0, 1)])
    for i in range(8):
        for j in range(i + 1, 8):
            if np.abs(cor[i] - cor[j]).sum() != 1: continue
            f0, f1 = F[tuple((cell + cor[i]).T)], F[tuple((cell + cor[j]).T)]; k = (f0 < 0) != (f1 < 0); t = (f0[k] / (f0[k] - f1[k]))[:, None]; acc[k] += cor[i] * (1 - t) + cor[j] * t; cnt[k] += 1
    V = lo + (cell + acc / cnt[:, None]) * vox; T = []
    for ax in range(3):
        u, v = (ax + 1) % 3, (ax + 2) % 3; e = np.zeros(3, int); e[ax] = 1; sl = tuple(slice(0, n - e[i]) for i, n in enumerate(F.shape)); A = s[sl]; B = s[tuple(slice(e[i], None) for i in range(3))]
        p = np.argwhere(A != B); p = p[(p[:, u] > 0) & (p[:, v] > 0) & (p[:, u] < F.shape[u] - 1) & (p[:, v] < F.shape[v] - 1)]; du = np.zeros(3, int); du[u] = 1; dv = np.zeros(3, int); dv[v] = 1
        q = np.stack([ids[tuple((p - du - dv).T)], ids[tuple((p - dv).T)], ids[tuple(p.T)], ids[tuple((p - du).T)]], 1); fl = ~A[tuple(p.T)]; q[fl] = q[fl][:, ::-1]; q = q[(q >= 0).all(1)]; T += [q[:, [0, 1, 2]], q[:, [0, 2, 3]]]
    T = np.concatenate(T); g = np.stack(np.gradient(F, vox), -1); ix = ((V - lo) / vox); i0 = np.clip(np.floor(ix).astype(int), 0, np.array(F.shape) - 2); fr = ix - i0; N = 0
    for a in (0, 1):
        for b in (0, 1):
            for d in (0, 1): N = N + g[i0[:, 0] + a, i0[:, 1] + b, i0[:, 2] + d] * ((fr[:, 0] if a else 1 - fr[:, 0]) * (fr[:, 1] if b else 1 - fr[:, 1]) * (fr[:, 2] if d else 1 - fr[:, 2]))[:, None]
    return V, unit(N), T


class Field:
    def __init__(s, lo, hi, vox):
        s.lo, s.vox = np.array(lo, float), vox; n = np.ceil((np.array(hi) - s.lo) / vox).astype(int) + 1; s.ax = [s.lo[i] + np.arange(n[i]) * vox for i in range(3)]; s.F = np.full(n, 9.0); s.D = np.full(n, 9.0); s.L = np.zeros(n, int); s.tags = []
    def part(s, lo, hi, pad):
        ix = tuple(slice(max(0, int((lo[i] - pad - s.lo[i]) / s.vox)), int((hi[i] + pad - s.lo[i]) / s.vox) + 2) for i in range(3)); return ix, np.stack(np.meshgrid(*[s.ax[i][ix[i]] for i in range(3)], indexing="ij"), -1)
    def put(s, ix, d, k, tag=0, sub=False):
        a = s.F[ix]
        if sub: h = np.clip(.5 - .5 * (a + d) / k, 0, 1); s.F[ix] = a * (1 - h) - d * h + k * h * (1 - h); return
        h = np.clip(.5 + .5 * (a - d) / k, 0, 1); s.F[ix] = a * (1 - h) + d * h - k * h * (1 - h); m = d < s.D[ix]; s.D[ix] = np.where(m, d, s.D[ix]); s.L[ix] = np.where(m, tag, s.L[ix])
    def cone(s, a, b, r0, r1, k=.03, tag=0, sub=False, bump=None):
        a, b = np.array(a, float), np.array(b, float); r = max(r0, r1); ix, P = s.part(np.minimum(a, b) - r, np.maximum(a, b) + r, .10); d = b - a; t = np.clip(((P - a) @ d) / (d @ d + 1e-9), 0, 1); D = np.linalg.norm(P - a - t[..., None] * d, axis=-1) - (r0 + (r1 - r0) * t)
        if bump: D = D + bump(P, t)
        s.put(ix, D, k, tag, sub)
    def ell(s, c, r, k=.04, tag=0, sub=False, rot=None, bump=None):
        c, r = np.array(c, float), np.array(r, float); m = r.max(); ix, P = s.part(c - m, c + m, .10); Q = P - c; Q = Q @ rot if rot is not None else Q; q = np.linalg.norm(Q / r, axis=-1); D = (q - 1) * r.min() * np.clip(.6 + .4 * q, .6, 1.3)
        if bump: D = D + bump(P)
        s.put(ix, D, k, tag, sub)
    def both(s, f, *a, **k):
        """Same shape on the left (-x) and the right."""
        for sg in (1, -1): getattr(s, f)(*[(np.array(v) * [sg, 1, 1] if np.ndim(v) else v) for v in a], **k) if f == "cone" else getattr(s, f)(np.array(a[0]) * [sg, 1, 1], *a[1:], **k)


def weights(V, bones, ends, p=5.0):
    names = list(bones); kids = {n: [c for c in names if bones[c][1] == n] for n in names}; D = np.zeros((len(V), len(names)))
    for i, n in enumerate(names):
        a = np.array(bones[n][0], float); segs = [np.array(bones[c][0], float) for c in kids[n]] + ([np.array(ends[n][0], float)] if n in ends else []) or [a + [0, 0, .001]]; best = np.full(len(V), 9.0)
        for b in segs: d = b - a; t = np.clip(((V - a) @ d) / (d @ d + 1e-9), 0, 1); best = np.minimum(best, np.linalg.norm(V - a - t[:, None] * d, axis=1))
        D[:, i] = best
    near = D.argmin(1); adj = np.zeros((len(names), len(names)), bool)
    for i, n in enumerate(names):
        adj[i, i] = True
        for c in kids[n]: adj[i, names.index(c)] = adj[names.index(c), i] = True
    W = np.where(adj[near], 1 / (D + .012) ** p, 0); o = np.argsort(-W, 1)[:, :4]; w = np.take_along_axis(W, o, 1); return o, w / w.sum(1, keepdims=True), names


def J(n, B=TENANT): return np.array(B[n][0], float)


def tenant():
    f = Field((-.98, -.52, -.03), (.98, .52, 2.95), .0135); E = {k: np.array(v[0]) for k, v in TENANT_ENDS.items()}
    sin = lambda P, fr, ax=2: np.sin(P[..., ax] * fr)
    ribs = lambda P: -.013 * np.clip(np.sin((P[..., 2] + .35 * np.abs(P[..., 0]) - .10 * P[..., 1]) * 62), -.3, 1) * np.clip((np.abs(P[..., 0]) - .02) * 14, 0, 1)
    skin = lambda P, t=None: .006 * fbm(P, 9, 3, 3)
    f.ell((0, 0, 1.36), (.135, .095, .13), .05); f.cone((0, -.02, 1.40), (0, -.02, 1.78), .062, .07, .05, bump=skin); f.ell((0, .02, 1.92), (.185, .135, .235), .05, bump=ribs)
    f.ell((0, .10, 1.66), (.075, .035, .12), .05, sub=True); f.cone((-.05, .01, 2.13), (-.23, 0, 2.11), .055, .05, .05); f.cone((.05, .01, 2.13), (.23, 0, 2.11), .055, .05, .05)
    f.cone((0, -.01, 2.10), J("neck"), .07, .052, .05); f.cone(J("neck"), J("neck2"), .052, .046, .03); f.cone(J("neck2"), (0, .08, 2.52), .046, .058, .03)
    for s in (-1, 1):
        f.cone((s * .035, .06, 2.08), (s * .03, .10, 2.44), .016, .013, .02); f.cone((s * .15, -.10, 2.06), (s * .10, -.11, 1.82), .035, .02, .05)               # neck cords, shoulder blades
    for i, z in enumerate(np.linspace(1.42, 2.36, 13)):                                                                                                   # the spine stands out like a fin
        y = np.interp(z, [1.4, 1.75, 2.0, 2.25, 2.4], [-.085, -.085, -.115, -.06, .0]); L = .05 + .045 * np.sin(i / 12 * np.pi); f.cone((0, y, z), (0, y - L, z - .055), .022, .004, .018)
    for s, q in (("L", -1), ("R", 1)):
        a, e, h = J("arm" + s), J("fore" + s), J("hand" + s); m = (a + e) / 2; f.ell(a, (.068, .066, .072), .045); f.cone(a, m, .050, .046, .04, bump=skin); f.cone(m, e, .044, .032, .03, bump=skin); f.ell(e + [0, -.018, 0], (.040, .046, .046), .02)
        m = e * .72 + h * .28; f.cone(e, m, .036, .044, .03, bump=skin); f.cone(m, h, .043, .024, .03, bump=skin); f.cone(h, (J("f2" + s) + h) / 2 + [0, .01, 0], .030, .040, .025)
        for n in "123": f.cone(h, J("f" + n + s), .024, .021, .02); f.cone(J("f" + n + s), J("g" + n + s), .0185, .0155, .010); f.ell(J("g" + n + s), (.019, .019, .019), .008); f.cone(J("g" + n + s), E["g" + n + s], .0145, .003, .008)
        f.cone(h, J("th" + s), .024, .018, .02); f.cone(J("th" + s), E["th" + s], .017, .003, .01)
        l, k, an, t = J("leg" + s), J("shin" + s), J("foot" + s), J("toe" + s); m = l * .6 + k * .4; f.cone(l, m, .078, .064, .05, bump=skin); f.cone(m, k, .062, .042, .04, bump=skin); f.ell(k + [0, .02, 0], (.046, .05, .058), .02); m = k * .7 + an * .3; f.cone(k, m + [0, -.02, 0], .042, .050, .03, bump=skin); f.cone(m + [0, -.02, 0], an, .046, .025, .03, bump=skin)
        f.cone(an, t, .030, .034, .025); [f.cone(t, E["toe" + s] + [d, -abs(d) * .5, 0], .024, .006, .015) for d in (-.055, 0, .055)]
    V, N, T = surface(f.F, f.lo, f.vox); W = weights(V, {k: v for k, v in TENANT.items() if "petal" not in k}, TENANT_ENDS); names = list(TENANT); remap = np.array([names.index(n) for n in W[2]]); out = [(V, N, T, remap[W[0]], W[1], np.tile([0.0, 0, 0, 0], (len(V), 1)))]
    # the head: a smooth, faceless hood that opens in four
    c = np.array([0, .235, 2.545]); rad = np.array([.098, .205, .118]); tilt = rotx(-14)
    for nm, sx, sz in (("petalUL", -1, 1), ("petalUR", 1, 1), ("petalDL", -1, -1), ("petalDR", 1, -1)):
        g = Field((-.15, -.03, 2.36), (.15, .50, 2.74), .0062); P = np.stack(np.meshgrid(*g.ax, indexing="ij"), -1); Q = (P - c) @ tilt; taper = 1 - .30 * np.clip(Q[..., 1] / .2, 0, 1); q = np.sqrt((Q[..., 0] / rad[0] / taper) ** 2 + (Q[..., 1] / rad[1]) ** 2 + (Q[..., 2] / rad[2] / taper) ** 2); D = (q - 1) * .098 + .003 * fbm(P, 14, 5, 3); inner = (q - .80) * .098
        w = np.maximum(-sx * Q[..., 0] + .0015, -sz * (Q[..., 2] + .012) + .0015); g.F = np.maximum(np.maximum(D, -inner), w); V, N, T = surface(g.F, g.lo, g.vox); i = names.index(nm); dd = (np.linalg.norm(((V - c) @ tilt) / rad, axis=1) < .90).astype(float); out.append((V, N, T, np.tile([i, i, i, i], (len(V), 1)), np.tile([1., 0, 0, 0], (len(V), 1)), np.stack([dd, dd * 0, dd * 0, dd * 0], 1)))
        m = Mesh(0); r = np.random.default_rng(i)
        for row, (rr, cnt, L) in enumerate(((.80, 11, .040), (.72, 8, .030))):                                                                            # needle teeth along the edges of each petal
            for k in range(cnt):
                t = .12 + .86 * k / (cnt - 1); y = (-.55 + 1.45 * t) * rad[1]; tp = 1 - .30 * np.clip(y / .2, 0, 1); hh = np.sqrt(max(.02, 1 - (y / rad[1]) ** 2)) * rr * tp
                for base, d in ((np.array([sx * .012, y, sz * rad[2] * hh]), np.array([-sx * .25, .35, -sz])), (np.array([sx * rad[0] * hh, y, sz * .012]), np.array([-sx, .35, -sz * .25]))): b0 = base @ tilt.T + c; d = unit(d) @ tilt.T; l = L * r.uniform(.7, 1.25); m.tube([b0 - d * .006, b0 + d * l * .5 + r.normal(0, .002, 3), b0 + d * l], [.0042, .003, .0004], BARE, (1, 1, 1), 5, caps=False)
        P, N, U, C, M, I = m.arrays(); out.append((P, N, I.astype(int), np.tile([i] * 4, (len(P), 1)), np.tile([1., 0, 0, 0], (len(P), 1)), np.tile([0, 1.0, 0, 0], (len(P), 1))))
    m = Mesh(0)                                                                                                                                              # throat and eyes
    with m.at(0, .115, 2.54, rx=-90 - 14): m.lathe([(.06, -.02), (.062, .03), (.045, .07), (.028, .06), (.016, .02), (.0, -.03)], RUBBER, (1, 1, 1), 20)
    P, N, U, C, M, I = m.arrays(); i = names.index("head"); out.append((P, N, I.astype(int), np.tile([i] * 4, (len(P), 1)), np.tile([1., 0, 0, 0], (len(P), 1)), np.tile([1.0, 0, 0, 0], (len(P), 1))))
    for nm, sx in (("petalUL", -1), ("petalUR", 1)):
        m = Mesh(0); e = np.array([sx * .062, .235 + .095, 2.590]) + [0, 0, .0]; m.at(*e); m.ball(.0125, RUBBER, (1, 1, 1), 12); m.__exit__(); P, N, U, C, M, I = m.arrays(); i = names.index(nm); out.append((P, N, I.astype(int), np.tile([i] * 4, (len(P), 1)), np.tile([1., 0, 0, 0], (len(P), 1)), np.tile([0, 0, 1.0, 0], (len(P), 1))))
    return out, names                                # last array: (flesh, tooth, eye, -)


COVER, VEST, BOOT, GLOVE, SKINHOOD, BELT = range(6)
def crew():
    f = Field((-.70, -.28, -.02), (.70, .32, 1.86), .0105); B = CREW; E = {k: np.array(v[0]) for k, v in CREW_ENDS.items()}; j = lambda n: J(n, B)
    fold = lambda P, t=None: .007 * fbm(P * [1, 1, 2.2], 7, 2, 3)
    f.ell((0, 0, .97), (.155, .115, .13), .05, COVER, bump=fold); f.cone((0, 0, 1.02), (0, .0, 1.22), .135, .14, .05, COVER, bump=fold); f.ell((0, .005, 1.32), (.175, .125, .17), .05, COVER, bump=fold); f.cone((0, 0, 1.44), (0, .01, 1.56), .062, .058, .03, SKINHOOD)
    f.ell((0, .02, 1.665), (.098, .118, .130), .02, SKINHOOD); f.cone((0, -.02, 1.50), (0, -.03, 1.56), .09, .075, .03, SKINHOOD)
    f.cone((0, -.135, 1.18), (0, -.135, 1.40), .075, .075, .015, VEST); [f.cone(p, q, .017, .017, .006, BELT) for s in (-1, 1) for p, q in (((s * .105, .055, 1.47), (s * .085, .128, 1.34)), ((s * .085, .128, 1.34), (s * .070, .128, 1.20)), ((s * .070, .128, 1.20), (s * .075, .118, 1.06)))]; f.cone((-.085, .134, 1.31), (.085, .134, 1.31), .013, .013, .005, BELT); f.cone((-.10, .02, 1.475), (-.13, -.06, 1.46), .036, .036, .02, VEST); f.cone((.10, .02, 1.475), (.13, -.06, 1.46), .036, .036, .02, VEST)
    for z in (1.035,): t = np.linspace(0, 2 * np.pi, 13); [f.cone((np.cos(a) * .142, np.sin(a) * .112, z), (np.cos(b) * .142, np.sin(b) * .112, z), .020, .020, .008, BELT) for a, b in zip(t, t[1:])]
    f.ell((-.13, .07, 1.0), (.045, .035, .055), .01, BELT); f.ell((.15, .0, 1.0), (.035, .05, .06), .01, BELT)
    for s in "LR":
        a, e, h = j("arm" + s), j("fore" + s), j("hand" + s); f.ell(a, (.075, .072, .075), .04, COVER); f.cone(a, e, .062, .050, .04, COVER, bump=fold); f.cone(e, h, .050, .042, .03, COVER, bump=fold); d = unit(E["hand" + s] - h); f.cone(h - d * .02, h + d * .015, .044, .046, .01, GLOVE); f.cone(h, h + d * .065, .036, .041, .02, GLOVE); x = np.array([-1 if s == "L" else 1, 0, 0]); u = unit(np.cross(d, x))
        for q in range(4): p = h + d * .07 + u * (q - 1.5) * .019; c = p + d * .035 - x * .005; f.cone(p, c, .0115, .011, .006, GLOVE); f.cone(c, c + d * .022 - x * .020, .011, .0085, .006, GLOVE)
        p = h + d * .02 + u * .034; f.cone(p, p + d * .045 + u * .016 - x * .012, .014, .011, .008, GLOVE)
        l, k, an, t = j("leg" + s), j("shin" + s), j("foot" + s), j("toe" + s); f.cone(l, k, .090, .066, .05, COVER, bump=fold); f.cone(k, an + [0, 0, .12], .066, .058, .04, COVER, bump=fold); f.cone(an + [0, 0, .20], an, .062, .056, .015, BOOT); f.cone(an + [0, -.01, -.035], t + [0, .05, .0], .052, .045, .02, BOOT); f.ell(k + [0, .055, 0], (.05, .03, .065), .02, BELT)
    V, N, T = surface(f.F, f.lo, f.vox); keep = V[:, 2] > -.012; i = np.clip(np.round((V - f.lo) / f.vox).astype(int), 0, np.array(f.F.shape) - 1); tag = f.L[tuple(i.T)]; W = weights(V, CREW, CREW_ENDS)
    lay = np.array([FABRIC, FABRIC, RUBBER, LEATHER, FABRIC, LEATHER])[tag]; col = np.array([(.060, .068, .080), (.8, .8, .8), (.35, .35, .35), (.75, .55, .36), (.060, .064, .070), (.30, .25, .20)])[tag]; team = (tag == VEST).astype(float)
    for s in "LR":                                                       # a band in the player's colour around each upper arm
        a, e = j("arm" + s), j("fore" + s); d = e - a; q = ((V - a) @ d) / (d @ d); team[(q > .42) & (q < .68) & (np.linalg.norm(V - a - q[:, None] * d, axis=1) < .10)] = 1
    ao = np.clip(1 + (f.D[tuple(i.T)] - .0) * 6, .55, 1); col = col * ao[:, None]
    def smooth(q, k):                                                                                                                                     # soft borders between the parts of the suit
        q = q.reshape(len(V), -1).astype(float)
        for _ in range(k):
            a = q.copy(); n = np.ones((len(V), 1))
            for x, y in ((0, 1), (1, 2), (2, 0)): np.add.at(a, T[:, x], q[T[:, y]]); np.add.at(n, T[:, x], 1)
            q = a / n
        return q
    team = smooth(team, 2)[:, 0]; col = smooth(col, 2)
    out = [(V, N, T, W[0], W[1], np.column_stack([lay, team, np.zeros(len(V)), np.ones(len(V))]), col)]; names = W[2]; h = names.index("head")
    m = Mesh(0)                                                                                                                                            # breathing mask, lenses, filter, head lamp
    m.at(0, .10, 1.60); organic = None; m.ball(.074, RUBBER, (.42, .42, .42), 20, sz=1.12); m.__exit__()
    for s in (-1, 1): m.at(s * .040, .137, 1.672, rx=-78, rz=-s * 16); m.cyl([0, 0, -.03], [0, 0, .004], .036, RUBBER, (.35, .35, .35), 20); m.torus(.031, .0055, BARE, (.55, .5, .4), 22, 6); m.cyl([0, 0, .0], [0, 0, .007], .029, RUBBER, (.10, .13, .13), 20, gloss=3); m.__exit__()
    m.at(0, .165, 1.575, rx=-105); m.cyl([0, 0, -.03], [0, 0, .035], .040, PAINT, (.30, .33, .28), 20); m.cyl([0, 0, .035], [0, 0, .042], .032, GRATE, (.6, .6, .6), 18); m.__exit__(); m.tube([[-.035, .15, 1.58], [-.13, .13, 1.50], [-.13, .02, 1.42], [-.07, -.10, 1.38]], .015, RUBBER, (.4, .4, .4), 9)
    t = np.linspace(0, 2 * np.pi, 25); m.tube([[np.cos(a) * .102, .02 + np.sin(a) * .122, 1.735] for a in t], .009, LEATHER, (.5, .4, .3), 6, caps=False); m.at(0, .145, 1.738, rx=-90); m.cyl([0, 0, -.02], [0, 0, .02], .026, PAINT, (.5, .5, .46), 16); m.__exit__()
    P, N, U, C, M, I = m.arrays(); out.append((P, N, I.astype(int), np.tile([h] * 4, (len(P), 1)), np.tile([1., 0, 0, 0], (len(P), 1)), np.column_stack([M[:, 0], np.zeros(len(P)), M[:, 2], M[:, 3]]), C)); return out, names


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    t0 = time.time(); res = {}
    with ProcessPoolExecutor(2) as ex: a, b = ex.submit(tenant), ex.submit(crew); A, B = a.result(), b.result()
    for nm, (parts, names) in (("tenant", A), ("crew", B)):
        n = 0; cols = [[] for _ in range(9)]
        for p in parts:
            V, N, T, bi, bw, tag = p[:6]; c = p[6] if len(p) > 6 else np.ones((len(V), 3)); T = T.copy(); nf = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); d = (nf * N[T].sum(1)).sum(1); T[d < 0] = T[d < 0][:, ::-1]
            uv = np.stack([V[:, 0] + V[:, 1], V[:, 2]], 1) / .35; [q.append(x) for q, x in zip(cols, (V, N, uv, c, tag, bi, bw, V, T + n))]; n += len(V)
        c = [np.concatenate(q) for q in cols]; assert all(np.isfinite(q).all() for q in c); res[nm + ".v"] = np.concatenate(c[:7], 1).astype(np.float32); res[nm + ".i"] = c[8].astype(np.uint32); res[nm + ".names"] = np.array(names); print(nm, n, "vertices", len(c[8]), "triangles", "bounds", c[0].min(0).round(2), c[0].max(0).round(2))
    f = os.path.join(HERE, "..", "assets", "models", "bodies.npz"); np.savez_compressed(f, **res); print(os.path.getsize(f) // 1024, "KB", round(time.time() - t0, 1), "s")
