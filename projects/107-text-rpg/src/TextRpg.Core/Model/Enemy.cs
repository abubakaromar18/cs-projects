namespace TextRpg.Core.Model;

/// <summary>Immutable enemy template, looked up by id like items.</summary>
public sealed record EnemyTemplate(
    string Id, string Name, Stats Stats, int XpReward, int GoldReward, string? LootId, bool IsBoss = false);

/// <summary>A live enemy instance in a fight, with its own mutable HP.</summary>
public sealed class Enemy
{
    public Enemy(EnemyTemplate template)
    {
        Template = template;
        Hp = template.Stats.MaxHp;
    }

    public EnemyTemplate Template { get; }
    public string Name => Template.Name;
    public Stats Stats => Template.Stats;
    public int Hp { get; private set; }
    public bool IsAlive => Hp > 0;

    public void TakeDamage(int amount) => Hp = Math.Max(0, Hp - Math.Max(0, amount));
}

public static class EnemyCatalog
{
    private static readonly Dictionary<string, EnemyTemplate> Enemies = new EnemyTemplate[]
    {
        new("rat",      "Giant Rat",       new Stats(10, 4, 0),  XpReward: 12,  GoldReward: 2,  LootId: null),
        new("goblin",   "Goblin",          new Stats(18, 6, 1),  XpReward: 25,  GoldReward: 8,  LootId: "small-potion"),
        new("skeleton", "Skeleton Knight", new Stats(30, 9, 3),  XpReward: 60,  GoldReward: 15, LootId: "tower-key"),
        new("wraith",   "Wraith",          new Stats(40, 12, 4), XpReward: 90,  GoldReward: 25, LootId: "large-potion"),
        new("dragon",   "Ember Dragon",    new Stats(70, 14, 6), XpReward: 300, GoldReward: 200, LootId: null, IsBoss: true),
    }.ToDictionary(e => e.Id, StringComparer.OrdinalIgnoreCase);

    public static EnemyTemplate Get(string id) =>
        Enemies.TryGetValue(id, out var e) ? e : throw new KeyNotFoundException($"Unknown enemy id '{id}'.");
}
