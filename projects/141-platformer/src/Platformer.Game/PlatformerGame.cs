using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Microsoft.Xna.Framework.Input;
using Platformer.Core.Engine;
using Platformer.Core.Entities;
using Platformer.Core.Physics;
using Platformer.Core.World;
using NVector2 = System.Numerics.Vector2;

namespace Platformer.Game;

/// <summary>
/// The MonoGame front end. It owns nothing but presentation and input mapping:
///   Update: read devices → InputState → run N fixed simulation steps → move camera.
///   Draw:   render the world at a low virtual resolution, scaled up with point sampling.
/// All game rules live in Platformer.Core, which is why they can be unit-tested headlessly.
/// </summary>
public sealed class PlatformerGame : Microsoft.Xna.Framework.Game
{
    // Virtual resolution: 20 x 11.25 tiles of 16 px, scaled 4x to 1280x720.
    private const int ViewWidth = 320;
    private const int ViewHeight = 180;
    private const int Scale = 4;
    private const int StartingLives = 3;

    private readonly GraphicsDeviceManager _graphics;
    private readonly FixedTimestep _clock = new(1.0 / 120.0);
    private SpriteBatch _batch = null!;
    private Texture2D _pixel = null!;
    private RenderTarget2D _target = null!;

    private int _levelIndex;
    private GameWorld _world = null!;
    private Camera _camera = null!;
    private KeyboardState _prevKeys;
    private float _flashTimer;

    public PlatformerGame()
    {
        _graphics = new GraphicsDeviceManager(this)
        {
            PreferredBackBufferWidth = ViewWidth * Scale,
            PreferredBackBufferHeight = ViewHeight * Scale,
            SynchronizeWithVerticalRetrace = true,
        };
        // Variable timestep from MonoGame's point of view: we do our own fixed stepping.
        IsFixedTimeStep = false;
        IsMouseVisible = false;
        Window.AllowUserResizing = false;
    }

    protected override void LoadContent()
    {
        _batch = new SpriteBatch(GraphicsDevice);
        // Everything is drawn as tinted rectangles of a single white pixel: no asset pipeline needed.
        _pixel = new Texture2D(GraphicsDevice, 1, 1);
        _pixel.SetData(new[] { Color.White });
        _target = new RenderTarget2D(GraphicsDevice, ViewWidth, ViewHeight);
        StartLevel(0, StartingLives, score: 0);
    }

    private void StartLevel(int index, int lives, int score)
    {
        _levelIndex = index;
        _world = new GameWorld(Levels.All[index], lives, PhysicsConfig.Default, score);
        _camera = new Camera(ViewWidth, ViewHeight, _world.Map.PixelWidth, _world.Map.PixelHeight);
        _camera.SnapTo(_world.Player.Bounds.Center);
        UpdateTitle();
    }

