using System.Diagnostics;
using System.Numerics;
using GrudgeLap.Physics.Race;
using GrudgeLap.Physics.Track;
using GrudgeLap.Physics.Vehicle;
using Xunit;
using Xunit.Abstractions;

namespace GrudgeLap.Physics.Tests;

/// <summary>What stands beside the road: marker posts, letter boxes, fences and gates, which give way to the car, and poles and trees, which do not.</summary>
public sealed class RoadsideTests
{
    private const float Dt = 1f / 60f;
    private readonly ITestOutputHelper _out;

    public RoadsideTests(ITestOutputHelper output) => _out = output;

    /// <summary>A credit on a long level straight along +z, driving, with these things beside (and across) the road.</summary>
    private static RaceSession Session(IReadOnlyList<RoadsideThing> things, VehicleSpec? spec = null, TrackGeometry? track = null)
    {
        var session = new RaceSession(track ?? HandlingRig.Proving(), spec ?? new VehicleSpec(), RaceOptions.MediumNoTraffic);
        session.SetRoadside(things);
        session.ChooseTransmission(TransmissionMode.Automatic);
        session.Step(new DriverInputs { Gear = DriverInputs.NoGearChange, Ignition = true }, Dt);
        Assert.Equal(SessionPhase.Driving, session.Phase);
        return session;
    }

    private static RoadsideThing Post(RoadsideKind kind, float x, float z) => new(kind, new Vector3(x, 0f, z), new Vector3(x, 0f, z));

    /// <summary>A row of bays from (x, z) on, each <paramref name="length"/> long, in the direction of <paramref name="yawDeg"/> (0 along +x, 90 along +z).</summary>
    private static List<RoadsideThing> Row(RoadsideKind kind, int bays, float x, float z, float yawDeg = 0f, float length = 3f)
    {
        var way = new Vector3(MathF.Cos(yawDeg * MathUtil.Deg2Rad), 0f, MathF.Sin(yawDeg * MathUtil.Deg2Rad)) * length;
        var from = new Vector3(x, 0f, z);
        return Enumerable.Range(0, bays).Select(i => new RoadsideThing(kind, from + way * i, from + way * (i + 1))).ToList();
    }

    /// <summary>One thing of a kind in the middle of the road, <paramref name="z"/> metres on.</summary>
    private static RoadsideThing Across(RoadsideKind kind, float z) =>
        kind is RoadsideKind.WireFence or RoadsideKind.RailFence or RoadsideKind.Gate ? Row(kind, 1, -1.5f, z)[0] : Post(kind, 0f, z);

    /// <summary>Lets the car roll with the throttle shut and the wheel straight; what gave way.</summary>
    private static List<RoadsideHit> Roll(RaceSession session, float seconds, List<RaceEvent>? events = null, Action? each = null)
    {
        var hits = new List<RoadsideHit>();
        for (var i = 0; i < seconds / Dt; i++)
        {
            session.Step(new DriverInputs { Gear = DriverInputs.NoGearChange }, Dt);
            hits.AddRange(session.RoadsideHits);
            events?.AddRange(session.Events);
            Assert.Equal(session.RoadsideHits.Count > 0, session.Events.Contains(RaceEvent.RoadsideHit));
            each?.Invoke();
        }
        return hits;
    }

    private static Footprint Plan(VehicleSim car) => Footprint.Of(car.Position, car.Forward, car.Spec.BodyFront, car.Spec.BodyRear, car.Spec.BodyHalfWidth);

    /// <summary>What the car's moving and turning over the ground holds (J).</summary>
    private static float Energy(VehicleSim car) =>
        Energy(car.Spec, car.VelocityAt(car.CentreOfMass)) + 0.5f * car.Spec.InertiaYaw * car.AngularVelocity.Y * car.AngularVelocity.Y;

    private static float Energy(VehicleSpec spec, Vector3 velocity) => 0.5f * spec.MassKg * (velocity.X * velocity.X + velocity.Z * velocity.Z);

    [Theory]
    [InlineData(RoadsideKind.Marker)]
    [InlineData(RoadsideKind.Mailbox)]
    [InlineData(RoadsideKind.WireFence)]
    [InlineData(RoadsideKind.RailFence)]
    [InlineData(RoadsideKind.Gate)]
    public void Gives_way_to_a_fast_car_and_costs_it_just_its_energy(RoadsideKind kind)
    {
        var session = Session([Across(kind, 112f)]);
        session.Place(0f, 100f, 0f, 22f);
        var events = new List<RaceEvent>();
        var after = 0f;
        var hits = Roll(session, 1.5f, events, () =>
        {
            if (session.RoadsideHits.Count > 0) after = Energy(session.Car);
        });
        var hit = Assert.Single(hits);
        var strength = Roadside.Strength(kind);
        // Square on: the whole car moved at the speed of the point that was struck.
        var cost = Energy(session.Car.Spec, hit.Velocity) - after;
        _out.WriteLine($"{kind}: struck at {hit.Velocity.Length() * 3.6f:F1} km/h, cost {cost:F0} J of {strength.Energy:F0}, now at {session.Car.Speed * 3.6f:F1} km/h, damage {session.Damage:F3}");
        Assert.InRange(cost / strength.Energy, 0.97f, 1.03f);
        Assert.Equal(0, hit.Index);
        Assert.InRange(hit.Point.Z, 111.8f, 112.2f);
        Assert.InRange(hit.Point.X, -0.1f, 0.1f);
        Assert.True(session.Roadside.IsBroken(0));
        Assert.Equal(strength.Damage, session.Damage, 4);
        Assert.DoesNotContain(RaceEvent.Knocked, events);
        Assert.Equal(SessionPhase.Driving, session.Phase);
        Assert.True(session.Car.Position.Z > 120f, "the car did not go on through it");
        Assert.True(MathF.Abs(session.Car.AngularVelocity.Y) < 0.05f && MathF.Abs(session.Car.Position.X) < 0.3f, "a blow in the middle turned the car");
    }

    [Theory]
    [InlineData(RoadsideKind.Mailbox, 1.1f)]
    [InlineData(RoadsideKind.WireFence, 2f)]
    [InlineData(RoadsideKind.RailFence, 3.4f)]
    [InlineData(RoadsideKind.Gate, 2.6f)]
    public void Holds_a_slow_car(RoadsideKind kind, float speed)
    {
        var session = Session([Across(kind, 105f)]);
        session.Place(0f, 105f - session.Car.Spec.BodyFront - 1f, 0f, speed);
        var events = new List<RaceEvent>();
        var furthest = 0f;
        var hits = Roll(session, 4f, events, () => furthest = MathF.Max(furthest, session.Car.Position.Z + session.Car.Spec.BodyFront));
        _out.WriteLine($"{kind} at {speed:F1} m/s: the nose came to {furthest - 105f:F2} m of its line, damage {session.Damage:F3}, now {session.Car.Speed:F2} m/s");
        Assert.Empty(hits);
        Assert.False(session.Roadside.IsBroken(0));
        Assert.InRange(furthest, 104.7f, 105.02f);
        Assert.Equal(SessionPhase.Driving, session.Phase);
        // No more harm than breaking it does, and the knock is said to be the thing's.
        Assert.InRange(session.Damage, 0f, Roadside.Strength(kind).Damage);
        if (events.Contains(RaceEvent.Knocked)) Assert.Equal((KnockKind.Roadside, 0), (session.LastKnock.Kind, session.LastKnock.Index));
    }

