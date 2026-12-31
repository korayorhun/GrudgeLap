using System.Numerics;
using GrudgeLap.Physics.Race;
using GrudgeLap.Physics.Track;
using GrudgeLap.Physics.Vehicle;
using Xunit;
using Xunit.Abstractions;

namespace GrudgeLap.Physics.Tests;

/// <summary>The truck and the school bus among the drones (0.92): how many, where they go, how they follow, stop, and take a knock.</summary>
public class HeavyTrafficTests(ITestOutputHelper output)
{
    private const float Dt = 1f / 60f;
    private readonly ITestOutputHelper _out = output;

    private static RaceOptions Heavy => RaceOptions.Medium with { HeavyTraffic = true };

    [Fact]
    public void One_truck_and_one_bus_and_only_when_asked_for()
    {
        var track = OriginalInspiredTrack.Build();
        Assert.All(new Traffic(track, 5, 3).Cars, c => Assert.Equal(TrafficKind.Car, c.Kind));

        var mixed = new Traffic(track, 5, 3, heavies: true).Cars;
        Assert.Equal(8, mixed.Count);
        Assert.False(Assert.Single(mixed, c => c.Kind == TrafficKind.Truck).Oncoming);
        Assert.True(Assert.Single(mixed, c => c.Kind == TrafficKind.Bus).Oncoming);
        // The drone just ahead of the start is a car: a truck there would block the first seconds.
        Assert.Equal(TrafficKind.Car, mixed[0].Kind);
    }

    /// <summary>On a road with few drones they all are cars.</summary>
    [Theory]
    [InlineData(2, 1, 0, 0)]
    [InlineData(3, 1, 1, 0)]
    [InlineData(1, 2, 0, 1)]
    [InlineData(9, 9, 4, 1)]     // every fifth on a busier road (0.102)
    public void Heavies_only_where_the_road_is_busy(int sameDirection, int oncoming, int trucks, int buses)
    {
        var cars = new Traffic(OriginalInspiredTrack.Build(), sameDirection, oncoming, heavies: true).Cars;
        Assert.Equal(sameDirection + oncoming, cars.Count);
        Assert.Equal(trucks, cars.Count(c => c.Kind == TrafficKind.Truck));
        Assert.Equal(buses, cars.Count(c => c.Kind == TrafficKind.Bus));
    }

    /// <summary>The other drones are the very same as without the heavies: where they start and how fast they cruise.</summary>
    [Fact]
    public void The_cars_do_not_change()
    {
        var track = OriginalInspiredTrack.Build();
        var before = new Traffic(track, 5, 3).Cars;
        var after = new Traffic(track, 5, 3, heavies: true).Cars;
        for (var i = 0; i < before.Count; i++)
        {
            Assert.InRange(Vector3.Distance(before[i].Position, after[i].Position), 0f, after[i].Kind == TrafficKind.Car ? 0f : 0.2f);
            if (after[i].Kind == TrafficKind.Car) Assert.Equal(before[i].CruiseSpeed, after[i].CruiseSpeed);
            else Assert.InRange(after[i].CruiseSpeed, 18f, 22f);
        }
    }

