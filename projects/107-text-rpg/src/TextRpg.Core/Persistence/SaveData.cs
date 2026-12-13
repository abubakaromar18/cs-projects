namespace TextRpg.Core.Persistence;

/// <summary>
/// Plain data-transfer object written to disk as JSON. It deliberately contains only
/// primitives and ids (never object references), so the format is stable, human-readable
/// and independent of the in-memory class layout. <see cref="Version"/> allows migrations.
/// </summary>
public sealed record SaveData
{
    public const int CurrentVersion = 1;

    public int Version { get; init; } = CurrentVersion;
    public DateTime SavedAtUtc { get; init; }

    public required string PlayerName { get; init; }
    public int MaxHp { get; init; }
    public int Attack { get; init; }
    public int Defense { get; init; }
    public int Hp { get; init; }
    public int Level { get; init; }
    public int Xp { get; init; }
    public int Gold { get; init; }
    public string? Weapon { get; init; }
    public string? Armor { get; init; }
    public Dictionary<string, int> Inventory { get; init; } = new();

    public required string CurrentRoom { get; init; }
    public string? PreviousRoom { get; init; }
    public int Turns { get; init; }
    public List<string> DefeatedRooms { get; init; } = new();
    public Dictionary<string, List<string>> RoomItems { get; init; } = new();
    public List<string> UnlockedExits { get; init; } = new();
}
