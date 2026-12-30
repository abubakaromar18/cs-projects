using System.Numerics;
using Platformer.Core.Engine;
using Platformer.Core.Physics;
using Platformer.Core.World;

namespace Platformer.Core.Entities;

/// <summary>
/// The player character: a kinematic controller (we integrate velocity ourselves and resolve
/// collisions against the tile map rather than using a rigid-body solver). It implements the
/// "forgiveness" mechanics that make platformers feel responsive: coyote time, jump buffering
/// and variable jump height.
/// </summary>
public sealed class Player : Entity
{
    public static readonly Vector2 Size = new(12, 14);

    private readonly PhysicsConfig _cfg;
    private bool _jumpWasHeld;
    private float _coyoteTimer;
    private float _jumpBufferTimer;

    public bool Grounded { get; private set; }
    /// <summary>True while rising from a jump the player can still cut short by releasing.</summary>
    public bool IsJumping { get; private set; }
    /// <summary>+1 facing right, -1 facing left. Used by the renderer.</summary>
    public int Facing { get; private set; } = 1;

    public Player(Vector2 position, PhysicsConfig? config = null) : base(position, Size)
    {
        _cfg = config ?? PhysicsConfig.Default;
    }

    /// <summary>Advances the player by one fixed tick. Returns true if a jump started this tick.</summary>
    public bool Update(float dt, InputState input, TileMap map)
    {
        var v = Velocity;

        // --- Timers -----------------------------------------------------------------------
        var jumpPressed = input.Jump && !_jumpWasHeld;
        _jumpWasHeld = input.Jump;
        _jumpBufferTimer = jumpPressed ? _cfg.JumpBufferTime : _jumpBufferTimer - dt;
        _coyoteTimer = Grounded ? _cfg.CoyoteTime : _coyoteTimer - dt;

        // --- Horizontal: accelerate toward the target speed --------------------------------
        var dir = input.Horizontal;
        if (dir != 0) Facing = dir;
        if (dir != 0)
        {
            var accel = Grounded ? _cfg.GroundAcceleration : _cfg.AirAcceleration;
            v.X = MoveToward(v.X, dir * _cfg.RunSpeed, accel * dt);
        }
        else if (Grounded)
        {
            v.X = MoveToward(v.X, 0, _cfg.GroundFriction * dt);
        }

        // --- Jumping ------------------------------------------------------------------------
        var jumped = false;
        if (_jumpBufferTimer > 0 && _coyoteTimer > 0)
        {
            v.Y = -_cfg.JumpSpeed;
            _jumpBufferTimer = 0;
            _coyoteTimer = 0;   // consume, so one ledge cannot grant two jumps
            Grounded = false;
            IsJumping = true;
            jumped = true;
        }
        else if (IsJumping && !input.Jump && v.Y < 0)
        {
            v.Y *= _cfg.JumpCutMultiplier;   // released early: short hop
            IsJumping = false;
        }

        // --- Gravity (semi-implicit Euler: update velocity, then position) ------------------
        v.Y = MathF.Min(v.Y + _cfg.Gravity * dt, _cfg.MaxFallSpeed);

        // --- Move and collide ---------------------------------------------------------------
        var box = Bounds;
        var contacts = TileCollider.Move(ref box, v * dt, map, dropThroughOneWay: input.Down);
        Bounds = box;

        if ((contacts & (Contacts.Left | Contacts.Right)) != 0) v.X = 0;
        if ((contacts & Contacts.Ceiling) != 0 && v.Y < 0) v.Y = 0;
        Grounded = (contacts & Contacts.Ground) != 0;
        if (Grounded)
        {
            v.Y = 0;
            IsJumping = false;
        }
        if (v.Y >= 0) IsJumping = false;

        Velocity = v;
        return jumped;
    }

    /// <summary>Called when the player lands on an enemy: bounce up (holding jump bounces higher).</summary>
    public void Bounce(bool jumpHeld)
    {
        Velocity = Velocity with { Y = -_cfg.StompBounceSpeed * (jumpHeld ? 1.25f : 1f) };
        Grounded = false;
        IsJumping = jumpHeld;
    }

    /// <summary>Puts the player back at a position with all motion state cleared.</summary>
    public void Respawn(Vector2 position)
    {
        Position = position;
        Velocity = Vector2.Zero;
        Grounded = false;
        IsJumping = false;
        _coyoteTimer = 0;
        _jumpBufferTimer = 0;
        Facing = 1;
    }

    private static float MoveToward(float current, float target, float maxDelta) =>
        MathF.Abs(target - current) <= maxDelta ? target : current + MathF.Sign(target - current) * maxDelta;
}
