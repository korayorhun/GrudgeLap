using System.Numerics;
using GrudgeLap.Physics.Race;
using GrudgeLap.Physics.Track;
using GrudgeLap.Physics.Vehicle;
using Xunit;
using Xunit.Abstractions;

namespace GrudgeLap.Physics.Tests;

/// <summary>A bridge from beside and from beneath (0.95): what a car on it meets is in VehicleTests.</summary>
public class DeckTests
{
    private const float Dt = 1f / 60f;
    /// <summary>The deck's outer face from the road's edge, and its underside under the road, as they are drawn (m).</summary>
    private const float Face = 0.45f, Soffit = 1.2f;
    private readonly ITestOutputHelper _out;

    public DeckTests(ITestOutputHelper output) => _out = output;

    private static RaceSession Session(TrackGeometry track, VehicleSpec? spec = null)
    {
        var session = new RaceSession(track, spec ?? new VehicleSpec(), RaceOptions.MediumNoTraffic);
        session.ChooseTransmission(TransmissionMode.Automatic);
        session.Step(new DriverInputs { Gear = DriverInputs.NoGearChange, Ignition = true }, Dt);
        Assert.Equal(SessionPhase.Driving, session.Phase);
        return session;
    }

    /// <summary>The middle of the deck next to the car in plan, how far beside it the car's middle is, and how far its tyres are under the road there.</summary>
    private static (float Beside, float Under) FromDeck(VehicleSim car, IReadOnlyList<RoadFrame> deck)
    {
        var f = deck.MinBy(x => Vector2.DistanceSquared(new Vector2(x.Origin.X, x.Origin.Z), new Vector2(car.Position.X, car.Position.Z)));
        var tyres = car.Position.Y - (car.Spec.SuspensionRest + car.Spec.WheelRadius - car.Spec.HubHeight - car.Spec.MassKg * MathUtil.Gravity / 4f / car.Spec.SuspensionStiffness);
        var d = car.Position - f.Origin;
        return MathF.Abs(Vector3.Dot(d with { Y = 0f }, Vector3.Normalize(f.Lateral with { Y = 0f }))) is var beside && MathF.Abs(Vector3.Dot(d with { Y = 0f }, Vector3.Normalize(f.Tangent with { Y = 0f }))) < 1.5f
            ? (beside, f.Origin.Y - tyres) : (float.MaxValue, 0f);
    }

    /// <summary>
    /// Both of the course's bridges run a metre over the meadow for most of their length. A car that comes out of the field at any speed and angle, anywhere along them and from
    /// either side, is stopped or turned by the flank, or drives through beneath where a road runs under the bridge; it is never inside the deck, and nothing throws it.
    /// </summary>
    [Theory]
    [InlineData(PathKind.Stunt)]
    [InlineData(PathKind.Final)]
    public void A_bridges_flank_holds_a_car_from_the_field(PathKind kind)
    {
        var track = OriginalInspiredTrack.Build();
        var path = track.Paths.Single(p => p.Kind == kind);
        var deck = path.Frames.Where(f => f.Kind == SegmentKind.Overpass).ToList();
        var (runs, crashes, knocks, beneath, jump) = (0, 0, 0, 0, 0f);
        for (var s = 4f; s < deck[^1].Distance - deck[0].Distance - 4f; s += 9f)
        {
            var f = path.FrameAt(deck[0].Distance + s);
            foreach (var side in new[] { -1f, 1f })
            foreach (var speed in new[] { 3f, 12f, 22f, 40f })
            foreach (var slant in new[] { -60f, 0f, 45f })
            {
                var session = Session(track);
                var car = session.Car;
                var way = Vector3.Normalize(Vector3.Transform(-f.Lateral * side, Quaternion.CreateFromAxisAngle(Vector3.UnitY, slant * MathUtil.Deg2Rad)) with { Y = 0f });
                var from = f.Origin + f.Lateral * (side * (f.HalfWidth + 3f)) - way * 6f;
                session.Place(from.X, from.Z, MathF.Atan2(way.X, way.Z) * MathUtil.Rad2Deg, speed);
                runs++;
                var (crashed, knocked, under) = (false, false, false);
                for (var i = 0; i < 60 * 3; i++)
                {
                    var before = car.Position;
                    session.Step(new DriverInputs { Gear = DriverInputs.NoGearChange }, Dt);
                    crashed |= session.Events.Contains(RaceEvent.Crashed);
                    knocked |= session.Events.Contains(RaceEvent.Knocked);
                    jump = MathF.Max(jump, (car.Position - before - car.Velocity * Dt).Length());
                    var (beside, below) = FromDeck(car, deck);
                    // One that has climbed a bank and turned over in the air comes down where it will.
                    if (car.Up.Y < 0.5f) break;
                    if (beside > f.HalfWidth + Face - 0.1f || below < 0.45f) continue;
                    Assert.True(below > Soffit + car.Spec.RoofHeight - 0.6f, $"{kind} at {s:F0} m, side {side}, {speed} m/s, {slant} deg: inside the deck after {i * Dt:F2} s, {beside:F2} m from its middle, {below:F2} m under the road");
                    under = true;
                }
                if (crashed) crashes++;
                if (knocked) knocks++;
                if (under) beneath++;
            }
        }
        _out.WriteLine($"{kind}: {runs} runs at the flank, {crashes} crashes, {knocks} with a knock, {beneath} through beneath, moved on {jump:F2} m at most in one frame besides its speed");
        Assert.True(crashes > runs / 5, "a car at 80 km/h is wrecked on the concrete");
        Assert.True(knocks > runs / 10, "a slow one is only knocked");
        Assert.True(jump < 0.75f, $"thrown {jump:F2} m in one frame");
    }

