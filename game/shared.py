# Ballast 1.6.0
"""Everything the server and the clients must agree on: the submarine's layout, rules, items, text."""
import heapq
import math

VERSION = "1.6.0"
PORT = 47810
MAX_PLAYERS = 6
NIGHT_LEN = 660.0          # seconds of real time from 00:00 to 06:00

# ------------------------------------------------------------------------------- layout (metres)
# x: port(-) starboard(+), y: stern(-) bow(+), z up. The hull is a tube along y.
HULL_R, HULL_Z = 3.6, 1.0
ENGINE, QUARTERS, LISTEN, LAB, CONTROL, BAY, CORRIDOR, OUTSIDE = range(8)
ROOM_NAMES = ["Engine Room", "Crew Quarters", "Listening Room", "Lab", "Control Room", "Sampling Bay", "Corridor", "Outside"]
ROOMS = [  # x0, y0, x1, y1, ceiling
    (-3.25, -17.0, 3.25, -8.1, 2.95),
    (-3.25, -8.0, -1.0, -0.05, 2.5),
    (-3.25, 0.05, -1.0, 8.0, 2.5),
    (1.0, -8.0, 3.25, -0.05, 2.5),
    (1.0, 0.05, 3.25, 8.0, 2.5),
    (-3.25, 8.1, 3.25, 16.6, 2.95),
    (-0.9, -8.0, 0.9, 8.0, 2.3),
]
DOOR_W, DOOR_H = 0.94, 1.98
# x, y, axis ("y": you walk along y through it), room a, room b
DOORS = [
    (0.0, -8.05, "y", CORRIDOR, ENGINE),
    (0.0, 8.05, "y", CORRIDOR, BAY),
    (-0.95, -5.6, "x", CORRIDOR, QUARTERS),
    (-0.95, 2.6, "x", CORRIDOR, LISTEN),
    (0.95, -2.6, "x", CORRIDOR, LAB),
    (0.95, 5.4, "x", CORRIDOR, CONTROL),
    (-2.3, -8.05, "y", QUARTERS, ENGINE),
    (-2.3, 8.05, "y", LISTEN, BAY),
    (2.0, 0.0, "y", LAB, CONTROL),
]
PAIR = {}
for _i, _d in enumerate(DOORS): PAIR[_d[3], _d[4]] = PAIR[_d[4], _d[3]] = _i

POOL = (0.0, 11.4, 0.85)                                    # moon pool: centre and half-size
VENTS = [(0.0, -11.5, ENGINE), (-2.0, -3.4, QUARTERS), (-2.0, 5.2, LISTEN), (2.0, -5.6, LAB), (2.0, 2.6, CONTROL), (0.0, 0.2, CORRIDOR)]
LAMPS = [  # x, y, z, room: ceiling lights
    (0.0, -4.3, 2.17, CORRIDOR), (0.0, 3.9, 2.17, CORRIDOR), (1.1, -10.4, 2.80, ENGINE), (0.9, -15.3, 2.80, ENGINE), (-2.0, -5.7, 2.38, QUARTERS),
    (-2.0, 3.0, 2.38, LISTEN), (1.95, -3.4, 2.38, LAB), (1.95, 4.6, 2.38, CONTROL), (0.0, 9.3, 2.80, BAY), (0.0, 14.0, 2.80, BAY)]
PORTHOLES = [  # x side, y, z, room
    (-1, -4.6, 1.5, QUARTERS), (-1, 1.5, 1.5, LISTEN), (1, -1.4, 1.5, LAB), (1, 6.5, 1.5, CONTROL), (1, 12.6, 1.5, BAY), (-1, 13.4, 1.5, BAY)]

