using Platformer.Core.Physics;
using Platformer.Core.World;

namespace Platformer.Tests;

public sealed class TileMapTests
{
    [Test]
    public void ParsesTilesAndEntities()
    {
        var level = T.Level(
            "..o..F..",
            ".P.-.E.G",
            "####^###");
        Assert.Equal(8, level.Map.Width);
        Assert.Equal(3, level.Map.Height);
        Assert.Equal((1, 1), level.PlayerSpawn);
        Assert.Equal(TileType.OneWay, level.Map[3, 1]);
        Assert.Equal(TileType.Spike, level.Map[4, 2]);
        Assert.Equal(TileType.Solid, level.Map[0, 2]);
        Assert.Equal(TileType.Empty, level.Map[1, 1], "entity tiles are empty space");
        Assert.Equal(2, level.Enemies.Count);
        Assert.Equal(new EnemySpawn(EnemyKind.Flyer, 5, 0), level.Enemies[0]);
        Assert.Equal(new EnemySpawn(EnemyKind.Walker, 5, 1), level.Enemies[1]);
        Assert.Equal((2, 0), level.Coins.Single());
        Assert.Equal((7, 1), level.Goals.Single());
    }

    [Test]
    public void RaggedRowsArePaddedAndBlankEdgeLinesIgnored()
    {
        var level = LevelParser.Parse("ragged", "\n\nPG\n####\n\n");
        Assert.Equal(4, level.Map.Width);
        Assert.Equal(2, level.Map.Height);
        Assert.Equal(TileType.Empty, level.Map[3, 0]);
    }

    [Test]
    public void RejectsBadLevels()
    {
        Assert.Contains("unknown tile", Assert.Throws<FormatException>(() => T.Level("P?G", "###")).Message);
        Assert.Contains("no player", Assert.Throws<FormatException>(() => T.Level("..G", "###")).Message);
        Assert.Contains("more than one", Assert.Throws<FormatException>(() => T.Level("PPG", "###")).Message);
        Assert.Contains("no goal", Assert.Throws<FormatException>(() => T.Level("P..", "###")).Message);
        Assert.Throws<FormatException>(() => LevelParser.Parse("empty", "  \n "));
    }

    [Test]
    public void OutOfBoundsSidesAreWallsButTopAndBottomAreOpen()
    {
        var map = T.Map("...", "###");
        Assert.True(map.IsSolid(-1, 0));
        Assert.True(map.IsSolid(3, 1));
        Assert.Equal(TileType.Empty, map[1, -1]);
        Assert.Equal(TileType.Empty, map[1, 5]);
        Assert.Throws<ArgumentOutOfRangeException>(() => map[5, 5] = TileType.Solid);
    }

    [Test]
    public void WorldToTileUsesFloorDivision()
    {
        var map = T.Map("...");
        Assert.Equal(0, map.ToTile(0));
        Assert.Equal(0, map.ToTile(15.99f));
        Assert.Equal(1, map.ToTile(16));
        Assert.Equal(-1, map.ToTile(-0.5f));
    }

    [Test]
    public void OverlapRangeExcludesTilesOnlyTouchedAtTheEdge()
    {
        var map = T.Map("....", "....");
        // A box from x=16 to x=32 exactly covers tile column 1 and only touches column 2.
        var (x0, y0, x1, y1) = map.TilesOverlapping(new Aabb(16, 0, 16, 16));
        Assert.Equal((1, 0, 1, 0), (x0, y0, x1, y1));
    }

    [Test]
    public void AabbTouchingIsNotIntersecting()
    {
        var a = new Aabb(0, 0, 10, 10);
        Assert.False(a.Intersects(new Aabb(10, 0, 10, 10)));
        Assert.False(a.Intersects(new Aabb(0, 10, 10, 10)));
        Assert.True(a.Intersects(new Aabb(9.9f, 9.9f, 10, 10)));
    }

    [Test]
    public void BuiltInLevelsAreWellFormed()
    {
        Assert.Equal(2, Levels.All.Count);
        foreach (var level in Levels.All)
        {
            var (px, py) = level.PlayerSpawn;
            Assert.True(level.Map.IsSolid(px, py + 1) || level.Map[px, py + 1] == TileType.OneWay,
                $"{level.Name}: player must start standing on something");
            Assert.True(level.Coins.Count > 0, $"{level.Name}: has coins");
            Assert.True(level.Enemies.Count > 0, $"{level.Name}: has enemies");
            foreach (var (gx, gy) in level.Goals)
                Assert.Equal(TileType.Empty, level.Map[gx, gy]);
        }
    }
}
