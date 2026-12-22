# Ballast 1.2.1
"""Networking. TCP for things that must arrive, UDP for positions (with TCP as the fallback).
Messages are plain JSON: nothing that arrives from the network is ever run as code."""
import json
import queue
import select
import socket
import struct
import threading
import time

from . import shared as S
from .sim import World

MAGIC = b"BALLAST?"
MAX_MSG = 200_000


def pack(m): b = json.dumps(m, separators=(",", ":")).encode("utf8"); return struct.pack("!I", len(b)) + b


def clean_name(n): return ("".join(c for c in str(n) if c.isprintable()).strip() or "Diver")[:16]


def my_addresses():
    """[(address, what it is)], the Radmin VPN address first."""
    out = []
    try: ips = {i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError: ips = set()
    for ip in sorted(ips, key=lambda a: (not a.startswith("26."), a)):
        if ip.startswith("127."): continue
        out.append((ip, "Radmin VPN" if ip.startswith("26.") else "Same Wi-Fi or network"))
    return out


class Buf:
    """Splits a TCP stream back into messages."""
    def __init__(self): self.b = bytearray()

    def feed(self, data):
        self.b += data; out = []
        while len(self.b) >= 4:
            n = struct.unpack("!I", self.b[:4])[0]
            if n > MAX_MSG: raise ValueError("message too long")
            if len(self.b) < 4 + n: break
            m = json.loads(self.b[4:4 + n].decode("utf8")); del self.b[:4 + n]
            if isinstance(m, dict): out.append(m)
        return out


class Conn:
    def __init__(self, sock, addr):
        self.s, self.addr, self.buf, self.out, self.pid = sock, addr, Buf(), bytearray(), None
        self.udp = None; self.t = time.monotonic(); self.token = ""


class Host(threading.Thread):
    """Runs the world and talks to everybody, including the host's own game over 127.0.0.1."""
    def __init__(self, port=S.PORT, solo=False, save=None, seed=None, speed=1.0):
        super().__init__(daemon=True)
        self.solo = solo; self.world = World(save, seed); self.speed = speed; self.running = True; self.error = None
        self.ls = socket.socket(); bind = "127.0.0.1" if solo else ""
        if not solo: self.ls.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", socket.SO_REUSEADDR), 1)
        self.ls.bind((bind, 0 if solo else port)); self.ls.listen(8); self.ls.setblocking(False); self.port = self.ls.getsockname()[1]
        self.us = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); self.us.bind((bind, self.port)); self.us.setblocking(False)
        if hasattr(socket, "SIO_UDP_CONNRESET"): self.us.ioctl(socket.SIO_UDP_CONNRESET, False)
        self.conns = []; self.name = "?"; self.seq = 0; self.next_token = int(time.time() * 1000) % 10 ** 9

    def run(self):
        last = time.perf_counter(); acc = snap = 0.0
        try:
            while self.running:
                now = time.perf_counter(); dt = min(.25, now - last); last = now
                self.pump_net(); acc += dt * self.speed
                while acc >= 1 / 30: acc -= 1 / 30; self.world.step(1 / 30)
                snap += dt
                if snap >= .05: snap = 0 if snap > .1 else snap - .05; self.send_state()
                self.flush(); time.sleep(max(.001, .012 - (time.perf_counter() - now)))
        except Exception as e:                                       # tell the player instead of freezing silently
            import traceback; self.error = traceback.format_exc(); print(self.error)
            for c in self.conns: c.out += pack(dict(k="bye", why=f"The host's game stopped: {e}"))
            self.flush()
        for c in self.conns: c.s.close()
        self.ls.close(); self.us.close()

    def stop(self): self.running = False

    def pump_net(self):
        while True:
            try: s, a = self.ls.accept()
            except OSError: break
            s.setblocking(False); s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            if len(self.conns) > 12: s.close(); continue
            self.conns.append(Conn(s, a))
        for c in self.conns[:]:
            try:
                while True:
                    try: d = c.s.recv(65536)
                    except BlockingIOError: break
                    if not d: raise ConnectionError
                    c.t = time.monotonic()
                    for m in c.buf.feed(d): self.got(c, m)
                if time.monotonic() - c.t > (12 if c.pid is not None else 6): raise ConnectionError
            except (OSError, ValueError): self.lose(c)
        for _ in range(200):
            try: d, a = self.us.recvfrom(4096)
            except BlockingIOError: break
            except OSError: continue
            if d == MAGIC:
                w = self.world
                self.udp_send(json.dumps(dict(ballast=S.VERSION, name=self.name, n=len(w.players), night=w.night, port=self.port, phase=w.phase)).encode(), a); continue
            try: m = json.loads(d.decode("utf8"))
            except ValueError: continue
            if not isinstance(m, dict): continue
            c = next((c for c in self.conns if c.pid is not None and c.token == m.get("tk") and c.addr[0] == a[0]), None)
            if not c: continue
            if c.udp != a: c.udp = a
            c.t = time.monotonic()
            if m.get("k") == "s": self.world.handle(c.pid, m)

    def udp_send(self, b, a):
        try: self.us.sendto(b, a)
        except OSError: pass

    def got(self, c, m):
        k = m.get("k")
        if c.pid is None:
            if k != "join": return
            if m.get("v") != S.VERSION: c.out += pack(dict(k="bye", why=f"Different versions: the host has {S.VERSION}, you have {m.get('v')}. Start the game with the .bat file to update.")); return
            used = set(self.world.players); free = [i for i in range(S.MAX_PLAYERS) if i not in used and (i or c.addr[0] == "127.0.0.1")]      # place 0 gives the orders: only the host's own PC can take it
            if not free: c.out += pack(dict(k="bye", why="The boat is full.")); return
            c.pid = free[0]; name = clean_name(m.get("name")); names = {p.name for p in self.world.players.values()}; base, i = name, 2
            while name in names: name = f"{base[:13]} {i}"; i += 1
            self.next_token += 7919; c.token = str(self.next_token); c.out += pack(dict(k="token", tk=c.token)); self.world.join(c.pid, name)
        elif k == "ping": c.out += pack(dict(k="pong", t=m.get("t")))
        elif k == "udpok": c.udpok = bool(m.get("ok", 1))
        else: self.world.handle(c.pid, m)

    def lose(self, c):
        if c in self.conns: self.conns.remove(c)
        try: c.s.close()
        except OSError: pass
        if c.pid is not None: self.world.leave(c.pid)

    def send_state(self):
        w = self.world
        if w.phase != "night": return
        self.seq += 1; s = w.snap(); s["q"] = self.seq
        w.env_t -= .05
        if w.env_t <= 0: w.env_t = .4; w.emit(dict(k="env", e=w.env()))
        b = json.dumps(s, separators=(",", ":")).encode()
        for c in self.conns:
            if c.pid is None: continue
            if c.udp and getattr(c, "udpok", False): self.udp_send(b, c.udp)
            else:
                if c.udp: self.udp_send(b, c.udp)
                if len(c.out) < 20000: c.out += struct.pack("!I", len(b)) + b

    def flush(self):
        out, self.world.out = self.world.out, []
        for to, m in out:
            b = pack(m)
            for c in self.conns:
                if c.pid is not None and (to is None or c.pid == to): c.out += b
        for c in self.conns[:]:
            if not c.out: continue
            try: n = c.s.send(c.out); del c.out[:n]
            except BlockingIOError:
                if len(c.out) > 2_000_000: self.lose(c)
            except OSError: self.lose(c)


