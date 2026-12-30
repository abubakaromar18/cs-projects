# 141 · Platformer

A side-scrolling 2D platformer in **C# with MonoGame**: tile maps loaded from ASCII art, a
hand-written kinematic physics/collision system, a player controller with the "game feel"
tricks real platformers use (coyote time, jump buffering, variable jump height), two enemy
types, coins, spikes, pits, lives, and a goal flag across two levels.

The project is split so that **all game rules live in a plain .NET library** with no MonoGame
dependency. The MonoGame project is a thin front end (input → simulation → drawing), a headless
CLI plays levels with a bot and prints ASCII frames, and 56 tests exercise the simulation
directly.

```
Level 1: Green Hills (60x14 tiles)
.........o........o.................F.....ooo...............
........---......###.....................------.............
......................---...................................
........................................##..................
.@.....oo......##........E.......o......##...E........^^..G.
####################..#######...###...##########..##########
```

## Key CS concepts

| Concept | Where |
|---|---|
| Grid spatial partitioning: flat row-major tile array, world↔tile conversion with floor division | `World/TileMap.cs` |
| AABB collision with **axis-separated resolution** (X then Y), which gives wall/floor sliding | `Physics/TileCollider.cs` |
| **Anti-tunnelling** by sub-stepping moves to ≤ ½ tile, so fast objects can't skip thin walls | `TileCollider.Move` |
| One-way ("jump-through") platforms, solid only when falling from above; drop-through | `TileCollider.MoveY` |
| Semi-implicit Euler integration, terminal velocity, acceleration/friction curves | `Entities/Player.cs` |
| Input forgiveness: coyote time, jump buffering, jump-cut variable height | `Player.Update` |
| Small per-enemy state machines: ledge-aware walker, sine-bobbing flyer | `Entities/Enemies.cs` |
| **Fixed timestep** accumulator with spiral-of-death clamp (deterministic, FPS-independent) | `Engine/FixedTimestep.cs` |
| Frame-rate-independent exponential camera smoothing with world clamping | `Engine/Camera.cs` |
| Deterministic simulation + event queue decoupling game rules from audio/visual effects | `Engine/GameWorld.cs` |
| Separation of simulation and presentation (same core drives MonoGame, the CLI and tests) | `Platformer.Core` vs `Platformer.Game` |
| Data-driven levels parsed from text, with validation and good error messages | `World/LevelParser.cs` |
| Render-to-texture at a low virtual resolution, point-sampled upscale, view culling | `Platformer.Game/PlatformerGame.cs` |

## Layout

```
141-platformer/
├── Platformer.sln
├── Directory.Build.props          shared settings: net8.0, nullable, warnings as errors
├── Makefile
├── src/
│   ├── Platformer.Core/           the game (no MonoGame dependency)
│   │   ├── Physics/               Aabb, TileCollider, PhysicsConfig
│   │   ├── World/                 TileMap, LevelParser, Levels (built-in ASCII levels)
│   │   ├── Entities/              Entity, Player, Enemy/Walker/Flyer
│   │   └── Engine/                GameWorld (rules), FixedTimestep, Camera, InputState,
│   │                              AsciiRenderer, Autopilot (demo bot)
│   ├── Platformer.Game/           MonoGame DesktopGL front end (draws with a 1x1 pixel texture)
│   └── Platformer.Cli/            headless demo: the bot plays a level in the terminal
└── tests/Platformer.Tests/        56 tests + a tiny reflection-based test runner
```

## Build, run, test

Requires the [.NET 8 SDK](https://dotnet.microsoft.com/download). The game window additionally
restores `MonoGame.Framework.DesktopGL` 3.8.2 from nuget.org on first build; no MonoGame
content pipeline or asset files are used (everything is drawn as coloured rectangles and the
HUD is in the window title).

```bash
make play                         # or: dotnet run --project src/Platformer.Game
make test                         # or: dotnet run --project tests/Platformer.Tests
dotnet run --project tests/Platformer.Tests -- Coyote    # only tests whose name contains "Coyote"
make demo                         # bot plays level 1 headlessly
make demo ARGS="--level 2 --frames"                       # ASCII snapshot every simulated second
make build                        # whole solution, including the MonoGame project
```

**Controls:** ←/→ or A/D to run · Space/↑/W to jump (hold for higher) · ↓/S to drop through
`-` platforms · R restart · Enter continue after a level/game over · Esc quit. A gamepad works
too (stick/D-pad, A to jump).

### About the tests

The suite has **zero NuGet dependencies**: `tests/Platformer.Tests` is a console app whose
~100-line runner discovers `[Test]` methods by reflection, so it runs offline. Assertions mirror
xUnit's names, so switching to xUnit is a find-and-replace plus a package reference.

It covers level parsing and validation, out-of-bounds rules, collision (landing flush, walls,
ceilings, one-way platforms from above/below/drop-through, no tunnelling at high speed), player
physics (acceleration, friction, terminal velocity, jump apex ≈ v²/2g, jump cut, coyote time
inside and outside the window, buffered jumps, no auto-repeat), enemy AI (walls, ledges, bobbing),
game rules (coins, stomps vs. side hits, invulnerability frames, spikes, pits, game over, goal),
the fixed timestep (30/60/144 FPS all give 120 steps per second, hitch clamping), the camera,
determinism, and an end-to-end run in which the autopilot finishes level 1 without dying.

**What was verified where:** the Core library, CLI and all 56 tests were built and run with the
.NET 8 SDK on Linux (all pass). The MonoGame project could not be restored in that environment
because nuget.org was not reachable, so it was type-checked against stub MonoGame types instead;
build it with `make build` / `make play` on a machine with internet access.

## Example output

```
$ make demo
Level 1: Green Hills (60x14 tiles)
...
  t=  0.63s  Coin          at tile (7,9)  score=10 lives=3
  t=  0.73s  Coin          at tile (8,9)  score=20 lives=3
  t=  1.80s  Coin          at tile (18,5)  score=30 lives=3
  t=  2.44s  Coin          at tile (24,2)  score=40 lives=3
  ...
  t=  6.26s  LevelComplete at tile (57,8)  score=90 lives=3
...
Result: LevelComplete after 6.26s — score 90, coins 9/11, enemies defeated 0/3, lives 3
```

## Writing levels

Levels are strings in `World/Levels.cs`; add one to `Levels.All` and it is playable:

```
#  solid      -  one-way platform   ^  spikes    o  coin
G  goal       P  player start       E  walker    F  flyer     .  empty
```

The map edges are walls on the left and right; the top is open and falling off the bottom costs
a life. With the default `PhysicsConfig` a full jump rises about 4.7 tiles and clears about
5 tiles horizontally, which is a useful budget when designing gaps.

## Possible extensions

- Interpolated rendering using `FixedTimestep.Alpha` for perfectly smooth motion at any refresh rate.
- Slopes (per-tile height functions) and moving platforms that carry the player.
- Checkpoints, a pause menu and a bitmap-font HUD instead of the window title.
- Load levels from [Tiled](https://www.mapeditor.org/) `.tmx` files; parallax backgrounds.
- Input recording and replay (inputs are already plain values and the sim is deterministic).
- A proper A*/graph-search bot over a jump-reachability graph instead of the reflex autopilot.
- Sound effects driven by the existing `GameEvent` queue.
