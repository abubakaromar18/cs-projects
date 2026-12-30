namespace Platformer.Core.Engine;

/// <summary>
/// The "fix your timestep" accumulator. Rendering happens at whatever rate the display runs,
/// but the simulation always advances in identical steps (default 1/120 s). That makes physics
/// deterministic and frame-rate independent: a jump reaches the same height at 30 or 240 FPS,
/// and a recorded input sequence replays exactly.
/// </summary>
public sealed class FixedTimestep
{
    private double _accumulator;

    public double StepSeconds { get; }
    /// <summary>
    /// Cap on steps per frame. Without it a slow frame needs more steps, which makes the next
    /// frame slower still ("spiral of death"); with it the game slows down instead of freezing.
    /// </summary>
    public int MaxStepsPerFrame { get; }

    /// <summary>Fraction (0..1) of a step left over; a renderer can interpolate with it.</summary>
    public double Alpha => _accumulator / StepSeconds;

    public FixedTimestep(double stepSeconds = 1.0 / 120.0, int maxStepsPerFrame = 8)
    {
        ArgumentOutOfRangeException.ThrowIfNegativeOrZero(stepSeconds);
        ArgumentOutOfRangeException.ThrowIfNegativeOrZero(maxStepsPerFrame);
        StepSeconds = stepSeconds;
        MaxStepsPerFrame = maxStepsPerFrame;
    }

    /// <summary>Adds a frame's elapsed time and returns how many fixed steps to simulate now.</summary>
    public int Advance(double elapsedSeconds)
    {
        if (elapsedSeconds < 0) throw new ArgumentOutOfRangeException(nameof(elapsedSeconds));
        _accumulator += elapsedSeconds;
        var steps = (int)Math.Floor(_accumulator / StepSeconds + 1e-9);
        if (steps > MaxStepsPerFrame)
        {
            steps = MaxStepsPerFrame;
            _accumulator = 0; // drop the backlog rather than carry it forward forever
        }
        else
        {
            _accumulator = Math.Max(0, _accumulator - steps * StepSeconds);
        }
        return steps;
    }
}
