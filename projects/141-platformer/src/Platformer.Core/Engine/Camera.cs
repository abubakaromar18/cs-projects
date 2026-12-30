using System.Numerics;

namespace Platformer.Core.Engine;

/// <summary>
/// A 2D follow camera. It eases toward a target point with exponential smoothing
/// (frame-rate independent: <c>1 - e^(-k·dt)</c>) and clamps so it never shows space
/// outside the level. <see cref="Position"/> is the world coordinate of the screen's top-left.
/// </summary>
public sealed class Camera
{
    public float ViewWidth { get; }
    public float ViewHeight { get; }
    public float WorldWidth { get; }
    public float WorldHeight { get; }
    /// <summary>Higher = snappier. 0 would never move; ~8 feels natural.</summary>
    public float Stiffness { get; init; } = 8f;

    public Vector2 Position { get; private set; }

    public Camera(float viewWidth, float viewHeight, float worldWidth, float worldHeight)
    {
        ViewWidth = viewWidth;
        ViewHeight = viewHeight;
        WorldWidth = worldWidth;
        WorldHeight = worldHeight;
    }

    /// <summary>Jumps straight to the target (used on level start and respawn).</summary>
    public void SnapTo(Vector2 target) => Position = Clamp(target - new Vector2(ViewWidth, ViewHeight) / 2f);

    public void Follow(Vector2 target, float dt)
    {
        var desired = Clamp(target - new Vector2(ViewWidth, ViewHeight) / 2f);
        var t = 1f - MathF.Exp(-Stiffness * dt);
        Position = Clamp(Vector2.Lerp(Position, desired, t));
    }

    /// <summary>Keeps the view inside the world; a world smaller than the view is centred.</summary>
    public Vector2 Clamp(Vector2 topLeft) => new(ClampAxis(topLeft.X, ViewWidth, WorldWidth),
                                                 ClampAxis(topLeft.Y, ViewHeight, WorldHeight));

    private static float ClampAxis(float value, float view, float world) =>
        world <= view ? (world - view) / 2f : Math.Clamp(value, 0, world - view);
}