    /// <summary>What decides is half the mass of the whole car times the square of its speed at right angles to the fence, whatever part of the car comes first.</summary>
    [Theory]
    [InlineData(RoadsideKind.WireFence, 0, 90f)]
    [InlineData(RoadsideKind.RailFence, 0, 90f)]
    [InlineData(RoadsideKind.RailFence, 2, 90f)]
    [InlineData(RoadsideKind.RailFence, 0, 35f)]
    [InlineData(RoadsideKind.Gate, 1, 60f)]
    [InlineData(RoadsideKind.Mailbox, 0, 90f)]
    public void Breaks_by_the_energy_the_car_brings_across_it(RoadsideKind kind, int car, float angle)
    {
        var spec = VehicleSpec.Catalogue[car];
        var takes = MathF.Sqrt(2f * Roadside.Strength(kind).Energy / spec.MassKg) / MathF.Sin(angle * MathUtil.Deg2Rad);
        bool Breaks(float speed)
        {
            // A line of them along +x; the car comes at it from 0.3 m off, its left front corner first (its whole front at 90 degrees).
            var heading = (90f - angle) * MathUtil.Deg2Rad;
            var ahead = new Vector2(MathF.Sin(heading), MathF.Cos(heading));
            var first = ahead * spec.BodyFront - new Vector2(ahead.Y, -ahead.X) * (angle < 90f ? spec.BodyHalfWidth : 0f);
            var session = Session(kind == RoadsideKind.Mailbox ? [Post(kind, 0f, 110f)] : Row(kind, 8, -10.5f, 110f), spec);
            session.Place(-first.X, 110f - first.Y - 0.3f, 90f - angle, speed);
            return Roll(session, 0.6f).Count > 0;
        }
        _out.WriteLine($"{kind} and {spec.Name} at {angle:F0} degrees: {takes:F2} m/s");
        Assert.True(Breaks(takes * 1.07f), $"held at {takes * 1.07f:F2} m/s");
        Assert.False(Breaks(takes * 0.93f), $"broke at {takes * 0.93f:F2} m/s");
    }

    /// <summary>A gate caught by one front corner alone costs what it always does, and turns the car a little to that side.</summary>
    [Theory]
    [InlineData(0.45f, 1)]
    [InlineData(-3.45f, -1)]
    public void A_corner_that_takes_the_blow_turns_the_car_a_little(float from, int side)
    {
        var session = Session(Row(RoadsideKind.Gate, 1, from, 112f));
        session.Place(0f, 100f, 0f, 22f);
        var (after, turn, most) = (0f, 0f, 0f);
        var hits = Roll(session, 1.5f, null, () =>
        {
            if (session.RoadsideHits.Count > 0) (after, turn) = (Energy(session.Car), session.Car.AngularVelocity.Y);
            var f = session.Car.Forward;
            most = MathF.Max(most, MathF.Abs(MathF.Atan2(f.X, f.Z)) * MathUtil.Rad2Deg);
        });
        var hit = Assert.Single(hits);
        var cost = Energy(session.Car.Spec, hit.Velocity) - after;
        _out.WriteLine($"struck at x {hit.Point.X:F2}: cost {cost:F0} J, turned at {turn * MathUtil.Rad2Deg:F1} deg/s, {most:F1} degrees at most");
        Assert.InRange(cost / Roadside.Strength(RoadsideKind.Gate).Energy, 0.97f, 1.03f);
        Assert.InRange(hit.Point.X * side, 0.45f, 1f);
        // Headings grow to the right, and so does the angular velocity about the axis up.
        Assert.InRange(turn * side, 0.03f, 0.5f);
        Assert.InRange(most, 0.2f, 12f);
    }

    /// <summary>At a shallow angle there is little energy across a rail fence: it leads the car along like a rail, over all its posts, and stands. At a steep one it breaks.</summary>
    [Fact]
    public void A_fence_leads_the_car_along_at_a_shallow_angle_and_breaks_at_a_steep_one()
    {
        var things = Row(RoadsideKind.RailFence, 60, 4f, 90f, 90f);
        var session = Session(things);
        session.Place(0f, 100f, 6f, 22f);
        var (deepest, beside) = (0f, 0);
        var hits = Roll(session, 4f, null, () =>
        {
            var plan = Plan(session.Car);
            for (var i = 0; i < things.Count; i++)
            {
                if (plan.Overlaps(session.Roadside.Plan(i, plan), out _, out var depth, out _)) deepest = MathF.Max(deepest, depth);
            }
            if (session.Car.Position.X > 4f - 0.125f - session.Car.Spec.BodyHalfWidth - 0.1f) beside++;
        });
        _out.WriteLine($"6 degrees at 79 km/h: x {session.Car.Position.X:F2}, z {session.Car.Position.Z:F0}, {session.Car.Speed * 3.6f:F0} km/h, damage {session.Damage:F2}, {beside} steps beside it, {deepest:F2} m into it at most");
        Assert.Empty(hits);
        Assert.Equal(SessionPhase.Driving, session.Phase);
        Assert.True(beside > 0, "the car never came to the fence");
        Assert.True(session.Car.Position.X < 4f - session.Car.Spec.BodyHalfWidth, "the car is through the fence");
        Assert.True(deepest < 0.1f, $"the car sank {deepest:F2} m into the fence");
        Assert.True(session.Car.Position.Z > 165f && session.Car.Speed > 16f, "a post stopped the car");
        Assert.True(session.Damage < 0.1f, $"damage {session.Damage:F2} from sliding along a fence");

        session = Session(things);
        session.Place(0f, 100f, 40f, 22f);
        hits = Roll(session, 2f);
        _out.WriteLine($"40 degrees: {hits.Count} bays broken, x {session.Car.Position.X:F1}, {session.Car.Speed * 3.6f:F0} km/h");
        Assert.InRange(hits.Count, 1, 4);
        Assert.True(session.Car.Position.X > 8f, "the car did not come through");
        Assert.Equal(SessionPhase.Driving, session.Phase);
    }

