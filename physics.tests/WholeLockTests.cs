using GrudgeLap.Physics.Controls;
using GrudgeLap.Physics.Race;
using GrudgeLap.Physics.Track;
using GrudgeLap.Physics.Vehicle;
using Xunit;
using Xunit.Abstractions;

namespace GrudgeLap.Physics.Tests;

/// <summary>A real steering wheel's ratio is the same at every speed; a key's and a thumb's lock still shrinks as the car goes faster.</summary>
public class WholeLockTests(ITestOutputHelper output)
{
    [Theory]
    [InlineData(8f)]
    [InlineData(30f)]
    [InlineData(55f)]
    public void OnlyARealWheelKeepsItsRatioAtSpeed(float speed)
    {
        var spec = VehicleSpec.Catalogue[0];
        float Angle(bool whole)
        {
            var track = HandlingRig.Proving();
            var car = HandlingRig.OnCircle(spec, track, 150f);
            car.LaunchAt(speed);
            car.Step(new DriverInputs { Gear = DriverInputs.NoGearChange, Steer = 0.1f, WholeLock = whole }, HandlingRig.Dt);
            return car.SteerAngle;
        }

        Assert.Equal(0.1f * spec.MaxSteerLowSpeedDeg * MathUtil.Deg2Rad, Angle(true), 1e-5f);
        var car = new VehicleSim(spec, HandlingRig.Proving());
        Assert.Equal(0.1f * car.MaxSteerAngleAt(speed), Angle(false), 2e-4f);
        Assert.True(Angle(false) < Angle(true));
    }

    /// <summary>
    /// A whole lap of either route the way a set on a desk gives it: the scripted driver's hands turn a 900 degree wheel no faster than hands do,
    /// at 12 to 1 and read in 16 bits, the pedals run backwards (full before they are touched) and the lever stands in its gate.
    /// </summary>
    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void AWholeLapIsDrivenWithAWheelPedalsAndALever(bool stunt)
    {
        const float turn = 900f, ratio = 12f, handSpeed = 720f, dt = 1f / 60f;
        static float Sixteen(float reading) => MathF.Round(reading * 32767f) / 32767f;
        var wheel = ControlAxis.Wheel();
        var pedal = ControlAxis.Pedal(1f, -1f, 0.03f);
        var session = new RaceSession(OriginalInspiredTrack.Build(), new VehicleSpec(), RaceOptions.MediumNoTraffic);
        session.ChooseTransmission(TransmissionMode.ManualAutoClutch);
        var driver = new ScriptedDriver { PreferStunt = stunt };
        var events = new List<RaceEvent>();
        float hands = 0f, fastest = 0f, widest = 0f, t = 0f;
        var lever = 0;
        for (; t < 240f && !events.Contains(RaceEvent.LapCompleted); t += dt)
        {
            var wanted = driver.Next(session);
            var car = session.Car;
            var lock0 = car.MaxSteerAngleAt(0f);
            hands = MathUtil.MoveToward(hands, wanted.Steer * car.MaxSteerAngleAt(car.Speed) * MathUtil.Rad2Deg * ratio, handSpeed * dt);
            var turned = wheel.Read(Sixteen(hands / (turn / 2f))) * turn / 2f;
            if (wanted.Gear != DriverInputs.NoGearChange) lever = wanted.Gear;
            else if (wanted.ShiftUp) lever++;
            else if (wanted.ShiftDown) lever--;
            session.Step(new DriverInputs
            {
                Steer = MathUtil.Clamp(turned * MathUtil.Deg2Rad / (ratio * lock0), -1f, 1f),
                WholeLock = true,
                Throttle = pedal.Read(Sixteen(1f - 2f * wanted.Throttle)),
                Brake = pedal.Read(Sixteen(1f - 2f * wanted.Brake)),
                Gear = lever,
                Ignition = wanted.Ignition,
            }, dt);
            events.AddRange(session.Events);
            fastest = MathF.Max(fastest, session.Car.SpeedMph);
            widest = MathF.Max(widest, MathF.Abs(hands));
        }

        output.WriteLine($"{(stunt ? "stunt" : "speed")} route: {t:F1} s, crashes {session.CrashCount}, up to {fastest:F0} mph, the wheel up to {widest:F0} degrees from its middle");
        Assert.Contains(RaceEvent.LapCompleted, events);
        Assert.DoesNotContain(RaceEvent.LeftRoad, events);
        Assert.Equal(0, session.CrashCount);
    }
}