# solid furniture: x0, y0, x1, y1, height, kind (used for collision AND to build the 3D models)
PROPS = [
    (-1.75, -14.3, 0.05, -12.5, 1.55, "generator"),
    (1.75, -16.9, 3.25, -14.9, 1.25, "batteries"),
    (2.65, -13.6, 3.25, -12.2, 2.05, "breakers"),
    (2.45, -11.4, 3.25, -10.2, 1.95, "scrubber"),
    (-3.25, -16.9, -2.35, -15.6, 1.2, "pump"),
    (-3.25, -10.8, -2.65, -9.6, 1.9, "lockerE"),
    (-3.25, -4.4, -2.45, -2.4, 1.95, "bunk"),
    (-3.25, -7.4, -2.45, -6.5, 1.95, "lockerQ"),
    (-3.25, -2.2, -2.45, -0.3, 1.95, "bunk"),
    (-1.55, -0.95, -1.0, -0.1, 0.8, "table"),
    (-3.25, 2.6, -2.35, 4.8, 1.3, "sonar"),
    (-3.25, 5.7, -2.6, 6.9, 1.9, "tapeshelf"),
    (-1.5, 6.0, -1.0, 7.1, 1.9, "lockerL"),
    (2.45, -4.6, 3.25, -3.3, 1.95, "freezer"),
    (2.45, -3.1, 3.25, -1.9, 1.35, "archive"),
    (1.0, -7.9, 2.1, -7.2, 1.95, "supplies"),
    (2.45, -7.4, 3.25, -5.6, 0.95, "bench"),
    (2.35, 1.3, 3.25, 3.4, 1.35, "helm"),
    (2.45, 3.6, 3.25, 5.6, 1.9, "cctv"),
    (1.0, 6.9, 1.6, 7.9, 1.9, "lockerC"),
    (-1.0, 15.3, 1.0, 16.6, 1.2, "arm"),
    (2.35, 9.2, 3.25, 10.6, 1.5, "drill"),
    (-3.25, 9.6, -2.7, 10.8, 1.9, "lockerB"),
    (-3.25, 12.2, -2.7, 13.05, 1.2, "sampler"),
    (-3.25, 14.4, -2.2, 15.8, 1.1, "crates"),
    (2.2, 14.6, 3.25, 15.9, 1.1, "crates"),
]
# hiding places: x, y to hide at, facing (degrees, 0 = +y), spot to stand when leaving, kind
HIDES = [
    (-2.95, -10.2, -90, (-2.25, -10.2), "locker"), (-2.9, -6.95, -90, (-2.0, -6.95), "locker"), (-1.25, 6.55, 90, (-1.95, 6.55), "locker"),
    (1.3, 7.4, -90, (2.05, 7.4), "locker"), (-2.98, 10.2, -90, (-2.3, 10.2), "locker"), (-2.85, -3.4, -90, (-2.05, -3.4), "bunk"), (-2.85, -1.25, -90, (-2.05, -1.25), "bunk")]
CAMS = [  # x, y, z, heading, pitch, room
    (3.0, -16.6, 2.6, 37, -24, ENGINE), (-1.2, -0.5, 2.25, 162, -26, QUARTERS), (-1.25, 0.5, 2.25, 14, -24, LISTEN), (1.25, -0.5, 2.25, 197, -26, LAB),
    (1.25, 7.6, 2.25, 196, -24, CONTROL), (-3.0, 16.0, 2.55, 212, -24, BAY), (0.0, -7.7, 2.15, 0, -13, CORRIDOR)]
LEAKS = [  # x, y, z, room: where the hull can crack
    (-3.35, -12.0, 1.7, ENGINE), (3.4, -9.2, 1.4, ENGINE), (1.0, -16.8, 1.8, ENGINE), (-3.4, -5.4, 1.5, QUARTERS), (-3.4, -0.6, 1.8, QUARTERS),
    (-3.4, 2.1, 1.7, LISTEN), (-3.4, 7.4, 1.4, LISTEN), (3.4, -5.1, 1.6, LAB), (3.4, -0.9, 1.4, LAB), (3.4, 0.7, 1.7, CONTROL), (3.4, 6.2, 1.5, CONTROL),
    (-3.4, 11.8, 1.6, BAY), (3.4, 11.7, 1.7, BAY), (-2.0, 16.5, 1.5, BAY)]
