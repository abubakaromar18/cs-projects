namespace TextRpg.Core.Model;

/// <summary>
/// Immutable bundle of combat statistics. Being a value type (record struct),
/// stats can be combined with <c>+</c> without any aliasing surprises.
/// </summary>
public readonly record struct Stats(int MaxHp, int Attack, int Defense)
{
    public static Stats Zero => new(0, 0, 0);

    public static Stats operator +(Stats a, Stats b) =>
        new(a.MaxHp + b.MaxHp, a.Attack + b.Attack, a.Defense + b.Defense);

    public override string ToString() => $"HP {MaxHp} / ATK {Attack} / DEF {Defense}";
}
