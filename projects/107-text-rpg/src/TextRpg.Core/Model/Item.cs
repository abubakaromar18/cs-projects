namespace TextRpg.Core.Model;

public enum ItemKind
{
    Weapon,
    Armor,
    Potion,
    Key,
}

/// <summary>
/// An item definition. Items are immutable templates identified by <see cref="Id"/>;
/// inventories and save files store only the id, and look the definition up in
/// <see cref="ItemCatalog"/>. This is the Flyweight pattern: one shared object per kind.
/// </summary>
/// <param name="Power">Attack bonus (weapon), defense bonus (armor) or HP restored (potion).</param>
/// <param name="Value">Gold value, used for the final score.</param>
public sealed record Item(string Id, string Name, ItemKind Kind, int Power, int Value, string Description)
{
    public Stats Bonus => Kind switch
    {
        ItemKind.Weapon => new Stats(0, Power, 0),
        ItemKind.Armor => new Stats(0, 0, Power),
        _ => Stats.Zero,
    };

    public bool IsEquippable => Kind is ItemKind.Weapon or ItemKind.Armor;
}

/// <summary>Registry of every item that exists in the game.</summary>
public static class ItemCatalog
{
    private static readonly Dictionary<string, Item> Items = new Item[]
    {
        new("rusty-sword",   "Rusty Sword",   ItemKind.Weapon, 2,  5,  "Pitted, but still pointy."),
        new("iron-sword",    "Iron Sword",    ItemKind.Weapon, 5,  25, "A well-balanced blade."),
        new("dragonbane",    "Dragonbane",    ItemKind.Weapon, 9,  80, "Runes along the fuller glow faintly red."),
        new("leather-armor", "Leather Armor", ItemKind.Armor,  2,  10, "Stiff boiled leather."),
        new("chainmail",     "Chainmail",     ItemKind.Armor,  4,  40, "Heavy, noisy, effective."),
        new("small-potion",  "Small Potion",  ItemKind.Potion, 15, 5,  "Restores 15 HP."),
        new("large-potion",  "Large Potion",  ItemKind.Potion, 40, 15, "Restores 40 HP."),
        new("tower-key",     "Tower Key",     ItemKind.Key,    0,  0,  "A heavy iron key stamped with a tower."),
    }.ToDictionary(i => i.Id, StringComparer.OrdinalIgnoreCase);

    public static IEnumerable<Item> All => Items.Values;

    public static Item Get(string id) =>
        Items.TryGetValue(id, out var item)
            ? item
            : throw new KeyNotFoundException($"Unknown item id '{id}'.");

    public static bool TryGet(string id, out Item item) => Items.TryGetValue(id, out item!);
}
