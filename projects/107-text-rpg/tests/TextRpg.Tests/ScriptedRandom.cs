using TextRpg.Core.Engine;

namespace TextRpg.Tests;

/// <summary>
/// Deterministic IRandom for tests. By default every roll is "average": variance 0
/// (Next returns the midpoint of [-1, 2) → 0) and NextDouble returns 0.5 (no crit,
/// flee succeeds only if FleeChance &gt; 0.5). Individual values can be queued.
/// </summary>
public sealed class ScriptedRandom : IRandom
{
    private readonly Queue<int> _ints = new();
    private readonly Queue<double> _doubles = new();

    public double DefaultDouble { get; set; } = 0.5;

    public ScriptedRandom QueueInt(params int[] values) { foreach (var v in values) _ints.Enqueue(v); return this; }
    public ScriptedRandom QueueDouble(params double[] values) { foreach (var v in values) _doubles.Enqueue(v); return this; }

    public int Next(int minInclusive, int maxExclusive)
    {
        var v = _ints.Count > 0 ? _ints.Dequeue() : 0;
        return Math.Clamp(v, minInclusive, maxExclusive - 1);
    }

    public double NextDouble() => _doubles.Count > 0 ? _doubles.Dequeue() : DefaultDouble;
}

/// <summary>Creates a unique temp directory for save tests and deletes it afterwards.</summary>
public abstract class TempDirTest : IDisposable
{
    protected TempDirTest()
    {
        TempDir = Path.Combine(Path.GetTempPath(), "textrpg-tests-" + Guid.NewGuid().ToString("N"));
    }

    protected string TempDir { get; }

    public void Dispose()
    {
        if (Directory.Exists(TempDir)) Directory.Delete(TempDir, recursive: true);
        GC.SuppressFinalize(this);
    }
}
