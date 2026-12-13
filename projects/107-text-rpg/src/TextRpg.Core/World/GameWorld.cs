namespace TextRpg.Core.World;

/// <summary>A map: a set of rooms plus a starting point.</summary>
public sealed class GameWorld
{
    private readonly Dictionary<string, Room> _rooms;

    public GameWorld(IEnumerable<Room> rooms, string startRoomId)
    {
        _rooms = rooms.ToDictionary(r => r.Id);
        if (!_rooms.ContainsKey(startRoomId))
            throw new ArgumentException($"Start room '{startRoomId}' is not in the world.");
        StartRoomId = startRoomId;
        Validate();
    }

    public string StartRoomId { get; }
    public IEnumerable<Room> Rooms => _rooms.Values;
    public Room this[string id] => _rooms[id];
    public bool Contains(string id) => _rooms.ContainsKey(id);

    /// <summary>Fails fast if any exit points at a room that doesn't exist.</summary>
    private void Validate()
    {
        foreach (var room in _rooms.Values)
        foreach (var (dir, target) in room.Exits)
            if (!_rooms.ContainsKey(target))
                throw new InvalidOperationException($"Room '{room.Id}' exit '{dir}' leads to unknown room '{target}'.");
    }

    /// <summary>
    /// Breadth-first search over exits (ignoring locks): every room reachable from the start.
    /// Used by tests to prove the map has no orphaned rooms.
    /// </summary>
    public HashSet<string> ReachableFrom(string startId)
    {
        var seen = new HashSet<string> { startId };
        var queue = new Queue<string>();
        queue.Enqueue(startId);
        while (queue.Count > 0)
            foreach (var next in _rooms[queue.Dequeue()].Exits.Values)
                if (seen.Add(next)) queue.Enqueue(next);
        return seen;
    }

    /// <summary>The built-in adventure: a village, a haunted road and a dragon's tower.</summary>
    public static GameWorld CreateDefault()
    {
        static Dictionary<string, string> Exits(params (string Dir, string To)[] e) =>
            e.ToDictionary(x => x.Dir, x => x.To);

        var rooms = new[]
        {
            new Room("village", "Millbrook Village",
                "Smoke curls from chimneys. The villagers whisper about a dragon in the old tower to the north.",
                Exits(("north", "forest")),
                StartingItems: new[] { "rusty-sword", "small-potion" }),

            new Room("forest", "Darkwood Forest",
                "Twisted trees block out the sun. Something skitters in the undergrowth.",
                Exits(("south", "village"), ("north", "crossroads"), ("east", "cave")),
                EnemyId: "rat",
                StartingItems: new[] { "leather-armor" }),

            new Room("cave", "Goblin Cave",
                "A damp cave littered with bones and stolen trinkets.",
                Exits(("west", "forest")),
                EnemyId: "goblin",
                StartingItems: new[] { "iron-sword" }),

            new Room("crossroads", "Weathered Crossroads",
                "A broken signpost points in three directions.",
                Exits(("south", "forest"), ("north", "graveyard"), ("east", "ruins")),
                EnemyId: "goblin"),

            new Room("ruins", "Collapsed Chapel",
                "Rubble and shattered stained glass. A glint of metal beneath a fallen pew.",
                Exits(("west", "crossroads")),
                EnemyId: "rat",
                StartingItems: new[] { "chainmail", "small-potion" }),

            new Room("graveyard", "Silent Graveyard",
                "Headstones lean at odd angles. An armored figure stands guard among them.",
                Exits(("south", "crossroads"), ("north", "tower-gate")),
                EnemyId: "skeleton"),

            new Room("tower-gate", "Tower Gate",
                "A black tower looms overhead. Its iron door is locked. A cold presence drifts nearby.",
                Exits(("south", "graveyard"), ("north", "tower-top")),
                EnemyId: "wraith",
                StartingItems: new[] { "dragonbane" },
                LockedExits: new Dictionary<string, string> { ["north"] = "tower-key" }),

            new Room("tower-top", "Tower Summit",
                "Wind howls across the summit. Coiled around the spire, the Ember Dragon opens one burning eye.",
                Exits(("south", "tower-gate")),
                EnemyId: "dragon"),
        };
        return new GameWorld(rooms, "village");
    }
}