    /// <summary>
    /// Ten minutes of road: no truck and no bus ever leaves the outer road for the stunt route (the ramp, the loop, the
    /// drawbridge), each keeps its lane, and no two drones of a lane come nearer than a standing gap, bumper to bumper.
    /// </summary>
    [Fact]
    public void They_keep_to_the_outer_road_and_their_distance()
    {
        var track = OriginalInspiredTrack.Build();
        var traffic = new Traffic(track, 5, 3, heavies: true);
        var loop = traffic.LoopLength;
        float At(TrafficCar c) => c.Path.Kind switch
        {
            PathKind.Common => c.Distance,
            PathKind.Speed => track.Common.Length + c.Distance,
            _ => track.Common.Length + track.Speed.Length + c.Distance,
        };
        var least = float.MaxValue;
        var segments = new HashSet<SegmentKind>();
        for (var i = 0; i < 60 * 600; i++)
        {
            traffic.Step(Dt);
            foreach (var car in traffic.Cars)
            {
                Assert.NotEqual(PathKind.Stunt, car.Path.Kind);
                // A long body on two axles cuts a bend by some centimetres in its middle.
                var play = car.Kind == TrafficKind.Car ? 0.01f : 0.15f;
                Assert.InRange(Vector3.Dot(car.Position - car.Frame.Origin, car.Frame.Lateral), car.LaneOffset - play, car.LaneOffset + play);
                Assert.True(car.Speed <= car.CruiseSpeed + 1e-3f);
                if (car.Kind != TrafficKind.Car) segments.Add(car.Frame.Kind);
                foreach (var other in traffic.Cars)
                {
                    if (ReferenceEquals(car, other) || car.Oncoming != other.Oncoming) continue;
                    var along = ((car.Oncoming ? At(car) - At(other) : At(other) - At(car)) + loop) % loop;
                    least = MathF.Min(least, along - car.Body.HalfLength - other.Body.HalfLength);
                }
            }
        }
        _out.WriteLine($"least gap {least:F1} m; the heavies rode on {string.Join(", ", segments)}");
        Assert.True(least > 2.5f, $"two drones came within {least:F2} m");
        Assert.DoesNotContain(SegmentKind.Loop, segments);
        Assert.DoesNotContain(SegmentKind.RampUp, segments);
        Assert.DoesNotContain(SegmentKind.RampDown, segments);
    }

    /// <summary>Over hills, crests and through dips both axles stand on the road, all the way round, across the paths' joints too.</summary>
    [Fact]
    public void Both_axles_stand_on_the_road()
    {
        var track = OriginalInspiredTrack.Build();
        var traffic = new Traffic(track, 5, 3, heavies: true);
        var heavies = traffic.Cars.Where(c => c.Kind != TrafficKind.Car).ToArray();
        var (worst, atMiddle, turn) = (0f, 0f, 0f);
        var paths = new[] { track.Common, track.Speed, track.Final };
        for (var i = 0; i < 60 * 240; i++)
        {
            var was = heavies.Select(c => c.Forward).ToArray();
            traffic.Step(Dt);
            foreach (var (car, forward) in heavies.Zip(was))
            {
                turn = MathF.Max(turn, MathF.Acos(MathF.Min(Vector3.Dot(car.Forward, forward), 1f)));
                if (i % 6 != 0) continue;       // two metres of road apart is close enough for the height
                var up = Vector3.Transform(Vector3.UnitY, car.Orientation);
                foreach (var axle in new[] { car.Body.FrontAxle, -car.Body.RearAxle })
                {
                    var foot = car.Position + car.Forward * axle - up * Traffic.RideHeight;
                    worst = MathF.Max(worst, Off(foot));
                    // How far off the wheels would be with the body posed at its middle, as a car's.
                    var ahead = car.Oncoming ? -car.Frame.Tangent : car.Frame.Tangent;
                    atMiddle = MathF.Max(atMiddle, Off(car.Frame.Origin + car.Frame.Lateral * car.LaneOffset + ahead * axle));
                }
            }
        }
        _out.WriteLine($"axles off the road by {worst * 100f:F1} cm at most; posed at the middle {atMiddle * 100f:F1} cm; at most {turn / Dt * 57.3f:F0} deg/s");
        Assert.True(worst < 0.03f, $"an axle stands {worst * 100f:F0} cm off the road");

        // The height over the nearest of the loop's three paths.
        float Off(Vector3 point)
        {
            var (nearest, off) = (float.MaxValue, 0f);
            foreach (var path in paths)
            {
                for (var index = 0; index < path.Frames.Count; index++)
                {
                    var frame = path.Frames[index];
                    var d = Vector3.DistanceSquared(frame.Origin, point);
                    if (d >= nearest) continue;
                    nearest = d;
                    var on = path.FrameAt(MathUtil.Clamp(frame.Distance + Vector3.Dot(point - frame.Origin, frame.Tangent), 0f, path.Length));
                    off = MathF.Abs(Vector3.Dot(point - on.Origin, on.Normal));
                }
            }
            return off;
        }
    }