    protected override void Update(GameTime gameTime)
    {
        var keys = Keyboard.GetState();
        var pad = GamePad.GetState(PlayerIndex.One);
        bool Pressed(Keys k) => keys.IsKeyDown(k) && !_prevKeys.IsKeyDown(k);

        if (keys.IsKeyDown(Keys.Escape) || pad.Buttons.Back == ButtonState.Pressed) Exit();
        if (Pressed(Keys.R)) StartLevel(_levelIndex, StartingLives, score: 0);

        // Between levels / after game over, Enter (or A) continues.
        if (_world.Status != GameStatus.Playing && (Pressed(Keys.Enter) || pad.Buttons.A == ButtonState.Pressed))
        {
            if (_world.Status == GameStatus.LevelComplete && _levelIndex + 1 < Levels.All.Count)
                StartLevel(_levelIndex + 1, _world.Lives, _world.Score);
            else
                StartLevel(0, StartingLives, score: 0);
        }

        var input = new InputState(
            Left: keys.IsKeyDown(Keys.Left) || keys.IsKeyDown(Keys.A) || pad.DPad.Left == ButtonState.Pressed || pad.ThumbSticks.Left.X < -0.4f,
            Right: keys.IsKeyDown(Keys.Right) || keys.IsKeyDown(Keys.D) || pad.DPad.Right == ButtonState.Pressed || pad.ThumbSticks.Left.X > 0.4f,
            Jump: keys.IsKeyDown(Keys.Space) || keys.IsKeyDown(Keys.Up) || keys.IsKeyDown(Keys.W) || pad.Buttons.A == ButtonState.Pressed,
            Down: keys.IsKeyDown(Keys.Down) || keys.IsKeyDown(Keys.S) || pad.DPad.Down == ButtonState.Pressed);

        var steps = _clock.Advance(gameTime.ElapsedGameTime.TotalSeconds);
        var dt = (float)_clock.StepSeconds;
        for (var i = 0; i < steps; i++)
        {
            _world.Step(dt, input);
            foreach (var e in _world.Events)
            {
                if (e.Type is GameEventType.Hurt) _flashTimer = 0.15f;
                if (e.Type is GameEventType.Coin or GameEventType.Stomp or GameEventType.Hurt
                           or GameEventType.LevelComplete or GameEventType.GameOver) UpdateTitle();
            }
            if (_world.Events.Any(e => e.Type == GameEventType.Hurt)) _camera.SnapTo(_world.Player.Bounds.Center);
            _camera.Follow(_world.Player.Bounds.Center, dt);
        }
        _flashTimer = MathF.Max(0, _flashTimer - (float)gameTime.ElapsedGameTime.TotalSeconds);

        _prevKeys = keys;
        base.Update(gameTime);
    }

    /// <summary>The HUD lives in the window title so the game needs no font asset.</summary>
    private void UpdateTitle()
    {
        var status = _world.Status switch
        {
            GameStatus.LevelComplete => _levelIndex + 1 < Levels.All.Count ? "  —  LEVEL CLEAR! Enter: next level" : "  —  YOU WIN! Enter: play again",
            GameStatus.GameOver => "  —  GAME OVER. Enter: retry",
            _ => "",
        };
        Window.Title = $"Platformer  |  {_world.Level.Name}  |  Score {_world.Score}  |  " +
                       $"Coins {_world.CoinsCollected}/{_world.Coins.Count}  |  Lives {_world.Lives}{status}";
    }

    protected override void Draw(GameTime gameTime)
    {
        // 1) Draw the scene at native pixel-art resolution into an off-screen target.
        GraphicsDevice.SetRenderTarget(_target);
        GraphicsDevice.Clear(new Color(92, 148, 252));

        var cam = _camera.Position;
        var view = Matrix.CreateTranslation(-MathF.Round(cam.X), -MathF.Round(cam.Y), 0);
        _batch.Begin(samplerState: SamplerState.PointClamp, transformMatrix: view);
        DrawTiles(cam);
        DrawWorldObjects((float)gameTime.TotalGameTime.TotalSeconds);
        _batch.End();

        // 2) Scale it up to the window with nearest-neighbour filtering for crisp pixels.
        GraphicsDevice.SetRenderTarget(null);
        GraphicsDevice.Clear(Color.Black);
        _batch.Begin(samplerState: SamplerState.PointClamp);
        _batch.Draw(_target, new Rectangle(0, 0, ViewWidth * Scale, ViewHeight * Scale), Color.White);
        if (_flashTimer > 0) _batch.Draw(_pixel, new Rectangle(0, 0, ViewWidth * Scale, ViewHeight * Scale), Color.Red * 0.35f);
        if (_world.Status != GameStatus.Playing)
            _batch.Draw(_pixel, new Rectangle(0, 0, ViewWidth * Scale, ViewHeight * Scale), Color.Black * 0.45f);
        _batch.End();

        base.Draw(gameTime);
    }