class Client:
    """One player's line to the host. poll() returns the messages that arrived."""
    def __init__(self, addr, port, name):
        self.name = name; self.q = queue.Queue(); self.error = None; self.ok = False; self.addr = (addr, port); self.token = None; self.ping = 0; self.last_q = 0
        self.closed = False; self.lock = threading.Lock(); self.udp_seen = False; self.pt = 0.0; self.sent_ok = False; self.told = False; self.ut = 0.0
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        try:
            self.s = socket.create_connection(self.addr, timeout=6)
        except OSError as e:
            self.error = "Nobody answered at that address. Check that the host has opened a boat, that you are both in the same Radmin network, and that Windows Firewall allows the game (Ballast or Python)." if not isinstance(e, socket.gaierror) else "That is not a valid address."
            return
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1); self.s.settimeout(None)
        self.u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); self.u.connect(self.s.getpeername())
        self.ok = True; self.send(dict(k="join", v=S.VERSION, name=self.name)); buf = Buf()
        try:
            while not self.closed:
                r, _, _ = select.select([self.s, self.u], [], [], .5)
                if self.u in r:
                    try:
                        m = json.loads(self.u.recv(65536).decode("utf8"))
                        if isinstance(m, dict) and m.get("k") == "n":
                            self.ut = time.monotonic()
                            if not self.sent_ok or not self.told: self.sent_ok = self.told = True; self.send(dict(k="udpok"))
                            self.push(m)
                    except (OSError, ValueError): pass
                if self.s in r:
                    d = self.s.recv(65536)
                    if not d: raise ConnectionError
                    for m in buf.feed(d):
                        k = m.get("k")
                        if k == "token": self.token = m["tk"]
                        elif k == "pong": self.ping = int((time.monotonic() - float(m["t"])) * 1000)
                        elif k == "n": self.push(m)
                        else: self.q.put(m)
                if self.told and time.monotonic() - self.ut > 1.2: self.told = self.sent_ok = False; self.send(dict(k="udpok", ok=0))       # UDP went quiet: the host sends over TCP again until it is back
                if self.token and time.monotonic() - self.pt > 1: self.pt = time.monotonic(); self.send(dict(k="ping", t=self.pt)); self.state(dict(k="hi"))
        except (OSError, ValueError, KeyError, TypeError):
            if not self.closed: self.error = self.error or "The connection to the host was lost."
        self.ok = False

    def push(self, m):
        if m.get("q", 0) > self.last_q: self.last_q = m["q"]; self.q.put(m)       # late positions are useless

    def send(self, m):
        if not self.ok: return
        try:
            with self.lock: self.s.sendall(pack(m))
        except OSError: self.error = self.error or "The connection to the host was lost."

    def state(self, m):
        """Sends a position. Over UDP when that works, otherwise over TCP."""
        if not self.ok or not self.token: return
        try: self.u.send(json.dumps(dict(m, tk=self.token), separators=(",", ":")).encode())
        except OSError: pass
        if not self.sent_ok and m["k"] == "s": self.send(m)

    def poll(self):
        out = []
        while True:
            try: out.append(self.q.get_nowait())
            except queue.Empty: return out

    def close(self):
        self.closed = True
        for s in ("s", "u"):
            try: getattr(self, s).close()
            except (OSError, AttributeError): pass


