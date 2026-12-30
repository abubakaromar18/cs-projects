using Platformer.Core.Physics;
using Platformer.Core.World;

namespace Platformer.Core.Engine;

/// <summary>
/// A deliberately simple "bot" that runs right and jumps when it sees a wall, a pit, spikes or
/// an enemy just ahead. It is not a path-finder: it exists to drive headless demos and the
/// end-to-end test, and it shows that all decisions can be made from the same public state a
/// renderer sees.
/// </summary>
public sealed class Autopilot
{
    /// <summary>How far ahead (px) to look for trouble.</summary>
    public float LookAhead { get; init; } = 20f;

    private int _holdJumpTicks;

    public InputState Next(GameWorld world)
    {
        var p = world.Player;
        var map = world.Map;
        var b = p.Bounds;

        if (_holdJumpTicks > 0)
        {
            _holdJumpTicks--;
            return new InputState(Right: true, Jump: true);
        }

        if (p.Grounded && DangerAhead(world, b, map))
        {
            _holdJumpTicks = 40; // hold for a full-height jump (~1/3 s at 120 Hz)
            return new InputState(Right: true, Jump: true);
        }
        return new InputState(Right: true);
    }

    private bool DangerAhead(GameWorld world, Aabb b, TileMap map)
    {
        var aheadX = b.Right + LookAhead;
        var footRow = map.ToTile(b.Bottom - 1);
        var wall = map.IsSolid(map.ToTile(aheadX), footRow);
        // Only a bottomless column counts as a pit; stepping off a ledge onto lower ground is fine.
        var pit = !TileCollider.HasFloorAt(map, aheadX, b.Bottom) && IsBottomless(map, map.ToTile(aheadX), footRow + 1);
        var spikes = map[map.ToTile(aheadX), footRow] == TileType.Spike ||
                     map[map.ToTile(aheadX), footRow + 1] == TileType.Spike;
        var enemy = world.Enemies.Any(e => e.Alive &&
                                           e.Bounds.Left > b.Left && e.Bounds.Left - b.Right < LookAhead * 2.5f &&
                                           MathF.Abs(e.Bounds.Bottom - b.Bottom) < map.TileSize * 2);
        return wall || pit || spikes || enemy;
    }

    private static bool IsBottomless(TileMap map, int tx, int fromRow)
    {
        for (var ty = fromRow; ty < map.Height; ty++)
            if (map[tx, ty] is TileType.Solid or TileType.OneWay) return false;
        return true;
    }
}