    /// <summary>Only tiles inside the camera view are drawn (simple frustum culling).</summary>
    private void DrawTiles(NVector2 cam)
    {
        var map = _world.Map;
        var ts = map.TileSize;
        int x0 = Math.Max(0, map.ToTile(cam.X)), x1 = Math.Min(map.Width - 1, map.ToTile(cam.X + ViewWidth));
        int y0 = Math.Max(0, map.ToTile(cam.Y)), y1 = Math.Min(map.Height - 1, map.ToTile(cam.Y + ViewHeight));

        for (var ty = y0; ty <= y1; ty++)
        {
            for (var tx = x0; tx <= x1; tx++)
            {
                var r = new Rectangle(tx * ts, ty * ts, ts, ts);
                switch (map[tx, ty])
                {
                    case TileType.Solid:
                        var grassTop = ty == 0 || !map.IsSolid(tx, ty - 1);
                        Fill(r, new Color(136, 84, 48));
                        if (grassTop) Fill(new Rectangle(r.X, r.Y, ts, 4), new Color(72, 176, 64));
                        Fill(new Rectangle(r.X, r.Bottom - 1, ts, 1), new Color(104, 60, 32));
                        break;
                    case TileType.OneWay:
                        Fill(new Rectangle(r.X, r.Y, ts, 5), new Color(196, 148, 92));
                        Fill(new Rectangle(r.X, r.Y + 5, ts, 1), new Color(120, 84, 48));
                        break;
                    case TileType.Spike:
                        // Two 8 px triangles built from 1 px rows that widen toward the base.
                        for (var s = 0; s < 2; s++)
                            for (var row = 0; row < 8; row++)
                                Fill(new Rectangle(r.X + s * 8 + 4 - (row + 1) / 2, r.Bottom - 8 + row, Math.Max(1, row + 1), 1), Color.Silver);
                        break;
                }
            }
        }
    }

    private void DrawWorldObjects(float time)
    {
        foreach (var g in _world.Goals)
        {
            Fill(new Rectangle((int)g.X + 7, (int)g.Y - 16, 2, 32), Color.WhiteSmoke);       // pole
            Fill(new Rectangle((int)g.X + 9, (int)g.Y - 16, 8, 6), new Color(248, 56, 0)); // flag
        }

        foreach (var c in _world.Coins.Where(c => !c.Collected))
        {
            // "Spin" by squashing the width over time.
            var w = (int)MathF.Max(2, MathF.Abs(MathF.Cos(time * 4f + c.Bounds.X)) * c.Bounds.Width);
            Fill(new Rectangle((int)(c.Bounds.Center.X - w / 2f), (int)c.Bounds.Y, w, (int)c.Bounds.Height), Color.Gold);
        }

        foreach (var e in _world.Enemies.Where(e => e.Alive))
        {
            var b = ToRect(e.Bounds);
            Fill(b, e.Kind == EnemyKind.Walker ? new Color(168, 64, 24) : new Color(120, 40, 160));
            var eyeX = e.Direction > 0 ? b.Right - 5 : b.X + 2;
            Fill(new Rectangle(eyeX, b.Y + 3, 3, 3), Color.White);
        }

        var p = _world.Player;
        // Blink while invulnerable.
        if (_world.InvulnerableTimer <= 0 || (int)(time * 20) % 2 == 0)
        {
            var b = ToRect(p.Bounds);
            Fill(b, new Color(228, 52, 52));
            Fill(new Rectangle(b.X, b.Y, b.Width, 4), new Color(252, 216, 168)); // face
            Fill(new Rectangle(p.Facing > 0 ? b.Right - 4 : b.X + 1, b.Y + 1, 2, 2), Color.Black);
        }
    }

    private static Rectangle ToRect(in Aabb a) =>
        new((int)MathF.Round(a.X), (int)MathF.Round(a.Y), (int)a.Width, (int)a.Height);

    private void Fill(Rectangle r, Color c) => _batch.Draw(_pixel, r, c);

    protected override void UnloadContent()
    {
        _target.Dispose();
        _pixel.Dispose();
        _batch.Dispose();
        base.UnloadContent();
    }
}
