using TextRpg.Core.Engine;
using TextRpg.Core.Model;
using TextRpg.Core.Persistence;

namespace TextRpg.Tests;

/// <summary>Integration tests that drive the engine through text commands, exactly like a player.</summary>
public class GameTests : TempDirTest
{
    private readonly ScriptedRandom _rng = new();
    private readonly Game _game;

    public GameTests() => _game = Game.NewGame("Tester", _rng, new SaveManager(TempDir));

    private string Run(string input) => _game.Execute(input).Text;

    private void FightToTheEnd()
    {
        for (var i = 0; i < 50 && _game.State.InCombat; i++) Run("attack");
    }

    [Test]
    public void Intro_DescribesStartingRoom()
    {
        var intro = _game.Intro();
        Assert.Contains("Welcome, Tester", intro);
        Assert.Contains("Millbrook Village", intro);
        Assert.Contains("Exits: north.", intro);
    }

    [Test]
    public void Take_And_Equip_FromStartingRoom()
    {
        Assert.Contains("Taken: Rusty Sword.\nTaken: Small Potion.", Run("take all"));
        Assert.Contains("You equip the Rusty Sword.", Run("equip sword"));
        Assert.Equal(6, _game.State.Player.EffectiveStats.Attack);
        Assert.Contains("Weapon: Rusty Sword", Run("i"));
    }

    [Test]
    public void UnknownCommand_IsReportedHelpfully() =>
        Assert.Contains("I don't understand 'xyzzy'", Run("xyzzy"));

    [Test]
    public void Moving_IntoEnemyRoom_StartsCombat_AndBlocksMovement()
    {
        Assert.Contains("A Giant Rat attacks!", Run("north"));
        Assert.True(_game.State.InCombat);
        Assert.Contains("can't do that while fighting", Run("south"));
        Assert.Equal("forest", _game.State.CurrentRoomId);
    }

    [Test]
    public void DefeatingEnemy_GrantsXpGoldAndClearsRoom()
    {
        Run("take all"); Run("equip rusty sword");
        Run("n");
        FightToTheEnd();
        var p = _game.State.Player;
        Assert.Equal(12, p.Xp);
        Assert.Equal(2, p.Gold);
        Assert.Equal(27, p.Hp); // rat hits once for 4 - 1 = 3
        Assert.True(_game.State.DefeatedRooms.Contains("forest"));

        Run("s");
        Assert.DoesNotContain("attacks!", Run("n")); // enemies stay dead
    }

    [Test]
    public void Flee_ReturnsToPreviousRoom_EnemyRespawnsAtFullHp()
    {
        Run("n");
        Run("attack");                          // rat 10 → 6
        _rng.QueueDouble(0.1);                  // flee roll succeeds
        Assert.Contains("You flee!", Run("flee"));
        Assert.Equal("village", _game.State.CurrentRoomId);
        Assert.False(_game.State.InCombat);
        Run("n");
        Assert.Equal(10, _game.State.CurrentEnemy!.Hp);
    }

    [Test]
    public void FailedFlee_GivesEnemyAFreeHit()
    {
        Run("n");
        _rng.QueueDouble(0.9);                  // flee roll fails
        var text = Run("flee");
        Assert.Contains("You fail to escape!", text);
        Assert.Contains("hits you for 3 damage", text);
    }

    [Test]
    public void UsingPotion_InCombat_CostsATurn()
    {
        Run("take potion");
        Run("n");
        Run("attack");                           // take 3 → 27
        var text = Run("use potion");
        Assert.Contains("recover 3 HP", text);
        Assert.Contains("Giant Rat hits you", text);
        Assert.Equal(27, _game.State.Player.Hp);
    }

    [Test]
    public void LockedDoor_NeedsKey()
    {
        var s = _game.State;
        s.CurrentRoomId = "tower-gate";
        s.DefeatedRooms.Add("tower-gate");
        Assert.Contains("north (locked)", Run("look"));
        Assert.Contains("locked. You'll need a Tower Key", Run("n"));
        s.Player.Inventory.Add("tower-key");
        _rng.DefaultDouble = 0.5;
        Assert.Contains("You unlock the way north", Run("n"));
        Assert.Equal("tower-top", s.CurrentRoomId);
        Assert.Contains("blocks every escape", Run("flee")); // can't flee the boss
    }

