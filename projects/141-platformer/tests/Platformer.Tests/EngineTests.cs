using System.Numerics;
using Platformer.Core.Engine;

namespace Platformer.Tests;

public sealed class EngineTests
{
    [Test]
    public void FixedTimestepRunsWholeStepsAndCarriesTheRemainder()
    {
        var ts = new FixedTimestep(stepSeconds: 0.01);
        Assert.Equal(1, ts.Advance(0.015));
        Assert.Near(0.5f, (float)ts.Alpha, 0.0001f);
        Assert.Equal(2, ts.Advance(0.015)); // 0.005 carried + 0.015 = 0.02
        Assert.Equal(0, ts.Advance(0.0));
    }

    [Test]
    public void FixedTimestepIsFrameRateIndependent()
    {
        int Total(double frame, int frames)
        {
            var ts = new FixedTimestep(1.0 / 120.0);
            var n = 0;
            for (var i = 0; i < frames; i++) n += ts.Advance(frame);
            return n;
        }
        // One simulated second at 30, 60 and 144 FPS produces the same 120 steps.
        Assert.Equal(120, Total(1.0 / 30, 30));
        Assert.Equal(120, Total(1.0 / 60, 60));
        Assert.Equal(120, Total(1.0 / 144, 144));
    }

    [Test]
    public void FixedTimestepClampsHugeFrames()
    {
        var ts = new FixedTimestep(1.0 / 120.0, maxStepsPerFrame: 5);
        Assert.Equal(5, ts.Advance(2.0)); // a 2-second hitch does not cause 240 catch-up steps
        Assert.Equal(0, ts.Advance(0.0), "the backlog was dropped");
        Assert.Throws<ArgumentOutOfRangeException>(() => ts.Advance(-1));
    }

    [Test]
    public void CameraCentresOnTargetAndClampsToTheWorld()
    {
        var cam = new Camera(320, 180, 960, 224);
        cam.SnapTo(new Vector2(480, 112));
        Assert.Equal(new Vector2(320, 22), cam.Position);

        cam.SnapTo(new Vector2(0, 0));
        Assert.Equal(new Vector2(0, 0), cam.Position);

        cam.SnapTo(new Vector2(5000, 5000));
        Assert.Equal(new Vector2(640, 44), cam.Position);
    }

    [Test]
    public void CameraCentresAWorldSmallerThanTheView()
    {
        var cam = new Camera(320, 180, 160, 100);
        cam.SnapTo(new Vector2(10, 10));
        Assert.Equal(new Vector2(-80, -40), cam.Position);
    }

    [Test]
    public void CameraFollowEasesTowardTheTarget()
    {
        var cam = new Camera(320, 180, 2000, 180);
        cam.SnapTo(new Vector2(160, 90));
        cam.Follow(new Vector2(1160, 90), 1f / 60f);
        Assert.True(cam.Position.X > 0 && cam.Position.X < 1000, "moves part of the way in one frame");
        for (var i = 0; i < 600; i++) cam.Follow(new Vector2(1160, 90), 1f / 60f);
        Assert.Near(1000, cam.Position.X, 0.5f);
    }
}