    /// <summary>What breaks goes with the car: bursting through a fence aslant at speed, its corner first, does not throw it round, and it goes on the way it went.</summary>
    [Theory]
    [InlineData(RoadsideKind.RailFence, 15f)]
    [InlineData(RoadsideKind.RailFence, 25f)]
    [InlineData(RoadsideKind.WireFence, 10f)]
    public void Bursting_through_aslant_does_not_spin_the_car(RoadsideKind kind, float angle)
    {
        var session = Session(Row(kind, 60, 4f, 90f, 90f));
        session.Place(0f, 100f, angle, 36f);
        var spin = 0f;
        var hits = Roll(session, 1.5f, null, () => spin = MathF.Max(spin, MathF.Abs(session.Car.AngularVelocity.Y)));
        var course = MathF.Atan2(session.Car.Velocity.X, session.Car.Velocity.Z) * MathUtil.Rad2Deg;
        _out.WriteLine($"{kind} at {angle:F0} degrees and 130 km/h: {hits.Count} bays, {spin * MathUtil.Rad2Deg:F0} deg/s at most, course {course:F1}, damage {session.Damage:F2}");
        Assert.InRange(hits.Count, 2, 6);
        Assert.True(spin < 0.7f, $"the fence spun the car at {spin * MathUtil.Rad2Deg:F0} deg/s");
        Assert.InRange(course, angle - 6f, angle + 6f);
        Assert.True(session.Car.Position.X > 6f);
    }

    /// <summary>Of five bays in a row the one that is hit goes and its neighbours stand; the gap it leaves lets the car through the next time. At a post both its bays go.</summary>
    [Fact]
    public void Of_a_row_only_what_is_hit_breaks()
    {
        var session = Session(Row(RoadsideKind.RailFence, 5, -7.5f, 112f));
        session.Place(0f, 100f, 0f, 22f);
        Assert.Equal([2], Roll(session, 1.5f).Select(h => h.Index));
        Assert.Equal([false, false, true, false, false], Enumerable.Range(0, 5).Select(session.Roadside.IsBroken));
        session.Place(0f, 100f, 0f, 22f);
        var events = new List<RaceEvent>();
        Assert.Empty(Roll(session, 1.5f, events));
        Assert.DoesNotContain(RaceEvent.Knocked, events);
        Assert.True(session.Car.Position.Z > 125f);

        session = Session(Row(RoadsideKind.RailFence, 5, -7.5f, 112f));
        session.Place(1.5f, 100f, 0f, 22f);
        var before = Energy(session.Car);
        Assert.Equal([2, 3], Roll(session, 1f).Select(h => h.Index).Order());
        Assert.True(before - Energy(session.Car) > 2f * Roadside.Strength(RoadsideKind.RailFence).Energy);
        Assert.Equal(2f * Roadside.Strength(RoadsideKind.RailFence).Damage, session.Damage, 4);
    }

    /// <summary>Two bays that meet at a post and hold are one wall: the car that stops with its nose at the post is held by its middle, and not turned by the bay that is looked at first.</summary>
    [Fact]
    public void A_fence_that_holds_is_one_wall_across_its_posts()
    {
        var session = Session(Row(RoadsideKind.RailFence, 4, -6f, 105f));
        session.Place(0f, 105f - session.Car.Spec.BodyFront - 1f, 0f, 3.5f);
        var (spin, knocks) = (0f, 0);
        Assert.Empty(Roll(session, 2f, null, () =>
        {
            spin = MathF.Max(spin, MathF.Abs(session.Car.AngularVelocity.Y));
            if (session.Events.Contains(RaceEvent.Knocked)) knocks++;
        }));
        _out.WriteLine($"{knocks} knocks, turned at {spin * MathUtil.Rad2Deg:F1} deg/s at most");
        Assert.True(knocks > 0, "the car never came to the fence");
        Assert.True(spin < 0.1f, $"the fence turned the car at {spin * MathUtil.Rad2Deg:F0} deg/s");
    }

    /// <summary>The tail of a car that spins strikes harder than the whole car moves. The rail fence that holds it does it no more harm than one that breaks.</summary>
    [Fact]
    public void A_fence_that_holds_does_no_more_harm_than_one_that_breaks()
    {
        var session = Session(Row(RoadsideKind.RailFence, 6, -9f, 101.5f));
        session.Place(0f, 100f, 90f, 0.5f);
        var car = session.Car;
        var twist = car.Right * (5f * car.Spec.InertiaYaw * 0.5f);
        car.ApplyImpulse(car.CentreOfMass + car.Forward, twist);
        car.ApplyImpulse(car.CentreOfMass - car.Forward, -twist);
        var first = 0f;
        Assert.Empty(Roll(session, 1f, null, () =>
        {
            if (first == 0f) first = session.Damage;
        }));
        _out.WriteLine($"struck at {session.LastKnock.Speed:F1} m/s: damage {first:F3}, in the end {session.Damage:F3}");
        Assert.True(session.LastKnock is { Kind: KnockKind.Roadside, Speed: > 6f }, $"knocked against {session.LastKnock}");
        Assert.Equal(Roadside.Strength(RoadsideKind.RailFence).Damage, first, 4);
    }

    /// <summary>A car that comes down a fence's own line takes one bay after the other, each by its end post, until its energy is spent.</summary>
    [Fact]
    public void Down_its_own_line_a_fence_gives_way_bay_by_bay()
    {
        var session = Session(Row(RoadsideKind.RailFence, 40, 0f, 110f, 90f));
        session.Place(0f, 100f, 0f, 20f);
        var before = Energy(session.Car);
        var hits = Roll(session, 12f);
        _out.WriteLine($"{hits.Count} bays for {before / 1000f:F0} kJ, the car stands at z {session.Car.Position.Z:F1}, damage {session.Damage:F2}, {session.Phase}");
        Assert.Equal(Enumerable.Range(0, hits.Count), hits.Select(h => h.Index));
        Assert.InRange(hits.Count, 5, (int)(before / Roadside.Strength(RoadsideKind.RailFence).Energy));
        Assert.Equal(SessionPhase.Driving, session.Phase);
        Assert.InRange(session.Car.Position.Z + session.Car.Spec.BodyFront, 110f + 3f * hits.Count - 3f, 110f + 3f * hits.Count + 0.1f);
    }

