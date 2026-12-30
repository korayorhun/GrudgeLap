using GrudgeLap.Physics.Controls;
using Xunit;

namespace GrudgeLap.Physics.Tests;

/// <summary>The reading of a controller's axes: ends, rest, dead zone, curve, turned round and shared axes.</summary>
public class ControlAxisTests
{
    private const float Close = 1e-5f;

    [Fact]
    public void AWheelIsAStraightLineFromStopToStop()
    {
        var wheel = ControlAxis.Wheel();
        for (var raw = -1f; raw <= 1f; raw += 0.05f) Assert.Equal(raw, wheel.Read(raw), Close);
    }

    /// <summary>What was wrong with a little wheel on the stick's curve (0.98): the first third did nothing and half a turn gave a tenth.</summary>
    [Fact]
    public void HalfATurnIsHalfTheSteeringAndTheMiddleHasNoHole()
    {
        var wheel = ControlAxis.Wheel(deadZone: 0.01f);
        Assert.InRange(wheel.Read(0.5f), 0.49f, 0.50f);
        Assert.InRange(wheel.Read(0.02f), 0.009f, 0.02f);
        Assert.InRange(wheel.Read(-0.02f), -0.02f, -0.009f);
    }

    [Theory]
    [InlineData(0f)]
    [InlineData(0.01f)]
    [InlineData(0.1f)]
    [InlineData(0.5f)]
    public void TheDeadZoneIsRestAndTheRestOfTheTravelStillReachesBothEnds(float dead)
    {
        var wheel = ControlAxis.Wheel(deadZone: dead);
        Assert.Equal(0f, wheel.Read(dead));
        Assert.Equal(0f, wheel.Read(-dead));
        Assert.Equal(1f, wheel.Read(1f), Close);
        Assert.Equal(-1f, wheel.Read(-1f), Close);
        // No jump where it ends, and never a step back on the way.
        Assert.InRange(wheel.Read(dead + 0.001f), 0f, 0.0025f);
        var before = 0f;
        for (var raw = 0f; raw <= 1f; raw += 0.001f)
        {
            var now = wheel.Read(raw);
            Assert.True(now >= before);
            Assert.Equal(-now, wheel.Read(-raw), Close);
            before = now;
        }
    }

    [Fact]
    public void AWheelThatRestsOffItsMiddleIsStraightThereAndReachesBothEnds()
    {
        var wheel = ControlAxis.Wheel(centre: 0.06f, deadZone: 0.01f);
        Assert.Equal(0f, wheel.Read(0.06f));
        Assert.Equal(0f, wheel.Read(0.065f));
        Assert.True(wheel.Read(0f) < -0.03f);
        Assert.Equal(1f, wheel.Read(1f), Close);
        Assert.Equal(-1f, wheel.Read(-1f), Close);
    }

    [Theory]
    [InlineData(1.5f, 0.5f, 0.75f)]
    [InlineData(1.5f, 0.8f, 1f)]
    [InlineData(0.5f, 1f, 0.5f)]
    [InlineData(1f, 2f, 1f)]
    public void TheGainScalesTheTravelAndTheControlStopsAtItsEnd(float gain, float raw, float expected)
    {
        var wheel = ControlAxis.Wheel(gain: gain);
        Assert.Equal(expected, wheel.Read(raw), Close);
        Assert.Equal(-expected, wheel.Read(-raw), Close);
    }

    [Fact]
    public void TheCurveIsFinerNearTheRestAndKeepsTheEnds()
    {
        var bent = new ControlAxis(0f, 1f, -1f, 0f, 2f);
        Assert.Equal(0.25f, bent.Read(0.5f), Close);
        Assert.Equal(-0.25f, bent.Read(-0.5f), Close);
        Assert.Equal(1f, bent.Read(1f), Close);
    }

    [Fact]
    public void AnAxisThatRunsBackwardsIsTurnedRound()
    {
        var wheel = ControlAxis.Wheel(left: 1f, right: -1f);
        Assert.Equal(0.4f, wheel.Read(-0.4f), Close);
        Assert.Equal(-0.4f, wheel.Read(0.4f), Close);
        // A pedal that reads full scale with no foot on it.
        var pedal = ControlAxis.Pedal(rest: 1f, full: -1f);
        Assert.Equal(0f, pedal.Read(1f));
        Assert.Equal(0.5f, pedal.Read(0f), Close);
        Assert.Equal(1f, pedal.Read(-1f), Close);
    }

    [Fact]
    public void APedalHasOneDirection()
    {
        var pedal = ControlAxis.Pedal(rest: 0.1f, full: 0.9f, deadZone: 0.05f);
        Assert.Equal(0f, pedal.Read(-1f));
        Assert.Equal(0f, pedal.Read(0.1f));
        Assert.Equal(0f, pedal.Read(0.13f));
        Assert.Equal(1f, pedal.Read(0.9f), Close);
        Assert.Equal(1f, pedal.Read(1f), Close);
    }

    [Fact]
    public void TwoPedalsOnOneAxisNeverPressEachOther()
    {
        var gas = ControlAxis.Pedal(rest: 0f, full: -1f);
        var brake = ControlAxis.Pedal(rest: 0f, full: 1f);
        for (var raw = -1f; raw <= 1f; raw += 0.01f)
        {
            Assert.Equal(MathF.Max(-raw, 0f), gas.Read(raw), Close);
            Assert.Equal(MathF.Max(raw, 0f), brake.Read(raw), Close);
        }
    }

    [Fact]
    public void ReadingsThatAreNoNumbersAndAxesWithoutTravelAreRest()
    {
        var wheel = ControlAxis.Wheel(deadZone: 0.01f);
        Assert.Equal(0f, wheel.Read(float.NaN));
        Assert.Equal(1f, wheel.Read(float.PositiveInfinity));
        Assert.Equal(0f, new ControlAxis(0f, 0f, 0f).Read(0.7f));
        Assert.Equal(0f, new ControlAxis(float.NaN, 1f, -1f).Read(0.7f));
    }
}