CRACKS = len(LEAKS)                                          # the entries after these are the windows
LEAKS += [(3.4 * sd, y, z, r) for sd, y, z, r in PORTHOLES]
LEAK_MAX, WINDOW_FLOW = 1.6, 3.0                             # how big a neglected leak grows, and how much comes in through a broken window
LEAK_HIT = .2                                                # what one good turn of the wrench takes off
FLOOD_MAX, SWIM = 2.2, 1.3                                   # metres of water: the most a room can hold, and where your feet leave the floor
HATCH = (0.0, 6.75)                                          # escape hatch in the corridor's ceiling
HATCH_FLOW = 8.0                                             # what pours in while it stands open: nearly three broken windows
AREA = [(x1 - x0) * (y1 - y0) for x0, y0, x1, y1, _ in ROOMS]      # floor of every room in square metres: the same water stands higher in a small one
MEAN = sum(AREA) / len(AREA)
SEAM = .008                                                  # how much of the doorway a shut door leaves open to the water


def spill(a, b, gap):
    """Cubic metres per second that run through a doorway from the higher water to the lower. a and b are the levels, gap how far the door stands open."""
    hi = max(a, b); return 4.5 * DOOR_W * gap * hi * math.sqrt(abs(a - b))


def stream(x, y, water, doors):
    """Which way the water pulls at this place, in metres per second. Only near an open door with different levels on its two sides."""
    u = v = 0.0; r = room_at(x, y)
    if r > 6: return u, v
    for (dx, dy, ax, a, b), o in zip(DOORS, doors):
        d = water[a] - water[b]; k = math.hypot(dx - x, dy - y)
        if o < .3 or abs(d) < .05 or k > 2.4 or (r != a and r != b): continue
        s = min(2.6, 1.9 * math.sqrt(abs(d))) * o * min(1, 1.35 - k / 1.8) * min(1, (water[r] + .35 * max(0.0, abs(d) - .1)) / .45); s = max(0.0, s); up = r == (a if d > 0 else b)
        if up and k > .35: u += (dx - x) / k * s; v += (dy - y) / k * s                                  # towards the door on this side
        else:                                                                                          # and straight on behind it
            i, j = (ROOMS[b if d > 0 else a][:2], ROOMS[b if d > 0 else a][2:4]); cx, cy = (i[0] + j[0]) / 2 - dx, (i[1] + j[1]) / 2 - dy
            if ax == "x": u += s if cx > 0 else -s
            else: v += s if cy > 0 else -s
    return u, v
WINDOW_BLOWS = 6                                             # so many blows and the glass is gone

# things you can use: id -> (x, y, z, room, label)
STATIONS = {
    "arm": (0.0, 15.35, 1.15, BAY, "Work the claw arm"),
    "drill": (2.45, 9.9, 1.2, BAY, "Work the core drill"),
    "pool": (1.45, 12.6, 1.1, BAY, "Moon pool cover"),
    "sonar": (-2.4, 3.7, 1.2, LISTEN, "Listen on the hydrophone"),
    "freezer": (2.55, -3.95, 1.2, LAB, "Specimen freezer"),
    "archive": (2.55, -2.5, 1.1, LAB, "Tape archive"),
    "supplies": (1.55, -7.25, 1.2, LAB, "Supply shelf"),
    "board": (2.45, 2.7, 1.2, CONTROL, "Flood lights"),
    "shock": (2.45, 1.75, 1.2, CONTROL, "Electrify the hull"),
    "ascend": (1.25, 4.35, 1.3, CONTROL, "Blow the ballast tanks"),
    "generator": (-0.1, -13.4, 1.2, ENGINE, "Generator"),
    "breakers": (2.7, -12.9, 1.3, ENGINE, "Breaker panel"),
    "scrubber": (2.5, -10.8, 1.2, ENGINE, "Air scrubber"),
    "pump": (-2.4, -16.2, 1.0, ENGINE, "Bilge pump"),
    "charger": (2.0, -14.95, 1.1, ENGINE, "Recharge flashlight"),
    "charger2": (2.45, 5.9, 1.1, CONTROL, "Recharge flashlight"),
    "sampler": (-2.65, 12.62, 1.0, BAY, "Water sampler"),
    "scope": (2.75, -6.95, 1.1, LAB, "Microscope"),
}
CONSOLES = ("arm", "drill", "sonar", "sampler", "scope")      # one person at a time sits down at these
RACK = (1.08, 2.2)                                           # the harpoon gun hangs here
SPAWNS = [(-0.4, -1.0), (0.4, -1.0), (-0.4, 1.0), (0.4, 1.0), (-0.4, 3.2), (0.4, 3.2)]

