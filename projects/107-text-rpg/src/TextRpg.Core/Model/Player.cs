namespace TextRpg.Core.Model;

/// <summary>
/// The player character: base stats, level/XP progression, equipment and inventory.
/// Effective stats are always derived (base + equipment), never stored, so they can't drift.
/// </summary>
public sealed class Player
{
    public const int MaxLevel = 10;

    public Player(string name, Stats baseStats, int inventoryCapacity = 8)
    {
        Name = string.IsNullOrWhiteSpace(name) ? "Hero" : name.Trim();
        BaseStats = baseStats;
        Hp = baseStats.MaxHp;
        Inventory = new Inventory(inventoryCapacity);
    }

    public static Player CreateNew(string name) => new(name, new Stats(MaxHp: 30, Attack: 4, Defense: 1));

    public string Name { get; }
    public Stats BaseStats { get; private set; }
    public int Hp { get; private set; }
    public int Level { get; private set; } = 1;
    public int Xp { get; private set; }
    public int Gold { get; private set; }
    public Inventory Inventory { get; }
    public Item? Weapon { get; private set; }
    public Item? Armor { get; private set; }

    public Stats EffectiveStats =>
        BaseStats + (Weapon?.Bonus ?? Stats.Zero) + (Armor?.Bonus ?? Stats.Zero);

    public bool IsAlive => Hp > 0;

    /// <summary>XP needed to go from <paramref name="level"/> to the next one. Grows quadratically.</summary>
    public static int XpToNext(int level) => 20 * level * level;

    public void TakeDamage(int amount) => Hp = Math.Max(0, Hp - Math.Max(0, amount));

    /// <summary>Heals up to max HP and returns how much was actually restored.</summary>
    public int Heal(int amount)
    {
        var before = Hp;
        Hp = Math.Min(EffectiveStats.MaxHp, Hp + Math.Max(0, amount));
        return Hp - before;
    }

    public void AddGold(int amount) => Gold += Math.Max(0, amount);

    /// <summary>Adds XP and applies as many level-ups as it pays for. Returns the levels gained.</summary>
    public int GainXp(int amount)
    {
        Xp += Math.Max(0, amount);
        var gained = 0;
        while (Level < MaxLevel && Xp >= XpToNext(Level))
        {
            Xp -= XpToNext(Level);
            Level++;
            gained++;
            BaseStats += new Stats(MaxHp: 8, Attack: 2, Defense: 1);
            Hp = EffectiveStats.MaxHp; // a level-up fully heals
        }
        return gained;
    }

    /// <summary>
    /// Equips an item from the inventory. The previously equipped item in that slot
    /// goes back into the bag. Equipped items do not occupy inventory slots.
    /// </summary>
    public string Equip(Item item)
    {
        if (!item.IsEquippable) return $"You can't equip the {item.Name}.";
        if (!Inventory.Remove(item.Id)) return $"You don't have a {item.Name}.";

        var previous = item.Kind == ItemKind.Weapon ? Weapon : Armor;
        if (previous is not null && !Inventory.Add(previous.Id))
        {
            Inventory.Add(item.Id); // roll back: nowhere to put the old one
            return $"Your bag is too full to swap out the {previous.Name}.";
        }

        if (item.Kind == ItemKind.Weapon) Weapon = item; else Armor = item;
        return previous is null
            ? $"You equip the {item.Name}."
            : $"You equip the {item.Name} and stow the {previous.Name}.";
    }

    /// <summary>Restores state from a save file. Bypasses game rules on purpose.</summary>
    internal void Restore(Stats baseStats, int hp, int level, int xp, int gold, Item? weapon, Item? armor)
    {
        BaseStats = baseStats;
        Level = level;
        Xp = xp;
        Gold = gold;
        Weapon = weapon;
        Armor = armor;
        Hp = Math.Clamp(hp, 0, EffectiveStats.MaxHp);
    }
}
