using System.Numerics;
using GrudgeLap.Physics.Track;
using GrudgeLap.Physics.Vehicle;

namespace GrudgeLap.Physics.Race;

/// <summary>
/// The car against what stands beside the road (<see cref="Race.Roadside"/>): a thing gives way when the car brings more energy to it
/// than it takes to break, costs the car just that energy and lies out of the way for the rest of the credit; one that holds is a
/// knock like any other. Nothing here runs, and nothing of the car changes, while it touches none of them.
/// </summary>
public sealed partial class RaceSession
{
    /// <summary>The longest the car moves on between two looks (s): a sixtieth and the 240th that <c>VehicleSim.Step</c> may have left over from the one before.</summary>
    private const float Look = 1f / 48f;
    /// <summary>
    /// A post, or a fence's end, that covers less than this of the car's corner (m) slides off it: the plan's corners are square, a
    /// car's are round. Without it a pole that brushed the flank at 60 km/h was a head-on crash. It is also how much deeper than its
    /// closing speed explains a touch may be and still be one the car has just come into: its turning, and the push-out's last look.
    /// </summary>
    private const float Glance = 0.12f;
    /// <summary>A fence is pressed on by all of the car's outline that lies within this of its deepest (m): rails and wire give that much before they break or throw the car back.</summary>
    private const float Give = 0.1f;
    /// <summary>What breaking things adds to the damage stops here: a fence costs paint and lamps, it does not write the car off.</summary>
    private const float MostByBreaking = 0.95f;
    /// <summary>Longer than any car (m): how far a fence that holds is taken as one wall.</summary>
    private const float CarReach = 6f;
    /// <summary>A touch this old (s) or without an approach at all is as old as any.</summary>
    private const float LongAgo = 10f;

    private readonly List<RoadsideHit> _roadsideHits = new();

    /// <summary>What stands beside the road; nothing until the host says so (<see cref="SetRoadside"/>).</summary>
    public Roadside Roadside { get; private set; } = new([]);
    /// <summary>What gave way during the last <see cref="Step"/>, in the order the car met it (<see cref="RaceEvent.RoadsideHit"/>).</summary>
    public IReadOnlyList<RoadsideHit> RoadsideHits => _roadsideHits;

    /// <summary>
    /// Says what stands beside the road, the host's own level, in place of what was said before; all of it stands. What the car then breaks
    /// stays broken for the credit, through crashes and returns, as the signs it knocks over do.
    /// </summary>
    public void SetRoadside(IReadOnlyList<RoadsideThing> things)
    {
        Roadside = new Roadside(things);
        _roadsideHits.Clear();
    }

    /// <summary>
    /// How the car's plan lies in a thing: the way from the car into it, how deep it is in along that way, where on the thing, for how long at
    /// the speed it closes at (s), and how much of its outline lies on a bay (m). <paramref name="Within"/>: the car stands in it and has
    /// come through none of its sides: it was set down there, or pushed there by something else.
    /// </summary>
    private readonly record struct Touch(Vector2 Normal, float Depth, Vector2 Point, float Since, float Width = 0f, bool Within = false)
    {
        /// <summary>The one the car met first; of two met together, as two bays that share a post are, the one that covers more of it.</summary>
        public bool Before(in Touch other) => MathF.Abs(Since - other.Since) > 2e-3f ? Since > other.Since : Width > other.Width;
    }

    /// <summary>Everything beside the road that the car touches at this look, in the order it was met; the crash one of them is, or none.</summary>
    private CrashReason KnockRoadside()
    {
        Span<int> touched = stackalloc int[24];
        var tyres = TyresHeight();
        var count = Roadside.Touched(CarPlan(), tyres, tyres + Car.Spec.RoofHeight, touched);
        for (var left = count; left > 0; left--)
        {
            // Looked at anew each time: what was met before has slowed the car, turned it or pushed it clear.
            var next = -1;
            Touch first = default;
            for (var i = 0; i < count; i++)
            {
                if (touched[i] < 0 || TouchOf(touched[i]) is not { } touch || next >= 0 && !touch.Before(first)) continue;
                next = i;
                first = touch;
            }
            if (next < 0) break;
            var index = touched[next];
            if (Meet(index, first)) return Roadside.Things[index].Kind == RoadsideKind.Tree ? CrashReason.HitTree : CrashReason.HitBuilding;
            touched[next] = -1;
        }
        return CrashReason.None;
    }

