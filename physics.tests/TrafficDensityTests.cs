using System.Numerics;
using GrudgeLap.Physics.Race;
using GrudgeLap.Physics.Track;
using GrudgeLap.Physics.Vehicle;
using Xunit;
using Xunit.Abstractions;

namespace GrudgeLap.Physics.Tests;

/// <summary>The menu's TRAFFIC line (0.102): how many drones each density has, that they behave on a full road as on the usual one, and that a credit starts clear of them.</summary>
public class TrafficDensityTests(ITestOutputHelper output)
{
    private const float Dt = 1f / 60f;
    private readonly ITestOutputHelper _out = output;

    [Theory]
    [InlineData(TrafficDensity.None, 0, 0)]
    [InlineData(TrafficDensity.Light, 1, 1)]
    [InlineData(TrafficDensity.Normal, 1, 1)]
    [InlineData(TrafficDensity.Heavy, 3, 1)]
    [InlineData(TrafficDensity.RushHour, 8, 1)]
    public void Every_step_is_busier_than_the_last(TrafficDensity density, int trucks, int buses)
    {
        var options = RaceOptions.Medium.WithTraffic(density) with { HeavyTraffic = true };
        var cars = new RaceSession(OriginalInspiredTrack.Build(), new VehicleSpec(), options).Traffic?.Cars ?? [];
        Assert.Equal(options.TrafficSameDirection + options.TrafficOncoming, cars.Count);
        Assert.Equal(trucks, cars.Count(c => c.Kind == TrafficKind.Truck));
        Assert.Equal(buses, cars.Count(c => c.Kind == TrafficKind.Bus));
        if (density == TrafficDensity.None) return;
        var (same, oncoming) = Traffic.CarsFor(density - 1);
        Assert.True(options.TrafficSameDirection > same && options.TrafficOncoming > oncoming);
    }

    /// <summary>The usual road is the one of 0.101: the same drones in the same places at the same speeds.</summary>
    [Fact]
    public void Normal_is_the_road_as_it_was()
    {
        var track = OriginalInspiredTrack.Build();
        var was = new Traffic(track, 5, 3, heavies: true).Cars;
        var now = new RaceSession(track, new VehicleSpec(), RaceOptions.Medium.WithTraffic(TrafficDensity.Normal) with { HeavyTraffic = true }).Traffic!.Cars;
        Assert.Equal(RaceOptions.Medium, RaceOptions.Medium.WithTraffic(TrafficDensity.Normal));
        Assert.Equal(was.Select(c => (c.Kind, c.Position, c.CruiseSpeed, c.Oncoming)), now.Select(c => (c.Kind, c.Position, c.CruiseSpeed, c.Oncoming)));
    }

    /// <summary>Ten minutes of a full road: each keeps its lane and its distance, whoever gathers behind the trucks, and the stream does not stand still.</summary>
    [Theory]
    [InlineData(TrafficDensity.Light)]
    [InlineData(TrafficDensity.Heavy)]
    [InlineData(TrafficDensity.RushHour)]
    public void They_keep_their_lane_and_their_distance(TrafficDensity density)
    {
        var track = OriginalInspiredTrack.Build();
        var (same, oncoming) = Traffic.CarsFor(density);
        var traffic = new Traffic(track, same, oncoming, heavies: true);
        var loop = traffic.LoopLength;
        float At(TrafficCar c) => c.Path.Kind switch
        {
            PathKind.Common => c.Distance,
            PathKind.Speed => track.Common.Length + c.Distance,
            _ => track.Common.Length + track.Speed.Length + c.Distance,
        };
        var (least, slowest) = (float.MaxValue, float.MaxValue);
        for (var i = 0; i < 60 * 600; i++)
        {
            traffic.Step(Dt);
            foreach (var car in traffic.Cars)
            {
                Assert.NotEqual(PathKind.Stunt, car.Path.Kind);
                Assert.InRange(Vector3.Dot(car.Position - car.Frame.Origin, car.Frame.Lateral), car.LaneOffset - 0.15f, car.LaneOffset + 0.15f);
                slowest = MathF.Min(slowest, car.Speed);
                foreach (var other in traffic.Cars)
                {
                    if (ReferenceEquals(car, other) || car.Oncoming != other.Oncoming) continue;
                    var along = ((car.Oncoming ? At(car) - At(other) : At(other) - At(car)) + loop) % loop;
                    least = MathF.Min(least, along - car.Body.HalfLength - other.Body.HalfLength);
                }
            }
        }
        _out.WriteLine($"{density}: least gap {least:F1} m, slowest {slowest * 3.6f:F0} km/h");
        Assert.True(least > 2.5f, $"two drones came within {least:F2} m");
        Assert.True(slowest > 15f, $"a drone slowed to {slowest:F1} m/s");
    }