# ------------------------------------------------------------------------------- samples
SPECIMENS = {  # id: (name, pay, note, how often, grip needed 0..1)
    "nodule": ("Manganese nodule", 40, "Grows one centimetre in a million years.", 5, .55),
    "coral": ("Blind coral", 55, "White, because nothing down here has eyes.", 4, .30),
    "worm": ("Tube worm cluster", 60, "It pulled back when the light touched it.", 4, .38),
    "sponge": ("Glass sponge", 70, "A skeleton spun out of glass. Do not squeeze.", 3, .20),
    "tooth": ("Fossil tooth", 85, "Eighteen centimetres. Worn on one side.", 2, .62),
    "buckle": ("Diver's helmet valve", 95, "Brass. Stamped 1961. We are the first boat here.", 1, .68),
    "egg": ("Black egg", 160, "Warm. It should not be warm.", 1, .42),
    "bottle": ("Bottle with a letter", 90, "It says: do not take the eggs.", 1, .26),
    "glove": ("Diving glove", 120, "Heavy. There is still something in it.", 1, .48),
    "pearl": ("Black pearl", 170, "It has a pupil.", 1, .34),
}
RARE = {"buckle": 1, "egg": 2, "bottle": 2, "glove": 4, "pearl": 6}      # from which night, and only one of each on the sea floor
WATER = {  # id: (name, pay, note)
    "brine": ("Black brine", 55, "So salty that nothing rots in it."),
    "old": ("Very old water", 70, "It has not seen the surface since the last ice age."),
    "film": ("Oily water", 65, "The film on top moves away from the light."),
    "red": ("Red water", 95, "Iron, says the label. The label is older than the boat."),
}

# ------------------------------------------------------------------------------- what is new on which night
FROM = dict(lure=2, sampler=3, tracker=4, scope=5, wedge=6, harpoon=7)
NEW = {  # night: (what the crew gets, how it works), what the creature has learned
    2: ("Noise maker", "On the supply shelf. Throw it with R. It rings, and the creature goes to look.", "It breaks windows to get in. Shine on it and it lets go. It also hangs from ceilings and reaches out of vents."),
    3: ("Water sampler", "In the sampling bay. A bottle of water counts as a specimen, and the pump is quiet.", "It rises out of flooded rooms, so patch the leaks. It can grab you, and it writes messages with your friends' names."),
    4: ("Motion tracker", "Take it out with V. It shows what moves near you, but it beeps.", "It opens the hatch in the corridor. Hold the wheel to keep it shut. If it gets in, the sea pours in behind it until somebody winds the hatch shut. It also cuts the lights first."),
    5: ("Microscope", "On the bench in the lab. A specimen you have studied counts as two, so the company wants more.", "It breaks things in the engine room. From tonight on the creature, the sea and the boat are all much worse."),
    6: ("Door wedges", "On the supply shelf. Look at a closed door and press X. The door holds three times as long.", "Sometimes it only pretends to leave. It now takes three flares to drive it out."),
    7: ("Harpoon gun", "On the wall in the control room. One shot. A hit drives the creature out of the boat.", "It is faster now."),
}
CAVE = {  # what is special about a cave
    "current": "A strong current runs through this cave. It pulls the claw arm to the side.",
    "echo": "This cave echoes. Every noise carries further.",
    "radio": "The radio does not work here. Only people near you can hear you.",
    "gas": "Gas leaks into the boat. Do not breathe it for long, and never light a flare in it.",
    "dark": "The battery is weak down here. The lamps only burn at half strength.",
    "eggs": "Black eggs lie everywhere. It gets angry while one of them is on board.",
}