    [Theory]
    [InlineData(RoadsideKind.Pole, CrashReason.HitBuilding)]
    [InlineData(RoadsideKind.Tree, CrashReason.HitTree)]
    public void A_pole_and_a_tree_stand_whatever_hits_them(RoadsideKind kind, CrashReason reason)
    {
        var session = Session([Post(kind, 0.3f, 112f)]);
        session.Place(0f, 100f, 0f, 9f);
        var events = new List<RaceEvent>();
        Assert.Empty(Roll(session, 3f, events));
        _out.WriteLine($"{kind} at 9 m/s: knock at {session.LastKnock.Speed:F1} m/s, damage {session.Damage:F2}");
        Assert.Contains(RaceEvent.Knocked, events);
        Assert.Equal((KnockKind.Roadside, 0), (session.LastKnock.Kind, session.LastKnock.Index));
        Assert.InRange(session.LastKnock.Speed, 7f, 9f);
        Assert.Equal(session.Damage, 0.4f * session.LastKnock.Speed * session.LastKnock.Speed / (15f * 15f), 2);
        Assert.InRange(session.Damage, 0.05f, 0.4f);
        Assert.Equal(SessionPhase.Driving, session.Phase);
        Assert.True(session.Car.Position.Z + session.Car.Spec.BodyFront < 112f, "the car went through it");

        session.Place(0f, 100f, 0f, 24f);
        events.Clear();
        Assert.Empty(Roll(session, 1.5f, events));
        Assert.Contains(RaceEvent.Crashed, events);
        Assert.Equal((SessionPhase.Replay, reason), (session.Phase, session.LastCrash));
        Assert.False(session.Roadside.IsBroken(0));
    }

    /// <summary>
    /// However fast it comes, forwards, sideways or turning, a car never stands in a pole or in the trunk of a tree after a step: at speed the
    /// first look finds it metres inside, and the shallowest way out would be past it, through the car's flank.
    /// </summary>
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void Nothing_that_stands_is_driven_through(bool prop)
    {
        var random = new Random(7);
        var (struck, crashes, deepest) = (0, 0, 0f);
        for (var run = 0; run < 250; run++)
        {
            float R(float a, float b) => a + (b - a) * random.NextSingle();
            var at = new Vector2(R(-1.2f, 1.2f), 125f);
            var half = prop ? 0.3f : 0.15f;
            var track = HandlingRig.Proving();
            if (prop) track.Props.Add(new TrackProp(PropKind.Tree, new Vector3(at.X, 0f, at.Y), 0f, new Vector3(6.5f, 9f, 6.5f), "tree"));
            var kind = random.Next(2) == 0 ? RoadsideKind.Pole : RoadsideKind.Tree;
            var session = Session(prop ? [] : [Post(kind, at.X, at.Y)], VehicleSpec.Catalogue[random.Next(VehicleSpec.Catalogue.Length)], track);
            var car = session.Car;
            session.Place(0f, 110f, 0f, R(5f, 65f));
            // Every other one slides: its nose is not where it goes.
            if (run % 2 == 0)
            {
                var v = car.Velocity;
                session.Place(0f, 110f, R(0f, 360f), v.Length());
                car.ApplyImpulse(car.CentreOfMass, (v - car.Velocity) * car.Spec.MassKg);
            }
            var met = false;
            Roll(session, 1.2f, null, () =>
            {
                met |= session.Events.Contains(RaceEvent.Knocked) || session.Events.Contains(RaceEvent.Crashed);
                var plan = Plan(car);
                if (plan.Overlaps(new Footprint(at, plan.Axis, half, half), out _, out var depth, out _)) deepest = MathF.Max(deepest, depth);
            });
            if (met) struck++;
            if (session.Phase == SessionPhase.Replay) crashes++;
        }
        _out.WriteLine($"{struck} of 250 struck it, {crashes} crashed, none deeper in than {deepest:F2} m after a step");
        Assert.True(struck > 150 && crashes > 100, "too few of the runs met it to say anything");
        Assert.True(deepest < 0.15f, $"a car stood {deepest:F2} m in it");
    }

    /// <summary>
    /// At 230 km/h a car that slides sideways moves on by more than half its width between two looks, so the first that finds the pole in it
    /// may find it past the middle: the car goes back the way it came all the same, wherever the looks fall.
    /// </summary>
    [Fact]
    public void A_pole_met_sideways_is_never_put_out_on_the_far_side()
    {
        for (var phase = 0; phase < 24; phase++)
        {
            var session = Session([Post(RoadsideKind.Pole, 0.4f, 125f)], VehicleSpec.Catalogue[2]);
            var car = session.Car;
            session.Place(0f, 110f + 0.05f * phase, 90f, 64f);
            car.ApplyImpulse(car.CentreOfMass, (new Vector3(0f, 0f, 64f) - car.Velocity) * car.Spec.MassKg);
            Roll(session, 0.4f);
            Assert.Equal(SessionPhase.Replay, session.Phase);
            Assert.True(car.Position.Z < 125f - car.Spec.BodyHalfWidth, $"set off {0.05f * phase:F2} m on, the car came out {car.Position.Z - 125f:F2} m past the pole");
        }
    }

    /// <summary>The plan's corners are square and a car's are round: a pole, a trunk or the end of a gate that covers less than a hand's breadth of one slides off, wherever the looks fall. More of it is a blow.</summary>
    [Theory]
    [InlineData(RoadsideKind.Pole, 0.15f)]
    [InlineData(RoadsideKind.Tree, 0.15f)]
    [InlineData(RoadsideKind.Gate, 0f)]
    public void What_only_brushes_a_corner_slides_off(RoadsideKind kind, float half)
    {
        for (var phase = 0; phase < 10; phase++)
        {
            foreach (var (cover, struck) in new[] { (0.08f, false), (0.3f, true) })
            {
                foreach (var side in new[] { -1, 1 })
                {
                    var x = new VehicleSpec().BodyHalfWidth + half - cover;
                    var session = Session([kind == RoadsideKind.Gate ? Row(kind, 1, side > 0 ? x : -x - 3f, 112f)[0] : Post(kind, side * x, 112f)]);
                    session.Place(0f, 100f + 0.05f * phase, 0f, 28f);
                    Roll(session, 0.8f);
                    var where = $"set off {0.05f * phase:F2} m on, {cover:F2} m of the {kind} in the way";
                    Assert.True(struck == (session.Phase == SessionPhase.Replay || session.Roadside.IsBroken(0)), where);
                    if (struck) continue;
                    Assert.True(session.Damage == 0f && session.Car.Speed > 25f && session.Car.Position.Z > 115f, where);
                }
            }
        }
        if (kind == RoadsideKind.Gate) return;
        // At a walk it is shoved aside bit by bit and comes past as well.
        var slow = Session([Post(kind, new VehicleSpec().BodyHalfWidth + half - 0.08f, 104f)]);
        slow.Place(0f, 100f, 0f, 2.5f);
        var (last, step) = (0f, 0f);
        Assert.Empty(Roll(slow, 4f, null, () =>
        {
            step = MathF.Max(step, MathF.Abs(slow.Car.Position.X - last));
            last = slow.Car.Position.X;
        }));
        _out.WriteLine($"{kind} at 2.5 m/s: {last:F2} m aside, {step:F3} m in a step at most, came to z {slow.Car.Position.Z:F1}");
        Assert.True(slow.Car.Position.Z > 105f && slow.Damage == 0f, $"the car hangs on it at {slow.Car.Position}");
        Assert.True(step < 0.06f, $"set aside {step:F3} m in one step");
    }

