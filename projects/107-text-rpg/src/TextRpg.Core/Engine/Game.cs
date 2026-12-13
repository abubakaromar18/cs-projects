using System.Text;
using TextRpg.Core.Model;
using TextRpg.Core.Persistence;
using TextRpg.Core.World;

namespace TextRpg.Core.Engine;

/// <summary>Output of one command: the text to show, and whether the program should exit.</summary>
public readonly record struct CommandResult(string Text, bool ExitRequested = false);

/// <summary>
/// The game engine: a small state machine (exploring ⇄ in combat → won/lost) driven by
/// text commands. It has no Console dependency at all — it takes a string and returns a
/// string — so it can be driven by the CLI, by tests, or by any other front end.
/// </summary>
public sealed class Game
{
    private readonly IRandom _rng;
    private readonly SaveManager _saves;
    private readonly Dictionary<string, Func<Command, string>> _handlers;

    public Game(GameState state, IRandom rng, SaveManager saves)
    {
        State = state;
        _rng = rng;
        _saves = saves;

        // Command dispatch table: verb → handler. Adding a command is one line here.
        _handlers = new()
        {
            ["help"] = _ => HelpText,
            ["look"] = _ => Describe(State.CurrentRoom),
            ["go"] = Go,
            ["take"] = Take,
            ["drop"] = Drop,
            ["inventory"] = _ => InventoryText(),
            ["equip"] = Equip,
            ["use"] = Use,
            ["stats"] = _ => StatsText(),
            ["attack"] = _ => Attack(),
            ["flee"] = _ => Flee(),
            ["save"] = Save,
            ["load"] = Load,
        };
    }

    public static Game NewGame(string playerName, IRandom rng, SaveManager saves, GameWorld? world = null) =>
        new(new GameState(Player.CreateNew(playerName), world ?? GameWorld.CreateDefault()), rng, saves);

    public GameState State { get; private set; }
    private Player Player => State.Player;

    public string Intro() =>
        $"Welcome, {Player.Name}. A dragon has nested atop the old tower north of Millbrook.\n" +
        "Type 'help' for commands.\n\n" + Describe(State.CurrentRoom);

    public const string HelpText =
        """
        Commands:
          look (l)                 describe where you are
          go <dir> / n s e w       move north, south, east or west
          take <item> / take all   pick something up
          drop <item>              drop something
          inventory (i)            list what you carry
          equip <item>             wield a weapon or wear armor
          use <item>               drink a potion
          stats (c)                show your character sheet
          attack (a)               strike the enemy you're fighting
          flee (run)               try to escape a fight (not from bosses)
          save [slot] / load [slot]  save or restore progress (default slot: 'quicksave')
          help, quit
        """;

    /// <summary>Parses and runs one line of player input.</summary>
    public CommandResult Execute(string? input)
    {
        var cmd = CommandParser.Parse(input);
        if (cmd.Verb.Length == 0) return new("");
        if (cmd.Verb == "quit") return new("Farewell, adventurer.", ExitRequested: true);

        if (State.Status != GameStatus.Playing && cmd.Verb is not ("load" or "help" or "stats"))
            return new(State.Status == GameStatus.Won
                ? "Your quest is complete. 'load' a save or 'quit'."
                : "You have fallen. 'load' a save or 'quit'.");

        if (!_handlers.TryGetValue(cmd.Verb, out var handler))
            return new($"I don't understand '{cmd.Verb}'. Type 'help' for commands.");

        if (State.InCombat && cmd.Verb is "go" or "take" or "drop" or "equip" or "save")
            return new($"You can't do that while fighting the {State.CurrentEnemy!.Name}! (attack, flee or use an item)");

        var text = handler(cmd);
        State.Turns++;
        return new(text);
    }

    // ---------------------------------------------------------------- exploration

    private string Describe(Room room)
    {
        var sb = new StringBuilder();
        sb.AppendLine($"== {room.Name} ==");
        sb.AppendLine(room.Description);
        var items = State.RoomItems[room.Id];
        if (items.Count > 0)
            sb.AppendLine("You see: " + string.Join(", ", items.Select(i => ItemCatalog.Get(i).Name)) + ".");
        if (State.InCombat)
            sb.AppendLine($"The {State.CurrentEnemy!.Name} blocks your way! ({State.CurrentEnemy.Hp} HP)");
        var exits = room.Exits.Keys.Select(dir =>
            room.Locks.ContainsKey(dir) && !State.UnlockedExits.Contains($"{room.Id}:{dir}") ? $"{dir} (locked)" : dir);
        sb.Append("Exits: " + string.Join(", ", exits) + ".");
        return sb.ToString();
    }

