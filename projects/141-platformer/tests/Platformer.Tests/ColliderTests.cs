using System.Numerics;
using Platformer.Core.Physics;

namespace Platformer.Tests;

public sealed class ColliderTests
{
    // 8 wide, 6 high; floor top at y = 80 (row 5), a wall column at x = 96 (col 6) on row 4.
    private readonly Platformer.Core.World.TileMap _map = T.Map(
        "........",
        "........",
        "...--...",
        "........",
        "......#.",
        "########");

    [Test]
    public void FallingBoxLandsFlushOnTheFloor()
    {
        var box = new Aabb(20, 60, 12, 14);
        var c = TileCollider.Move(ref box, new Vector2(0, 30), _map);
        Assert.True(c.HasFlag(Contacts.Ground));
        Assert.Near(80, box.Bottom, 0.0001f);
    }

    [Test]
    public void WallStopsHorizontalMovementButNotVertical()
    {
        var box = new Aabb(70, 66, 12, 14); // feet on the floor, wall tile starts at x=96
        var c = TileCollider.Move(ref box, new Vector2(40, 0), _map);
        Assert.True(c.HasFlag(Contacts.Right));
        Assert.Near(96, box.Right, 0.0001f);
        Assert.Near(66, box.Y, 0.0001f);
    }

    [Test]
    public void MovingLeftAgainstTheWorldEdgeStops()
    {
        var box = new Aabb(4, 66, 12, 14);
        var c = TileCollider.Move(ref box, new Vector2(-20, 0), _map);
        Assert.True(c.HasFlag(Contacts.Left));
        Assert.Near(0, box.Left, 0.0001f);
    }

    [Test]
    public void SlidesAlongFloorWhileStandingOnIt()
    {
        var box = new Aabb(10, 66, 12, 14);
        var c = TileCollider.Move(ref box, new Vector2(30, 1), _map);
        Assert.Equal(Contacts.Ground, c);
        Assert.Near(40, box.X, 0.0001f);
        Assert.Near(80, box.Bottom, 0.0001f);
    }

    [Test]
    public void CeilingStopsUpwardMovement()
    {
        var map = T.Map("####", "....", "....", "####");
        var box = new Aabb(10, 30, 12, 14);
        var c = TileCollider.Move(ref box, new Vector2(0, -40), map);
        Assert.True(c.HasFlag(Contacts.Ceiling));
        Assert.Near(16, box.Top, 0.0001f);
    }

    [Test]
    public void OneWayPlatformCatchesFromAbove()
    {
        var box = new Aabb(50, 10, 12, 14); // bottom 24, platform top at y=32
        var c = TileCollider.Move(ref box, new Vector2(0, 20), _map);
        Assert.True(c.HasFlag(Contacts.Ground));
        Assert.Near(32, box.Bottom, 0.0001f);
    }

    [Test]
    public void OneWayPlatformLetsYouJumpUpThroughIt()
    {
        var box = new Aabb(50, 50, 12, 14); // below the platform
        var c = TileCollider.Move(ref box, new Vector2(0, -40), _map);
        Assert.Equal(Contacts.None, c);
        Assert.Near(10, box.Y, 0.0001f);
    }

    [Test]
    public void OneWayPlatformCanBeDroppedThrough()
    {
        var box = new Aabb(50, 18, 12, 14); // standing on it (bottom = 32)
        var c = TileCollider.Move(ref box, new Vector2(0, 10), _map, dropThroughOneWay: true);
        Assert.Equal(Contacts.None, c);
        Assert.Near(42, box.Bottom, 0.0001f);
    }

    [Test]
    public void HighSpeedDoesNotTunnelThroughThinWalls()
    {
        var map = T.Map("..#.....", "########");
        var box = new Aabb(2, 2, 12, 14);
        // 100 px in a single call would skip clean over the 16 px wall without sub-stepping.
        var c = TileCollider.Move(ref box, new Vector2(100, 0), map);
        Assert.True(c.HasFlag(Contacts.Right));
        Assert.Near(32, box.Right, 0.0001f);
    }

    [Test]
    public void HighSpeedFallDoesNotTunnelThroughFloor()
    {
        var box = new Aabb(20, 0, 12, 14);
        var c = TileCollider.Move(ref box, new Vector2(0, 500), _map);
        Assert.True(c.HasFlag(Contacts.Ground));
        Assert.Near(80, box.Bottom, 0.0001f);
    }

    [Test]
    public void FloorProbeDetectsLedges()
    {
        Assert.True(TileCollider.HasFloorAt(_map, 40, 80));
        Assert.False(TileCollider.HasFloorAt(_map, 40, 60), "nothing directly under y=60 in row 3");
        Assert.True(TileCollider.HasFloorAt(_map, 50, 32), "one-way platforms count as floor");
    }
}