    [Test]
    public void Death_EndsTheGame()
    {
        _game.State.Player.TakeDamage(28); // 2 HP left
        Run("n");
        var text = Run("attack");
        Assert.Contains("You have been slain", text);
        Assert.Equal(GameStatus.Lost, _game.State.Status);
        Assert.Contains("You have fallen", Run("look"));
    }

    [Test]
    public void SaveAndLoad_RoundTripThroughCommands()
    {
        Run("take all"); Run("equip rusty sword");
        Run("n"); FightToTheEnd();
        Assert.Contains("Game saved to slot 'slot1'", Run("save slot1"));

        Run("take leather armor");
        Run("s");
        Assert.Contains("Loaded slot 'slot1'", Run("load slot1"));
        Assert.Equal("forest", _game.State.CurrentRoomId);
        Assert.False(_game.State.Player.Inventory.Contains("leather-armor"));
        Assert.Contains("Leather Armor", Run("look")); // the armor is back on the floor
    }

    [Test]
    public void Save_IsBlockedDuringCombat_AndBadSlotsAreRejected()
    {
        Assert.Contains("Slot names may use", Run("save ../../etc"));
        Run("n");
        Assert.Contains("can't do that while fighting", Run("save"));
        Assert.Contains("No save named 'nope'", Run("load nope"));
    }

    [Test]
    public void Quit_RequestsExit() => Assert.True(_game.Execute("quit").ExitRequested);

    /// <summary>
    /// A full scripted playthrough from the village to the dragon with average rolls
    /// (no variance, no crits). Proves the adventure is beatable and the balance holds.
    /// </summary>
    [Test]
    public void FullPlaythrough_WithAverageRolls_DefeatsTheDragon()
    {
        string[] script =
        {
            "take all", "equip rusty sword", "n",           // village → forest (rat)
        };
        foreach (var c in script) Run(c);
        FightToTheEnd();
        Run("take all"); Run("equip leather armor");
        Run("e"); FightToTheEnd();                          // cave (goblin) → level 2
        Run("take all"); Run("equip iron sword");
        Run("w"); Run("n"); FightToTheEnd();                // crossroads (goblin)
        Run("take all");
        Run("e"); FightToTheEnd();                          // ruins (rat)
        Run("take all"); Run("equip chainmail");
        Run("w"); Run("n"); FightToTheEnd();                // graveyard (skeleton) → level 3, drops key
        Run("take all");
        Run("n"); FightToTheEnd();                          // tower gate (wraith)
        Run("take all"); Run("equip dragonbane");
        Assert.Equal(3, _game.State.Player.Level);
        Run("use large potion");
        while (_game.State.Player.Inventory.Contains("small-potion")) Run("use small potion");

        var p = _game.State.Player;
        Assert.Equal(p.EffectiveStats.MaxHp, p.Hp);
        Assert.Equal(17, p.EffectiveStats.Attack);
        Assert.Equal(7, p.EffectiveStats.Defense);

        Assert.Contains("Ember Dragon attacks!", Run("n"));
        string last = "";
        while (_game.State.InCombat) last = Run("attack");

        Assert.Contains("VICTORY!", last);
        Assert.Equal(GameStatus.Won, _game.State.Status);
        Assert.True(p.IsAlive);
        Assert.Contains("quest is complete", Run("n"));
    }
}

public class SaveManagerTests : TempDirTest
{
    private static GameState SampleState()
    {
        var game = Game.NewGame("Saver", new ScriptedRandom(), new SaveManager(Path.GetTempPath()));
        game.Execute("take all");
        game.Execute("equip rusty sword");
        game.Execute("n");
        while (game.State.InCombat) game.Execute("attack");
        game.Execute("drop small potion");
        return game.State;
    }