def has(what, night): return night >= FROM[what]


def cave_kind(night):
    return None if night < 2 else list(CAVE)[(night - 2) % len(CAVE)]
CORE = ("Rock core", 65, "The layers are bent, as if something pushed from below.")
SIGNALS = {  # id: (name, pay, note, real-world explanation)
    "bloop": ("The Bloop", 90, "Heard across 5,000 km in 1997. Now thought to be a giant ice quake."),
    "upsweep": ("Upsweep", 75, "Rising wails, first heard in 1991. Probably undersea volcanoes."),
    "slowdown": ("Slow Down", 80, "Recorded 1997. An iceberg grinding to a stop on the sea floor."),
    "train": ("Train", 80, "Recorded 1997. An iceberg dragging along the bottom of the Ross Sea."),
    "whistle": ("Whistle", 70, "Recorded 1997 near a volcano. Boiling water meeting lava."),
    "julia": ("Julia", 85, "Recorded 1999. Loud enough to be heard on every hydrophone in the ocean."),
    "whale52": ("52 Hz whale", 100, "A whale that sings at a pitch no other whale uses."),
    "humpback": ("Humpback song", 45, "Alaska. A song that changes a little every year."),
    "minke": ("Minke pulse train", 45, "Atlantic minke whale, beating like a slow engine."),
    "blue_ne": ("Blue whale, NE Pacific", 55, "The loudest animal that has ever lived."),
    "blue_sp": ("Blue whale, S Pacific", 55, "Below human hearing. Sped up ten times on this tape."),
    "fin": ("Fin whale pulses", 45, "Once mistaken for enemy submarines."),
    "icetremor": ("Ice tremor", 65, "An iceberg singing as it scrapes past another."),
    "calving": ("Ice calving", 60, "A glacier letting go."),
    "tremor": ("Volcanic tremor", 60, "South of Japan. The note is a chamber full of moving magma."),
    "tenant": ("Unknown contact", 220, "It is not far away. It is not below us either."),
}

SHOP = {  # id: (name, price of the first level, max level, text)
    "flare": ("Flares", 90, 3, "+1 flare on the shelf every night"),
    "medkit": ("Bandages", 90, 3, "+1 bandage on the shelf every night"),
    "battery": ("Bigger flashlight battery", 140, 3, "+40% flashlight time"),
    "bolts": ("Door bolts", 200, 3, "Closed doors hold 45% longer"),
    "welds": ("Hull welds", 180, 3, "Fewer leaks, and they let in less water"),
    "grip": ("Claw stabilizer", 160, 2, "The claw arm sways less"),
    "filter": ("Hydrophone filter", 160, 2, "Signals are easier to hold"),
    "cells": ("Battery cells", 210, 3, "+25% ship battery"),
    "trap": ("Vent alarms", 300, 1, "A buzzer sounds when something moves in the vents"),
}
OLD_PRICE = dict(flare=60, medkit=60, battery=90, bolts=130, welds=120, grip=110, filter=110, cells=140, trap=160)      # before 1.4.0, level n cost n times this


def cost(k, level):
    """What the next level costs when you have this many. The first is cheap, the last is seven times the price."""
    return SHOP[k][1] * (1, 3, 7)[level]