    /// <summary>A fence's posts are no ends that a car could catch on while the next bay stands: only the last of a line is, one at a corner, and one beside a gap.</summary>
    [Fact]
    public void A_bay_ends_only_where_nothing_carries_the_fence_on()
    {
        // Three bays in a line along +x, the second told the other way round, the third a hand's breadth off; and one that turns off at the end.
        var y = Vector3.Zero;
        var side = new Roadside([
            new(RoadsideKind.WireFence, y, new Vector3(3f, 0f, 0f)), new(RoadsideKind.WireFence, new Vector3(6f, 0f, 0f), new Vector3(3f, 0f, 0f)),
            new(RoadsideKind.WireFence, new Vector3(6.1f, 0f, 0f), new Vector3(9f, 0f, 0.4f)), new(RoadsideKind.WireFence, new Vector3(9f, 0f, 0.4f), new Vector3(9.5f, 0f, 3.4f))]);
        bool Ends(int index, float x, bool last, out Roadside.Pressure end) => side.PressEnd(index, new Footprint(new Vector2(x, 0f), Vector2.UnitX, 1f, 0.9f), last, out end);
        Assert.True(Ends(0, 0f, false, out var end));
        Assert.Equal((Vector2.UnitX, 1f, Vector2.Zero), (end.Normal, end.Depth, end.Point));
        Assert.False(Ends(0, 3f, true, out _));
        Assert.False(Ends(1, 3f, true, out _));
        Assert.False(Ends(1, 6f, false, out _));
        Assert.False(Ends(2, 6f, false, out _));
        Assert.True(Ends(2, 9f, true, out _));
        side.Break(1);
        Assert.True(Ends(0, 3f, true, out end));
        Assert.Equal(-Vector2.UnitX, end.Normal);
        Assert.True(Ends(2, 6f, false, out _));
        // Clear of the end, or not reaching out past it, the car does not touch it.
        Assert.False(Ends(0, 4.1f, true, out _));
        Assert.False(Ends(0, 1.5f, true, out _));
    }

    /// <summary>A tree is its trunk: the car passes under the crown, which is wider than its half of the road, and crashes into what stands in the middle of it.</summary>
    [Fact]
    public void A_tree_is_solid_by_its_trunk_not_by_its_crown()
    {
        static RaceSession Past(float lateral)
        {
            var track = HandlingRig.Proving();
            track.Props.Add(new TrackProp(PropKind.Tree, new Vector3(lateral, 0f, 125f), 20f, new Vector3(6.5f, 9f, 6.5f), "tree"));
            var session = Session([], track: track);
            session.Place(0f, 100f, 0f, 30f);
            Roll(session, 1.2f);
            return session;
        }
        var half = new VehicleSpec().BodyHalfWidth;
        foreach (var side in new[] { -1f, 1f })
        {
            var clear = Past(side * (half + 0.4f));
            Assert.Equal((SessionPhase.Driving, 0f), (clear.Phase, clear.Damage));
            Assert.True(clear.Car.Position.Z > 130f && MathF.Abs(clear.Car.Position.X) < 0.1f, "the crown pushed the car aside");
            // In the middle; nearer to the flank than to the nose when it is first seen; and by the corner alone.
            foreach (var lateral in new[] { 0f, 0.6f * half, half })
            {
                var crashed = Past(side * lateral);
                Assert.Equal((SessionPhase.Replay, CrashReason.HitTree), (crashed.Phase, crashed.LastCrash));
                Assert.True(crashed.Car.Position.Z < 125f, "the car went through the trunk");
            }
        }
    }

    /// <summary>What is broken stays so for the credit, as a knocked-over sign does, through a crash and the return to the road; a new credit, or a new list, stands whole.</summary>
    [Fact]
    public void Broken_things_stay_broken_until_a_new_credit()
    {
        RoadsideThing[] things = [Across(RoadsideKind.Gate, 112f), Across(RoadsideKind.Pole, 126f)];
        var track = HandlingRig.Proving();
        var session = Session(things, track: track);
        session.Place(0f, 100f, 0f, 26f);
        Assert.Equal([0], Roll(session, 1.5f).Select(h => h.Index));
        Assert.Equal(SessionPhase.Replay, session.Phase);
        Roll(session, session.ReplayLength + 0.5f);
        Assert.Equal(SessionPhase.StartEngine, session.Phase);
        session.Step(new DriverInputs { Gear = DriverInputs.NoGearChange, Ignition = true }, Dt);
        Assert.Equal((true, false), (session.Roadside.IsBroken(0), session.Roadside.IsBroken(1)));
        session.Place(0f, 100f, 0f, 10f);
        Assert.Empty(Roll(session, 1.2f));
        Assert.True(session.Car.Position.Z > 110.5f, "the broken gate held the car");

        session.SetRoadside(things);
        Assert.False(session.Roadside.IsBroken(0));
        Assert.Empty(session.RoadsideHits);
        session.Place(0f, 100f, 0f, 22f);
        Assert.Equal([0], Roll(session, 0.8f).Select(h => h.Index));
        Assert.False(Session(things, track: track).Roadside.IsBroken(0));
    }

    /// <summary>Fences cost paint, lamps and power, never the car: what they add to the damage stops at 0.95.</summary>
    [Fact]
    public void Breaking_things_alone_never_writes_the_car_off()
    {
        var session = Session(Enumerable.Range(0, 28).Select(i => Across(RoadsideKind.RailFence, 110f + 4f * i)).ToList());
        session.Place(0f, 100f, 0f, 38f);
        var events = new List<RaceEvent>();
        var hits = Roll(session, 5f, events);
        _out.WriteLine($"{hits.Count} bays: damage {session.Damage:F3}, engine at {session.Car.Drivetrain.Engine.PowerFactor:P0}, {session.Car.Speed * 3.6f:F0} km/h");
        Assert.Equal(28, hits.Count);
        Assert.Equal(0.95f, session.Damage, 4);
        Assert.InRange(session.Car.Drivetrain.Engine.PowerFactor, 0.7f, 0.75f);
        Assert.Equal(SessionPhase.Driving, session.Phase);
        Assert.DoesNotContain(RaceEvent.Crashed, events);
    }

    /// <summary>The wreck slides on for the two seconds it is watched for, and what it meets then gives way too; after them it is a recording.</summary>
    [Fact]
    public void A_wreck_breaks_fences_too()
    {
        var things = Row(RoadsideKind.WireFence, 12, 6f, 95f, 90f);
        things.Add(Post(RoadsideKind.Pole, 0f, 112f));
        var session = Session(things);
        session.Place(0f, 100f, 0f, 24f);
        Roll(session, 0.6f);
        Assert.Equal(SessionPhase.Replay, session.Phase);
        session.Car.SetVelocity(new Vector3(11f, 0f, -2f));
        var hits = Roll(session, session.Options.ImpactSeconds);
        _out.WriteLine($"the wreck broke {string.Join(", ", hits.Select(h => $"bay {h.Index} at {h.Velocity.Length():F1} m/s"))} and lies at x {session.Car.Position.X:F1}");
        Assert.NotEmpty(hits);
        Assert.All(hits, h => Assert.InRange(h.Index, 0, 11));
        Assert.True(session.ReplayPlaying);
        Assert.Empty(Roll(session, 2f));
    }

