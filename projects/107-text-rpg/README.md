# Text RPG

A small but complete text adventure RPG in **C# / .NET 8**. Explore eight rooms, fight five
kinds of enemies in turn-based combat, level up, collect and equip gear, unlock the tower, and
slay the Ember Dragon. Progress can be saved to and loaded from named JSON save slots.

The engine has **no Console dependency**: it takes a line of text and returns a line of text, so
the same core drives the CLI and a 50-case test suite, including a full scripted playthrough.

```
> n
== Darkwood Forest ==
Twisted trees block out the sun. Something skitters in the undergrowth.
You see: Leather Armor.
The Giant Rat blocks your way! (10 HP)
Exits: south, north, east.

A Giant Rat attacks! (HP 10 / ATK 4 / DEF 0)

> a
You hit the Giant Rat for 6 damage. (Giant Rat: 4/10 HP)
The Giant Rat CRITICALLY hits you for 6 damage. (You: 24/30 HP)

> a
You hit the Giant Rat for 6 damage. (Giant Rat: 0/10 HP)
The Giant Rat is defeated! +12 XP, +2 gold.

> stats
Ada — Level 1 (XP 12/20)
HP  24/30  [################....]
ATK 6 (base 4)   DEF 1 (base 1)
Gold 2   Turns 5   Score 62
```

## Features

- **Stats & progression:** HP / ATK / DEF, XP with a quadratic level curve (`20·level²`), stat
  growth and a full heal on level-up, multi-level jumps, a level cap.
- **Inventory:** slot-limited bag that stacks duplicates, fuzzy item names (`equip iron`,
  `drink large potion`), weapons and armor that swap back into the bag (with rollback if it's full).
- **Turn-based combat:** `attack − defense ± 1` damage (minimum 1), 10% critical hits, a 50% flee
  chance with a free enemy hit on failure, potions that cost your turn, an unfleeable boss.
- **World:** a room graph with directional exits, a locked door that needs a key dropped by an
  enemy, loot drops, enemies that stay dead.
- **Save / load:** versioned, human-readable JSON; atomic writes; strict validation of every id;
  slot names checked against path traversal.
- **Natural-ish parser:** shortcuts (`n`, `i`, `a`), synonyms (`get`, `grab`, `pick up`, `drink`,
  `wield`) and filler words (`go to the north`).

## Key CS concepts

| Concept | Where |
| --- | --- |
| Finite state machine (exploring ⇄ combat → won / lost) | `Engine/Game.cs` |
| Command pattern / dispatch table (verb → handler delegate) | `Game` constructor |
| Graph modelling + breadth-first search (reachability check) | `World/GameWorld.cs` |
| Flyweight: immutable item/enemy templates shared by id | `Model/Item.cs`, `Model/Enemy.cs` |
| Separating static data (map) from mutable state (a save's "diff") | `World/Room.cs`, `Engine/GameState.cs` |
| Serialization with DTOs, schema versioning, input validation | `Persistence/` |
| Atomic file writes (write temp → rename) | `SaveManager.Save` |
| Dependency injection of randomness for deterministic tests | `Engine/IRandom.cs`, `tests/ScriptedRandom.cs` |
| Value types and operator overloading | `Model/Stats.cs` (`record struct` with `+`) |
| Derived vs stored state (effective stats are always computed) | `Player.EffectiveStats` |
| Reflection (attribute-based test discovery) | `tests/TestFramework.cs` |

## Layout

```
107-text-rpg/
├── TextRpg.sln
├── Directory.Build.props        shared settings: net8.0, nullable, warnings as errors
├── src/
│   ├── TextRpg.Core/            the game engine (class library, no I/O except save files)
│   │   ├── Model/               Stats, Item + ItemCatalog, Inventory, Player, Enemy
│   │   ├── World/               Room, GameWorld (map + BFS)
│   │   ├── Engine/              Game, GameState, Combat, CommandParser, IRandom
│   │   └── Persistence/         SaveData (DTO), SaveManager
│   └── TextRpg.Cli/             Console front end (Program.cs)
└── tests/TextRpg.Tests/         50 tests + a tiny reflection-based test runner
```

## Build, run, test

Requires the [.NET 8 SDK](https://dotnet.microsoft.com/download).

```bash
make build                         # or: dotnet build TextRpg.sln
make run                           # or: dotnet run --project src/TextRpg.Cli
make run ARGS="--seed 7 --name Ada --saves ./saves"
make test                          # or: dotnet run --project tests/TextRpg.Tests
dotnet run --project tests/TextRpg.Tests -- Save   # run only tests whose name contains "Save"
```

CLI options: `--seed N` makes every roll reproducible, `--saves DIR` picks where save slots go
(default `./saves`), `--name NAME` skips the name prompt. Input can be piped in, e.g.
`printf 'take all\nequip sword\nn\na\na\n' | dotnet run --project src/TextRpg.Cli -- --name Ada`.

### About the tests

The project has **zero NuGet dependencies**, including for tests: `tests/TextRpg.Tests` is a
console app with a ~100-line runner that discovers `[Test]` methods by reflection, runs each on a
fresh instance, disposes temp directories and returns a non-zero exit code on failure. That keeps
the suite runnable offline. The assertions mirror xUnit's names (`Assert.Equal`, `Assert.Throws`…),
so moving to xUnit is a find-and-replace of `[Test]` → `[Fact]` plus a package reference.

The suite covers the stat maths, inventory edge cases, levelling, equipment swaps and rollback,
combat formulas, the parser, map integrity (every room reachable, every id valid), save/load round
trips and corrupt-file rejection, and an end-to-end playthrough that beats the dragon with
average rolls, which also guards the game balance.

## Commands

| Command | Shortcut | |
| --- | --- | --- |
| `look` | `l` | describe the room |
| `go <dir>` | `n` `s` `e` `w` | move |
| `take <item>` / `take all` | `get`, `pick up` | pick up items |
| `drop <item>` | | leave an item here |
| `inventory` | `i` | gear, gold and bag contents |
| `equip <item>` | `wield`, `wear` | equip a weapon or armor |
| `use <item>` | `drink` | drink a potion |
| `stats` | `c` | character sheet |
| `attack` | `a` | hit the enemy you're fighting |
| `flee` | `run` | try to escape (not from the boss) |
| `save [slot]` / `load [slot]` | | default slot `quicksave` |
| `help`, `quit` | `?`, `q` | |

## Save file format

`saves/<slot>.save.json` stores only ids and numbers: the player sheet, inventory counts,
current room, defeated rooms, items left on each floor and opened doors.

```json
{
  "version": 1,
  "playerName": "Ada",
  "maxHp": 30, "attack": 4, "defense": 1,
  "hp": 24, "level": 1, "xp": 12, "gold": 2,
  "weapon": "rusty-sword",
  "inventory": { "small-potion": 1 },
  "currentRoom": "forest",
  "defeatedRooms": [ "forest" ],
  "roomItems": { "forest": [ "leather-armor" ], "cave": [ "iron-sword" ] }
}
```

## Possible extensions

- Load the map, items and enemies from JSON data files so new adventures need no code.
- A shop in the village that spends gold, and item rarity / random loot tables.
- Status effects (poison, stun) and enemy abilities, or a speed stat that decides turn order.
- Multiple enemies per room and target selection.
- Save-format migrations (v1 → v2) to exercise the `version` field.
- A different front end (web, Spectre.Console TUI) on top of the same `Game.Execute` API.