    /// <summary>However busy the road, a credit's first seconds are the player's: nobody in the lane near the start, and nobody runs into a car that is still being started.</summary>
    [Theory]
    [InlineData(TrafficDensity.Normal)]
    [InlineData(TrafficDensity.Heavy)]
    [InlineData(TrafficDensity.RushHour)]
    public void A_credit_starts_on_a_clear_piece_of_road(TrafficDensity density)
    {
        var track = OriginalInspiredTrack.Build();
        var session = new RaceSession(track, new VehicleSpec(), RaceOptions.Medium.WithTraffic(density) with { HeavyTraffic = true });
        // On the road that leads to the start and away from it; the speed route passes under it 58 m off.
        var nearest = session.Traffic!.Cars.Where(c => c.Path.Kind != PathKind.Speed).Select(c => Vector3.Distance(c.Position, session.Car.Position)).DefaultIfEmpty(float.MaxValue).Min();
        _out.WriteLine($"{density}: the nearest drone stands {nearest:F0} m from the start");
        Assert.True(nearest > 80f, $"a drone stands {nearest:F0} m from the start");
        // The key is not turned for twenty seconds, in which the road drives by.
        session.ChooseTransmission(TransmissionMode.Automatic);
        for (var i = 0; i < 60 * 20; i++) session.Step(new DriverInputs { Gear = DriverInputs.NoGearChange }, Dt);
        Assert.Equal(SessionPhase.StartEngine, session.Phase);
        Assert.Equal(0, session.CrashCount);
        Assert.Equal(0f, session.Damage);
    }

    /// <summary>
    /// The train goes first (0.102): in half an hour of a full road no drone touches a wagon, whichever way it drives, none stands on the rails, and
    /// those that wait drive on when it has passed. The usual road likewise, whose drones drove through the train until 0.101.
    /// </summary>
    [Theory]
    [InlineData(TrafficDensity.Normal)]
    [InlineData(TrafficDensity.RushHour)]
    public void Nobody_drives_through_the_train(TrafficDensity density)
    {
        var track = OriginalInspiredTrack.Build();
        var (same, oncoming) = Traffic.CarsFor(density);
        var traffic = new Traffic(track, same, oncoming, heavies: true);
        var train = track.Train!;
        var (waited, longest, hardest, stood) = (0, 0f, 0f, new Dictionary<TrafficCar, float>());
        for (var i = 0; i < 60 * 1800; i++)
        {
            var before = traffic.Cars.Select(c => c.Speed).ToArray();
            traffic.Step(Dt);
            train.Step(Dt);
            for (var c = 0; c < traffic.Cars.Count; c++)
            {
                var car = traffic.Cars[c];
                hardest = MathF.Max(hardest, (before[c] - car.Speed) / Dt - car.Body.Braking);
                if (car.Path.Kind == PathKind.Speed && MathF.Abs(car.Distance - track.CrossingDistance) < 60f)
                {
                    var ground = track.Terrain.Height(car.Position.X, car.Position.Z);
                    for (var along = -car.Body.HalfLength; along <= car.Body.HalfLength; along += 0.5f)
                    {
                        Assert.False(train.Hits(car.Position + car.Forward * along, ground), $"{car.Kind}, oncoming {car.Oncoming}, in the train after {i * Dt:F0} s, {car.Distance - track.CrossingDistance:F1} m from the rails at {car.Speed:F1} m/s");
                    }
                    if (car.Speed < 0.2f) Assert.True(MathF.Abs(car.Distance - track.CrossingDistance) > car.Body.HalfLength + 4f, "it stands on the rails");
                }
                if (car.Speed < 0.2f) stood[car] = stood.GetValueOrDefault(car) + Dt;
                else if (stood.Remove(car, out var time))
                {
                    waited++;
                    longest = MathF.Max(longest, time);
                }
            }
        }
        _out.WriteLine($"{density}: {waited} stops for the train, the longest {longest:F0} s");
        Assert.True(waited > 0 && longest < 40f && stood.Count < traffic.Cars.Count / 2);
        Assert.True(hardest < 0.05f, "a drone braked harder than it can");
    }

    /// <summary>The demo's driver comes round on a full road: three laps' time on the speed route without a crash, in a quick car and in the slowest, dry and in the rain.</summary>
    [Theory]
    [InlineData(TrafficDensity.Heavy, 0, Weather.Dry)]
    [InlineData(TrafficDensity.Heavy, 6, Weather.Rain)]
    [InlineData(TrafficDensity.RushHour, 0, Weather.Dry)]
    [InlineData(TrafficDensity.RushHour, 4, Weather.Rain)]
    [InlineData(TrafficDensity.RushHour, 6, Weather.Dry)]
    public void The_demo_driver_comes_round_in_it(TrafficDensity density, int car, Weather weather)
    {
        var options = RaceOptions.Medium.WithTraffic(density) with { HeavyTraffic = true, Weather = weather, InitialTime = 1000f };
        var session = new RaceSession(OriginalInspiredTrack.Build(), VehicleSpec.Catalogue[car], options);
        var driver = new ScriptedDriver { PreferStunt = false };
        session.ChooseTransmission(TransmissionMode.Automatic);
        for (var i = 0; i < 60 * 600 && session.CompletedLaps < 3; i++)
        {
            session.Step(driver.Next(session), Dt);
            if (session.Events.Contains(RaceEvent.Crashed)) _out.WriteLine($"{session.Elapsed:F0} s: {session.LastCrash} at {session.CurrentPathKind} {session.PathDistance:F0} m");
        }
        _out.WriteLine($"{density}, {session.Car.Spec.Name}, {weather}: {session.CompletedLaps} laps in {session.Elapsed:F0} s, best {RaceSession.FormatLapTime(session.CreditBestLap)}, {session.CrashCount} crashes");
        Assert.Equal(3, session.CompletedLaps);
        Assert.Equal(0, session.CrashCount);
    }
}
