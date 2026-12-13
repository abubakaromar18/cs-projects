namespace TextRpg.Core.Engine;

/// <summary>
/// Abstraction over randomness. The game never calls <see cref="Random"/> directly,
/// so tests can inject a scripted sequence and get fully deterministic fights
/// (dependency injection for testability).
/// </summary>
public interface IRandom
{
    /// <summary>Returns an int in [minInclusive, maxExclusive).</summary>
    int Next(int minInclusive, int maxExclusive);

    /// <summary>Returns a double in [0, 1).</summary>
    double NextDouble();
}

/// <summary>Production RNG. A fixed seed gives a reproducible playthrough.</summary>
public sealed class SystemRandom : IRandom
{
    private readonly Random _random;
    public SystemRandom(int? seed = null) => _random = seed is { } s ? new Random(s) : new Random();
    public int Next(int minInclusive, int maxExclusive) => _random.Next(minInclusive, maxExclusive);
    public double NextDouble() => _random.NextDouble();
}