    /// <summary>
    /// After a head-on crash too fast for the simulation's own blow, or with a truck, the host moves the wreck, and the car skids on here where nobody
    /// sees it: it touches nothing more, and the fence it goes through stays whole and solid. After a slower crash the wreck is ours and breaks it.
    /// </summary>
    [Theory]
    [InlineData(TrafficKind.Car, 36f, false)]
    [InlineData(TrafficKind.Truck, 14f, false)]
    [InlineData(TrafficKind.Car, 4f, true)]
    public void Only_a_wreck_that_is_seen_breaks_a_fence(TrafficKind kind, float speed, bool breaks)
    {
        var session = new RaceSession(OriginalInspiredTrack.Build(), new VehicleSpec(), RaceOptions.Medium with { HeavyTraffic = kind != TrafficKind.Car });
        session.ChooseTransmission(TransmissionMode.Automatic);
        session.Step(new DriverInputs { Gear = DriverInputs.NoGearChange, Ignition = true }, Dt);
        for (var i = 0; i < 90; i++) session.Step(new DriverInputs { Brake = 1f, Gear = DriverInputs.NoGearChange }, Dt);      // the grace of the start
        var drone = session.Traffic!.Cars.First(c => c.Kind == kind && c.Path.Kind == PathKind.Speed);
        var at = drone.Distance + (drone.Oncoming ? -1f : 1f) * (drone.Body.HalfLength + 4f);
        session.Car.Reset(drone.Path.FrameAt(at), new PathCursor(drone.Path, drone.Path.FrameIndexAt(at)));
        session.Car.LaunchAt(drone.Oncoming ? speed : -speed, drone.LaneOffset);
        for (var i = 0; i < 60 && session.Phase == SessionPhase.Driving; i++) session.Step(new DriverInputs { Gear = DriverInputs.NoGearChange }, 1f / 240f);
        Assert.Equal(CrashReason.HitTraffic, session.LastCrash);

        // Eight metres before the wreck, whichever way it is going, on the ground there.
        var way = Vector3.Normalize(session.Car.Velocity with { Y = 0f });
        session.Car.SetVelocity(way * 15f);
        var from = session.Car.Position;
        Vector3 Foot(float aside)
        {
            var at = from + way * 8f + new Vector3(-way.Z, 0f, way.X) * aside;
            return at with { Y = session.Track.Terrain.Height(at.X, at.Z) };
        }
        session.SetRoadside([new RoadsideThing(RoadsideKind.WireFence, Foot(-6f), Foot(6f))]);
        var hits = Roll(session, session.Options.ImpactSeconds);
        _out.WriteLine($"{kind} at {speed} m/s: {hits.Count} broken, the car went {Vector3.Dot(session.Car.Position - from, way):F1} m on");
        Assert.True(Vector3.Dot(session.Car.Position - from, way) > 6f, "the wreck did not come to the fence");
        Assert.Equal(breaks, hits.Count > 0);
        Assert.Equal(breaks, session.Roadside.IsBroken(0));
    }

    /// <summary>Only what the car's body can reach: not from a deck above, not in a jump that clears it, not from a road in a cutting below it; on a slope by the ground where the car is.</summary>
    [Fact]
    public void Only_a_car_at_its_own_height_touches_a_thing()
    {
        var slope = new RoadsideThing(RoadsideKind.RailFence, new Vector3(20f, 0f, 0f), new Vector3(40f, 10f, 0f));
        var side = new Roadside([Across(RoadsideKind.RailFence, 0f), Post(RoadsideKind.Pole, 0f, 50f), Post(RoadsideKind.Tree, 0f, 90f), slope]);
        var found = new int[8];
        int Touched(float x, float z, float tyres) => side.Touched(new Footprint(new Vector2(x, z), Vector2.UnitY, 2.2f, 0.95f), tyres, tyres + 1.2f, found);
        foreach (var (tyres, count) in new[] { (0f, 1), (1.2f, 1), (1.4f, 0), (6f, 0), (-1f, 1), (-1.3f, 0) }) Assert.Equal(count, Touched(0f, 0f, tyres));
        foreach (var (tyres, count) in new[] { (0f, 1), (6f, 1), (9.9f, 1), (10.1f, 0) }) Assert.Equal(count, Touched(0f, 50f, tyres));
        foreach (var (tyres, count) in new[] { (0f, 1), (7.9f, 1), (8.1f, 0) }) Assert.Equal(count, Touched(0f, 90f, tyres));
        foreach (var (tyres, count) in new[] { (0f, 0), (4f, 1), (6.2f, 1), (6.4f, 0) }) Assert.Equal(count, Touched(30f, 0f, tyres));

        // The game's own bridge: the car drives over a fence that stands across its line on the ground beneath, and breaks the same fence up on the deck.
        var track = OriginalInspiredTrack.Build();
        var path = track.Paths.First(p => p.Frames.Any(f => f.Kind == SegmentKind.Overpass));
        float Under(RoadFrame f) => f.Origin.Y - track.Terrain.Height(f.Origin.X, f.Origin.Z);
        var deck = path.Frames.Where(f => f.Kind == SegmentKind.Overpass).MaxBy(Under);
        Assert.True(Under(deck) > 3f, "the bridge is no bridge");
        foreach (var (y, broken) in new[] { (deck.Origin.Y - Under(deck), 0), (deck.Origin.Y, 1) })
        {
            var foot = deck.Origin with { Y = y };
            var session = Session([new RoadsideThing(RoadsideKind.WireFence, foot - deck.Lateral * 1.5f, foot + deck.Lateral * 1.5f)], track: track);
            session.Car.Reset(path.FrameAt(deck.Distance - 12f), new PathCursor(path, path.FrameIndexAt(deck.Distance - 12f)));
            session.Car.Drivetrain.Engine.Start();
            session.Car.LaunchAt(18f);
            Assert.Equal(broken, Roll(session, 1.2f).Count);
            Assert.Equal(SessionPhase.Driving, session.Phase);
        }
    }