    /// <summary>One thing beside the road gives way to the car, or the car knocks against it; true when the knock wrecks the car.</summary>
    private bool Meet(int index, in Touch touch)
    {
        var strength = Roadside.Strength(Roadside.Things[index].Kind);
        var breakable = float.IsFinite(strength.Energy);
        var point = new Vector3(touch.Point.X, Car.CentreOfMass.Y, touch.Point.Y);
        var velocity = Car.VelocityAt(point);
        var travel = MathUtil.SafeNormalize(velocity with { Y = 0f }, Car.Forward);
        // A post breaks by the car's whole speed there, however it is struck; a bay by what comes at it squarely.
        var way = touch.Within || Roadside.IsPost(index) ? travel : new Vector3(touch.Normal.X, 0f, touch.Normal.Y);
        if (breakable && BlowFor(strength.Energy, point, way) is { } square)
        {
            // What breaks goes with the car, so the blow is against the car's own way: square to the fence, it spun a car that went through
            // at 15 degrees and 130 km/h round at 220 degrees a second.
            var (at, impulse) = BlowFor(strength.Energy, point, travel) ?? square;
            Car.ApplyImpulse(at, impulse);
            Roadside.Break(index);
            if (_roadsideHits.Count == 0) _events.Add(RaceEvent.RoadsideHit);
            _roadsideHits.Add(new RoadsideHit(index, point, velocity));
            if (Damage < MostByBreaking) Suffer(MathF.Min(Damage + strength.Damage, MostByBreaking));
            return false;
        }
        // A car that was set down in a fence drives out of it; out of a pole it is put the shorter way, as out of any wall.
        if (touch.Within && breakable) return false;
        var held = TouchOf(index, run: CarReach) ?? touch;
        // What holds has taken less out of the car than breaking it would, and does it no more harm.
        return Knock(held.Normal, held.Depth, held.Point, Vector3.Zero, 0f, 1f, Options.ImpactCrashSpeed, KnockKind.Roadside, index, out _, out _,
            breakable ? strength.Damage : float.PositiveInfinity);
    }

    /// <summary>
    /// The blow against <paramref name="way"/> that takes <paramref name="energy"/> (J) out of the car at <paramref name="point"/>, or null when the car
    /// has not so much that way: half its mass times the square of the speed it closes at.
    /// </summary>
    /// <remarks>
    /// The blow J that takes the energy E out of a body that closes at u with the mass 1/w is the smaller root of E = J u - w J^2 / 2. A
    /// corner has less mass behind it than the car has (the car turns round it), and stops before it has given what the whole car could:
    /// the blow then falls as far out from the car's centre as still gives it, as it does when a fence that has caught the corner breaks
    /// under the flank that follows.
    /// </remarks>
    private (Vector3 At, Vector3 Impulse)? BlowFor(float energy, Vector3 point, Vector3 way)
    {
        // The square of the closing speed left after the blow, at a share of the way from the centre of mass out to the point.
        float Left(float share, out Vector3 at, out float closing, out float yielding)
        {
            at = Vector3.Lerp(Car.CentreOfMass, point, share);
            closing = Vector3.Dot(Car.VelocityAt(at), way);
            yielding = Car.InverseMassAlong(at, way);
            return closing > 0f ? closing * closing - 2f * yielding * energy : -1f;
        }
        var left = Left(1f, out var at, out var closing, out var yielding);
        if (closing <= 0f) return null;
        if (left < 0f)
        {
            if (Left(0f, out _, out _, out _) < 0f) return null;
            var (inner, outer) = (0f, 1f);
            for (var i = 0; i < 10; i++)
            {
                var share = 0.5f * (inner + outer);
                if (Left(share, out _, out _, out _) < 0f) outer = share;
                else inner = share;
            }
            left = Left(inner, out at, out closing, out yielding);
        }
        return (at, way * ((MathF.Sqrt(left) - closing) / yielding));
    }

    private Footprint CarPlan() => Footprint.Of(Car.Position, Car.Forward, Car.Spec.BodyFront, Car.Spec.BodyRear, Car.Spec.BodyHalfWidth);

    /// <summary>The touch between the car as it stands now and a thing, or null when they are clear of each other. A fence is one wall over <paramref name="run"/> metres past the bay's posts (<see cref="Race.Roadside.Press"/>).</summary>
    private Touch? TouchOf(int index, float run = 0f)
    {
        var plan = CarPlan();
        var thing = Roadside.Plan(index, plan);
        if (!plan.Overlaps(thing, out _, out _, out _)) return null;
        return Roadside.IsPost(index) ? OnPost(plan, thing) : OnBay(index, plan, run);
    }

    /// <summary>A touch at the speed the car has there.</summary>
    private Touch At(Vector2 normal, float depth, Vector2 point, float width = 0f)
    {
        var closing = Vector2.Dot(VelocityOver(point), normal);
        return new Touch(normal, depth, point, closing > 1e-3f ? MathF.Min(depth / closing, LongAgo) : LongAgo, width, depth > MathF.Max(closing, 0f) * Look + Glance);
    }

    /// <summary>The car's velocity over the ground at a point of the plan.</summary>
    private Vector2 VelocityOver(Vector2 at)
    {
        var v = Car.VelocityAt(new Vector3(at.X, Car.CentreOfMass.Y, at.Y));
        return new Vector2(v.X, v.Z);
    }

