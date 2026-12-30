using Platformer.Core.Engine;
using Platformer.Core.Entities;
using Platformer.Core.Physics;

namespace Platformer.Tests;

public sealed class PlayerTests
{
    private static readonly PhysicsConfig Cfg = PhysicsConfig.Default;

    // Long flat floor whose top is y = 144 (row 9).
    private readonly Platformer.Core.World.TileMap _flat = T.Map(
        "........................................",
        "........................................",
        "........................................",
        "........................................",
        "........................................",
        "........................................",
        "........................................",
        "........................................",
        "........................................",
        "########################################");

    private static readonly InputState Right = new(Right: true);
    private static readonly InputState Jump = new(Jump: true);

    [Test]
    public void FallsUnderGravityAndLands()
    {
        var p = new Player(new(40, 0));
        T.Run(p, _flat, 0.1f);
        Assert.False(p.Grounded);
        Assert.True(p.Velocity.Y > 0);
        T.Run(p, _flat, 1f);
        Assert.True(p.Grounded);
        Assert.Near(144, p.Bounds.Bottom, 0.0001f);
        Assert.Equal(0f, p.Velocity.Y);
    }

    [Test]
    public void FallSpeedIsCappedAtTerminalVelocity()
    {
        var deep = T.Map(Enumerable.Repeat("....", 200).Append("####").ToArray());
        var p = new Player(new(10, 0));
        T.Run(p, deep, 2f);
        Assert.Equal(Cfg.MaxFallSpeed, p.Velocity.Y);
    }

    [Test]
    public void AcceleratesToRunSpeedThenStopsWithFriction()
    {
        var p = T.Settled(_flat, 20, 120);
        p.Update(T.Dt, Right, _flat);
        Assert.Near(Cfg.GroundAcceleration * T.Dt, p.Velocity.X, 0.001f, "one tick of acceleration");
        T.Run(p, _flat, 0.5f, Right);
        Assert.Equal(Cfg.RunSpeed, p.Velocity.X);
        Assert.Equal(1, p.Facing);

        T.Run(p, _flat, 0.5f);
        Assert.Equal(0f, p.Velocity.X);
    }

    [Test]
    public void HoldingBothDirectionsCancelsOut()
    {
        var p = T.Settled(_flat, 20, 120);
        T.Run(p, _flat, 0.3f, new InputState(Left: true, Right: true));
        Assert.Equal(0f, p.Velocity.X);
    }

    [Test]
    public void FullJumpReachesTheTheoreticalApex()
    {
        var p = T.Settled(_flat, 20, 120);
        var startY = p.Bounds.Y;
        var minY = startY;
        var jumped = p.Update(T.Dt, Jump, _flat);
        Assert.True(jumped);
        for (var i = 0; i < 120; i++)
        {
            p.Update(T.Dt, Jump, _flat);
            minY = MathF.Min(minY, p.Bounds.Y);
        }
        var expected = Cfg.JumpSpeed * Cfg.JumpSpeed / (2 * Cfg.Gravity); // v²/2g ≈ 75 px
        // Discrete integration lands within a couple of pixels of the continuous answer.
        Assert.Near(expected, startY - minY, 3f);
        Assert.True(p.Grounded, "back on the ground after a second");
    }

    [Test]
    public void ReleasingJumpEarlyGivesALowerJump()
    {
        float Apex(int holdTicks)
        {
            var p = T.Settled(_flat, 20, 120);
            var start = p.Bounds.Y;
            var min = start;
            for (var i = 0; i < 120; i++)
            {
                p.Update(T.Dt, new InputState(Jump: i < holdTicks), _flat);
                min = MathF.Min(min, p.Bounds.Y);
            }
            return start - min;
        }

        var tap = Apex(3);
        var hold = Apex(120);
        Assert.True(tap < hold * 0.5f, $"tap {tap:0.0}px should be well under half of hold {hold:0.0}px");
    }

    [Test]
    public void CannotJumpInMidAir()
    {
        var p = new Player(new(40, 0));
        T.Run(p, _flat, 0.3f); // falling for longer than coyote time
        Assert.False(p.Update(T.Dt, Jump, _flat));
    }

    [Test]
    public void HoldingJumpDoesNotAutoRepeat()
    {
        var p = T.Settled(_flat, 20, 120);
        var jumps = 0;
        for (var i = 0; i < 240; i++)
            if (p.Update(T.Dt, Jump, _flat)) jumps++;
        Assert.Equal(1, jumps);
    }

    [Test]
    public void CoyoteTimeAllowsAJumpJustAfterLeavingALedge()
    {
        var ledge = T.Map("........", "........", "........", "##......");
        // Stand on the 2-tile ledge, then walk off the right edge.
        var p = T.Settled(ledge, 10, 20);
        while (p.Grounded) p.Update(T.Dt, Right, ledge);
        // A few ticks into the fall (well under 0.1 s) the jump is still granted...
        T.Run(p, ledge, 0.05f, Right);
        Assert.True(p.Update(T.Dt, new InputState(Right: true, Jump: true), ledge));

        // ...but after the window closes it is not.
        var late = T.Settled(ledge, 10, 20);
        while (late.Grounded) late.Update(T.Dt, Right, ledge);
        T.Run(late, ledge, 0.15f, Right);
        Assert.False(late.Update(T.Dt, new InputState(Right: true, Jump: true), ledge));
    }

    [Test]
    public void JumpPressedJustBeforeLandingIsBuffered()
    {
        var p = new Player(new(40, 100)); // bottom at 114, floor at 144: lands in ~0.18 s
        var ticksToLand = 0;
        var probe = new Player(new(40, 100));
        while (!probe.Grounded) { probe.Update(T.Dt, default, _flat); ticksToLand++; }

        // Press jump 6 ticks (0.05 s) before touching down and keep holding it.
        T.Run(p, _flat, (ticksToLand - 6) * T.Dt);
        var jumped = false;
        for (var i = 0; i < 20 && !jumped; i++) jumped = p.Update(T.Dt, Jump, _flat);
        Assert.True(jumped, "buffered press should fire on landing");
    }

    [Test]
    public void JumpPressedTooEarlyIsForgotten()
    {
        var p = new Player(new(40, 0)); // long fall
        p.Update(T.Dt, Jump, _flat);   // press once, high in the air, then release
        var jumped = false;
        for (var i = 0; i < 120; i++) jumped |= p.Update(T.Dt, default, _flat);
        Assert.True(p.Grounded);
        Assert.False(jumped);
    }

    [Test]
    public void HeadBumpKillsUpwardVelocity()
    {
        var low = T.Map("........", "........", "####....", "........", "........", "########");
        var p = T.Settled(low, 10, 60); // ceiling bottom at y=48, player top at 66
        var minTop = p.Bounds.Top;
        p.Update(T.Dt, Jump, low);
        for (var i = 0; i < 10 && p.Velocity.Y < 0; i++)
        {
            p.Update(T.Dt, Jump, low);
            minTop = MathF.Min(minTop, p.Bounds.Top);
        }
        Assert.Near(48, minTop, 0.0001f, "head stopped flush against the ceiling");
        Assert.True(p.Velocity.Y >= 0, "upward speed was cancelled, well before the natural apex");
    }

    [Test]
    public void DownDropsThroughOneWayPlatforms()
    {
        var map = T.Map("........", "........", "--------", "........", "........", "########");
        var p = T.Settled(map, 20, 0);
        Assert.Near(32, p.Bounds.Bottom, 0.0001f);
        T.Run(p, map, 0.5f, new InputState(Down: true));
        Assert.Near(80, p.Bounds.Bottom, 0.0001f);
    }
}
