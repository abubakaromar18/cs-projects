using TextRpg.Core.Model;

namespace TextRpg.Tests;

public class StatsTests
{
    [Test]
    public void Addition_IsComponentWise() =>
        Assert.Equal(new Stats(11, 22, 33), new Stats(1, 2, 3) + new Stats(10, 20, 30));

    [Test]
    public void ItemBonus_DependsOnKind()
    {
        Assert.Equal(new Stats(0, 5, 0), ItemCatalog.Get("iron-sword").Bonus);
        Assert.Equal(new Stats(0, 0, 4), ItemCatalog.Get("chainmail").Bonus);
        Assert.Equal(Stats.Zero, ItemCatalog.Get("small-potion").Bonus);
    }
}

public class InventoryTests
{
    [Test]
    public void Add_StacksDuplicatesInOneSlot()
    {
        var inv = new Inventory(2);
        Assert.True(inv.Add("small-potion"));
        Assert.True(inv.Add("small-potion", 2));
        Assert.Equal(3, inv.CountOf("small-potion"));
        Assert.Equal(1, inv.SlotsUsed);
    }

    [Test]
    public void Add_FailsWhenNoFreeSlotForNewKind()
    {
        var inv = new Inventory(1);
        Assert.True(inv.Add("rusty-sword"));
        Assert.False(inv.Add("chainmail"));
        Assert.False(inv.Contains("chainmail"));
        Assert.True(inv.Add("rusty-sword"), "existing stack still grows when full");
    }

    [Test]
    public void Remove_DecrementsThenFreesSlot()
    {
        var inv = new Inventory();
        inv.Add("small-potion", 2);
        Assert.True(inv.Remove("small-potion"));
        Assert.Equal(1, inv.SlotsUsed);
        Assert.True(inv.Remove("SMALL-POTION"), "ids are case-insensitive");
        Assert.True(inv.IsEmpty);
        Assert.False(inv.Remove("small-potion"));
    }

    [Test]
    public void Add_UnknownId_Throws() =>
        Assert.Throws<KeyNotFoundException>(() => new Inventory().Add("excalibur"));

    [Test]
    public void Find_MatchesExactThenUniquePartialName()
    {
        var inv = new Inventory();
        inv.Add("small-potion");
        inv.Add("large-potion");
        inv.Add("iron-sword");
        Assert.Equal("iron-sword", inv.Find("iron")?.Id);
        Assert.Equal("large-potion", inv.Find("Large Potion")?.Id);
        Assert.Equal("small-potion", inv.Find("small-potion")?.Id);
        Assert.Null(inv.Find("potion")); // ambiguous
        Assert.Null(inv.Find("axe"));
    }

    [Test]
    public void Stacks_PreserveInsertionOrder()
    {
        var inv = new Inventory();
        inv.Add("tower-key");
        inv.Add("rusty-sword");
        inv.Add("tower-key");
        Assert.Equal("tower-key,rusty-sword", string.Join(",", inv.Stacks.Select(s => s.Item.Id)));
    }
}

public class PlayerTests
{
    [Test]
    public void NewPlayer_StartsAtFullHealth()
    {
        var p = Player.CreateNew("  Ada  ");
        Assert.Equal("Ada", p.Name);
        Assert.Equal(p.EffectiveStats.MaxHp, p.Hp);
        Assert.Equal(1, p.Level);
    }

    [Test]
    public void BlankName_DefaultsToHero() => Assert.Equal("Hero", Player.CreateNew(" ").Name);

    [Test]
    public void Damage_AndHeal_AreClamped()
    {
        var p = Player.CreateNew("A");
        p.TakeDamage(1000);
        Assert.Equal(0, p.Hp);
        Assert.False(p.IsAlive);
        Assert.Equal(p.EffectiveStats.MaxHp, p.Heal(1000));
        Assert.Equal(0, p.Heal(5));
    }

    [Test]
    public void GainXp_LevelsUpAndCarriesRemainder()
    {
        var p = Player.CreateNew("A");
        p.TakeDamage(10);
        var levels = p.GainXp(Player.XpToNext(1) + 5);
        Assert.Equal(1, levels);
        Assert.Equal(2, p.Level);
        Assert.Equal(5, p.Xp);
        Assert.Equal(new Stats(38, 6, 2), p.BaseStats);
        Assert.Equal(38, p.Hp, "level-up fully heals");
    }

    [Test]
    public void GainXp_CanGainSeveralLevelsAtOnce()
    {
        var p = Player.CreateNew("A");
        Assert.Equal(3, p.GainXp(Player.XpToNext(1) + Player.XpToNext(2) + Player.XpToNext(3)));
        Assert.Equal(4, p.Level);
    }

    [Test]
    public void GainXp_StopsAtMaxLevel()
    {
        var p = Player.CreateNew("A");
        p.GainXp(1_000_000);
        Assert.Equal(Player.MaxLevel, p.Level);
    }

    [Test]
    public void Equip_AppliesBonusAndSwapsPreviousIntoBag()
    {
        var p = Player.CreateNew("A");
        p.Inventory.Add("rusty-sword");
        p.Inventory.Add("iron-sword");
        p.Equip(ItemCatalog.Get("rusty-sword"));
        Assert.Equal(6, p.EffectiveStats.Attack);
        Assert.False(p.Inventory.Contains("rusty-sword"), "equipped items leave the bag");

        var msg = p.Equip(ItemCatalog.Get("iron-sword"));
        Assert.Contains("stow the Rusty Sword", msg);
        Assert.Equal(9, p.EffectiveStats.Attack);
        Assert.True(p.Inventory.Contains("rusty-sword"));
    }

    [Test]
    public void Equip_RejectsPotionsAndItemsNotHeld()
    {
        var p = Player.CreateNew("A");
        Assert.Contains("can't equip", p.Equip(ItemCatalog.Get("small-potion")));
        Assert.Contains("don't have", p.Equip(ItemCatalog.Get("chainmail")));
        Assert.Null(p.Armor);
    }

    [Test]
    public void Equip_RollsBackWhenBagCannotHoldOldItem()
    {
        var p = new Player("A", new Stats(10, 1, 1), inventoryCapacity: 1);
        p.Inventory.Add("rusty-sword");
        p.Equip(ItemCatalog.Get("rusty-sword"));
        p.Inventory.Add("iron-sword", 2); // bag full (1/1) and the iron stack won't empty
        var msg = p.Equip(ItemCatalog.Get("iron-sword"));
        Assert.Contains("too full", msg);
        Assert.Equal("rusty-sword", p.Weapon?.Id);
        Assert.Equal(2, p.Inventory.CountOf("iron-sword"), "the attempted item is returned");
    }
}
