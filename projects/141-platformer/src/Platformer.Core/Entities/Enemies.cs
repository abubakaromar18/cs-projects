using System.Numerics;
using Platformer.Core.Physics;
using Platformer.Core.World;

namespace Platformer.Core.Entities;

/// <summary>
/// Common enemy behaviour. Each concrete enemy is a tiny state machine driven by
/// <see cref="Update"/>; the world handles player interaction (stomp vs. hurt) uniformly.
/// </summary>
public abstract class Enemy : Entity
{
    /// <summary>-1 = moving left, +1 = moving right.</summary>
    public int Direction { get; protected set; } = -1;
    public abstract EnemyKind Kind { get; }

    protected Enemy(Vector2 position, Vector2 size) : base(position, size) { }

    public abstract void Update(float dt, TileMap map);

    public static Enemy Create(EnemySpawn spawn, TileMap map) => spawn.Kind switch
    {
        EnemyKind.Walker => new Walker(LevelParser.SpawnPosition(map, spawn.TileX, spawn.TileY, Walker.Size)),
        EnemyKind.Flyer => new Flyer(LevelParser.SpawnPosition(map, spawn.TileX, spawn.TileY, Flyer.Size)),
        _ => throw new ArgumentOutOfRangeException(nameof(spawn)),
    };
}

/// <summary>
/// A ground patroller: walks until it meets a wall or the edge of a platform, then turns
/// around. Ledge detection probes the tile just below its leading foot.
/// </summary>
public sealed class Walker : Enemy
{
    public static readonly Vector2 Size = new(14, 12);
    public const float Speed = 40f;

    private readonly PhysicsConfig _cfg;
    public bool Grounded { get; private set; }
    public override EnemyKind Kind => EnemyKind.Walker;

    public Walker(Vector2 position, PhysicsConfig? config = null) : base(position, Size)
    {
        _cfg = config ?? PhysicsConfig.Default;
    }

    public override void Update(float dt, TileMap map)
    {
        // Turn at ledges before stepping off them (only meaningful while standing on something).
        if (Grounded)
        {
            var probeX = Direction > 0 ? Bounds.Right + 1 : Bounds.Left - 1;
            if (!TileCollider.HasFloorAt(map, probeX, Bounds.Bottom)) Direction = -Direction;
        }

        var v = new Vector2(Direction * Speed, MathF.Min(Velocity.Y + _cfg.Gravity * dt, _cfg.MaxFallSpeed));
        var box = Bounds;
        var contacts = TileCollider.Move(ref box, v * dt, map);
        Bounds = box;

        if ((contacts & (Contacts.Left | Contacts.Right)) != 0) Direction = -Direction;
        Grounded = (contacts & Contacts.Ground) != 0;
        if (Grounded) v.Y = 0;
        Velocity = v;
    }
}

/// <summary>
/// A flying patroller: ignores gravity and ledges, drifts horizontally between walls while
/// bobbing on a sine wave around the height it spawned at.
/// </summary>
public sealed class Flyer : Enemy
{
    public static readonly Vector2 Size = new(14, 10);
    public const float Speed = 50f;
    public const float BobAmplitude = 10f;
    public const float BobFrequency = 0.8f; // cycles per second

    private readonly float _baseY;
    private float _time;
    public override EnemyKind Kind => EnemyKind.Flyer;

    public Flyer(Vector2 position) : base(position, Size)
    {
        _baseY = position.Y;
    }

    public override void Update(float dt, TileMap map)
    {
        _time += dt;
        var targetY = _baseY + MathF.Sin(_time * MathF.Tau * BobFrequency) * BobAmplitude;
        var delta = new Vector2(Direction * Speed * dt, targetY - Bounds.Y);

        var box = Bounds;
        var contacts = TileCollider.Move(ref box, delta, map);
        Bounds = box;
        if ((contacts & (Contacts.Left | Contacts.Right)) != 0) Direction = -Direction;
        Velocity = delta / dt;
    }
}