    [Test]
    public void SerializeDeserialize_PreservesEverything()
    {
        var original = SampleState();
        var json = SaveManager.Serialize(original);
        var copy = SaveManager.Deserialize(json, original.World);

        Assert.Equal(original.Player.Name, copy.Player.Name);
        Assert.Equal(original.Player.Hp, copy.Player.Hp);
        Assert.Equal(original.Player.Xp, copy.Player.Xp);
        Assert.Equal(original.Player.Gold, copy.Player.Gold);
        Assert.Equal(original.Player.BaseStats, copy.Player.BaseStats);
        Assert.Equal("rusty-sword", copy.Player.Weapon?.Id);
        Assert.Equal(original.CurrentRoomId, copy.CurrentRoomId);
        Assert.Equal(original.PreviousRoomId, copy.PreviousRoomId);
        Assert.Equal(original.Turns, copy.Turns);
        Assert.True(copy.DefeatedRooms.SetEquals(original.DefeatedRooms));
        Assert.Equal(string.Join(",", original.ItemsHere), string.Join(",", copy.ItemsHere));
        Assert.Equal(0, copy.RoomItems["village"].Count, "items taken from the village stay taken");
        // Re-serializing gives the same document (apart from the timestamp line).
        static string Strip(string j) => string.Join('\n', j.Split('\n').Where(l => !l.Contains("savedAtUtc")));
        Assert.Equal(Strip(json), Strip(SaveManager.Serialize(copy)));
    }

    [Test]
    public void Json_UsesReadableIds()
    {
        var json = SaveManager.Serialize(SampleState());
        Assert.Contains("\"playerName\": \"Saver\"", json);
        Assert.Contains("\"weapon\": \"rusty-sword\"", json);
        Assert.Contains("\"version\": 1", json);
    }

    [Test]
    public void Deserialize_RejectsCorruptOrInvalidFiles()
    {
        var world = SampleState().World;
        var good = SaveManager.Serialize(SampleState());
        Assert.Contains("not valid JSON", Assert.Throws<SaveException>(() => SaveManager.Deserialize("{oops", world)).Message);
        Assert.Contains("version 99", Assert.Throws<SaveException>(() =>
            SaveManager.Deserialize(good.Replace("\"version\": 1", "\"version\": 99"), world)).Message);
        Assert.Contains("unknown room 'moon'", Assert.Throws<SaveException>(() =>
            SaveManager.Deserialize(good.Replace("\"currentRoom\": \"forest\"", "\"currentRoom\": \"moon\""), world)).Message);
        Assert.Contains("unknown item 'laser'", Assert.Throws<SaveException>(() =>
            SaveManager.Deserialize(good.Replace("\"rusty-sword\"", "\"laser\""), world)).Message);
        Assert.Contains("cannot be equipped", Assert.Throws<SaveException>(() =>
            SaveManager.Deserialize(good.Replace("\"weapon\": \"rusty-sword\"", "\"weapon\": \"chainmail\""), world)).Message);
    }

    [Test]
    public void SaveToDisk_ListsAndLoadsSlots()
    {
        var mgr = new SaveManager(TempDir);
        var state = SampleState();
        mgr.Save(state, "b-slot");
        mgr.Save(state, "a_slot");
        Assert.Equal("a_slot,b-slot", string.Join(",", mgr.ListSlots()));
        Assert.Equal(state.Player.Xp, mgr.Load("a_slot", state.World).Player.Xp);
        Assert.False(File.Exists(mgr.PathFor("a_slot") + ".tmp"), "temp file is cleaned up");
    }

    [Test]
    public void PathFor_RejectsTraversal()
    {
        var mgr = new SaveManager(TempDir);
        Assert.Throws<SaveException>(() => mgr.PathFor("../evil"));
        Assert.Throws<SaveException>(() => mgr.PathFor(""));
        Assert.Throws<SaveException>(() => mgr.PathFor(new string('x', 33)));
    }

    [Test]
    public void HpBar_RendersProportionally()
    {
        Assert.Equal("[##########..........]", Game.HpBar(5, 10));
        Assert.Equal("[....................]", Game.HpBar(0, 10));
    }
}