    private string Go(Command cmd)
    {
        if (!cmd.HasArgument) return "Go where?";
        var room = State.CurrentRoom;
        if (!room.Exits.TryGetValue(cmd.Argument, out var targetId))
            return $"You can't go {cmd.Argument} from here.";

        var unlockNote = "";
        var lockKey = $"{room.Id}:{cmd.Argument}";
        if (room.Locks.TryGetValue(cmd.Argument, out var keyId) && !State.UnlockedExits.Contains(lockKey))
        {
            if (!Player.Inventory.Contains(keyId))
                return $"The way {cmd.Argument} is locked. You'll need a {ItemCatalog.Get(keyId).Name}.";
            State.UnlockedExits.Add(lockKey);
            unlockNote = $"You unlock the way {cmd.Argument} with the {ItemCatalog.Get(keyId).Name}.\n";
        }

        State.PreviousRoomId = State.CurrentRoomId;
        State.CurrentRoomId = targetId;
        return unlockNote + EnterRoom();
    }

    /// <summary>Describes the new room and starts a fight if an undefeated enemy lives here.</summary>
    private string EnterRoom()
    {
        var room = State.CurrentRoom;
        State.CurrentEnemy = null;
        if (room.EnemyId is { } enemyId && !State.DefeatedRooms.Contains(room.Id))
        {
            State.CurrentEnemy = new Enemy(EnemyCatalog.Get(enemyId));
            return Describe(room) + $"\n\nA {State.CurrentEnemy.Name} attacks! ({State.CurrentEnemy.Stats})";
        }
        return Describe(room);
    }

    private string Take(Command cmd)
    {
        if (!cmd.HasArgument) return "Take what?";
        var floor = State.ItemsHere;
        if (floor.Count == 0) return "There's nothing here to take.";

        var targets = cmd.Argument.Equals("all", StringComparison.OrdinalIgnoreCase)
            ? floor.Select(ItemCatalog.Get).ToList()
            : Inventory.FindByName(floor.Select(ItemCatalog.Get), cmd.Argument) is { } one ? new List<Item> { one } : new();
        if (targets.Count == 0) return $"There's no '{cmd.Argument}' here.";

        var lines = new List<string>();
        foreach (var item in targets)
        {
            if (!Player.Inventory.Add(item.Id))
            {
                lines.Add($"Your bag is full; you leave the {item.Name}.");
                continue;
            }
            floor.Remove(item.Id);
            lines.Add($"Taken: {item.Name}.");
        }
        return string.Join('\n', lines);
    }

    private string Drop(Command cmd)
    {
        var item = Player.Inventory.Find(cmd.Argument);
        if (item is null) return cmd.HasArgument ? $"You don't have '{cmd.Argument}'." : "Drop what?";
        Player.Inventory.Remove(item.Id);
        State.ItemsHere.Add(item.Id);
        return $"Dropped: {item.Name}.";
    }

    private string Equip(Command cmd)
    {
        var item = Player.Inventory.Find(cmd.Argument);
        return item is null
            ? (cmd.HasArgument ? $"You don't have '{cmd.Argument}'." : "Equip what?")
            : Player.Equip(item);
    }

    private string Use(Command cmd)
    {
        var item = Player.Inventory.Find(cmd.Argument);
        if (item is null) return cmd.HasArgument ? $"You don't have '{cmd.Argument}'." : "Use what?";
        if (item.Kind != ItemKind.Potion)
            return item.IsEquippable ? $"Try 'equip {item.Name.ToLowerInvariant()}'." : $"You can't use the {item.Name} like that.";

        Player.Inventory.Remove(item.Id);
        var healed = Player.Heal(item.Power);
        var text = $"You drink the {item.Name} and recover {healed} HP. ({Player.Hp}/{Player.EffectiveStats.MaxHp})";
        // Drinking in combat costs your turn: the enemy gets a swing.
        return State.InCombat ? text + "\n" + EnemyTurn() : text;
    }

    // ---------------------------------------------------------------- combat

    private string Attack()
    {
        if (!State.InCombat) return "There's nothing to fight here.";
        var enemy = State.CurrentEnemy!;
        var sb = new StringBuilder(Combat.PlayerAttacks(Player, enemy, _rng));
        if (!enemy.IsAlive) return sb.Append('\n').Append(Victory(enemy)).ToString();
        return sb.Append('\n').Append(EnemyTurn()).ToString();
    }

