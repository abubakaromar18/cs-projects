using Platformer.Core.Engine;
using Platformer.Core.World;

namespace Platformer.Tests;

public sealed class GameWorldTests
{
    private static readonly InputState Right = new(Right: true);

    [Test]
    public void CollectingACoinScoresOnce()
    {
        var w = new GameWorld(T.Level(
            "..........G",
            ".P..o......",
            "###########"));
        var events = T.Run(w, 0.6f, Right);
        Assert.Equal(1, w.CoinsCollected);
        Assert.Equal(GameWorld.CoinScore, w.Score);
        Assert.Equal(1, events.Count(e => e.Type == GameEventType.Coin));
        T.Run(w, 0.2f, new InputState(Left: true));
        Assert.Equal(GameWorld.CoinScore, w.Score, "walking back over the spot scores nothing");
    }

    [Test]
    public void LandingOnAnEnemyStompsItAndBounces()
    {
        var w = new GameWorld(T.Level(
            "....P.....G",
            "...........",
            "...........",
            "...........",
            "....E......",
            "###########"));
        var events = T.Run(w, 0.4f);
        Assert.Equal(1, events.Count(e => e.Type == GameEventType.Stomp));
        Assert.False(w.Enemies[0].Alive);
        Assert.Equal(GameWorld.StompScore, w.Score);
        Assert.Equal(3, w.Lives);
        Assert.True(events.All(e => e.Type != GameEventType.Hurt));
    }

    [Test]
    public void StompBounceSendsThePlayerBackUp()
    {
        var w = new GameWorld(T.Level(
            "....P.....G",
            "...........",
            "...........",
            "...........",
            "....E......",
            "###########"));
        while (w.Enemies[0].Alive && w.Ticks < 240) w.Step(T.Dt, default);
        Assert.True(w.Player.Velocity.Y < 0, "moving upward after the stomp");
    }

    [Test]
    public void RunningIntoAnEnemyHurtsAndRespawns()
    {
        var w = new GameWorld(T.Level(
            "..............G",
            ".P......E......",
            "###############"));
        var spawn = w.Player.Position;
        var events = T.Run(w, 1.0f, Right);
        Assert.Equal(2, w.Lives);
        Assert.Equal(1, events.Count(e => e.Type == GameEventType.Hurt));
        Assert.True(w.Enemies[0].Alive);
        Assert.True(w.InvulnerableTimer > 0);
        Assert.True(w.Player.Bounds.X < spawn.X + 80, "sent back to the start");
    }

    [Test]
    public void InvulnerabilityPreventsRepeatedHits()
    {
        // The walker spawns right next to the start, so the player overlaps it again after respawning.
        var w = new GameWorld(T.Level(
            "...........G",
            "PE..........",
            "############"), lives: 5);
        T.Run(w, GameWorld.InvulnerabilitySeconds - 0.2f, Right);
        Assert.Equal(4, w.Lives);
    }

    [Test]
    public void SpikesHurt()
    {
        var w = new GameWorld(T.Level(
            ".........G",
            ".P..^^....",
            "##########"));
        var events = T.Run(w, 0.5f, Right);
        Assert.Equal(2, w.Lives);
        Assert.True(events.Any(e => e.Type == GameEventType.Hurt));
    }

    [Test]
    public void FallingIntoAPitCostsALife()
    {
        var w = new GameWorld(T.Level(
            "..........G",
            ".P.........",
            "###....####"));
        var hurt = false;
        for (var i = 0; i < 240 && !hurt; i++)
        {
            w.Step(T.Dt, Right);
            hurt = w.Events.Any(e => e.Type == GameEventType.Hurt);
        }
        Assert.True(hurt, "fell out of the bottom of the map");
        Assert.Equal(2, w.Lives);
        Assert.Equal(GameStatus.Playing, w.Status);
    }

    [Test]
    public void LosingTheLastLifeEndsTheGame()
    {
        var w = new GameWorld(T.Level(
            ".........G",
            "P.........",
            "...#######"), lives: 1);
        var events = T.Run(w, 2f, default); // just stand still... over a pit
        Assert.Equal(GameStatus.GameOver, w.Status);
        Assert.Equal(0, w.Lives);
        Assert.Equal(GameEventType.GameOver, events.Last().Type);

        var ticks = w.Ticks;
        T.Run(w, 0.5f, Right);
        Assert.Equal(ticks, w.Ticks, "simulation is frozen after game over");
    }

    [Test]
    public void ReachingTheGoalCompletesTheLevel()
    {
        var w = new GameWorld(T.Level(
            ".......",
            ".P...G.",
            "#######"));
        var events = T.Run(w, 1.5f, Right);
        Assert.Equal(GameStatus.LevelComplete, w.Status);
        Assert.Equal(1, events.Count(e => e.Type == GameEventType.LevelComplete));
    }

    [Test]
    public void JumpEventsAreReported()
    {
        var w = new GameWorld(T.Level(".......", ".P...G.", "#######"));
        T.Run(w, 0.3f);
        w.Step(T.Dt, new InputState(Jump: true));
        Assert.Equal(GameEventType.Jump, w.Events.Single().Type);
    }

    [Test]
    public void SimulationIsDeterministic()
    {
        string Play()
        {
            var w = new GameWorld(Levels.All[0]);
            var bot = new Autopilot();
            for (var i = 0; i < 600; i++) w.Step(T.Dt, bot.Next(w));
            return $"{w.Player.Bounds} {w.Score} {w.Lives} {AsciiRenderer.Render(w)}";
        }
        Assert.Equal(Play(), Play());
    }

    [Test]
    public void AutopilotCompletesTheFirstLevel()
    {
        // End-to-end: parsing, physics, enemies, pickups and the goal all working together.
        var w = new GameWorld(Levels.All[0]);
        var bot = new Autopilot();
        while (w.Status == GameStatus.Playing && w.Ticks < 120 * 60) w.Step(T.Dt, bot.Next(w));
        Assert.Equal(GameStatus.LevelComplete, w.Status, AsciiRenderer.Render(w));
        Assert.Equal(3, w.Lives);
        Assert.True(w.CoinsCollected >= 5, $"collected {w.CoinsCollected} coins on the way");
    }

    [Test]
    public void AsciiRendererShowsThePlayerAndHidesCollectedCoins()
    {
        var w = new GameWorld(T.Level("........G", ".P.o.....", "#########"));
        Assert.Contains(".@.o", AsciiRenderer.Render(w));
        T.Run(w, 0.5f, Right);
        Assert.DoesNotContain("o", AsciiRenderer.Render(w));
    }
}
