# Ballast

A first-person horror game for 1 to 6 players. You keep an old research submarine alive on the floor of a cave while something black and very tall looks for a way in.

## Download

On https://github.com/nema20131011-cpu/Ballast click **Code**, then **Download ZIP**, and unpack it anywhere. After that the game updates itself: every start with `play_ballast.bat` checks for a new version first.

## Start

Double-click **`play_ballast.bat`**.

You need Python 3.10 or newer from [python.org](https://www.python.org/downloads/) (tick "Add python.exe to PATH" when you install it). The first start installs the rest (`panda3d` and `numpy`) by itself.

## Play with friends over Radmin VPN

1. Everybody joins the same network in Radmin VPN.
2. One player clicks **Host a boat**. The lobby shows their address, it starts with `26.`. Clicking it copies it.
3. The others click **Join a boat**. The boat usually appears on the right by itself. If it does not, they type the address and click **Join**.

If a friend cannot connect, Windows Firewall is almost always the reason. On the host's PC, allow Python on **private and public** networks. Windows treats Radmin's network as public. The game uses port 47810, TCP and UDP.

Everybody needs the same version of the game. Port forwarding is not needed.

## A night

Every night the boat sinks into a deeper cave. The company wants a number of **specimens** and **recordings**.

- **Claw arm** (sampling bay): grab things from the sea floor. Every specimen needs its own grip strength.
- **Core drill** (sampling bay): drill rock through the open moon pool. It is loud, and the pool is an open door.
- **Hydrophone** (listening room): turn to a green mark on the compass, move the frequency onto its mark, and stay on it until the tape is full. A half-full tape keeps what it has.
- Carry specimens and cores to the freezer and tapes to the archive. Both are in the lab.
- When you have enough, pull the ballast lever in the control room and stay alive for 40 seconds.

Meanwhile the boat falls apart: leaks that grow until you patch them, tripped breakers, a battery that needs the noisy generator, an air scrubber that needs new filters.

## New every night

If you survive, the next night brings something new. The descent tells you how it works, and the pause menu lists what you have so far.

| Night | You get | The cave |
|---|---|---|
| 2 | Noise maker: throw it, it rings, the creature goes to look | A current pulls at the claw arm |
| 3 | Water sampler: a quiet job in the sampling bay | Sounds carry further |
| 4 | Motion tracker: shows what moves near you, but it beeps | The intercom only reaches people near you |
| 5 | Microscope: a studied specimen counts as two | Gas pockets. Never burn a flare in gas |
| 6 | Door wedges: a closed door holds three times as long | The lamps are weak |
| 7 | Harpoon gun: one shot that drives the creature out | Black eggs everywhere. It wants them back |

The creature learns new things as well. Night 5 is where it gets serious: the company wants half as many specimens again, and the creature, the leaks and the repairs get much harder at once.

In the lobby the host can go back to any night you have reached, with **Previous** and **Next** beside the night's name. Your progress stays, but the money and the upgrades are the ones you had when you first came to that night. On night 1 that is nothing.

## Water

- A leak grows until somebody patches it. A slip of the wrench makes it bigger.
- A broken window is the worst leak there is. Sealing it takes long, and the water pushes back when you stop. Do it with two people.
- Water runs through every open door until it stands equally high on both sides. The same water stands higher in a small room than in a big one. Shut the doors and it stays in one room.
- When you open a door with a flooded room behind it, a wave comes out and the current takes you along. Water at the seams of a shut door warns you.
- When the creature comes in through the hatch, the hatch stays open and the sea pours in, faster than through any window. Wind it shut, best with two people. As long as it is open, the creature can come back that way at once.
- The bilge pump in the engine room drains the whole boat, but slowly.
- Rooms fill up almost to the ceiling. Deep water is cold, and in the end there is no air left.

If you die, you are dead until the next night. You watch through the security cameras and can tap on their speakers to warn the others.

## How it gets in

| Way in | From night | What you hear or see | How to stop it |
|---|---|---|---|
| Moon pool | 1 | Splashing, bangs on the cover | Keep the cover closed when nobody needs it |
| Vents | 1 | Scratching above you | You cannot, so listen for it |
| Windows | 2 | It hammers on the glass, and cracks grow | Keep a flashlight on it |
| Flooded rooms | 3 | The water turns black and bubbles | Patch the leaks or pump the room dry |
| Hatch in the corridor | 4 | The wheel turns with a grinding sound | Hold the wheel shut, best with two people |

The current through the hull works against all of them while it is still outside.

## Keys

| Key | |
|---|---|
| W A S D | Walk |
| Shift | Run (it hears that) |
| C | Crouch |
| E | Use, take, open, leave |
| F | Flashlight |
| G | Drop a flare |
| H | Use a bandage |
| R | Throw a noise maker (from night 2) |
| V | Motion tracker (from night 4) |
| X | Wedge a closed door (from night 6) |
| Left mouse button | Close the claw, shoot the harpoon gun |
| Q | Drop what you carry |
| T | Talk on the intercom (typing) |
| Space | Hold your breath while hiding |
| A and D, quickly | Break free |
| 1 to 7 | Choose in the breaker panel and at the supply shelf |
| Esc, F11 | Pause menu, full screen |

## If it runs slowly

Settings, Graphics: Low. It needs a graphics card with OpenGL 3.3. Bright flashes and camera shake can be turned off there too.

## Files

`ballast_save.json` is the host's progress and `ballast_settings.json` your settings. Delete one to start fresh. Sounds, surfaces and typefaces are listed in `CREDITS.md`.