    private string EnemyTurn()
    {
        var text = Combat.EnemyAttacks(State.CurrentEnemy!, Player, _rng);
        if (Player.IsAlive) return text;
        State.Status = GameStatus.Lost;
        return text + $"\n\n*** You have been slain by the {State.CurrentEnemy!.Name}. ***\nFinal score: {State.Score}. 'load' a save or 'quit'.";
    }

    private string Victory(Enemy enemy)
    {
        State.DefeatedRooms.Add(State.CurrentRoomId);
        State.CurrentEnemy = null;
        var t = enemy.Template;
        var sb = new StringBuilder($"The {enemy.Name} is defeated! +{t.XpReward} XP, +{t.GoldReward} gold.");
        Player.AddGold(t.GoldReward);
        var levels = Player.GainXp(t.XpReward);
        if (levels > 0)
            sb.Append($"\nLEVEL UP! You are now level {Player.Level}. ({Player.EffectiveStats})");
        if (t.LootId is { } loot)
        {
            State.ItemsHere.Add(loot);
            sb.Append($"\nIt dropped a {ItemCatalog.Get(loot).Name}.");
        }
        if (t.IsBoss)
        {
            State.Status = GameStatus.Won;
            sb.Append($"\n\n*** VICTORY! The dragon is slain and Millbrook is saved. ***\nTurns: {State.Turns + 1}. Final score: {State.Score}.");
        }
        return sb.ToString();
    }

    private string Flee()
    {
        if (!State.InCombat) return "You're not fighting anything.";
        var enemy = State.CurrentEnemy!;
        if (enemy.Template.IsBoss) return $"The {enemy.Name} blocks every escape. You must fight!";
        if (State.PreviousRoomId is null || !Combat.TryFlee(_rng))
            return "You fail to escape!\n" + EnemyTurn();

        // Retreat to where we came from. The enemy stays and will be back at full HP.
        (State.CurrentRoomId, State.PreviousRoomId) = (State.PreviousRoomId, State.CurrentRoomId);
        State.CurrentEnemy = null;
        return "You flee!\n\n" + Describe(State.CurrentRoom);
    }

    // ---------------------------------------------------------------- info

    private string InventoryText()
    {
        var sb = new StringBuilder();
        sb.AppendLine($"Weapon: {Player.Weapon?.Name ?? "(bare fists)"}   Armor: {Player.Armor?.Name ?? "(none)"}");
        sb.AppendLine($"Gold: {Player.Gold}   Bag: {Player.Inventory.SlotsUsed}/{Player.Inventory.Capacity} slots");
        if (Player.Inventory.IsEmpty) return sb.Append("Your bag is empty.").ToString();
        foreach (var (item, count) in Player.Inventory.Stacks)
            sb.AppendLine($"  {item.Name,-14} x{count}  {item.Kind,-6}  {item.Description}");
        return sb.ToString().TrimEnd();
    }

    private string StatsText()
    {
        var s = Player.EffectiveStats;
        var xpLine = Player.Level >= Player.MaxLevel ? "MAX" : $"{Player.Xp}/{Player.XpToNext(Player.Level)}";
        return $"""
                {Player.Name} — Level {Player.Level} (XP {xpLine})
                HP  {Player.Hp}/{s.MaxHp}  {HpBar(Player.Hp, s.MaxHp)}
                ATK {s.Attack} (base {Player.BaseStats.Attack})   DEF {s.Defense} (base {Player.BaseStats.Defense})
                Gold {Player.Gold}   Turns {State.Turns}   Score {State.Score}
                """;
    }

    public static string HpBar(int hp, int max, int width = 20)
    {
        var filled = max <= 0 ? 0 : (int)Math.Round((double)hp / max * width);
        return "[" + new string('#', filled) + new string('.', width - filled) + "]";
    }

    // ---------------------------------------------------------------- persistence

    private string Save(Command cmd)
    {
        var slot = cmd.HasArgument ? cmd.Argument : "quicksave";
        try
        {
            _saves.Save(State, slot);
            return $"Game saved to slot '{slot}'.";
        }
        catch (Exception ex) when (ex is SaveException or IOException or UnauthorizedAccessException)
        {
            return "Save failed: " + ex.Message;
        }
    }

    private string Load(Command cmd)
    {
        var slot = cmd.HasArgument ? cmd.Argument : "quicksave";
        try
        {
            State = _saves.Load(slot, State.World);
            return $"Loaded slot '{slot}'.\n\n" + Describe(State.CurrentRoom);
        }
        catch (Exception ex) when (ex is SaveException or IOException or UnauthorizedAccessException)
        {
            var slots = _saves.ListSlots().ToList();
            return "Load failed: " + ex.Message + (slots.Count > 0 ? $" Available: {string.Join(", ", slots)}." : "");
        }
    }
}
