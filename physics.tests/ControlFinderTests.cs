using GrudgeLap.Physics.Controls;
using Xunit;

namespace GrudgeLap.Physics.Tests;

/// <summary>
/// The assignment screen's ear: which axis was moved, and how it reads, on sets that behave as real ones do. Two devices' axes stand in
/// one row here as they do in the game: the wheel, three pedals, and a fifth axis nobody touches.
/// </summary>
public class ControlFinderTests
{
    private const float Dt = 1f / 60f;
    private const int Wheel = 0, Gas = 1, Brake = 2, Clutch = 3, Idle = 4;

    /// <summary>What a set reports: a number for each axis, with the hand's and the sensor's trembling on top.</summary>
    private sealed class Rig(params float[] raw)
    {
        private readonly Random _noise = new(7);
        public readonly float[] Raw = raw;
        public ControlFinder Finder { get; private set; } = new(raw.Length);

        public void Ask() => Finder = new ControlFinder(Raw.Length);

        /// <summary>Moves an axis to a reading over some seconds, then keeps it there.</summary>
        public void Move(int axis, float to, float seconds, float hold = 0f)
        {
            var from = Raw[axis];
            var frames = Math.Max(1, (int)(seconds / Dt));
            for (var i = 1; i <= frames; i++)
            {
                Raw[axis] = from + (to - from) * i / frames;
                Frame();
            }
            for (var i = 0; i < hold / Dt; i++) Frame();
        }

        private void Frame() => Finder.Feed(Array.ConvertAll(Raw, r => Math.Clamp(r + (float)(_noise.NextDouble() - 0.5) * 0.01f, -1f, 1f)), Dt);

        public int Pedal(out ControlAxis axis, params int[] taken) => Finder.FindPedal(taken, out axis);
    }

    [Theory]
    [InlineData(-0.2f, -1f, 1f)]    // the common way round: left is down
    [InlineData(0.2f, 1f, -1f)]     // and one that counts the other way
    public void AWheelIsFoundByAQuarterTurnToTheLeft(float turned, float left, float right)
    {
        var rig = new Rig(0f, -1f, -1f, -1f, 0f);
        rig.Move(Wheel, turned, 0.8f);
        Assert.Equal(-1, rig.Finder.FindWheel(out _));   // still turning: not yet
        rig.Move(Wheel, turned, 0.1f, hold: 0.5f);
        Assert.Equal(Wheel, rig.Finder.FindWheel(out var axis));
        Assert.Equal(-1f, axis.Read(left), 1e-4f);
        Assert.Equal(1f, axis.Read(right), 1e-4f);
        Assert.Equal(0f, axis.Read(0f), 1e-4f);
    }

    [Fact]
    public void AWheelNobodyTurnsIsNotFound()
    {
        var rig = new Rig(0f, -1f, -1f, -1f, 0f);
        rig.Move(Wheel, 0.03f, 0.3f, hold: 2f);
        Assert.Equal(-1, rig.Finder.FindWheel(out _));
        Assert.Equal(-1, rig.Pedal(out _));
    }

    /// <summary>Rest and end of a pedal, and what it reported before it was first touched: its own rest, or the middle, which is a driver that has heard nothing yet.</summary>
    [Theory]
    [InlineData(-1f, 1f, -1f)]
    [InlineData(1f, -1f, 1f)]
    [InlineData(-1f, 1f, 0f)]
    [InlineData(1f, -1f, 0f)]
    [InlineData(-0.8f, 0.7f, -0.8f)]
    [InlineData(-1f, -0.6f, -1f)]   // a stiff brake that is not pressed far
    public void APedalIsFoundWhenItIsLetGoAndReadsNoughtAtRestAndOneAtItsEnd(float rest, float full, float before)
    {
        var rig = new Rig(0f, before, -1f, 1f, 0f);
        rig.Ask();
        for (var i = 0; i < 30; i++) rig.Move(Idle, 0f, Dt);
        rig.Raw[Gas] = rest + (full - rest) * 0.05f;   // the first number of its own comes with the first movement
        rig.Move(Gas, full, 0.5f, hold: 0.8f);
        Assert.Equal(-1, rig.Pedal(out _));            // held down is not let go
        rig.Move(Gas, rest, 0.4f, hold: 0.5f);
        Assert.Equal(Gas, rig.Pedal(out var axis));
        Assert.Equal(0f, axis.Read(rest));
        Assert.Equal(1f, axis.Read(full));
        Assert.InRange(axis.Read((rest + full) / 2f), 0.45f, 0.55f);
    }

    [Fact]
    public void TwoPedalsOnOneAxisAreTwoPedals()
    {
        // Gas above the middle, brake below it, on one axis.
        var rig = new Rig(0f, 0f, -1f, -1f, 0f);
        rig.Move(Gas, 1f, 0.5f, hold: 0.2f);
        rig.Move(Gas, 0f, 0.4f, hold: 0.5f);
        Assert.Equal(Gas, rig.Pedal(out var gas, 2, 0, 0, 0, 0));
        rig.Ask();
        rig.Move(Gas, -1f, 0.5f, hold: 0.2f);
        rig.Move(Gas, 0f, 0.4f, hold: 0.5f);
        Assert.Equal(Gas, rig.Pedal(out var brake, 2, 1, 0, 0, 0));
        Assert.Equal((1f, 0f), (gas.Read(1f), brake.Read(1f)));
        Assert.Equal((0f, 1f), (gas.Read(-1f), brake.Read(-1f)));
        Assert.Equal((0f, 0f), (gas.Read(0f), brake.Read(0f)));
        Assert.InRange(gas.Read(0.5f), 0.45f, 0.55f);
        Assert.InRange(brake.Read(-0.5f), 0.45f, 0.55f);
    }

    [Fact]
    public void WhatHasBeenGivenAwayIsNotFoundAgain()
    {
        var rig = new Rig(0f, 0f, -1f, -1f, 0f);
        rig.Move(Gas, 1f, 0.5f, hold: 0.2f);
        rig.Move(Gas, 0f, 0.4f, hold: 0.5f);
        Assert.Equal(-1, rig.Pedal(out _, 2, 1, 0, 0, 0));
        Assert.Equal(-1, rig.Pedal(out _, 2, 2, 0, 0, 0));
    }

    /// <summary>The other foot rests on the clutch and the wheel jerks while the brake is pressed: the longest way wins.</summary>
    [Fact]
    public void TheOneThatWentFarthestIsMeant()
    {
        var rig = new Rig(0f, -1f, 1f, -1f, 0f);
        rig.Move(Clutch, -0.6f, 0.2f);
        rig.Move(Wheel, 0.2f, 0.1f);
        rig.Move(Brake, -1f, 0.5f, hold: 0.1f);
        rig.Move(Wheel, 0f, 0.1f);
        rig.Move(Clutch, -1f, 0.2f);
        rig.Move(Brake, 1f, 0.4f, hold: 0.5f);
        Assert.Equal(Brake, rig.Pedal(out var axis));
        Assert.Equal((0f, 1f), (axis.Read(1f), axis.Read(-1f)));
    }

    [Fact]
    public void ANumberThatIsNoneIsPassedOver()
    {
        var finder = new ControlFinder(2);
        for (var i = 0; i < 60; i++) finder.Feed([float.NaN, 0f], Dt);
        Assert.Equal(-1, finder.FindWheel(out _));
        finder.Feed([], Dt);                       // a device pulled out in between
        finder.Feed([0f, 0f, 0f], Dt);             // one more than was asked about
        Assert.Equal(-1, finder.FindPedal([], out _));
    }
}
