using TextRpg.Core.Model;

namespace TextRpg.Core.Engine;

/// <summary>
/// Pure combat formulas. Kept separate from the game loop so the maths can be
/// unit-tested and tuned in one place.
/// </summary>
public static class Combat
{
    public const double CritChance = 0.10;
    public const double FleeChance = 0.50;

    /// <summary>
    /// Damage = attack − defense, plus a variance of −1, 0 or +1, never below 1,
    /// doubled on a critical hit. The minimum of 1 guarantees every fight ends.
    /// </summary>
    public static (int Damage, bool Crit) RollDamage(int attack, int defense, IRandom rng)
    {
        var variance = rng.Next(-1, 2);
        var damage = Math.Max(1, attack - defense + variance);
        var crit = rng.NextDouble() < CritChance;
        return (crit ? damage * 2 : damage, crit);
    }

    public static bool TryFlee(IRandom rng) => rng.NextDouble() < FleeChance;

    /// <summary>Player strikes the enemy. Returns a line of narration.</summary>
    public static string PlayerAttacks(Player player, Enemy enemy, IRandom rng)
    {
        var (dmg, crit) = RollDamage(player.EffectiveStats.Attack, enemy.Stats.Defense, rng);
        enemy.TakeDamage(dmg);
        var verb = crit ? "land a CRITICAL hit on" : "hit";
        return $"You {verb} the {enemy.Name} for {dmg} damage. ({enemy.Name}: {enemy.Hp}/{enemy.Stats.MaxHp} HP)";
    }

    /// <summary>Enemy strikes the player. Returns a line of narration.</summary>
    public static string EnemyAttacks(Enemy enemy, Player player, IRandom rng)
    {
        var (dmg, crit) = RollDamage(enemy.Stats.Attack, player.EffectiveStats.Defense, rng);
        player.TakeDamage(dmg);
        var verb = crit ? "CRITICALLY hits" : "hits";
        return $"The {enemy.Name} {verb} you for {dmg} damage. (You: {player.Hp}/{player.EffectiveStats.MaxHp} HP)";
    }
}
