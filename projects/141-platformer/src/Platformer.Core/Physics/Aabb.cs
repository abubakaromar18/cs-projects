using System.Numerics;

namespace Platformer.Core.Physics;

/// <summary>
/// An axis-aligned bounding box in world pixels. The origin is the top-left corner and
/// +Y points down, matching screen coordinates (and MonoGame's SpriteBatch).
/// </summary>
public readonly record struct Aabb(float X, float Y, float Width, float Height)
{
    public float Left => X;
    public float Top => Y;
    public float Right => X + Width;
    public float Bottom => Y + Height;
    public Vector2 Position => new(X, Y);
    public Vector2 Center => new(X + Width / 2f, Y + Height / 2f);

    public Aabb WithPosition(float x, float y) => this with { X = x, Y = y };
    public Aabb Translate(Vector2 delta) => this with { X = X + delta.X, Y = Y + delta.Y };

    /// <summary>
    /// Strict overlap test: boxes that merely touch along an edge do NOT intersect.
    /// That matters for collision: a player standing exactly on a floor is touching it,
    /// not inside it, and must be free to walk sideways.
    /// </summary>
    public bool Intersects(in Aabb other) =>
        Left < other.Right && other.Left < Right &&
        Top < other.Bottom && other.Top < Bottom;

    public bool Contains(Vector2 point) =>
        point.X >= Left && point.X < Right && point.Y >= Top && point.Y < Bottom;
}
