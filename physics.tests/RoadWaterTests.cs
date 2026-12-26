using System.Numerics;
using GrudgeLap.Physics.Race;
using GrudgeLap.Physics.Track;
using GrudgeLap.Physics.Vehicle;
using Xunit;
using Xunit.Abstractions;

namespace GrudgeLap.Physics.Tests;

/// <summary>The water of the Unreal version's road (0.93): the same puddles as its road shader draws, under the tyres.</summary>
public sealed class RoadWaterTests(ITestOutputHelper output)
{
    /// <summary>Points worked out from the shader's own arithmetic (unreal/Scripts/world/road_water.py say).</summary>
    [Theory]
    [InlineData(0.15f, 828.8f, 0.623f)]
    [InlineData(-4.46f, 1111.8f, 0.55f)]
    [InlineData(3.8f, 186.2f, 0.304f)]
    [InlineData(-2.64f, 927.4f, 0.496f)]
    [InlineData(0.06f, 685.0f, 0.231f)]
    [InlineData(-0.53f, 166.0f, 0.6f)]
    public void The_puddles_lie_where_the_road_shader_draws_them(float lateral, float distance, float depth) =>
        Assert.Equal(depth, RoadWater.Road.At(lateral, 5.5f, distance), 0.01f);

    [Fact]
    public void About_a_sixth_of_the_road_stands_under_water_and_more_of_the_wheel_tracks()
    {
        Assert.InRange(Share(-5.4f, 5.4f), 0.12f, 0.24f);
        var tracks = (Share(1.8f, 2.1f) + Share(-2.1f, -1.8f)) / 2f;
        var between = (Share(0.6f, 0.9f) + Share(-0.9f, -0.6f)) / 2f;
        Assert.True(tracks > between * 1.4f, $"{tracks:P0} of the wheel tracks, {between:P0} between them");
    }

    private static float Share(float from, float to)
    {
        int wet = 0, all = 0;
        for (var s = 0f; s < 1500f; s += 1.7f)
        {
            for (var x = from; x <= to; x += 0.1f)
            {
                all++;
                if (RoadWater.Road.At(x, 5.5f, s) > 0.05f) wet++;
            }
        }
        return (float)wet / all;
    }

    [Fact]
    public void The_wind_blows_six_metres_a_second_on_average_and_never_dies()
    {
        float sum = 0f, least = 100f, most = 0f;
        const int Steps = 60000;
        for (var i = 0; i < Steps; i++)
        {
            var wind = PrairieWind.At(i * 0.01f);
            Assert.Equal(0f, wind.Y);
            var speed = wind.Length();
            sum += speed;
            least = MathF.Min(least, speed);
            most = MathF.Max(most, speed);
        }
        Assert.InRange(sum / Steps, 5.8f, 6.4f);
        Assert.InRange(least, 1.7f, 2.6f);
        Assert.InRange(most, 9f, 10.5f);
    }

    /// <summary>The demo driver laps both routes in the rain, through the puddles and in the wind, with every car that drives another way, and leaves the road no oftener than without them.</summary>
    [Theory]
    [InlineData(0, true)]
    [InlineData(0, false)]
    [InlineData(1, true)]
    [InlineData(1, false)]
    [InlineData(2, true)]
    [InlineData(2, false)]
    [InlineData(6, true)]
    [InlineData(6, false)]
    [InlineData(7, true)]
    [InlineData(7, false)]
    [InlineData(8, true)]
    [InlineData(8, false)]
    [InlineData(12, true)]
    [InlineData(12, false)]
    public void The_demo_driver_gets_round_in_the_rain(int car, bool stunt)
    {
        var with = Drive(car, stunt, true);
        var without = Drive(car, stunt, false);
        output.WriteLine($"{VehicleSpec.Catalogue[car].Name} {(stunt ? "stunt" : "speed")}: with water and wind {with}, without {without}");
        Assert.True(with.Laps == 1, $"{with} against {without}");
        Assert.True(with.Crashes + with.Off <= without.Crashes + without.Off, $"{with} against {without}");
    }

    private static (int Laps, int Crashes, int Off, float Best, float Afloat, string Where) Drive(int car, bool stunt, bool outside)
    {
        var session = new RaceSession(OriginalInspiredTrack.Build(), VehicleSpec.Catalogue[car], RaceOptions.MediumNoTraffic with { Weather = Weather.Rain, InitialTime = 300f });
        if (outside) session.Car.Puddles = RoadWater.Road;
        session.ChooseTransmission(TransmissionMode.ManualAutoClutch);
        var driver = new ScriptedDriver { PreferStunt = stunt };
        int laps = 0, off = 0;
        var afloat = 0f;
        var where = "";
        for (var t = 0f; t < 300f && laps < 1 && session.Phase != SessionPhase.Finished; t += HandlingRig.Dt)
        {
            if (outside) session.Car.Wind = PrairieWind.At(session.Elapsed);
            session.Step(driver.Next(session), HandlingRig.Dt);
            foreach (var e in session.Events)
            {
                if (e == RaceEvent.LapCompleted) laps++;
                if (e == RaceEvent.LeftRoad) off++;
                if (e is RaceEvent.LeftRoad or RaceEvent.Crashed) where += $" {e} {session.CurrentPathKind} s={session.PathDistance:F0} v={session.Car.SpeedMph:F0} mph plan={driver.PlannedMph:F0} lat={session.Car.BodyHit.Lateral:F1} {session.LastCrash};";
            }
            foreach (var wheel in session.Car.Wheels) if (wheel.InContact) afloat = MathF.Max(afloat, wheel.Aquaplaning);
            if (session.Phase == SessionPhase.Replay) session.Abort();
        }
        return (laps, session.CrashCount, off, session.CreditBestLap, afloat, where);
    }
}
