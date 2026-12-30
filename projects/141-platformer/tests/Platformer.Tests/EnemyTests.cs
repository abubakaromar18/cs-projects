using Platformer.Core.Entities;
using Platformer.Core.World;

namespace Platformer.Tests;

public sealed class EnemyTests
{
    private static void Run(Enemy e, TileMap map, float seconds)
    {
        for (var i = 0; i < (int)(seconds / T.Dt); i++) e.Update(T.Dt, map);
    }

    [Test]
    public void WalkerTurnsAroundAtWalls()
    {
        var map = T.Map("#......#", "########");
        var w = (Walker)Enemy.Create(new EnemySpawn(EnemyKind.Walker, 3, 0), map);
        Assert.Equal(-1, w.Direction);
        Run(w, map, 2f); // 80 px is more than enough to reach the left wall at x=16
        Assert.Equal(1, w.Direction);
        Assert.True(w.Bounds.Left >= 16);
    }

    [Test]
    public void WalkerTurnsAroundAtLedgesInsteadOfFalling()
    {
        var map = T.Map("........", "........", "..####..", "........", "........");
        var w = (Walker)Enemy.Create(new EnemySpawn(EnemyKind.Walker, 3, 1), map);
        var sawLeft = false;
        var sawRight = false;
        for (var i = 0; i < 120 * 10; i++)
        {
            w.Update(T.Dt, map);
            sawLeft |= w.Direction < 0;
            sawRight |= w.Direction > 0;
            Assert.True(w.Bounds.Bottom <= 32.001f, "never falls off the platform");
            Assert.True(w.Bounds.Left >= 31 && w.Bounds.Right <= 97, $"stays over the platform (x={w.Bounds.X})");
        }
        Assert.True(sawLeft && sawRight, "patrols in both directions");
        Assert.True(w.Grounded);
    }

    [Test]
    public void WalkerFallsWhenSpawnedInTheAir()
    {
        var map = T.Map("........", "........", "........", "########");
        var w = (Walker)Enemy.Create(new EnemySpawn(EnemyKind.Walker, 3, 0), map);
        Run(w, map, 1f);
        Assert.Near(48, w.Bounds.Bottom, 0.0001f);
    }

    [Test]
    public void FlyerIgnoresGravityAndBobsAroundItsSpawnHeight()
    {
        var map = T.Map("#..........#", "............", "............", "............", "............");
        var f = (Flyer)Enemy.Create(new EnemySpawn(EnemyKind.Flyer, 6, 2), map);
        var baseY = f.Bounds.Y;
        float minY = baseY, maxY = baseY;
        for (var i = 0; i < 120 * 3; i++)
        {
            f.Update(T.Dt, map);
            minY = MathF.Min(minY, f.Bounds.Y);
            maxY = MathF.Max(maxY, f.Bounds.Y);
        }
        Assert.Near(baseY - Flyer.BobAmplitude, minY, 0.5f);
        Assert.Near(baseY + Flyer.BobAmplitude, maxY, 0.5f);
    }

    [Test]
    public void FlyerReversesAtWalls()
    {
        var map = T.Map("#....#", "......");
        var f = (Flyer)Enemy.Create(new EnemySpawn(EnemyKind.Flyer, 2, 1), map);
        Run(f, map, 1.5f);
        Assert.Equal(1, f.Direction);
    }
}