# ------------------------------------------------------------------------------- every night is harder than the one before
HARD = {  # what: (on night 1, where it is heading, how fast it gets there). It never arrives, so no two nights are the same.
    # the creature: how often it comes
    "quiet": (78, 12, .26),              # seconds before its first move
    "need": (78, 22, .12),               # how angry it has to be to come in
    "anger": (.48, 2.4, .042),           # how fast it gets there
    "pause": (.95, .30, .11),            # the wait between two moves
    # the creature: how hard it hits
    "prowl": (1.33, 2.3, .07), "chase": (3.03, 4.0, .12),      # metres per second
    "claw": (42.5, 95, .08), "recover": (1.70, 1.0, .09),       # damage, and the breath you get after it
    "grab": (.22, .60, .10), "grip": (12, 24, .09),            # how often it grabs you, and how hard you have to pull
    "dazzle": (3.7, .8, .15),            # seconds of flashlight before it stops caring
    "snoop": (.06, .85, .10), "miss": (.50, .04, .13),         # looks into lockers, and overlooks somebody who holds their breath
    "breath": (.10, .60, .08),           # chance per second that it hears you breathe in there
    "door": (1.0, .50, .07),             # how long doors, the pool cover and the black water hold it up
    "blow": (2.2, 1.2, .09), "glare": (1.6, 4.5, .06), "wheel": (15, 8, .05),     # windows and the hatch
    # the boat
    "ram": (3.5, 14, .06), "ram2": (.10, .90, .12),            # hull damage, and the chance of a second leak
    "leak": (1.4, .30, .17), "wear": (.95, .40, .11),          # time between leaks, and between other breakdowns
    "flow": (.60, 2.2, .11),             # the pressure outside
    "green": (20, 9, .10), "hand": (185, 330, .07),            # patching: half the green zone in degrees, and degrees per second
}


DEEP = 5                                 # the microscope makes specimens count double, so from this night on the company wants half as many again ...
JUMP = 2                                 # ... and every danger is that of a night this much deeper


def hard(what, night):
    night += JUMP if night >= DEEP else 0; a, b, k = HARD[what]; return b + (a - b) * math.exp(-k * (night - 1))


