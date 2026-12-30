using System.Numerics;

namespace Platformer.Core.World;

public enum EnemyKind { Walker, Flyer }

/// <summary>Where an enemy starts, in tile coordinates.</summary>
public readonly record struct EnemySpawn(EnemyKind Kind, int TileX, int TileY);

/// <summary>Everything a level file describes: the static map plus where dynamic things start.</summary>
public sealed record LevelData(
    string Name,
    TileMap Map,
    (int X, int Y) PlayerSpawn,
    IReadOnlyList<EnemySpawn> Enemies,
    IReadOnlyList<(int X, int Y)> Coins,
    IReadOnlyList<(int X, int Y)> Goals);

/// <summary>
/// Parses levels written as ASCII art, one character per tile. Text levels are easy to
/// diff, review and write tests against, and need no editor.
///
/// <code>
///   #  solid block        -  one-way platform    ^  spikes
///   o  coin               G  goal flag           P  player start (exactly one)
///   E  walking enemy      F  flying enemy        .  or space: empty
/// </code>
/// Rows may have different lengths; short rows are padded with empty tiles.
/// </summary>
public static class LevelParser
{
    public const int DefaultTileSize = 16;

    public static LevelData Parse(string name, string text, int tileSize = DefaultTileSize)
    {
        var lines = text.Replace("\r\n", "\n").Split('\n');
        // Ignore blank leading/trailing lines so levels can be written as raw string literals.
        var rows = lines.SkipWhile(string.IsNullOrWhiteSpace).Reverse()
                        .SkipWhile(string.IsNullOrWhiteSpace).Reverse().ToArray();
        if (rows.Length == 0) throw new FormatException($"Level '{name}' is empty.");

        var width = rows.Max(r => r.Length);
        var map = new TileMap(width, rows.Length, tileSize);
        (int, int)? player = null;
        var enemies = new List<EnemySpawn>();
        var coins = new List<(int, int)>();
        var goals = new List<(int, int)>();

        for (var y = 0; y < rows.Length; y++)
        {
            for (var x = 0; x < rows[y].Length; x++)
            {
                switch (rows[y][x])
                {
                    case '.' or ' ': break;
                    case '#': map[x, y] = TileType.Solid; break;
                    case '-': map[x, y] = TileType.OneWay; break;
                    case '^': map[x, y] = TileType.Spike; break;
                    case 'o': coins.Add((x, y)); break;
                    case 'G': goals.Add((x, y)); break;
                    case 'E': enemies.Add(new EnemySpawn(EnemyKind.Walker, x, y)); break;
                    case 'F': enemies.Add(new EnemySpawn(EnemyKind.Flyer, x, y)); break;
                    case 'P':
                        if (player is not null)
                            throw new FormatException($"Level '{name}' has more than one player start (second at {x},{y}).");
                        player = (x, y);
                        break;
                    default:
                        throw new FormatException($"Level '{name}': unknown tile '{rows[y][x]}' at ({x},{y}).");
                }
            }
        }

        if (player is null) throw new FormatException($"Level '{name}' has no player start 'P'.");
        if (goals.Count == 0) throw new FormatException($"Level '{name}' has no goal 'G'.");
        return new LevelData(name, map, player.Value, enemies, coins, goals);
    }

    /// <summary>
    /// World position for an entity of the given size spawned in a tile: horizontally
    /// centred, feet resting on the tile's bottom edge.
    /// </summary>
    public static Vector2 SpawnPosition(TileMap map, int tx, int ty, Vector2 size) =>
        new(tx * map.TileSize + (map.TileSize - size.X) / 2f, (ty + 1) * map.TileSize - size.Y);
}
