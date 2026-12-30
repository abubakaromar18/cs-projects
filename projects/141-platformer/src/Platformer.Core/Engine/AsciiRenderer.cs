using System.Text;
using Platformer.Core.World;

namespace Platformer.Core.Engine;

/// <summary>
/// Renders a <see cref="GameWorld"/> as text using the level legend, with '@' for the player.
/// Used by the headless CLI and handy in failing-test messages.
/// </summary>
public static class AsciiRenderer
{
    public static string Render(GameWorld world)
    {
        var map = world.Map;
        var grid = new char[map.Height, map.Width];
        for (var y = 0; y < map.Height; y++)
            for (var x = 0; x < map.Width; x++)
                grid[y, x] = map[x, y] switch
                {
                    TileType.Solid => '#',
                    TileType.OneWay => '-',
                    TileType.Spike => '^',
                    _ => '.',
                };

        foreach (var g in world.Goals) Plot(grid, map, g.Center.X, g.Center.Y, 'G');
        foreach (var c in world.Coins.Where(c => !c.Collected)) Plot(grid, map, c.Bounds.Center.X, c.Bounds.Center.Y, 'o');
        foreach (var e in world.Enemies.Where(e => e.Alive))
            Plot(grid, map, e.Bounds.Center.X, e.Bounds.Center.Y, e.Kind == EnemyKind.Walker ? 'E' : 'F');
        Plot(grid, map, world.Player.Bounds.Center.X, world.Player.Bounds.Center.Y, '@');

        var sb = new StringBuilder();
        for (var y = 0; y < map.Height; y++)
        {
            for (var x = 0; x < map.Width; x++) sb.Append(grid[y, x]);
            sb.Append('\n');
        }
        return sb.ToString();
    }

    private static void Plot(char[,] grid, TileMap map, float wx, float wy, char c)
    {
        var tx = map.ToTile(wx);
        var ty = map.ToTile(wy);
        if (map.InBounds(tx, ty)) grid[ty, tx] = c;
    }
}