def quota(night, players):
    """(physical samples, sound samples) needed to be paid."""
    a = 2 + min(3, night // 4) + max(0, players - 1); return math.ceil(a * 1.5) if night >= DEEP else a, 1 + min(3, (night + 1) // 4) + max(0, players - 2)


def room_at(x, y):
    for i, (x0, y0, x1, y1, _) in enumerate(ROOMS):
        if x0 - .06 <= x <= x1 + .06 and y0 - .06 <= y <= y1 + .06: return i
    return OUTSIDE


# ------------------------------------------------------------------------------- walls and paths
def _wall_boxes():
    """Solid walls between rooms, with holes where the doors are."""
    out = []

    def wall(axis, c, a, b, half):
        gaps = sorted((d[0] if axis == "y" else d[1]) for d in DOORS if d[2] == axis and abs((d[1] if axis == "y" else d[0]) - c) < .2
                      and a < (d[0] if axis == "y" else d[1]) < b)
        s = a
        for g in gaps + [None]:
            e = b if g is None else g - DOOR_W / 2
            if e > s: out.append((s, c - half, e, c + half) if axis == "y" else (c - half, s, c + half, e))
            if g is not None: s = g + DOOR_W / 2
    wall("y", -8.05, -3.6, 3.6, .1); wall("y", 8.05, -3.6, 3.6, .1)
    wall("x", -.95, -8.0, 8.0, .07); wall("x", .95, -8.0, 8.0, .07)
    wall("y", 0.0, -3.6, -.95, .07); wall("y", 0.0, .95, 3.6, .07)
    return out


WALLS = _wall_boxes()
SOLIDS = WALLS + [p[:4] for p in PROPS]
BOUNDS = [(-9, -40, -3.25, 40), (3.25, -40, 9, 40), (-9, -40, 9, -17.0), (-9, 16.6, 9, 40)]


def door_box(i):
    x, y, ax = DOORS[i][:3]
    return (x - DOOR_W / 2, y - .09, x + DOOR_W / 2, y + .09) if ax == "y" else (x - .09, y - DOOR_W / 2, x + .09, y + DOOR_W / 2)


def pool_box():
    x, y, h = POOL
    return x - h, y - h, x + h, y + h


def collide(x, y, r, doors, pool_open=False):
    """Pushes a circle out of everything solid. doors: how far each door is open (0..1)."""
    boxes = SOLIDS + BOUNDS + [door_box(i) for i, o in enumerate(doors) if o < .6]
    if pool_open: boxes = boxes + [pool_box()]
    for _ in range(3):
        moved = False
        for x0, y0, x1, y1 in boxes:
            if x + r <= x0 or x - r >= x1 or y + r <= y0 or y - r >= y1: continue
            cx, cy = min(max(x, x0), x1), min(max(y, y0), y1)
            dx, dy = x - cx, y - cy; d2 = dx * dx + dy * dy
            if d2 > r * r - 1e-9: continue
            if d2 > 1e-9:
                d = math.sqrt(d2); x, y = cx + dx / d * r, cy + dy / d * r
            else:                                             # centre is inside: leave by the nearest side
                m = min((x - x0, 0), (x1 - x, 1), (y - y0, 2), (y1 - y, 3))[1]
                if m == 0: x = x0 - r
                elif m == 1: x = x1 + r
                elif m == 2: y = y0 - r
                else: y = y1 + r
            moved = True
        if not moved: break
    return x, y


def _hit(ax, ay, bx, by, box):
    x0, y0, x1, y1 = box; t0, t1 = 0.0, 1.0
    for a, d, lo, hi in ((ax, bx - ax, x0, x1), (ay, by - ay, y0, y1)):
        if abs(d) < 1e-9:
            if a < lo or a > hi: return False
        else:
            u, v = (lo - a) / d, (hi - a) / d
            if u > v: u, v = v, u
            t0, t1 = max(t0, u), min(t1, v)
            if t0 > t1: return False
    return True


TALL = [p[:4] for p in PROPS if p[4] > 1.5]


def sees(ax, ay, bx, by, doors):
    """True if nothing tall stands between two points."""
    for b in WALLS:
        if _hit(ax, ay, bx, by, b): return False
    for b in TALL:
        if _hit(ax, ay, bx, by, b): return False
    return not any(o < .5 and _hit(ax, ay, bx, by, door_box(i)) for i, o in enumerate(doors))


CELL = .25
GX, GY = 27, 136
X0, Y0 = -3.375, -17.1


def _grid(r=.27):
    g = [[True] * GX for _ in range(GY)]
    for j in range(GY):
        for i in range(GX):
            x, y = X0 + i * CELL, Y0 + j * CELL
            for x0, y0, x1, y1 in SOLIDS + BOUNDS:
                cx, cy = min(max(x, x0), x1), min(max(y, y0), y1)
                if (x - cx) ** 2 + (y - cy) ** 2 < r * r: g[j][i] = False; break
    return g


GRID = _grid()
_doorcell = {}
for _i in range(len(DOORS)):
    _b = door_box(_i)
    for _j in range(GY):
        for _k in range(GX):
            if _b[0] - .1 <= X0 + _k * CELL <= _b[2] + .1 and _b[1] - .2 <= Y0 + _j * CELL <= _b[3] + .2: _doorcell[_k, _j] = _i


def cell(x, y): return int(round((x - X0) / CELL)), int(round((y - Y0) / CELL))


def _pit(i, j):
    x, y, h = POOL; return abs(X0 + i * CELL - x) < h + .2 and abs(Y0 + j * CELL - y) < h + .2


def free_cell(x, y, pool_open=False):
    cx, cy = cell(x, y); best = None
    for r in range(8):
        for j in range(cy - r, cy + r + 1):
            for i in range(cx - r, cx + r + 1):
                if 0 <= i < GX and 0 <= j < GY and GRID[j][i] and not (pool_open and _pit(i, j)):
                    d = (X0 + i * CELL - x) ** 2 + (Y0 + j * CELL - y) ** 2
                    if best is None or d < best[0]: best = d, (i, j)
        if best: return best[1]
    return cx, cy


def path(ax, ay, bx, by, doors, door_cost=4.0, pool_open=False):
    """A* over the deck. Returns [(x, y, door or None)], and the length in metres."""
    s, g = free_cell(ax, ay, pool_open), free_cell(bx, by, pool_open)
    q = [(0, 0.0, s, None)]; came = {}; cost = {s: 0.0}
    while q:
        _, c, n, p = heapq.heappop(q)
        if n in came: continue
        came[n] = p
        if n == g: break
        for dx, dy, w in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)):
            i, j = n[0] + dx, n[1] + dy
            if not (0 <= i < GX and 0 <= j < GY and GRID[j][i]) or (i, j) in came: continue
            if dx and dy and not (GRID[n[1]][i] and GRID[j][n[0]]): continue
            if pool_open and _pit(i, j): continue
            d = _doorcell.get((i, j)); k = c + w * CELL
            if d is not None and doors[d] < .6 and _doorcell.get(n) != d: k += door_cost
            if k < cost.get((i, j), 1e9):
                cost[i, j] = k
                heapq.heappush(q, (k + math.hypot(i - g[0], j - g[1]) * CELL, k, (i, j), n))
    if g not in came: return [], 1e9
    out = []; n = g
    while n is not None: out.append((X0 + n[0] * CELL, Y0 + n[1] * CELL, _doorcell.get(n))); n = came[n]
    return out[::-1], cost[g]


