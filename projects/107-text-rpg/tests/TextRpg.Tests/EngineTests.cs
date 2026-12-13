using TextRpg.Core.Engine;
using TextRpg.Core.Model;
using TextRpg.Core.World;

namespace TextRpg.Tests;

public class CombatTests
{
    [Test]
    public void Damage_IsAttackMinusDefensePlusVariance()
    {
        Assert.Equal((7, false), Combat.RollDamage(10, 3, new ScriptedRandom()));
        Assert.Equal((8, false), Combat.RollDamage(10, 3, new ScriptedRandom().QueueInt(1)));
        Assert.Equal((6, false), Combat.RollDamage(10, 3, new ScriptedRandom().QueueInt(-1)));
    }

    [Test]
    public void Damage_IsNeverBelowOne() =>
        Assert.Equal((1, false), Combat.RollDamage(1, 50, new ScriptedRandom().QueueInt(-1)));

    [Test]
    public void CriticalHit_DoublesDamage() =>
        Assert.Equal((14, true), Combat.RollDamage(10, 3, new ScriptedRandom().QueueDouble(0.01)));

    [Test]
    public void Flee_SucceedsBelowThreshold()
    {
        Assert.True(Combat.TryFlee(new ScriptedRandom().QueueDouble(0.2)));
        Assert.False(Combat.TryFlee(new ScriptedRandom().QueueDouble(0.9)));
    }

    [Test]
    public void SystemRandom_WithSeed_IsReproducible()
    {
        var a = new SystemRandom(42);
        var b = new SystemRandom(42);
        for (var i = 0; i < 20; i++) Assert.Equal(a.Next(0, 100), b.Next(0, 100));
    }
}

public class CommandParserTests
{
    [Test]
    public void Parses_BareDirectionsAndShortcuts()
    {
        Assert.Equal(new Command("go", "north"), CommandParser.Parse("n"));
        Assert.Equal(new Command("go", "west"), CommandParser.Parse("WEST"));
        Assert.Equal(new Command("go", "east"), CommandParser.Parse("go e"));
        Assert.Equal(new Command("inventory", ""), CommandParser.Parse("i"));
        Assert.Equal(new Command("attack", ""), CommandParser.Parse("a"));
    }

    [Test]
    public void Parses_SynonymsAndFillerWords()
    {
        Assert.Equal(new Command("take", "iron sword"), CommandParser.Parse("pick up the iron sword"));
        Assert.Equal(new Command("take", "potion"), CommandParser.Parse("  get   a  potion "));
        Assert.Equal(new Command("use", "large potion"), CommandParser.Parse("drink the large potion"));
        Assert.Equal(new Command("go", "north"), CommandParser.Parse("walk to the north"));
    }

    [Test]
    public void EmptyAndUnknownInput()
    {
        Assert.Equal(new Command("", ""), CommandParser.Parse("   "));
        Assert.Equal(new Command("", ""), CommandParser.Parse(null));
        Assert.Equal("dance", CommandParser.Parse("Dance wildly").Verb);
    }
}

public class WorldTests
{
    [Test]
    public void DefaultWorld_EveryRoomIsReachable()
    {
        var world = GameWorld.CreateDefault();
        var reachable = world.ReachableFrom(world.StartRoomId);
        Assert.Equal(world.Rooms.Count(), reachable.Count);
    }

    [Test]
    public void DefaultWorld_ReferencesOnlyKnownItemsAndEnemies()
    {
        foreach (var room in GameWorld.CreateDefault().Rooms)
        {
            foreach (var item in room.Items) Assert.True(ItemCatalog.TryGet(item, out _), $"{room.Id}: {item}");
            foreach (var key in room.Locks.Values) Assert.Equal(ItemKind.Key, ItemCatalog.Get(key).Kind);
            if (room.EnemyId is not null) Assert.NotNull(EnemyCatalog.Get(room.EnemyId));
        }
    }

    [Test]
    public void DefaultWorld_HasExactlyOneBoss() =>
        Assert.Equal(1, GameWorld.CreateDefault().Rooms
            .Count(r => r.EnemyId is not null && EnemyCatalog.Get(r.EnemyId).IsBoss));

    [Test]
    public void World_RejectsDanglingExits() =>
        Assert.Throws<InvalidOperationException>(() => new GameWorld(
            new[] { new Room("a", "A", "", new Dictionary<string, string> { ["north"] = "nowhere" }) }, "a"));

    [Test]
    public void World_RejectsUnknownStartRoom() =>
        Assert.Throws<ArgumentException>(() => new GameWorld(
            new[] { new Room("a", "A", "", new Dictionary<string, string>()) }, "b"));
}
