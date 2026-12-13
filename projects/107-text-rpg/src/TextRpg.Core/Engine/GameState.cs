using TextRpg.Core.Model;
using TextRpg.Core.World;

namespace TextRpg.Core.Engine;

public enum GameStatus
{
    Playing,
    Won,
    Lost,
}

/// <summary>
/// Everything that changes during one playthrough. The <see cref="GameWorld"/> is the
/// immutable map; this is the per-save "diff" on top of it. Keeping the two apart is what
/// makes save files small: they store only this object.
/// </summary>
public sealed class GameState
{
    public GameState(Player player, GameWorld world)
    {
        Player = player;
        World = world;
        CurrentRoomId = world.StartRoomId;
        foreach (var room in world.Rooms)
            RoomItems[room.Id] = new List<string>(room.Items);
    }

    public Player Player { get; }
    public GameWorld World { get; }
    public string CurrentRoomId { get; set; }
    public string? PreviousRoomId { get; set; }
    public int Turns { get; set; }
    public GameStatus Status { get; set; } = GameStatus.Playing;

    /// <summary>Rooms whose enemy has been defeated (enemies don't respawn).</summary>
    public HashSet<string> DefeatedRooms { get; } = new();

    /// <summary>Items currently lying in each room (starting items, minus taken, plus dropped/loot).</summary>
    public Dictionary<string, List<string>> RoomItems { get; } = new();

    /// <summary>Locked exits that have been opened, stored as "roomId:direction".</summary>
    public HashSet<string> UnlockedExits { get; } = new();

    /// <summary>The enemy currently being fought, or null when not in combat.</summary>
    public Enemy? CurrentEnemy { get; set; }

    public bool InCombat => CurrentEnemy is { IsAlive: true };
    public Room CurrentRoom => World[CurrentRoomId];

    public List<string> ItemsHere => RoomItems[CurrentRoomId];

    /// <summary>Final score: gold + value of carried and equipped gear + 50 per level.</summary>
    public int Score =>
        Player.Gold + Player.Inventory.TotalValue +
        (Player.Weapon?.Value ?? 0) + (Player.Armor?.Value ?? 0) + Player.Level * 50;
}