    /// <summary>A country of crooked fence lines with gates in them, and posts of every kind, on sloping ground.</summary>
    private static List<RoadsideThing> Country(Random random, int count, float reach)
    {
        float R(float a, float b) => a + (b - a) * random.NextSingle();
        static Vector3 On(Vector2 at) => new(at.X, Slope(at), at.Y);
        var things = new List<RoadsideThing>();
        while (things.Count < count)
        {
            var at = new Vector2(R(-reach, reach), R(-reach, reach));
            var yaw = R(0f, MathF.Tau);
            var bend = R(-0.1f, 0.1f);
            var kind = random.Next(2) == 0 ? RoadsideKind.WireFence : RoadsideKind.RailFence;
            for (var bay = 0; bay < 25; bay++)
            {
                var next = at + new Vector2(MathF.Cos(yaw), MathF.Sin(yaw)) * R(2.3f, 3.5f);
                things.Add(new RoadsideThing(random.Next(20) == 0 ? RoadsideKind.Gate : kind, On(at), On(next)));
                at = next;
                yaw += bend;
            }
            for (var post = 0; post < 25; post++)
            {
                var foot = On(new Vector2(R(-reach, reach), R(-reach, reach)));
                things.Add(new RoadsideThing(Posts[random.Next(Posts.Length)], foot, foot));
            }
        }
        return things;
    }

    private static readonly RoadsideKind[] Posts = [RoadsideKind.Marker, RoadsideKind.Mailbox, RoadsideKind.Pole, RoadsideKind.Tree];

    private static float Slope(Vector2 at) => 0.03f * at.X - 0.02f * at.Y;

    [Fact]
    public void The_search_finds_what_a_look_at_every_thing_finds()
    {
        var random = new Random(95);
        // Dense enough that most poses touch something, and on both sides of the origin, where the cells' numbers change sign.
        var things = Country(random, 3300, 100f);
        var side = new Roadside(things);
        for (var i = 0; i < things.Count; i += 5) side.Break(i);
        var found = new int[64];
        var (touched, most) = (0, 0);
        for (var pose = 0; pose < 2000; pose++)
        {
            var angle = random.NextSingle() * MathF.Tau;
            var car = new Footprint(new Vector2(random.NextSingle() * 220f - 110f, random.NextSingle() * 220f - 110f), new Vector2(MathF.Cos(angle), MathF.Sin(angle)), 2.2f, 0.95f);
            var tyres = Slope(car.Centre) + random.NextSingle() * 4f - 2f;
            var expected = new List<int>();
            for (var i = 0; i < things.Count; i++)
            {
                if (i % 5 == 0 || !car.Overlaps(side.Plan(i, car), out _, out _, out _)) continue;
                var (start, along) = (things[i].Start, things[i].End - things[i].Start);
                var share = side.IsPost(i) ? 0f : Math.Clamp(((car.Centre.X - start.X) * along.X + (car.Centre.Y - start.Z) * along.Z) / (along.X * along.X + along.Z * along.Z), 0f, 1f);
                var foot = start.Y + along.Y * share;
                if (tyres <= foot + Roadside.Strength(things[i].Kind).Height && tyres + 1.2f >= foot) expected.Add(i);
            }
            var count = side.Touched(car, tyres, tyres + 1.2f, found);
            Assert.Equal(expected, found.Take(count).Order());
            touched += count > 0 ? 1 : 0;
            most = Math.Max(most, count);
        }
        _out.WriteLine($"{things.Count} things, 2000 poses: {touched} touched something, {most} things at most");
        Assert.True(touched > 500);
        // A list too short for all of them is filled, and no more.
        Assert.Equal(1, side.Touched(new Footprint(Vector2.Zero, Vector2.UnitX, 90f, 90f), 0f, 1.2f, new int[1]));
    }

    /// <summary>Every step looks for them, some hundreds of times a second: among 7000, right beside the fences, a look may cost 20 microseconds. It takes about one.</summary>
    [Fact]
    public void A_look_among_seven_thousand_things_is_cheap()
    {
        var random = new Random(4);
        var things = Country(random, 7000, 1200f);
        var side = new Roadside(things);
        var cars = Enumerable.Range(0, 2000).Select(_ =>
        {
            var beside = things[random.Next(things.Count)].Start;
            var angle = random.NextSingle() * MathF.Tau;
            return new Footprint(new Vector2(beside.X + random.NextSingle() * 6f - 3f, beside.Z + random.NextSingle() * 6f - 3f), new Vector2(MathF.Cos(angle), MathF.Sin(angle)), 2.2f, 0.95f);
        }).ToArray();
        var found = new int[24];
        var best = double.MaxValue;
        // The best of some rounds: other tests run at the same time.
        for (var round = 0; round < 20; round++)
        {
            var watch = Stopwatch.StartNew();
            foreach (var car in cars) side.Touched(car, Slope(car.Centre), Slope(car.Centre) + 1.2f, found);
            best = Math.Min(best, watch.Elapsed.TotalMicroseconds / cars.Length);
        }
        _out.WriteLine($"a look among {things.Count} things: {best:F2} microseconds");
        Assert.True(best < 20.0, $"a look takes {best:F1} microseconds");
    }

    /// <summary>
    /// Things along both edges of every road, 1.5 m out, where the scripted driver never comes: the whole lap, the drones, the clocks and the
    /// ghost it leaves are the same bit by bit as without them.
    /// </summary>
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void A_lap_that_touches_none_is_the_same_bit_by_bit(bool stunt)
    {
        (List<Vector3> Poses, LapRecording? Ghost, float Best, int Hits) Lap(IReadOnlyList<RoadsideThing> things)
        {
            var session = new RaceSession(OriginalInspiredTrack.Build(), new VehicleSpec(), RaceOptions.Medium with { HeavyTraffic = true });
            session.SetRoadside(things);
            session.ChooseTransmission(TransmissionMode.Automatic);
            var driver = new ScriptedDriver { PreferStunt = stunt };
            var poses = new List<Vector3>();
            var hits = 0;
            for (var i = 0; i < 60 * 260 && session.CompletedLaps == 0; i++)
            {
                session.Step(driver.Next(session), Dt);
                hits += session.RoadsideHits.Count;
                var car = session.Car;
                var turn = car.Orientation;
                poses.AddRange([car.Position, car.Velocity, car.AngularVelocity, new Vector3(turn.X, turn.Y, turn.Z), new Vector3(turn.W, session.Damage, session.LapTime)]);
                poses.AddRange(session.Traffic!.Cars.Select(c => c.Position));
            }
            Assert.Equal(1, session.CompletedLaps);
            return (poses, session.BestLap, session.BestLapTime, hits);
        }
        var things = BesideTheRoads();
        var bare = Lap([]);
        var fenced = Lap(things);
        _out.WriteLine($"{things.Count} things ({string.Join(", ", things.GroupBy(t => t.Kind).Select(g => $"{g.Count()} {g.Key}"))}); {(stunt ? "stunt" : "speed")} lap in {fenced.Best:F2} s, {bare.Poses.Count} vectors compared");
        Assert.True(things.Count > 3300);
        Assert.Equal(0, fenced.Hits);
        Assert.True(bare.Poses.SequenceEqual(fenced.Poses), "the lap is another one");
        Assert.Equal(bare.Best, fenced.Best);
        Assert.NotNull(bare.Ghost);
        for (var t = 0f; t < bare.Best; t += 0.37f)
        {
            Assert.True(bare.Ghost.TryPose(t, out var position, out var orientation, out var steer));
            Assert.True(fenced.Ghost!.TryPose(t, out var p, out var o, out var s));
            Assert.Equal((position, orientation, steer), (p, o, s));
        }
    }

