namespace Platformer.Core.Engine;

/// <summary>
/// A snapshot of which buttons are held this tick. The front end (MonoGame keyboard/gamepad,
/// a test script, a replay file) fills this in; the simulation never touches devices directly.
/// "Pressed this tick" edges are derived inside the simulation by comparing with the previous
/// snapshot, so inputs stay a plain value that is trivial to record and replay.
/// </summary>
public readonly record struct InputState(bool Left = false, bool Right = false, bool Jump = false, bool Down = false)
{
    public static InputState None => default;

    /// <summary>-1, 0 or +1. Holding both directions cancels out.</summary>
    public int Horizontal => (Right ? 1 : 0) - (Left ? 1 : 0);
}