    /// <summary>A truck and a bus coming up behind a stopped car brake no harder than their brakes can and stop short of it.</summary>
    [Theory]
    [InlineData(TrafficKind.Truck)]
    [InlineData(TrafficKind.Bus)]
    public void They_stop_behind_a_car_stopped_in_their_lane(TrafficKind kind)
    {
        var track = OriginalInspiredTrack.Build();
        var traffic = new Traffic(track, 5, 3, heavies: true);
        var heavy = traffic.Cars.Single(c => c.Kind == kind);
        // Until it is on a long piece of the speed route.
        for (var i = 0; i < 60 * 400 && !(heavy.Path.Kind == PathKind.Speed && heavy.Distance is > 250f && heavy.Distance < heavy.Path.Length - 250f); i++) traffic.Step(Dt);
        Assert.Equal(PathKind.Speed, heavy.Path.Kind);
        var standing = new RoadUser(heavy.Path, heavy.Distance + (heavy.Oncoming ? -160f : 160f), heavy.LaneOffset, Vector3.Zero);
        var hardest = 0f;
        for (var i = 0; i < 60 * 25; i++)
        {
            var before = heavy.Speed;
            traffic.Step(Dt, standing);
            hardest = MathF.Max(hardest, (before - heavy.Speed) / Dt);
        }
        var gap = MathF.Abs(standing.Distance - heavy.Distance) - heavy.Body.HalfLength - Traffic.HalfLength;
        _out.WriteLine($"{kind}: stopped {gap:F1} m short of the car, braked at up to {hardest:F1} m/s^2");
        Assert.True(heavy.Speed < 0.3f, $"it still rolls at {heavy.Speed:F2} m/s");
        Assert.InRange(gap, 2f, 8f);
        Assert.True(hardest <= heavy.Body.Braking + 0.01f);
    }

    /// <summary>The same knock from behind moves a car by metres a second and a loaded truck hardly at all.</summary>
    [Fact]
    public void A_knock_hardly_moves_a_truck()
    {
        var traffic = new Traffic(OriginalInspiredTrack.Build(), 5, 3, heavies: true);
        var truck = traffic.Cars.Single(c => c.Kind == TrafficKind.Truck);
        var car = traffic.Cars.First(c => c.Kind == TrafficKind.Car);
        var (truckWas, carWas) = (truck.Speed, car.Speed);
        Traffic.Knock(truck, truck.Forward * 5000f);
        Traffic.Knock(car, car.Forward * 5000f);
        Assert.Equal(4f, car.Speed - carWas, 2);
        Assert.InRange(truck.Speed - truckWas, 0.4f, 0.5f);
    }

    /// <summary>
    /// The player's car meets the whole of the bus and of the truck: beside the tail, where a car's box would long have ended,
    /// it touches; the same distance behind the tail it does not.
    /// </summary>
    [Theory]
    [InlineData(TrafficKind.Truck)]
    [InlineData(TrafficKind.Bus)]
    public void Their_whole_length_and_width_is_solid(TrafficKind kind)
    {
        var body = TrafficBody.Of(kind);
        Assert.Equal(CrashReason.HitTraffic, Meet(kind, body.HalfLength - 0.5f, body.HalfWidth - 0.1f));
        Assert.Equal(CrashReason.HitTraffic, Meet(kind, -body.HalfLength + 0.5f, -body.HalfWidth + 0.1f));
        Assert.Equal(CrashReason.None, Meet(kind, body.HalfLength + 3.5f, 0f));
        Assert.Equal(CrashReason.None, Meet(kind, 0f, body.HalfWidth + 1.6f));
    }