    /// <summary>Fences 1.5 m outside both edges of every road at grade, with a post of one kind or another behind every fourth bay; none on another road.</summary>
    private static List<RoadsideThing> BesideTheRoads()
    {
        var track = OriginalInspiredTrack.Build();
        static (int, int) Cell(Vector3 at) => ((int)MathF.Floor(at.X / 16f), (int)MathF.Floor(at.Z / 16f));
        // Every road's frames by the cell they lie in, to keep a fence beside one road off the next.
        var cells = track.Paths.SelectMany(p => p.Frames).ToLookup(f => Cell(f.Origin));
        bool Clear(Vector3 at)
        {
            var (cx, cz) = Cell(at);
            for (var i = 0; i < 9; i++)
            {
                foreach (var f in cells[(cx - 1 + i / 3, cz - 1 + i % 3)])
                {
                    var d = at - f.Origin;
                    if (d.X * d.X + d.Z * d.Z < (f.HalfWidth + 1.3f) * (f.HalfWidth + 1.3f)) return false;
                }
            }
            return true;
        }
        Vector3 On(RoadFrame f, float lateral)
        {
            var at = f.Origin + f.Lateral * lateral;
            return at with { Y = track.Terrain.Height(at.X, at.Z) };
        }
        var things = new List<RoadsideThing>();
        foreach (var path in track.Paths)
        {
            foreach (var side in new[] { -1f, 1f })
            {
                var number = 0;
                for (var d = 0f; d + 3f < path.Length; d += 3f)
                {
                    var (a, b) = (path.FrameAt(d), path.FrameAt(d + 3f));
                    var (from, to) = (On(a, side * (a.HalfWidth + 1.5f)), On(b, side * (b.HalfWidth + 1.5f)));
                    if (a.Normal.Y < 0.9f || !Clear(from) || !Clear(to)) continue;
                    things.Add(new RoadsideThing((RoadsideKind)((int)RoadsideKind.WireFence + number / 12 % 3), from, to));
                    if (number++ % 4 != 0) continue;
                    var post = On(a, side * (a.HalfWidth + 2.2f));
                    if (Clear(post)) things.Add(new RoadsideThing(Posts[number / 4 % Posts.Length], post, post));
                }
            }
        }
        return things;
    }

    [Fact]
    public void A_list_with_a_thing_that_cannot_stand_is_refused_and_the_old_one_stays()
    {
        var session = Session([Across(RoadsideKind.Gate, 112f)]);
        var good = Post(RoadsideKind.Marker, 3f, 3f);
        foreach (var bad in new[]
        {
            good with { Kind = RoadsideKind.Tree + 1 }, good with { Kind = (RoadsideKind)(-1) }, good with { Start = new Vector3(float.NaN, 0f, 0f) },
            good with { End = new Vector3(0f, float.PositiveInfinity, 0f) }, good with { Start = new Vector3(0f, 0f, 2e6f) },
            new RoadsideThing(RoadsideKind.RailFence, Vector3.Zero, new Vector3(300f, 0f, 0f)),
        })
        {
            Assert.Throws<ArgumentException>(() => session.SetRoadside([good, bad]));
        }
        Assert.Equal(RoadsideKind.Gate, Assert.Single(session.Roadside.Things).Kind);
        // A bay without a length is a post; the other end of what stands on one post is not looked at.
        session.SetRoadside([good with { Kind = RoadsideKind.WireFence }, good with { End = new Vector3(900f, 0f, 0f) }]);
        Assert.True(session.Roadside.IsPost(0) && session.Roadside.IsPost(1));
    }

    /// <summary>The staged tests' start: on the ground, in gear, rolling the way its nose points.</summary>
    [Fact]
    public void A_car_can_be_set_down_anywhere_while_it_is_driven()
    {
        var track = OriginalInspiredTrack.Build();
        var session = new RaceSession(track, new VehicleSpec(), RaceOptions.MediumNoTraffic);
        Assert.Throws<InvalidOperationException>(() => session.Place(0f, 0f, 0f, 10f));
        session.ChooseTransmission(TransmissionMode.Automatic);
        session.Step(new DriverInputs { Gear = DriverInputs.NoGearChange, Ignition = true }, Dt);
        // Set down in a pole it is beside it after a step; out of a fence it drives. It is caught in neither.
        session.SetRoadside([new(RoadsideKind.Pole, new Vector3(30.3f, 0f, 40f), new Vector3(30.3f, 0f, 40f)), new(RoadsideKind.RailFence, new Vector3(60f, 0f, 38f), new Vector3(60f, 0f, 41f))]);
        foreach (var x in new[] { 30f, 60f })
        {
            session.Place(x, 40f, 0f, 3f);
            Assert.Empty(Roll(session, Dt));
            var plan = Plan(session.Car);
            Assert.False(plan.Overlaps(session.Roadside.Plan(0, plan), out _, out _, out _), "the car stands in the pole");
            Assert.Empty(Roll(session, 2f));
            Assert.Equal(SessionPhase.Driving, session.Phase);
            Assert.True(session.Car.Position.Z > 43.5f, $"caught at {session.Car.Position}");
        }
        // On the grass 25 m beside the first straight, and on the road itself.
        var start = track.StartFrame;
        foreach (var at in new[] { start.Origin + start.Lateral * 25f + start.Tangent * 60f, start.Origin + start.Tangent * 60f })
        {
            session.Place(at.X, at.Z, 90f, 14f);
            var car = session.Car;
            Assert.True(car.Forward.X > 0.95f, $"the nose points along {car.Forward}");
            Assert.InRange(Vector3.Dot(car.Velocity, car.Forward), 13.5f, 14.5f);
            Assert.True(car.Drivetrain.Gear >= 1 && car.Drivetrain.Engine.Running);
            Assert.InRange(car.Position.Y - track.Terrain.Height(at.X, at.Z), 0.1f, 1f);
            for (var i = 0; i < 20; i++)
            {
                session.Step(new DriverInputs { Gear = DriverInputs.NoGearChange }, Dt);
                Assert.Equal(SessionPhase.Driving, session.Phase);
                Assert.True(car.Up.Y > 0.95f, $"the car tilts, {car.Up}");
            }
            Assert.True(car.Position.X > at.X + 3.5f, "the car did not roll the way it was set down");
            Assert.All(car.Wheels, w => Assert.True(w.InContact));
        }
    }
}
