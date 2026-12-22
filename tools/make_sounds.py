"""Builds the game's sounds from the raw recordings (see SOUND_CREDITS.md).
Usage: py -3 make_sounds.py RAW_DIR NOAA_DIR OUT_DIR"""
import os, sys, json, zlib
import numpy as np, soundfile as sf
from scipy import signal
from concurrent.futures import ProcessPoolExecutor

SR = 44100
RAW = NOAA = OUT = ""


def rng(name): return np.random.default_rng(zlib.crc32(name.encode()))


def load(name):
    p = os.path.join(RAW, name)
    f = next((p + e for e in (".flac", ".wav") if os.path.exists(p + e)), None) or os.path.join(NOAA, name + ".wav")
    x, sr = sf.read(f, always_2d=True)
    x = x.mean(1).astype(np.float64)
    if sr != SR:
        g = np.gcd(int(sr), SR)
        x = signal.resample_poly(x, SR // g, int(sr) // g)
    return x - x.mean()


def filt(x, lo=None, hi=None, order=2):
    if lo: x = signal.sosfilt(signal.butter(order, lo, "high", fs=SR, output="sos"), x)
    if hi: x = signal.sosfilt(signal.butter(order, min(hi, 20000), "low", fs=SR, output="sos"), x)
    return x


def pitch(x, r):
    n = int(len(x) / r)
    return np.interp(np.arange(n) * r, np.arange(len(x)), x)


def denoise(x, amount=1.6, floor=0.06):
    """Spectral gate: old film stock hisses, and the hiss would give the edits away."""
    if len(x) < 4096: return x
    f, t, Z = signal.stft(x, SR, nperseg=1024, noverlap=768)
    m = np.abs(Z)
    noise = np.quantile(m, 0.12, axis=1, keepdims=True)
    g = np.clip((m - amount * noise) / (m + 1e-9), floor, 1)
    g = signal.convolve2d(g, np.ones((3, 5)) / 15, mode="same", boundary="symm")
    return signal.istft(Z * g, SR, nperseg=1024, noverlap=768)[1][:len(x)]


def fade(x, a=0.004, b=0.08):
    x = x.copy(); na, nb = min(len(x) // 2, int(a * SR)), min(len(x) // 2, int(b * SR))
    if na: x[:na] *= np.linspace(0, 1, na)
    if nb: x[-nb:] *= np.cos(np.linspace(0, np.pi / 2, nb)) ** 2
    return x


def norm(x, peak=0.89): return x * (peak / (np.abs(x).max() + 1e-9))
def rms(x, db=-20):
    y = x * (10 ** (db / 20) / (np.sqrt((x ** 2).mean()) + 1e-9))
    return np.where(np.abs(y) > .6, np.sign(y) * (.6 + .3 * np.tanh((np.abs(y) - .6) / .3)), y)


def limit(x, drive=1.0): return np.tanh(x * drive) / np.tanh(max(drive, 1e-3))


def ir(kind="hull"):
    r = rng("ir" + kind)
    rt, n = {"hull": (0.9, 1.3), "far": (2.2, 2.6), "cave": (3.6, 3.8)}[kind]
    t = np.arange(int(n * SR)) / SR
    x = r.standard_normal(len(t)) * np.exp(-6.9 * t / rt)
    x = filt(x, 90, {"hull": 5200, "far": 1500, "cave": 2400}[kind], 1)
    if kind != "cave":                                    # a steel tube rings at a few pitches
        for f in (87, 131, 178, 243, 317, 402, 533, 688, 870):
            x += r.uniform(.25, .6) * .5 * np.sin(2 * np.pi * f * t + r.uniform(0, 6)) * np.exp(-6.9 * t / (rt * r.uniform(.6, 1.3)))
    for d, a in ((.007, .8), (.013, .65), (.021, .5), (.034, .4)): x[int(d * SR)] += a * 4
    return x / np.sqrt((x ** 2).sum())


def verb(x, kind="hull", wet=0.3, tail=1.0):
    h = ir(kind); y = signal.fftconvolve(np.pad(x, (0, int(tail * SR))), h)[:len(x) + int(tail * SR)]
    y *= np.sqrt((x ** 2).sum() / ((y ** 2).sum() + 1e-12))
    return fade(np.pad(x, (0, int(tail * SR))) * (1 - wet) + y * wet, 0, min(.5, tail * .6))


def seg(name, a, b, dn=True):
    x = load(name)[int(a * SR):int(b * SR)]
    return denoise(x) if dn else x


def hits(name, a, b, n, length, gap=0.16, pre=0.006, dn=True):
    """The n strongest separate hits between a and b seconds."""
    x = seg(name, a, b, dn)
    e = signal.sosfiltfilt(signal.butter(2, 60, fs=SR, output="sos"), np.abs(x))
    d = np.maximum(np.gradient(e), 0)
    pk, pr = signal.find_peaks(d, distance=int(gap * SR), height=d.max() * .08)
    pk = pk[np.argsort(-pr["peak_heights"])][:n]
    out = []
    for i, p in enumerate(sorted(pk)):
        s = max(0, p - int((pre + .012) * SR)); nxt = [q for q in sorted(pk) if q > p + 100]
        e2 = min(s + int(length * SR), (nxt[0] - int(.02 * SR)) if nxt else len(x), len(x))
        if e2 - s > .06 * SR: out.append(fade(x[s:e2], .002, min(.12, (e2 - s) / SR * .4)))
    return out


def loop(x, cross=0.6):
    """Seamless loop with an equal-power crossfade of the end into the start."""
    c = int(cross * SR); t = np.linspace(0, np.pi / 2, c)
    y = x[:-c].copy(); y[:c] = x[:c] * np.sin(t) + x[-c:] * np.cos(t)
    return y


def level(x, win=0.8):
    """Evens out slow volume changes so that a loop does not pulse."""
    e = np.sqrt(signal.sosfiltfilt(signal.butter(1, 1 / win, fs=SR, output="sos"), x ** 2).clip(1e-9))
    e = np.maximum(e, np.median(e) * .4); k = int(.2 * SR)     # the filters ring at both ends: cut that off
    return (x / e * np.median(e))[k:-k]


def mix(*parts):
    n = max(int(o * SR) + len(x) for x, o, g in parts); y = np.zeros(n)
    for x, o, g in parts: i = int(o * SR); y[i:i + len(x)] += x * g
    return y


def noise(name, sec): return rng(name).standard_normal(int(sec * SR))
def tline(sec): return np.arange(int(sec * SR)) / SR


def boom(sec=1.2, f0=70, f1=32, k=5):
    t = tline(sec); f = f1 + (f0 - f1) * np.exp(-t * 9)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * k)


def whoosh(name, sec=.45, lo=250, hi=2400):
    t = tline(sec); e = np.sin(np.pi * (t / sec) ** .7) ** 2
    return filt(noise(name, sec), lo, hi, 1) * e


# --- recipes: each returns {name: samples}. "3d" ones also get a muffled copy ---------------
def r_steps():
    o = {}
    for i, h in enumerate(hits("steps_metal", .4, 7.2, 8, .42)[:8]): o[f"step{i+1}"] = norm(verb(filt(h, 70, 7000), "hull", .18, .35), .7)
    for i, h in enumerate(hits("steps_metalstairs", 21.5, 27.8, 8, .3)[:6]): o[f"run{i+1}"] = norm(verb(filt(h, 60, 7000), "hull", .2, .4), .8)
    for i, h in enumerate((hits("run_water", 3.05, 6.3, 5, .4, .2) + hits("run_water", 7.8, 11, 4, .4, .2))[:6]): o[f"wade{i+1}"] = norm(verb(filt(h, 90, 9000), "hull", .22, .4), .7)
    return o


def r_mstep():
    o = {}; sl = hits("steps_water", 1, 28, 8, .4, .3); lo = hits("metal_hits2", .3, 16, 6, .9, .8)
    for i in range(6):
        a = filt(pitch(lo[i % len(lo)], .42), 32, 420); b = filt(pitch(sl[i % len(sl)], .62), 120, 4200)
        o[f"mstep{i+1}"] = norm(verb(mix((norm(a), 0, .85), (norm(b), .03, .42), (boom(.35, 74, 38, 13), .0, .5)), "hull", .25, .5), .85)
    for i, h in enumerate(hits("metal_clicks", 3.5, 21, 5, .25, .5)): o[f"claw{i+1}"] = norm(verb(filt(pitch(h, .8), 300), "hull", .3, .4), .5)
    return o


def r_doors():
    o = {}
    wheel = mix(*[(norm(h), i * .16, .6 - i * .06) for i, h in enumerate(hits("metal_crank", 3, 24, 5, .3, .5))])
    sq = pitch(seg("big_squeak", 4.4, 5.5), .55)
    o["door_open"] = norm(verb(mix((wheel, 0, .55), (norm(seg("hatch", 2.52, 4.3)), .55, .9), (norm(fade(sq, .1, .5)), .7, .12)), "hull", .25, .7))
    slam = fade(seg("bang_door", .38, 1.7), .002, .5)
    o["door_close"] = norm(verb(mix((norm(fade(sq, .1, .4)), 0, .1), (norm(slam), .42, 1), (boom(.6, 90, 45, 8), .43, .5), (wheel, .8, .4)), "hull", .3, .9))
    h2 = hits("metal_hits2", .3, 16, 6, 1.4, .8); sh = seg("shake_door", 1.05, 3.4)
    for i in range(4):
        a = filt(pitch(h2[i], .55 + .05 * i), 35, 3600)
        rat = fade(sh[int(i * .35 * SR):int((i * .35 + .8) * SR)], .01, .4)
        o[f"bash{i+1}"] = norm(limit(verb(mix((norm(a), 0, 1), (boom(.8, 80, 36, 6), 0, .9), (norm(rat), .04, .4)), "hull", .35, 1.0), 1.4))
    o["door_break"] = norm(limit(mix((o["bash1"], 0, 1), (norm(seg("bang_door", .38, 4.6)), .05, .9), (norm(pitch(seg("crusher", 6, 8), .7)), .1, .45)), 1.5))
    o["locker_open"] = norm(verb(fade(seg("cabinet", 2.2, 3.4), .02, .3), "hull", .15, .3), .6)
    o["locker_close"] = norm(verb(fade(seg("cabinet", 13.15, 14.2), .004, .3), "hull", .15, .3), .75)
    o["pool_cover"] = norm(verb(mix((norm(fade(level(seg("heavy_slide", 6.4, 9.6)), .2, .5)), 0, .8), (norm(fade(seg("servo", 20.2, 23.4), .1, .6)), 0, .22), (norm(slam), 3.0, .7)), "hull", .25, .8))
    return o


def r_hull():
    o = {}
    h2 = hits("metal_hits2", .3, 16, 6, 1.4, .8); hh = hits("hollow_hits", .2, 34, 10, .7, .4)
    for i in range(4):
        a = mix((norm(filt(pitch(h2[i + 1], .42), 28, 900)), 0, 1), (norm(filt(pitch(hh[i], .6), 60, 1400)), 0, .35), (boom(1.1, 62, 29, 4), 0, .8))
        o[f"knock{i+1}"] = norm(verb(a, "far", .5, 2.0))
    o["ram"] = norm(limit(verb(mix((norm(filt(pitch(h2[0], .33), 25, 900)), 0, 1), (boom(2.2, 60, 24, 2.2), 0, 1.2), (norm(pitch(seg("girders", 14, 17), .5)), .15, .55), (norm(pitch(seg("shake_door", 1.05, 3), .6)), .1, .35)), "far", .4, 2.4), 1.6))
    for i, (s, a, b, p, hi) in enumerate((("girders", 1, 4.5, .42, 1600), ("girders", 25, 29, .36, 1300), ("cr_treegroan", 2.6, 8.8, .72, 1500), ("cr_treegroan", 13.6, 15.8, .5, 1500), ("big_squeak", 3.6, 7.3, .3, 1400), ("ship_creaks", 29.6, 34, .55, 1500), ("crusher", 7, 11, .45, 1100))):
        o[f"groan{i+1}"] = norm(verb(fade(filt(pitch(seg(s, a, b), p), 35, hi), .5, 1.4), "far", .45, 2.0), .8)
    for i, (a, b) in enumerate(((.5, 1.9), (8.4, 9.9), (10.8, 12.3))):
        o[f"scrape{i+1}"] = norm(verb(fade(filt(pitch(seg("scrapes", a, b), .42), 60, 2600), .2, .8), "far", .4, 1.4), .7)
    return o


def r_water():
    o = {}
    o["leak_loop"] = rms(loop(level(filt(seg("firehose", 6, 14, False), 400, 9000))), -20)
    o["flood_loop"] = rms(loop(level(filt(seg("rushing_water", 8, 17, False), 80, 6000))), -20)
    o["slosh_loop"] = rms(loop(level(filt(seg("slosh", 12, 24), 60, 6000))), -22)
    o["bubble_loop"] = rms(loop(filt(seg("water_bubbling", 24, 34), 60, 3500)), -22)
    o["under_loop"] = rms(loop(level(filt(pitch(seg("water_under", 3, 13, False), .6), 30, 900))), -20)
    for i, h in enumerate(hits("water_drip", 3, 50, 5, .5, .5)): o[f"drip{i+1}"] = norm(verb(filt(h, 200, 9000), "hull", .45, .9), .5)
    o["burst"] = norm(verb(mix((norm(seg("ballast_blow2", 1.05, 3.6, False)), 0, .9), (norm(hits("metal_hits2", .3, 16, 3, 1)[1]), 0, .7)), "hull", .2, .8))
    a = seg("reverb_splash", 27, 30.4); b = seg("heavy_splashing", 3, 5.6)
    o["splash1"] = norm(verb(fade(a, .02, .7), "hull", .25, .9)); o["splash2"] = norm(verb(fade(pitch(b, .85), .03, .9), "hull", .25, .9))
    o["pool_exit"] = norm(verb(mix((norm(fade(pitch(b, .7), .4, 1)), 0, .8), (norm(fade(pitch(a, .8), .1, 1)), 1.0, .8), (norm(pitch(seg("cr_growl", 11, 13.4), .85)), 1.6, .28)), "hull", .3, 1.2))
    return o


def r_machines():
    o = {}
    o["gen_loop"] = rms(loop(level(filt(seg("engine_room", 50, 62, False), 35, 5000)), 1), -17)
    o["gen_start"] = norm(mix((fade(seg("engine_start", 1.2, 8.5, False), .02, 2.5), 0, 1)), .8)
    o["gen_stop"] = gen_stop()
    o["amb_loop"] = rms(loop(level(filt(seg("interior_general", 34, 54, False), 30, 3000)), 1.5), -24)
    o["hum_loop"] = rms(loop(level(filt(seg("conning_hum", 15, 32, False), 35, 3500)), 1), -24)
    o["vent_loop"] = rms(loop(level(filt(seg("aircon", 12, 26, False), 60, 6000)), 1), -22)
    o["bay_loop"] = rms(loop(level(filt(seg("torpedo_room", 9, 20, False), 35, 3500)), 1), -24)
    o["lamp_loop"] = rms(loop(level(filt(seg("elec_buzz", 20, 26, False), 90, 5000)), .5), -24)
    o["pump_loop"] = rms(loop(level(filt(seg("quiet_motor", 6, 16, False), 50, 5000)), 1), -20)
    o["servo_loop"] = rms(loop(level(filt(seg("servo", 21, 25, False), 80, 6000)), .5), -20)
    o["drill_loop"] = rms(loop(level(filt(pitch(seg("drill", 25, 30, False), .5), 40, 6000)), .8), -18)
    o["tape_loop"] = rms(loop(level(filt(seg("tape_recorder", 20, 30, False), 80, 6000)), .5), -24)
    o["charge_loop"] = rms(loop(level(filt(seg("battery_charger", 10, 20, False), 60, 5000)), .6), -22)
    cl = hits("metal_clicks", 3.5, 21, 6, .3, .5); sw = hits("switches", 1.3, 4.9, 5, .4, .4)
    for i in range(3): o[f"switch{i+1}"] = norm(verb(sw[i], "hull", .12, .25), .6)
    for i in range(3): o[f"click{i+1}"] = norm(cl[i], .45)
    o["breaker"] = norm(verb(mix((norm(cl[3]), 0, .8), (norm(hits("metal_hits", 4, 34, 8, .5)[2]), .01, .5), (boom(.25, 120, 60, 16), 0, .5)), "hull", .25, .5), .85)
    o["trip"] = norm(verb(mix((o["breaker"], 0, 1), (norm(seg("panel_sparks", 9.1, 10.2)), .05, .5), (norm(gen_stop(.6)), .1, .5)), "hull", .3, .6))
    for i, (a, b) in enumerate(((4.4, 5.4), (6.8, 7.7), (13.2, 14.2))): o[f"spark{i+1}"] = norm(verb(fade(seg("panel_sparks", a, b), .003, .4), "hull", .2, .4), .7)
    t = tline(2.2)
    o["shock"] = norm(limit(verb(mix((norm(seg("elec_loud", 8, 10.4)), 0, .8), (norm(seg("panel_sparks", 17.5, 20)), 0, .6), (boom(1.6, 90, 40, 2.4), 0, .9), (np.sign(np.sin(2 * np.pi * 50 * t)) * np.exp(-t * 1.7), 0, .3)), "hull", .3, 1.4), 1.6))
    for i, h in enumerate(hits("ratchet", 4.4, 9, 6, .3, .1)[:4]): o[f"wrench{i+1}"] = norm(verb(h, "hull", .15, .3), .6)
    o["patch_ok"] = norm(verb(mix((norm(hits("metal_hits", 20, 34, 5, .6)[1]), 0, .8), (norm(cl[2]), .12, .5)), "hull", .2, .5), .7)
    return o


def gen_stop(sec=3.6):
    x = seg("engine_room", 60, 60 + sec, False); n = len(x); r = np.linspace(1, .18, n) ** 1.3
    ph = np.cumsum(r); y = np.interp(ph, np.arange(n), x) * np.linspace(1, 0, n) ** 1.2
    return norm(fade(filt(y, 35, 4000), .01, .4), .7)


def r_alarms():
    o = {}
    o["alarm_loop"] = rms(loop(filt(seg("horn_alarm", 1.62, 4.45), 150, 6000), .05), -16)
    o["bell_loop"] = rms(loop(filt(seg("bell_alarm", 4, 8.2), 200, 8000), .05), -18)
    o["dive_alarm"] = norm(verb(fade(seg("sub_alarm", 1, 5.2), .01, 1.0), "hull", .3, 1), .8)
    o["buzzer"] = norm(verb(fade(seg("buzzer", 5.65, 6.6), .005, .1), "hull", .2, .5), .6)
    x = load("sonar_ping"); o["sonar"] = norm(verb(fade(x[:int(1.4 * SR)], .002, .5), "far", .4, 1.6), .7)
    o["contact"] = norm(pitch(o["sonar"], .72), .7)
    b = hits("annunciator", 12.8, 14.6, 1, 1.4, .3)
    o["bell"] = norm(verb(b[0] if b else seg("annunciator", 13.3, 14.4), "hull", .2, .6), .6)
    o["tele_loop"] = rms(loop(seg("teletype", 3, 7, False), .2), -22)
    st = load("shortwave"); o["static_loop"] = rms(loop(level(filt(st[int(20 * SR):int(30 * SR)], 250, 4500))), -22)
    t = tline(.16); sq = filt(noise("sq", .16), 500, 4000) * np.exp(-t * 14)
    o["radio_on"] = norm(mix((sq, 0, .5), (norm(hits("metal_clicks", 3.5, 21, 6, .1)[1]), 0, .5)), .5)
    o["radio_off"] = norm(mix((sq[::-1] * .8, 0, .5), (norm(hits("metal_clicks", 3.5, 21, 6, .1)[2]), .14, .5)), .45)
    return o


def r_creature():
    o = {}
    br = filt(pitch(seg("cr_breath", 24.4, 50), .74), 60, 4200)
    o["breath_loop"] = rms(loop(br, .5), -20)
    for i, (s, a, b, p) in enumerate((("cr_growl", .1, 4, .8), ("cr_growl", 11, 14, .78), ("cr_groan", 6.4, 11.4, .74), ("cr_growl", 32.4, 36, .72), ("cr_panther", 28, 31.6, .7))):
        o[f"growl{i+1}"] = norm(verb(fade(filt(pitch(seg(s, a, b), p), 38, 3800), .06, .8), "hull", .28, .9))
    for i, (s, a, b, p) in enumerate((("cr_elephant", 18.9, 23.6, .82), ("cr_elephant", 24.6, 30, .74), ("cr_elephant", 30.8, 36, .9))):
        x = pitch(seg(s, a, b), p); d = seg("cr_demon", 10 + i * 14, 10 + i * 14 + 5); sc = pitch(seg("screech", 16 + i * 8, 20 + i * 8), .8)
        n = min(len(x), int(4.2 * SR)); e = np.minimum(1, np.linspace(0, 14, n)) * np.linspace(1, 0, n) ** .6
        y = norm(x[:n]) + .45 * norm(d[:n]) * e[:min(n, len(d))] + .16 * np.pad(norm(sc), (0, max(0, n - len(sc))))[:n] * e
        o[f"scream{i+1}"] = norm(limit(verb(fade(filt(y, 60, 9000), .004, .9), "hull", .35, 1.3), 1.8))
    o["hiss1"] = norm(verb(fade(filt(pitch(seg("cr_hiss", 1.4, 5.5), .9), 120), .1, .8), "hull", .25, .8), .7)
    o["hiss2"] = norm(verb(fade(filt(pitch(seg("cr_hiss", 13.2, 16.5), 1.0), 120), .05, .8), "hull", .25, .8), .7)
    wh = filt(seg("cr_whisper", .2, 11.5), 120, 5000)
    for i, (a, b) in enumerate(((0, 3.2), (3.1, 6.2), (6.2, 9.4))):
        w = wh[int(a * SR):int(b * SR)]
        o[f"whisper{i+1}"] = norm(verb(fade(pitch(w, .92), .05, .3), "far", .3, 1.0), .7)
    call = pitch(seg("cr_groan", 23.6, 30, True), .5); hb = pitch(filt(seg("humpback", 24, 30, True), 80, 1800)[::-1], .55)
    o["tenant_call"] = norm(verb(mix((norm(fade(call, .4, 2)), 0, .9), (norm(fade(hb, 1, 2)), 1.2, .5)), "cave", .55, 3))
    o["swipe"] = norm(mix((whoosh("a", .4, 180, 2200), 0, 1), (norm(pitch(seg("cr_growl", 11, 12), 1.1)), .02, .3)), .8)
    bh = hits("bodyhits", .1, 34, 6, .5, .4)
    for i in range(3): o[f"flesh{i+1}"] = norm(verb(mix((norm(filt(pitch(bh[i], .7), 50, 5000)), 0, 1), (norm(filt(seg("steps_water", 5 + i, 5.4 + i), 200, 6000)), .02, .4), (boom(.3, 100, 50, 12), 0, .5)), "hull", .15, .4))
    cr = norm(filt(pitch(seg("ratchet", 4.6, 5.6), .55), 80, 3500))
    o["kill"] = norm(limit(mix((o["flesh1"], 0, 1), (fade(cr, .01, .5), .25, .7), (o["flesh2"], .55, 1), (norm(pitch(seg("cr_growl", .2, 3.4), .7)), .2, .55), (o["flesh3"], 1.15, .9)), 1.4))
    h = seg("heartbeat", 3, 5.4); o["heart1"] = norm(filt(hits("heartbeat", 3, 9, 1, .75, .5)[0], 28, 900), .9)
    o["pant_loop"] = rms(loop(filt(seg("cr_pant", 36, 48), 150, 6000), .3), -22)
    bf = hits("bodyfall", 2, 21, 4, 1.0, 1.2); o["bodyfall"] = norm(verb(filt(bf[1], 50, 5000), "hull", .2, .5))
    return o


def r_misc():
    o = {}
    o["ballast_blow"] = norm(verb(fade(seg("ballast_blow2", 1.05, 11, False), .01, 3), "hull", .2, 1))
    o["ballast_loop"] = rms(loop(level(filt(seg("ballast_blow", 7, 17, False), 40, 8000)), 1), -17)
    o["motor_loop"] = rms(loop(level(filt(seg("motor_underwater", 6, 26, False), 30, 2500)), 1), -20)
    o["periscope"] = norm(fade(seg("periscope", 1, 5, False), .2, 1), .6)
    j = hits("metal_hits", 20, 34, 8, .5)
    for i in range(2): o[f"jar{i+1}"] = norm(verb(filt(pitch(j[i], 1.9), 700), "hull", .12, .25), .45)
    o["pickup"] = norm(verb(mix((norm(hits("metal_clicks", 3.5, 21, 6, .2)[4]), 0, .4), (whoosh("p", .22, 300, 3000), 0, .35)), "hull", .1, .2), .45)
    r = noise("flare", 6); cr = (rng("fc").random(len(r)) > .9993) * rng("fd").uniform(.4, 1, len(r))
    o["flare_loop"] = rms(loop(filt(r, 900, 8000) * .3 + filt(signal.fftconvolve(cr, np.exp(-np.arange(900) / 110) * noise("fe", .1)[:900], "same"), 500) * 1.4), -20)
    o["flare_start"] = norm(mix((filt(noise("fs", 1.2), 500, 9000) * np.exp(-tline(1.2) * 3.5), 0, 1), (norm(hits("metal_clicks", 3.5, 21, 6, .1)[0]), 0, .6)), .7)
    o["stinger1"] = norm(verb(mix((norm(fade(pitch(seg("screech", 20, 24), .5), .01, 2)), 0, .5), (boom(2.6, 58, 27, 1.6), 0, 1), (norm(pitch(seg("cr_treegroan", 13.7, 15.8), .42)), 0, .5)), "cave", .4, 2.4))
    x = seg("big_squeak", 3.6, 6.2); o["stinger2"] = norm(verb(mix((norm(fade(pitch(x, .62)[::-1], .8, .05)), 0, .6), (boom(2, 70, 30, 2), 3.9, 1)), "cave", .45, 2.2))
    return o


def r_signals():
    """Real hydrophone recordings. These ARE the sound samples of the game."""
    o = {}
    cut = dict(bloop=(0, 10), upsweep=(4, 22), slowdown=(2, 17), train=(12, 30), whistle=(16, 34), julia=(2, 10), whale52=(0, 15),
               humpback=(8, 30), minke=(1, 9), blue_ne=(4, 23), blue_sp=(1, 21), fin=(0, 18), icetremor=(20, 50), calving=(230, 255), tremor=(8, 36))
    for n, (a, b) in cut.items():
        x = load(n)[int(a * SR):int(b * SR)]
        if n == "icetremor": x = pitch(x, 1.6)
        x = denoise(filt(x, 45, 3800), 1.2, .18)
        o["sig_" + n] = rms(loop(limit(rms(x, -16), 1.2), .5), -18)
    c = r_creature_call(); o["sig_tenant"] = rms(loop(c, .8), -17)
    nz = filt(noise("sea", 16), 60, 2600, 1) + 1.6 * filt(noise("sea2", 16), 30, 240, 1)
    o["sea_loop"] = rms(loop(nz, 1), -22)
    return o


def r_creature_call():
    a = pitch(seg("cr_groan", 13, 17), .45); b = pitch(seg("cr_treegroan", 2.6, 8.8), .6); w = filt(pitch(seg("cr_whisper", 2, 9), .6), 150, 1600)
    return filt(mix((norm(fade(a, .5, 2)), 0, .8), (norm(fade(b, 1, 2)), 5, .6), (norm(fade(w, 1, 2)), 3, .35), (np.zeros(10), 15.5, 0)), 45, 3000)


RECIPES = [r_steps, r_mstep, r_doors, r_hull, r_water, r_machines, r_alarms, r_creature, r_misc, r_signals]
FLAT = ("click", "radio_", "sig_", "sea_", "stinger", "heart", "pant", "tele", "under_", "amb_", "motor_loop", "dive_alarm", "ballast_loop")


def write(path, x):
    x = np.clip(np.nan_to_num(x), -1, 1).astype(np.float32)
    with sf.SoundFile(path, "w", SR, 1, format="OGG", subtype="VORBIS") as f:
        for i in range(0, len(x), 4096): f.write(x[i:i + 4096])


def work(a):
    global RAW, NOAA, OUT
    i, RAW, NOAA, OUT = a
    info = {}
    for n, x in RECIPES[i]().items():
        write(os.path.join(OUT, n + ".ogg"), x)
        info[n] = [round(len(x) / SR, 3), round(float(20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9)), 1), round(float(np.abs(x).max()), 2)]
        if not n.startswith(FLAT):                         # heard through a closed steel door
            m = filt(filt(x, 30, 420), None, 900); m = m * min(1.6, .89 / (np.abs(m).max() + 1e-9))
            write(os.path.join(OUT, n + "_m.ogg"), m)
    return info


if __name__ == "__main__":
    raw, noaa, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True)
    jp = os.path.join(out, "sounds.json")
    allinfo = json.load(open(jp)) if len(sys.argv) > 4 and os.path.exists(jp) else {}
    with ProcessPoolExecutor(6) as ex:
        for r in ex.map(work, [(i, raw, noaa, out) for i in (map(int, sys.argv[4].split(",")) if len(sys.argv) > 4 else range(len(RECIPES)))]): allinfo.update(r)
    json.dump(allinfo, open(os.path.join(out, "sounds.json"), "w"), indent=0, sort_keys=True)
    print(len(allinfo), "sounds,", sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out)) // 1024, "KB")
    print("loops:", {k: v[2] for k, v in allinfo.items() if k.endswith("_loop")}, "over 1:", [k for k, v in allinfo.items() if v[2] > 1])
