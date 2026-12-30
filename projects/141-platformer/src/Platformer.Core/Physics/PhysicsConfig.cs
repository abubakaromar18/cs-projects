namespace Platformer.Core.Physics;

/// <summary>
/// Movement tuning, in pixels and seconds. Kept in one immutable record so "game feel" can be
/// tweaked in one place and tests can pin exact values.
/// </summary>
public sealed record PhysicsConfig
{
    /// <summary>Downward acceleration (px/s²).</summary>
    public float Gravity { get; init; } = 1800f;
    /// <summary>Terminal velocity (px/s); keeps falls readable and collision sub-steps bounded.</summary>
    public float MaxFallSpeed { get; init; } = 600f;

    public float RunSpeed { get; init; } = 150f;
    /// <summary>Horizontal acceleration while a direction is held on the ground (px/s²).</summary>
    public float GroundAcceleration { get; init; } = 1400f;
    /// <summary>Weaker acceleration in the air gives the jump arc some commitment.</summary>
    public float AirAcceleration { get; init; } = 900f;
    /// <summary>Deceleration when no direction is held on the ground (px/s²).</summary>
    public float GroundFriction { get; init; } = 1600f;

    /// <summary>Initial upward speed of a jump. Apex height = v² / (2g) ≈ 75 px ≈ 4.7 tiles.</summary>
    public float JumpSpeed { get; init; } = 520f;
    /// <summary>
    /// Variable jump height: releasing jump while still rising multiplies upward speed by this,
    /// so a tap gives a short hop and a hold gives a full jump.
    /// </summary>
    public float JumpCutMultiplier { get; init; } = 0.45f;
    /// <summary>"Coyote time": a jump still works this long after running off a ledge.</summary>
    public float CoyoteTime { get; init; } = 0.10f;
    /// <summary>Jump buffering: a press this long before landing is remembered and fires on landing.</summary>
    public float JumpBufferTime { get; init; } = 0.12f;

    /// <summary>Upward speed given to the player after stomping an enemy.</summary>
    public float StompBounceSpeed { get; init; } = 380f;

    public static PhysicsConfig Default { get; } = new();
}
