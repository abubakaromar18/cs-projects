using Platformer.Core.Engine;
using Platformer.Core.World;

// Headless demo: plays a level with the Autopilot bot at a fixed 120 Hz tick and prints
// the event log plus ASCII snapshots. No window or GPU needed.
//
//   dotnet run --project src/Platformer.Cli               # level 1
//   dotnet run --project src/Platformer.Cli -- --level 2 --frames

var levelIndex = 0;
var showFrames = false;
for (var i = 0; i < args.Length; i++)
{
    switch (args[i])
    {
        case "--level" when i + 1 < args.Length && int.TryParse(args[i + 1], out var n) && n >= 1 && n <= Levels.All.Count:
            levelIndex = n - 1;
            i++;
            break;
        case "--frames":
            showFrames = true;
            break;
        default:
            Console.Error.WriteLine($"usage: Platformer.Cli [--level 1..{Levels.All.Count}] [--frames]");
            return 2;
    }
}

const float dt = 1f / 120f;
var level = Levels.All[levelIndex];
var world = new GameWorld(level);
var bot = new Autopilot();

Console.WriteLine($"Level {levelIndex + 1}: {level.Name} ({level.Map.Width}x{level.Map.Height} tiles)");
Console.Write(AsciiRenderer.Render(world));
Console.WriteLine();

const int maxTicks = 120 * 60; // give up after one simulated minute
while (world.Status == GameStatus.Playing && world.Ticks < maxTicks)
{
    world.Step(dt, bot.Next(world));
    foreach (var e in world.Events.Where(e => e.Type != GameEventType.Jump))
        Console.WriteLine($"  t={world.ElapsedSeconds,6:0.00}s  {e.Type,-13} at tile ({(int)(e.Position.X / level.Map.TileSize)},{(int)(e.Position.Y / level.Map.TileSize)})  score={world.Score} lives={world.Lives}");
    if (showFrames && world.Ticks % 120 == 0)
        Console.Write($"\n-- t={world.ElapsedSeconds:0.0}s --\n{AsciiRenderer.Render(world)}");
}

Console.WriteLine();
Console.Write(AsciiRenderer.Render(world));
Console.WriteLine($"Result: {world.Status} after {world.ElapsedSeconds:0.00}s — score {world.Score}, " +
                  $"coins {world.CoinsCollected}/{world.Coins.Count}, enemies defeated {world.Enemies.Count(e => !e.Alive)}/{world.Enemies.Count}, lives {world.Lives}");
return world.Status == GameStatus.LevelComplete ? 0 : 1;
