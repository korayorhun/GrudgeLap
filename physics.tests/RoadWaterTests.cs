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
    [InlineData(-4.74f, 393.9f, 0.43f)]
    [InlineData(4.96f, 530.2f, 0.718f)]
    [InlineData(4.63f, 2042.8f, 0.458f)]
    [InlineData(0.06f, 685.0f, 0.087f)]
    [InlineData(1.35f, 1091.9f, 0.515f)]
    [InlineData(2.13f, 2458.1f, 0.105f)]
    [InlineData(-1.04f, 2266.9f, 0.201f)]
    [InlineData(-1.77f, 1814.6f, 0.791f)]
    public void The_puddles_lie_where_the_road_shader_draws_them(float lateral, float distance, float depth) =>
        Assert.Equal(depth, RoadWater.Road.At(lateral, 5.5f, distance), 0.01f);

    [Fact]
    public void About_a_ninth_of_the_road_stands_under_water_and_more_of_the_wheel_tracks()
    {
        Assert.InRange(Share(-5.4f, 5.4f), 0.08f, 0.16f);
        var tracks = (Share(1.8f, 2.1f) + Share(-2.1f, -1.8f)) / 2f;
        var between = (Share(0.6f, 0.9f) + Share(-0.9f, -0.6f)) / 2f;
        Assert.True(tracks > between * 1.4f, $"{tracks:P0} of the wheel tracks, {between:P0} between them");
    }

    /// <summary>The common stretch is level for 80 m and climbs 5 to 10 in a hundred from 112 to 208 m: there the water runs off, and the field's puddles are not met.</summary>
    [Fact]
    public void No_puddle_stands_on_the_climb_and_those_on_the_level_stay_whole()
    {
        int onTheHill = 0, onTheLevel = 0;
        foreach (var frame in OriginalInspiredTrack.Build().Common.Frames)
        {
            for (var x = -5.4f; x <= 5.4f; x += 0.3f)
            {
                var drawn = RoadWater.Road.At(x, frame.HalfWidth, frame.Distance);
                var met = RoadWater.Road.At(x, frame.HalfWidth, frame.Distance, frame.Normal);
                if (frame.Distance < 80f)
                {
                    Assert.Equal(drawn, met, 0.001f);
                    if (drawn > 0f) onTheLevel++;
                }
                else if (frame.Distance is > 112f and < 208f)
                {
                    Assert.Equal(0f, met);
                    if (drawn > 0f) onTheHill++;
                }
            }
        }
        Assert.True(onTheHill > 100 && onTheLevel > 100, $"the field has {onTheHill} wet points on the hill, {onTheLevel} on the level");
    }

    /// <summary>The next path's field begins anew where one ends: a pool that lay across the joint would be cut off there. The four lengths are the shader's too (road_materials.py reads them from the track's export).</summary>
    [Fact]
    public void No_pool_reaches_the_place_where_two_paths_meet()
    {
        var track = OriginalInspiredTrack.Build();
        TrackPath[] paths = [track.Common, track.Speed, track.Stunt, track.Final];
        int beside = 0, beyond = 0;
        foreach (var path in paths)
        {
            Assert.Contains(RoadWater.Ends, end => MathF.Abs(end - path.Length) < 0.01f);
            for (var x = -5.4f; x <= 5.4f; x += 0.1f)
            {
                for (var s = 0f; s < 20f; s += 0.25f)
                {
                    var wet = (RoadWater.Road.At(x, 5.5f, s) > 0f ? 1 : 0) + (RoadWater.Road.At(x, 5.5f, path.Length - s) > 0f ? 1 : 0);
                    if (s < 2f) beside += wet;
                    if (s >= 8f) beyond += wet;
                }
            }
        }
        Assert.Equal(0, beside);
        // From eight metres on the pools are what they are everywhere: at least one point in twenty.
        Assert.True(beyond > 4 * 2 * 48 * 109 / 20, $"{beyond} wet points beyond the joints");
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
        // On the climb behind START the wheels meet the rain's film, half a millimetre, and never a puddle.
        Assert.InRange(with.Hill, 0.4f, 0.6f);
    }

    private static (int Laps, int Crashes, int Off, float Best, float Afloat, float Hill, string Where) Drive(int car, bool stunt, bool outside)
    {
        var session = new RaceSession(OriginalInspiredTrack.Build(), VehicleSpec.Catalogue[car], RaceOptions.MediumNoTraffic with { Weather = Weather.Rain, InitialTime = 300f });
        if (outside) session.Car.Puddles = RoadWater.Road;
        session.ChooseTransmission(TransmissionMode.ManualAutoClutch);
        var driver = new ScriptedDriver { PreferStunt = stunt };
        int laps = 0, off = 0;
        float afloat = 0f, hill = 0f;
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
            if (session.CurrentPathKind == PathKind.Common && session.PathDistance is > 118f and < 200f)
                foreach (var wheel in session.Car.Wheels) hill = MathF.Max(hill, wheel.WaterDepth);
            if (session.Phase == SessionPhase.Replay) session.Abort();
        }
        return (laps, session.CrashCount, off, session.CreditBestLap, afloat, hill, where);
    }
}
