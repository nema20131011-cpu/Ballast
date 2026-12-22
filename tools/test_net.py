"""Real sockets on this PC only: a host, three players, UDP and the TCP fallback, bad messages, a wrong version, a full boat, a lost player."""
import sys, os, time, socket, struct, json, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from game import netcode as N, shared as S
bad = []
def check(name, ok, extra=""): print(("pass  " if ok else "FAIL  ") + name, extra); ok or bad.append(name)
def wait(f, sec=4):
    t = time.time()
    while time.time() - t < sec:
        if f(): return True
        time.sleep(.02)
    return False
h = N.Host(solo=True, seed=3); h.name = "Host"; h.start(); C = []
for n in ("Anna", "Béla őű", "Anna"): C.append(N.Client("127.0.0.1", h.port, n)); time.sleep(.3)
log = [[] for _ in C]
def pump(): [l.extend(c.poll()) for c, l in zip(C, log)]; return True
def got(i, k): pump(); return [m for m in log[i] if m["k"] == k]
check("three players join", wait(lambda: pump() and all(got(i, "welcome") for i in range(3)))); check("same names are told apart", sorted(p.name for p in h.world.players.values()) == ["Anna", "Anna 2", "Béla őű"], [p.name for p in h.world.players.values()])
tcp = C[2]; real = tcp.u; dead = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); dead.bind(("127.0.0.1", 0)); dead.connect(("127.0.0.1", dead.getsockname()[1])); tcp.u = dead; tcp.sent_ok = False       # this player's UDP is blocked
C[1].send(dict(k="start")); time.sleep(.3); check("only the first player can start", h.world.phase == "lobby"); C[0].send(dict(k="start")); check("the night starts for everyone", wait(lambda: all(got(i, "descent") for i in range(3)))); h.world.phase_t = 12.9; check("night message", wait(lambda: all(got(i, "night") for i in range(3))))
def move(sec):
    t = time.time(); n = 0
    while time.time() - t < sec:
        for i, c in enumerate(C): c.state(dict(k="s", x=.1 * i, y=2 + i + n * .01, h=10, p=0, f=2))
        n += 1; time.sleep(1 / 30); pump()
move(2.0); w = h.world; check("positions reach the host", all(abs(p.y - (2 + i)) < 1.2 and p.y > 1.9 for i, p in w.players.items()), [round(p.y, 2) for p in w.players.values()]); check("UDP is in use", [c.sent_ok for c in C][:2] == [True, True]); snaps = [len(got(i, "n")) for i in range(3)]; check("everybody gets snapshots", min(snaps) > 20, snaps)
live = C[1].u; mute = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); mute.bind(("127.0.0.1", 0)); mute.connect(("127.0.0.1", mute.getsockname()[1])); C[1].u = mute; move(3.0); n0 = len(got(1, "n")); move(2.0); check("a player whose UDP dies in the middle of a night goes on over TCP", len(got(1, "n")) - n0 > 20, len(got(1, "n")) - n0)
y0 = w.players[1].y; [C[1].state(dict(k="s", x=.1, y=5.5, h=10, p=0, f=2)) or time.sleep(1 / 30) for _ in range(20)]; check("and the host still sees that player move", abs(w.players[1].y - y0) > .3, (y0, w.players[1].y)); C[1].u = live; move(2.0); check("UDP is used again when it is back", C[1].sent_ok and C[1].told)
C[1].send(dict(k="say", t="hello\nthere")); check("intercom", wait(lambda: got(2, "say"), 2), got(2, "say")[-1:] )
r = socket.create_connection(("127.0.0.1", h.port)); r.sendall(struct.pack("!I", 5) + b"{{{{{"); r2 = socket.create_connection(("127.0.0.1", h.port)); r2.sendall(struct.pack("!I", 2 ** 31)); r3 = socket.create_connection(("127.0.0.1", h.port)); r3.sendall(N.pack(dict(k="s", x="NaN"))); C[1].send(dict(k="door", i="x")); C[1].send(dict(k="reset")); C[1].send(dict(k="__class__")); C[1].send(dict(k="arm", a=[[[]]])); C[1].state(dict(k="s", x=float("nan"), y=1e300, h=[], p={}, f="z")); time.sleep(.5); check("junk does not stop the host", h.is_alive() and h.error is None); check("junk positions are ignored", abs(w.players[1].x) <= 4 and abs(w.players[1].y) <= 18)
old = N.S.VERSION; o = socket.create_connection(("127.0.0.1", h.port)); o.sendall(N.pack(dict(k="join", v="0.0.1", name="old"))); o.settimeout(3); d = o.recv(4096); check("old version gets an explanation", b"versions" in d, d[4:90]); more = [N.Client("127.0.0.1", h.port, f"P{i}") for i in range(4)]; time.sleep(.8); byes = [m for c in more for m in c.poll() if m["k"] == "bye"]; check("the seventh player is told the boat is full", len(byes) == 1 and "full" in byes[0]["why"], byes); check("late players watch", all(not p.alive for i, p in w.players.items() if i > 2)); n = len(w.players); C[1].close(); check("a player who leaves is removed", wait(lambda: len(w.players) == n - 1)); [c.close() for c in more]
f = N.Finder.__new__(N.Finder); u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.settimeout(2); u.sendto(N.MAGIC, ("127.0.0.1", h.port)); d = json.loads(u.recv(2048)); check("the boat answers when friends look for it", d["ballast"] == S.VERSION, d); move(.5); print("ping", [c.ping for c in C], "ms"); h.stop(); check("players notice when the host closes", wait(lambda: C[0].error)); print("ALL GOOD" if not bad else f"FAILED: {bad}"); sys.exit(bool(bad))