    /// <summary>Under a high bridge a car drives through; towards the bridge's end, where the deck comes down to the ground, it stands before the abutment.</summary>
    [Theory]
    [InlineData(5f)]
    [InlineData(20f)]
    public void Beneath_a_bridge_a_car_drives_until_its_roof_meets_the_deck(float speed)
    {
        var common = new TrackBuilder(PathKind.Common, Vector3.Zero, 0f).Straight(120f).Overpass(300f, 6f).Straight(300f);
        var fast = TrackBuilder.ContinueFrom(common.Path, PathKind.Speed).Straight(50f);
        var stunt = TrackBuilder.ContinueFrom(common.Path, PathKind.Stunt).Straight(50f);
        var final = TrackBuilder.ContinueFrom(fast.Path, PathKind.Final).Straight(50f);
        var track = new TrackGeometry(common.Path, fast.Path, stunt.Path, final.Path, rollingGround: 0f);
        var deck = common.Path.Frames.Where(f => f.Kind == SegmentKind.Overpass).ToList();

        // Across, beneath the middle: nothing there.
        var across = Session(track);
        across.Place(20f, 270f, -90f, 15f);
        for (var i = 0; i < 60 * 3; i++) across.Step(new DriverInputs { Throttle = 0.4f, Gear = DriverInputs.NoGearChange }, Dt);
        Assert.True(across.Car.Position.X < -8f, "the bridge's middle let nobody through");
        Assert.Equal(0f, across.Damage);

        // Along, beneath it, towards its beginning.
        var along = Session(track);
        along.Place(0f, 190f, 180f, speed);
        var lowest = float.MaxValue;
        var ended = false;
        for (var i = 0; i < 60 * 12 && !ended; i++)
        {
            along.Step(new DriverInputs { Throttle = along.Car.Speed < speed ? 0.5f : 0f, Gear = DriverInputs.NoGearChange }, Dt);
            var (_, below) = FromDeck(along.Car, deck);
            lowest = MathF.Min(lowest, below);
            ended = along.Phase != SessionPhase.Driving || along.Damage > 0f;
        }
        for (var i = 0; i < 60 * 2; i++)
        {
            along.Step(new DriverInputs { Gear = DriverInputs.NoGearChange }, Dt);
            if (along.Phase is SessionPhase.Driving or SessionPhase.Replay) lowest = MathF.Min(lowest, FromDeck(along.Car, deck).Under);
        }
        _out.WriteLine($"along beneath the bridge at {speed} m/s: {lowest:F2} m under the road at the least, damage {along.Damage:F2}, crash {along.LastCrash}");
        Assert.True(ended, "met the abutment");
        Assert.True(lowest > Soffit + 0.5f, $"in the deck: {lowest:F2} m under its road");
        Assert.Equal(speed > 15f ? CrashReason.HitBuilding : CrashReason.None, along.LastCrash);
    }
}