class Finder(threading.Thread):
    """Looks for open boats on every network this PC is part of (Radmin's included)."""
    def __init__(self, port=S.PORT): super().__init__(daemon=True); self.found = {}; self.running = True; self.port = port; self.start()

    def run(self):
        socks = []
        for ip in [a for a, _ in my_addresses()] + ["127.0.0.1"]:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1); s.bind((ip, 0)); s.setblocking(False); socks.append((s, ip))
            except OSError: pass
        t = 0
        while self.running:
            if time.monotonic() - t > 1.5:
                t = time.monotonic()
                for s, ip in socks:
                    a = ip.split("."); targets = ["127.0.0.1"] if ip == "127.0.0.1" else ["255.255.255.255", ".".join(a[:3] + ["255"])] + (["26.255.255.255"] if a[0] == "26" else [])
                    for b in targets:
                        try: s.sendto(MAGIC, (b, self.port))
                        except OSError: pass
                self.found = {k: v for k, v in self.found.items() if t - v["seen"] < 6}
            r = select.select([s for s, _ in socks], [], [], .3)[0] if socks else time.sleep(.3) or []
            for s in r:
                try:
                    d, a = s.recvfrom(2048); m = json.loads(d.decode("utf8"))
                    if isinstance(m, dict) and "ballast" in m: self.found[a[0]] = dict(name=clean_name(m.get("name")), n=int(m.get("n", 0)), night=int(m.get("night", 1)), port=int(m.get("port", self.port)), v=str(m["ballast"])[:12], phase=str(m.get("phase"))[:10], seen=time.monotonic())
                except (OSError, ValueError, TypeError): pass
        for s, _ in socks: s.close()

    def stop(self): self.running = False
