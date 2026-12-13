using System.Text.Json;
using System.Text.RegularExpressions;
using TextRpg.Core.Engine;
using TextRpg.Core.Model;
using TextRpg.Core.World;

namespace TextRpg.Core.Persistence;

/// <summary>Raised when a save file is missing, malformed or refers to things that don't exist.</summary>
public sealed class SaveException(string message, Exception? inner = null) : Exception(message, inner);

/// <summary>
/// Converts between <see cref="GameState"/> and JSON save files (serialization), and
/// manages named save slots in a directory. Loading validates every id against the
/// catalogs, so a hand-edited or corrupted file fails with a clear message instead of
/// crashing the game later.
/// </summary>
public sealed partial class SaveManager
{
    private static readonly JsonSerializerOptions Options = new()
    {
        WriteIndented = true,
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
    };

    public SaveManager(string directory) => Directory = directory;

    public string Directory { get; }

    [GeneratedRegex("^[A-Za-z0-9_-]{1,32}$")]
    private static partial Regex SlotPattern();

    /// <summary>Maps a slot name to a file path, rejecting anything that could escape the save directory.</summary>
    public string PathFor(string slot)
    {
        if (!SlotPattern().IsMatch(slot))
            throw new SaveException("Slot names may use letters, digits, '-' and '_' (max 32 characters).");
        return Path.Combine(Directory, slot + ".save.json");
    }

    public void Save(GameState state, string slot)
    {
        var path = PathFor(slot);
        System.IO.Directory.CreateDirectory(Directory);
        // Write to a temp file then move, so a crash mid-write never corrupts an existing save.
        var tmp = path + ".tmp";
        File.WriteAllText(tmp, Serialize(state));
        File.Move(tmp, path, overwrite: true);
    }

    public GameState Load(string slot, GameWorld world)
    {
        var path = PathFor(slot);
        if (!File.Exists(path)) throw new SaveException($"No save named '{slot}'.");
        return Deserialize(File.ReadAllText(path), world);
    }

    public IEnumerable<string> ListSlots() =>
        System.IO.Directory.Exists(Directory)
            ? System.IO.Directory.GetFiles(Directory, "*.save.json")
                .Select(f => Path.GetFileName(f)[..^".save.json".Length])
                .Order()
            : Enumerable.Empty<string>();

    public static string Serialize(GameState s)
    {
        var p = s.Player;
        var data = new SaveData
        {
            SavedAtUtc = DateTime.UtcNow,
            PlayerName = p.Name,
            MaxHp = p.BaseStats.MaxHp,
            Attack = p.BaseStats.Attack,
            Defense = p.BaseStats.Defense,
            Hp = p.Hp,
            Level = p.Level,
            Xp = p.Xp,
            Gold = p.Gold,
            Weapon = p.Weapon?.Id,
            Armor = p.Armor?.Id,
            Inventory = p.Inventory.ToDictionary(),
            CurrentRoom = s.CurrentRoomId,
            PreviousRoom = s.PreviousRoomId,
            Turns = s.Turns,
            DefeatedRooms = s.DefeatedRooms.Order().ToList(),
            RoomItems = s.RoomItems.Where(kv => kv.Value.Count > 0)
                                   .ToDictionary(kv => kv.Key, kv => kv.Value.ToList()),
            UnlockedExits = s.UnlockedExits.Order().ToList(),
        };
        return JsonSerializer.Serialize(data, Options);
    }

    public static GameState Deserialize(string json, GameWorld world)
    {
        SaveData? data;
        try
        {
            data = JsonSerializer.Deserialize<SaveData>(json, Options);
        }
        catch (JsonException ex)
        {
            throw new SaveException("Save file is not valid JSON.", ex);
        }
        if (data is null) throw new SaveException("Save file is empty.");
        if (data.Version != SaveData.CurrentVersion)
            throw new SaveException($"Unsupported save version {data.Version} (expected {SaveData.CurrentVersion}).");

        RequireRoom(world, data.CurrentRoom);
        if (data.PreviousRoom is not null) RequireRoom(world, data.PreviousRoom);
        if (data.Level is < 1 or > Player.MaxLevel) throw new SaveException($"Invalid level {data.Level}.");
        if (data.MaxHp <= 0) throw new SaveException("Invalid max HP.");

        var player = new Player(data.PlayerName, new Stats(data.MaxHp, data.Attack, data.Defense));
        foreach (var (id, count) in data.Inventory)
        {
            RequireItem(id);
            if (count <= 0 || !player.Inventory.Add(id, count))
                throw new SaveException($"Invalid inventory entry '{id}' x{count}.");
        }
        player.Restore(
            new Stats(data.MaxHp, data.Attack, data.Defense), data.Hp, data.Level, data.Xp, data.Gold,
            OptionalEquip(data.Weapon, ItemKind.Weapon), OptionalEquip(data.Armor, ItemKind.Armor));

        var state = new GameState(player, world)
        {
            CurrentRoomId = data.CurrentRoom,
            PreviousRoomId = data.PreviousRoom,
            Turns = data.Turns,
        };

        foreach (var room in data.DefeatedRooms)
        {
            RequireRoom(world, room);
            state.DefeatedRooms.Add(room);
        }
        // Replace the default floor items with what the save says (empty rooms are omitted).
        foreach (var list in state.RoomItems.Values) list.Clear();
        foreach (var (room, items) in data.RoomItems)
        {
            RequireRoom(world, room);
            items.ForEach(RequireItem);
            state.RoomItems[room].AddRange(items);
        }
        foreach (var exit in data.UnlockedExits) state.UnlockedExits.Add(exit);

        if (!player.IsAlive) state.Status = GameStatus.Lost;
        return state;
    }

    private static Item? OptionalEquip(string? id, ItemKind kind)
    {
        if (id is null) return null;
        RequireItem(id);
        var item = ItemCatalog.Get(id);
        if (item.Kind != kind) throw new SaveException($"'{id}' cannot be equipped as {kind}.");
        return item;
    }

    private static void RequireRoom(GameWorld world, string id)
    {
        if (!world.Contains(id)) throw new SaveException($"Save refers to unknown room '{id}'.");
    }

    private static void RequireItem(string id)
    {
        if (!ItemCatalog.TryGet(id, out _)) throw new SaveException($"Save refers to unknown item '{id}'.");
    }
}