    /// <summary>Puts the car at an offset (ahead, right) from the drone's middle, standing across the drone's speed, and steps once.</summary>
    private static CrashReason Meet(TrafficKind kind, float ahead, float right)
    {
        var track = OriginalInspiredTrack.Build();
        var session = new RaceSession(track, new VehicleSpec(), Heavy);
        session.ChooseTransmission(TransmissionMode.Automatic);
        session.Step(new DriverInputs { Gear = DriverInputs.NoGearChange, Ignition = true }, Dt);
        for (var i = 0; i < 90; i++) session.Step(new DriverInputs { Brake = 1f, Gear = DriverInputs.NoGearChange }, Dt);      // the grace of the start
        var drone = session.Traffic!.Cars.Single(c => c.Kind == kind);
        var at = drone.Distance + (drone.Oncoming ? -ahead : ahead);
        session.Car.Reset(drone.Path.FrameAt(at), new PathCursor(drone.Path, drone.Path.FrameIndexAt(at)));
        // Head on at 40 m/s against the drone's way: any touch is over the crash speed.
        session.Car.LaunchAt(drone.Oncoming ? 40f : -40f, drone.LaneOffset + right);
        session.Step(new DriverInputs { Gear = DriverInputs.NoGearChange }, 1f / 240f);
        return session.Phase == SessionPhase.Replay ? session.LastCrash : CrashReason.None;
    }

    [Fact]
    public void Scripted_driver_threads_the_traffic_with_the_heavies()
    {
        var track = OriginalInspiredTrack.Build();
        foreach (var stunt in new[] { false, true })
        {
            var session = new RaceSession(track, new VehicleSpec(), Heavy);
            var driver = new ScriptedDriver { PreferStunt = stunt };
            session.ChooseTransmission(TransmissionMode.Automatic);
            var laps = 0;
            var passed = 0;
            var truck = session.Traffic!.Cars.Single(c => c.Kind == TrafficKind.Truck);
            var side = 0f;
            for (var i = 0; i < 60 * 150 && laps == 0; i++)
            {
                session.Step(driver.Next(session), Dt);
                if (session.Events.Contains(RaceEvent.LapCompleted)) laps++;
                var d = Vector3.Dot(truck.Position - session.Car.Position, truck.Forward);
                if (Vector3.Distance(truck.Position, session.Car.Position) < 30f && side > 0f && d <= 0f) passed++;
                side = Vector3.Distance(truck.Position, session.Car.Position) < 60f ? d : 0f;
            }
            _out.WriteLine($"stunt {stunt}: {laps} lap(s) in {session.Elapsed:F0} s, {session.CrashCount} crash(es) (last {session.LastCrash}), passed the truck {passed} time(s)");
            Assert.True(laps > 0, "no lap");
            Assert.True(session.CrashCount <= 1, $"crashes {session.CrashCount} (last {session.LastCrash})");
        }
    }

    /// <summary>
    /// At 20 frames a second the driver feels its brakes three times less often than in the other tests. Braking at once and
    /// hard for the truck, with the bus coming, it locked the wheels in the bend after the north straight and left the road.
    /// </summary>
    [Fact]
    public void Scripted_driver_stays_on_the_road_behind_the_truck_at_twenty_frames()
    {
        var session = new RaceSession(OriginalInspiredTrack.Build(), VehicleSpec.Catalogue[0], Heavy);
        var driver = new ScriptedDriver { PreferStunt = false };
        session.ChooseTransmission(TransmissionMode.ManualAutoClutch);
        var nearest = float.MaxValue;
        while (session.Elapsed < 92f)
        {
            session.Step(driver.Next(session), 1f / 20f);
            nearest = MathF.Min(nearest, Vector3.Distance(session.Traffic!.Cars.Single(c => c.Kind == TrafficKind.Truck).Position, session.Car.Position));
            Assert.False(session.Events.Contains(RaceEvent.LeftRoad), $"off the road after {session.Elapsed:F1} s at {session.Car.Position}, the truck {nearest:F0} m off");
        }
        Assert.InRange(nearest, 0f, 40f);
    }
}
