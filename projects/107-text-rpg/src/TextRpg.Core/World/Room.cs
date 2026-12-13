namespace TextRpg.Core.World;

/// <summary>
/// Static description of a location. Rooms form a directed graph through <see cref="Exits"/>
/// (direction → room id). Mutable per-playthrough data (items on the floor, whether the
/// enemy was beaten) lives in <see cref="Engine.GameState"/>, so the map itself is shared and immutable.
/// </summary>
public sealed record Room(
    string Id,
    string Name,
    string Description,
    IReadOnlyDictionary<string, string> Exits,
    string? EnemyId = null,
    IReadOnlyList<string>? StartingItems = null,
    IReadOnlyDictionary<string, string>? LockedExits = null)
{
    public IReadOnlyList<string> Items => StartingItems ?? Array.Empty<string>();

    /// <summary>Direction → id of the key item required to pass.</summary>
    public IReadOnlyDictionary<string, string> Locks =>
        LockedExits ?? new Dictionary<string, string>();
}