def room_route(a, b, doors):
    """Doors a sound passes between two rooms: (list of door numbers, how many are shut)."""
    if a == b: return [], 0
    if a == OUTSIDE or b == OUTSIDE: return None, 1
    best = {a: (0, [], 0)}; q = [(0, a)]
    while q:
        c, r = heapq.heappop(q)
        if r == b: break
        if c > best[r][0]: continue
        for i, d in enumerate(DOORS):
            if r not in d[3:5]: continue
            n = d[4] if d[3] == r else d[3]; shut = doors[i] < .35
            k = c + (3 if shut else 1)
            if n not in best or k < best[n][0]: best[n] = k, best[r][1] + [i], best[r][2] + shut; heapq.heappush(q, (k, n))
    return (best[b][1], best[b][2]) if b in best else (None, 1)


def clock(t):
    m = int(max(0, min(t / NIGHT_LEN, 1)) * 360)
    return f"{m // 60:02d}:{m % 60:02d}"


TIPS = [
    "Sound carries. Walk when you can. Crouch when you must.",
    "The generator fills the battery. It is also the loudest thing on the boat.",
    "A closed door will not stop it. It will tell you where it is.",
    "Shut the moon pool when you finish drilling.",
    "If the scrubber filter is black, so is your future. Change it.",
    "Lockers are safe. The same locker twice is less safe.",
    "Water on the floor that you did not spill is worth thinking about.",
    "Flares burn for twenty seconds. Spend them walking away from it.",
    "Hold your light on it and it will hesitate. It will also remember.",
    "Someone should always be watching the cameras.",
    "Dead crew can still tap on the camera speakers. Listen for them.",
    "If the intercom says something your crew would not say, do not answer.",
    "Count the drips.",
    "A small leak is a big leak that nobody went to see.",
    "Shut the doors around a flooded room. The water stays there. So does whoever is inside.",
    "Two people seal a broken window. One person loses to it.",
    "Glass cracks before it breaks. Your flashlight reaches through it.",
    "Black water does not reflect anything. Do not stand in it.",
    "Two pairs of hands hold a hatch better than one.",
    "Current through the hull hurts anything that is holding on to it.",
]
