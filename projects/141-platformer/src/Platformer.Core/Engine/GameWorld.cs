using System.Numerics;
using Platformer.Core.Entities;
using Platformer.Core.Physics;
using Platformer.Core.World;

namespace Platformer.Core.Engine;

public enum GameStatus { Playing, LevelComplete, GameOver }

public enum GameEventType { Jump, Coin, Stomp, Hurt, LevelComplete, GameOver }

/// <summary>Something noteworthy that happened during a step: front ends turn these into sounds/effects.</summary>
public readonly record struct GameEvent(GameEventType Type, Vector2 Position);

/// <summary>A collectible coin; its hitbox is smaller than the tile so you have to actually touch it.</summary>
public sealed class Coin(Aabb bounds)
{
    public Aabb Bounds { get; } = bounds;
    public bool Collected { get; internal set; }
}

/// <summary>
/// The whole simulation for one level: owns the map, the player, enemies and pickups, and
/// applies the game rules (stomping, damage, lives, scoring, winning). It is deterministic:
/// the same level plus the same sequence of <see cref="InputState"/>s always yields the same
/// result, which is what makes it testable and replayable.
/// </summary>
public sealed class GameWorld
{
    public const int CoinScore = 10;
    public const int StompScore = 100;
    public const float InvulnerabilitySeconds = 1.5f;
    /// <summary>How far below an enemy's top the player's feet may have been and still count as a stomp.</summary>
    public const float StompTolerance = 4f;

    private readonly List<GameEvent> _events = new();
    private readonly List<Enemy> _enemies;
    private readonly Vector2 _spawn;

    public LevelData Level { get; }
    public TileMap Map => Level.Map;
    public Player Player { get; }
    public IReadOnlyList<Enemy> Enemies => _enemies;
    public IReadOnlyList<Coin> Coins { get; }
    public IReadOnlyList<Aabb> Goals { get; }

    public GameStatus Status { get; private set; } = GameStatus.Playing;
    public int Score { get; private set; }
    public int Lives { get; private set; }
    public float InvulnerableTimer { get; private set; }
    public double ElapsedSeconds { get; private set; }
    public long Ticks { get; private set; }

    /// <summary>Events produced by the most recent <see cref="Step"/>.</summary>
    public IReadOnlyList<GameEvent> Events => _events;

    public GameWorld(LevelData level, int lives = 3, PhysicsConfig? config = null, int score = 0)
    {
        ArgumentOutOfRangeException.ThrowIfNegativeOrZero(lives);
        Level = level;
        Lives = lives;
        Score = score;
        _spawn = LevelParser.SpawnPosition(level.Map, level.PlayerSpawn.X, level.PlayerSpawn.Y, Player.Size);
        Player = new Player(_spawn, config);
        _enemies = level.Enemies.Select(e => Enemy.Create(e, level.Map)).ToList();

        var ts = level.Map.TileSize;
        Coins = level.Coins.Select(c => new Coin(new Aabb(c.X * ts + ts / 4f, c.Y * ts + ts / 4f, ts / 2f, ts / 2f))).ToList();
        Goals = level.Goals.Select(g => level.Map.TileBounds(g.X, g.Y)).ToList();
    }

    public int CoinsCollected => Coins.Count(c => c.Collected);

    /// <summary>Advances the simulation by one fixed tick.</summary>
    public void Step(float dt, InputState input)
    {
        _events.Clear();
        if (Status != GameStatus.Playing) return;

        Ticks++;
        ElapsedSeconds += dt;
        InvulnerableTimer = MathF.Max(0, InvulnerableTimer - dt);

        var prevBottom = Player.Bounds.Bottom;
        if (Player.Update(dt, input, Map)) Emit(GameEventType.Jump, Player.Bounds.Center);

        foreach (var enemy in _enemies)
            if (enemy.Alive) enemy.Update(dt, Map);

        CollectCoins();
        ResolveEnemyContacts(prevBottom, input.Jump);
        if (Status != GameStatus.Playing) return;

        // Hazards: spikes hurt (respecting invulnerability); falling out of the world always does.
        if (Player.Bounds.Top > Map.PixelHeight)
            Hurt(ignoreInvulnerability: true);
        else if (Map.AnyOverlapping(Player.Bounds, TileType.Spike))
            Hurt();
        if (Status != GameStatus.Playing) return;

        if (Goals.Any(g => g.Intersects(Player.Bounds)))
        {
            Status = GameStatus.LevelComplete;
            Emit(GameEventType.LevelComplete, Player.Bounds.Center);
        }
    }

    private void CollectCoins()
    {
        foreach (var coin in Coins)
        {
            if (coin.Collected || !coin.Bounds.Intersects(Player.Bounds)) continue;
            coin.Collected = true;
            Score += CoinScore;
            Emit(GameEventType.Coin, coin.Bounds.Center);
        }
    }

    /// <summary>
    /// The core platformer rule: touching an enemy from above kills it, touching it any other
    /// way hurts you. "From above" means the player is descending and their feet were at (or
    /// within a small tolerance of) the enemy's top on the previous tick.
    /// </summary>
    private void ResolveEnemyContacts(float prevPlayerBottom, bool jumpHeld)
    {
        var descending = Player.Bounds.Bottom > prevPlayerBottom;
        foreach (var enemy in _enemies)
        {
            if (!enemy.Alive || !enemy.Bounds.Intersects(Player.Bounds)) continue;

            if (descending && prevPlayerBottom <= enemy.Bounds.Top + StompTolerance)
            {
                enemy.Alive = false;
                Score += StompScore;
                Player.Bounce(jumpHeld);
                Emit(GameEventType.Stomp, enemy.Bounds.Center);
            }
            else
            {
                Hurt();
                return; // one hit per tick is enough
            }
        }
    }

    private void Hurt(bool ignoreInvulnerability = false)
    {
        if (InvulnerableTimer > 0 && !ignoreInvulnerability) return;

        Lives--;
        Emit(GameEventType.Hurt, Player.Bounds.Center);
        if (Lives <= 0)
        {
            Status = GameStatus.GameOver;
            Emit(GameEventType.GameOver, Player.Bounds.Center);
            return;
        }
        Player.Respawn(_spawn);
        InvulnerableTimer = InvulnerabilitySeconds;
    }

    private void Emit(GameEventType type, Vector2 at) => _events.Add(new GameEvent(type, at));
}
