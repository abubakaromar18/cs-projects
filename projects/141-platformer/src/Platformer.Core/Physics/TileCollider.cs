using System.Numerics;
using Platformer.Core.World;

namespace Platformer.Core.Physics;

/// <summary>Which sides of a moving box were blocked during a move.</summary>
[Flags]
public enum Contacts
{
    None = 0,
    Left = 1,
    Right = 2,
    Ceiling = 4,
    Ground = 8,
}

/// <summary>
/// Moves boxes through a <see cref="TileMap"/> and resolves collisions.
///
/// The technique is the classic "axis-separated" resolution used by most tile platformers:
/// move along X, push out of any solid tiles horizontally, then move along Y and push out
/// vertically. Resolving one axis at a time avoids the ambiguity of diagonal penetration
/// (did we hit the wall or the floor?) and is what lets a player slide along walls and floors.
///
/// To prevent tunnelling (passing through a thin wall in one big step at high speed), each
/// move is split into sub-steps no longer than half a tile. After a sub-step the box can only
/// have entered the tiles directly adjacent to it, so the push-out direction is unambiguous.
/// </summary>
public static class TileCollider
{
    private const float Epsilon = 0.001f;

    public static Contacts Move(ref Aabb box, Vector2 delta, TileMap map, bool dropThroughOneWay = false)
    {
        var contacts = Contacts.None;
        var maxStep = map.TileSize / 2f;
        var steps = Math.Max(1, (int)MathF.Ceiling(MathF.Max(MathF.Abs(delta.X), MathF.Abs(delta.Y)) / maxStep));
        var step = delta / steps;

        for (var i = 0; i < steps; i++)
        {
            if (step.X != 0 && (contacts & (Contacts.Left | Contacts.Right)) == 0)
                contacts |= MoveX(ref box, step.X, map);
            if (step.Y != 0 && (contacts & (Contacts.Ground | Contacts.Ceiling)) == 0)
                contacts |= MoveY(ref box, step.Y, map, dropThroughOneWay);
        }
        return contacts;
    }

    private static Contacts MoveX(ref Aabb box, float dx, TileMap map)
    {
        var moved = box with { X = box.X + dx };
        var (x0, y0, x1, y1) = map.TilesOverlapping(moved);
        var hit = Contacts.None;
        var resolvedX = moved.X;

        for (var ty = y0; ty <= y1; ty++)
        {
            for (var tx = x0; tx <= x1; tx++)
            {
                if (!map.IsSolid(tx, ty)) continue;
                var tile = map.TileBounds(tx, ty);
                if (dx > 0)
                {
                    resolvedX = MathF.Min(resolvedX, tile.Left - box.Width);
                    hit = Contacts.Right;
                }
                else
                {
                    resolvedX = MathF.Max(resolvedX, tile.Right);
                    hit = Contacts.Left;
                }
            }
        }
        box = moved with { X = resolvedX };
        return hit;
    }

    private static Contacts MoveY(ref Aabb box, float dy, TileMap map, bool dropThrough)
    {
        var oldBottom = box.Bottom;
        var moved = box with { Y = box.Y + dy };
        var (x0, y0, x1, y1) = map.TilesOverlapping(moved);
        var hit = Contacts.None;
        var resolvedY = moved.Y;

        for (var ty = y0; ty <= y1; ty++)
        {
            for (var tx = x0; tx <= x1; tx++)
            {
                var type = map[tx, ty];
                var tile = map.TileBounds(tx, ty);
                var blocks = type switch
                {
                    TileType.Solid => true,
                    // A one-way platform only stops a box that is falling and was entirely
                    // above the platform's top edge before this step.
                    TileType.OneWay => dy > 0 && !dropThrough && oldBottom <= tile.Top + Epsilon,
                    _ => false,
                };
                if (!blocks) continue;

                if (dy > 0)
                {
                    resolvedY = MathF.Min(resolvedY, tile.Top - box.Height);
                    hit = Contacts.Ground;
                }
                else
                {
                    resolvedY = MathF.Max(resolvedY, tile.Bottom);
                    hit = Contacts.Ceiling;
                }
            }
        }
        box = moved with { Y = resolvedY };
        return hit;
    }

    /// <summary>
    /// True if there is something to stand on directly beneath the given world X coordinate at
    /// the box's feet. Enemies use this to detect ledges and turn around before falling off.
    /// </summary>
    public static bool HasFloorAt(TileMap map, float worldX, float feetY)
    {
        var tx = map.ToTile(worldX);
        var ty = map.ToTile(feetY + Epsilon);
        var type = map[tx, ty];
        return type is TileType.Solid or TileType.OneWay;
    }
}