    /// <summary>
    /// The side a thing goes out by, of two that it may have come in through. That is the one it came through, the one it has been inside
    /// of for the shorter time; but if it covers no more than a <see cref="Glance"/> of the car past the other, it slides off by that one.
    /// </summary>
    /// <remarks>
    /// By the shallower way out, as <see cref="Footprint.Overlaps"/> has it, a pole met head-on at speed lay nearer to the car's flank at the
    /// first look and shoved the car aside. The shallower way is right only for a thing that came in through neither.
    /// </remarks>
    private static Touch Out(in Touch a, in Touch b)
    {
        if (a.Within && b.Within) return a.Depth < b.Depth ? a : b;
        var (through, other) = (a.Within != b.Within ? b.Within : a.Since < b.Since) ? (a, b) : (b, a);
        // As over a corner bevelled by a glance, the further aside the further it has come in: a car that creeps past a post would otherwise be
        // set a hand's breadth aside in one step.
        return other.Depth < Glance ? other with { Depth = MathUtil.Clamp(through.Depth + other.Depth - Glance, 0f, other.Depth) } : through;
    }

    /// <summary>A post in the car's plan, through its front, its tail or a flank.</summary>
    private Touch OnPost(in Footprint plan, in Footprint post)
    {
        // Where it stood a look ago tells which of two opposite sides: at speed the first look may find it past the car's middle.
        var offset = post.Centre - plan.Centre;
        var before = offset + VelocityOver(post.Centre) * Look;
        var ahead = Vector2.Dot(before, plan.Axis) >= 0f ? plan.Axis : -plan.Axis;
        var beside = Vector2.Dot(before, plan.Across) >= 0f ? plan.Across : -plan.Across;
        var end = At(ahead, plan.HalfLength + post.HalfWidth - Vector2.Dot(offset, ahead), post.Centre);
        var flank = At(beside, plan.HalfWidth + post.HalfWidth - Vector2.Dot(offset, beside), post.Centre);
        return Out(end, flank);
    }

    /// <summary>
    /// A bay in the car's plan: pressed on from the side the car came from, or met at an end where the fence has none to carry it on
    /// (a line's last post, or beside a bay already broken). The posts in between are no obstacle: a car that slides along a fence
    /// would catch on every one.
    /// </summary>
    private Touch? OnBay(int index, in Footprint plan, float run)
    {
        // Where the car's middle was a look ago tells the side: at speed the first look may find the middle past the line.
        if (!Roadside.Press(index, plan, plan.Centre - VelocityOver(plan.Centre) * Look, run, Give, out var side)) return null;
        var touch = At(side.Normal, side.Depth, side.Point, side.Width);
        for (var last = 0; last < 2; last++)
        {
            if (Roadside.PressEnd(index, plan, last == 1, out var end)) touch = Out(touch, At(end.Normal, end.Depth, end.Point));
        }
        return touch;
    }

    /// <summary>
    /// For staged tests: sets the car down on the ground at (<paramref name="x"/>, <paramref name="z"/>), its nose along
    /// <paramref name="headingDeg"/> (0 along +z, 90 along +x), rolling at <paramref name="speed"/> (m/s) in a gear that suits it with the
    /// engine running. The next step may strike something. The lap in progress is none any more: the line opens the next one.
    /// </summary>
    /// <exception cref="InvalidOperationException">The car is not being driven (<see cref="SessionPhase.Driving"/>).</exception>
    public void Place(float x, float z, float headingDeg, float speed)
    {
        if (Phase != SessionPhase.Driving) throw new InvalidOperationException($"the car can be placed only while it is driven, not in {Phase}");
        var cursor = Track.StartCursor;
        var nearest = float.MaxValue;
        foreach (var path in Track.Paths)
        {
            for (var i = 0; i < path.Frames.Count; i++)
            {
                var d = path.Frames[i].Origin - new Vector3(x, 0f, z);
                if (d.X * d.X + d.Z * d.Z >= nearest) continue;
                nearest = d.X * d.X + d.Z * d.Z;
                cursor = new PathCursor(path, i);
            }
        }
        var ground = new Vector3(x, Track.Terrain.Height(x, z), z);
        var under = Track.Probe(ground + MathUtil.Up * 0.5f, ref cursor, true);
        var up = under.HasSurface ? under.SurfaceNormal : MathUtil.Up;
        var ahead = MathUtil.SafeNormalize(MathUtil.ProjectOnPlane(MathUtil.HeadingDirection(headingDeg * MathUtil.Deg2Rad), up), Vector3.UnitZ);
        Car.Reset(new RoadFrame(under.HasSurface ? under.SurfacePoint : ground, ahead, up, Vector3.Cross(up, ahead), 0f, 5.5f, SurfaceType.Road, SegmentKind.Straight, 0), cursor);
        Car.Drivetrain.Engine.Start();
        if (speed > 0f) Car.LaunchAt(speed);
        Traffic?.ClearAround(Car.Position, RespawnClearance);
        _lastPath = cursor.Path;
        _lastDistance = cursor.Distance;
        _lapOpened = false;
        OffRoad = false;
        OffRoadTimer = 0f;
        WrongWay = false;
        _wrongWayTime = 0f;
        _gracePeriod = 0f;
        _replay.Clear();
        _replayTraffic.Clear();
        Message = "";
    }
}
