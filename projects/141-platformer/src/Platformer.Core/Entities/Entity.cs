using System.Numerics;
using Platformer.Core.Physics;

namespace Platformer.Core.Entities;

/// <summary>Base for anything that moves: a bounding box plus a velocity.</summary>
public abstract class Entity
{
    public Aabb Bounds { get; set; }
    public Vector2 Velocity { get; set; }
    public bool Alive { get; set; } = true;

    protected Entity(Vector2 position, Vector2 size)
    {
        Bounds = new Aabb(position.X, position.Y, size.X, size.Y);
    }

    public Vector2 Position
    {
        get => Bounds.Position;
        set => Bounds = Bounds.WithPosition(value.X, value.Y);
    }
}
