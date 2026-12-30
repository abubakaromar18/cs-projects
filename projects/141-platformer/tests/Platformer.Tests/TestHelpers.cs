using Platformer.Core.Engine;
using Platformer.Core.Entities;
using Platformer.Core.World;

namespace Platformer.Tests;

/// <summary>Shared fixtures: tiny inline levels and a fixed-step simulation loop.</summary>
internal static class T
{
    public const float Dt = 1f / 120f;

    /// <summary>Parses rows as a level (needs a 'P' and a 'G').</summary>
    public static LevelData Level(params string[] rows) => LevelParser.Parse("test", string.Join("\n", rows));

    /// <summary>Builds just a tile map from rows; entity letters are not allowed.</summary>
    public static TileMap Map(params string[] rows)
    {
        var map = new TileMap(rows.Max(r => r.Length), rows.Length, LevelParser.DefaultTileSize);
        for (var y = 0; y < rows.Length; y++)
            for (var x = 0; x < rows[y].Length; x++)
                map[x, y] = rows[y][x] switch
                {
                    '#' => TileType.Solid,
                    '-' => TileType.OneWay,
                    '^' => TileType.Spike,
                    _ => TileType.Empty,
                };
        return map;
    }

    /// <summary>Steps a player for the given duration with constant input.</summary>
    public static void Run(Player p, TileMap map, float seconds, InputState input = default)
    {
        for (var i = 0; i < (int)MathF.Round(seconds / Dt); i++) p.Update(Dt, input, map);
    }

    /// <summary>Steps a world for the given duration with constant input; returns all events seen.</summary>
    public static List<GameEvent> Run(GameWorld w, float seconds, InputState input = default)
    {
        var events = new List<GameEvent>();
        for (var i = 0; i < (int)MathF.Round(seconds / Dt); i++)
        {
            w.Step(Dt, input);
            events.AddRange(w.Events);
        }
        return events;
    }

    /// <summary>Lets a freshly created player fall onto whatever is beneath it.</summary>
    public static Player Settled(TileMap map, float x, float y)
    {
        var p = new Player(new(x, y));
        Run(p, map, 0.5f);
        Assert.True(p.Grounded, "player should have landed");
        return p;
    }
}
