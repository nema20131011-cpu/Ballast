"""Clicks in a real game window, on a separate invisible Windows desktop, so that nothing the user has open is disturbed. py -3 tools/test_window.py"""
import ctypes, os, subprocess, sys, tempfile, time, traceback
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

def parent():
    from ctypes import wintypes as W
    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32"); u.CreateDesktopW.restype = ctypes.c_void_p; u.CreateDesktopW.argtypes = [W.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, W.DWORD, W.DWORD, ctypes.c_void_p]
    class SI(ctypes.Structure): _fields_ = [("cb", W.DWORD), ("r", W.LPWSTR), ("desk", W.LPWSTR), ("title", W.LPWSTR)] + [(f"a{i}", W.DWORD) for i in range(8)] + [("sw", W.WORD), ("cr", W.WORD), ("lr", ctypes.c_void_p), ("i", W.HANDLE), ("o", W.HANDLE), ("e", W.HANDLE)]
    class PI(ctypes.Structure): _fields_ = [("p", W.HANDLE), ("t", W.HANDLE), ("pid", W.DWORD), ("tid", W.DWORD)]
    assert u.CreateDesktopW("BallastTest", None, None, 0, 0x10000000, None); out = os.path.join(tempfile.mkdtemp(), "log.txt"); s, p = SI(), PI(); s.cb = ctypes.sizeof(SI); s.desk = "winsta0\\BallastTest"
    assert k.CreateProcessW(None, ctypes.create_unicode_buffer(subprocess.list2cmdline([sys.executable, os.path.abspath(__file__), out])), None, None, False, 0x4000 | 0x08000000, None, None, ctypes.byref(s), ctypes.byref(p))
    if k.WaitForSingleObject(p.p, 80000): k.TerminateProcess(p.p, 9)
    t = open(out).read(); print(t); sys.exit("ALL GOOD" not in t)

def child(out):
    sys.stdout = sys.stderr = open(out, "w", buffering=1); sys.path.insert(0, ROOT); os.chdir(ROOT); bad = []
    def check(n, ok, info=""): print("ok  " if ok else "FAIL", n, "" if ok else info); ok or bad.append(n)
    from panda3d.core import WindowProperties as WP, loadPrcFileData
    loadPrcFileData("", "window-title BallastTest\nwin-size 960 540\nsync-video 0\ntextures-power-2 none\naudio-library-name null\nnotify-level-display error")
    from game import shared as S; S.PORT = int(os.environ.get("BALLAST_PORT", 47995))
    from game import client, work
    clips = []; real = client.USER                                  # the user's own mouse is never touched: calls that could do that are only written down
    class Fake:
        def __getattr__(s, n): return getattr(real, n)
        def ClipCursor(s, r): clips.append(r is not None)
        def GetForegroundWindow(s): return hwnd
    class Shim:
        M_confined = M_absolute = WP.M_absolute
        def __call__(s): return WP()
    client.USER, client.WindowProperties = Fake(), Shim(); g = client.Game("BallastTest", os.path.join(os.path.dirname(out), "save.json"), False); g.save_settings = lambda: None
    u = ctypes.WinDLL("user32"); u.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]; hwnd = g.win.getWindowHandle().getIntHandle()
    def run(sec):
        t = time.time()
        while time.time() - t < sec: g.taskMgr.step()
    def post(*a): [u.PostMessageW(hwnd, m, p, 0) for m, p in a]; run(.4)
    def click(x, y): u.PostMessageW(hwnd, 0x201, 1, x | y << 16); run(.1); u.PostMessageW(hwnd, 0x202, 0, x | y << 16); run(.1)
    def good(x, y):
        """One click at the right moment, at this place in the window."""
        w.players[0].hp = 100; w.leaks[7] = 1.6; t = time.time()
        while time.time() - t < 4 and g.job:
            if abs((g.job.a - g.job.c + 180) % 360 - 180) < 6 and g.job.wait <= 0: click(x, y); return w.leaks.get(7, 0) < 1.55 and isinstance(g.job, work.Leak) and not g.paused
            run(.005)
    g.open_boat(True); run(.6); w = g.host.world; w.night = 2; g.send(dict(k="start")); run(.4); w.phase_t = 12.9; run(1); w.m.next_act = w.m.quiet = w.event_t = w.cave_t = w.leak_t = 9e9
    w.open_leak(7, 1.6); g.me.x, g.me.y, g.me.h, g.me.p = 2.0, -5.1, -90, 0; run(.6); g.key_use(); run(.3); check("the repair starts", isinstance(g.job, work.Leak))
    for x, y in ((480, 270), (4, 4), (955, 535)): check(f"a click at {x}, {y} works on the leak", good(x, y))
    for n in ("full screen", "a window"): g.toggle_full(); run(.6); check(f"also after F11 to {n}", good(g.win.getXSize() // 2, g.win.getYSize() // 2))
    check("the mouse is held inside the window", clips.count(True) > 5); clips.clear(); post((0x6, 0), (0x8, 0)); check("another window in front pauses the game and lets the mouse go", g.paused and not g.locked and False in clips); n = clips.count(True); run(.6); check("   and it stays free", clips.count(True) == n)
    post((0x6, 1), (0x7, 0)); check("the repair waits", isinstance(g.job, work.Leak)); next(b for b in g.ui.widgets if getattr(b, "l", None) and b.l.s == "Continue").click(); run(.3); check("Continue goes on with it", not g.paused and isinstance(g.job, work.Leak) and good(480, 270))
    g.key_esc(); check("Esc still lets go of the repair", g.job is None and not g.paused); g.leave(); print("ALL GOOD" if not bad else f"{len(bad)} FAILED: {bad}")

if __name__ == "__main__":
    if len(sys.argv) < 2: parent()
    try: child(sys.argv[1])
    except BaseException: traceback.print_exc()
    sys.stdout.flush(); os._exit(0)
