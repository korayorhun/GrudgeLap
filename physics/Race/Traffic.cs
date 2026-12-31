using System.Numerics;
using GrudgeLap.Physics.Track;

namespace GrudgeLap.Physics.Race;

/// <summary>
/// The "drone" cars of the original: traffic that keeps to its lane on the start straight and the speed route, in
/// both directions. Kinematic: they ride the road frames and never leave their lane, so avoiding them is the
/// player's problem; but since 0.9.1 they keep their distance like drivers do, slowing behind a slower drone or the
/// player's car in their lane (before, a faster drone drove through a slower one, and a car stopped in a lane was
/// run down at full speed), and a knock from the player changes their speed. Since 0.92 one of them may be a tipper
/// truck and one a school bus (<see cref="TrafficKind"/>), each with its own size, weight and manners
/// (<see cref="TrafficBody"/>); they ride the same loop, which never touches the stunt route.
/// </summary>
public sealed class Traffic
{
    /// <summary>Lane centre offset from the road centre line; the road is two lanes wide.</summary>
    public const float LaneOffset = 2.75f;
    /// <summary>
    /// How far above the road the drones are carried (m), whatever car the view draws for them: the height of a car's
    /// reference point at rest, about the sports car's. Each car the view draws stands at its own (CarView.SetTrafficPose
    /// lifts it by the difference).
    /// </summary>
    public const float RideHeight = 0.61f;
    /// <summary>Half a car's length and width (m), for the gap ahead and the knocks; the heavy drones have their own (<see cref="TrafficBody"/>).</summary>
    public const float HalfLength = 2.15f;
    public const float HalfWidth = 0.95f;
    /// <summary>A car among the drones, kg.</summary>
    public const float Mass = 1250f;
    /// <summary>The gap (m, bumper to bumper) a drone stops at behind a standing car.</summary>
    private const float StandingGap = 3f;
    /// <summary>How far before the rails' middle a drone's nose stops for the train (m), and from how far off its driver looks for one.</summary>
    private const float StopLine = 7f, CrossingSight = 120f;
    /// <summary>
    /// The fewest drones going the player's way for one of them to be the truck, and the fewest coming the other way for
    /// one of them to be the bus: on an emptier road every drone stays a car.
    /// </summary>
    public const int FewestWithTruck = 3, FewestWithBus = 2;

    private readonly TrackGeometry _track;
    private readonly List<TrafficCar> _cars = new();

    /// <summary>
    /// How many drones go the player's way and how many come the other way for a density (0.102). Normal is the road as it always was; in the
    /// rush hour one comes the other way every 190 m, a car every five seconds, which leaves a gap to pass in here and there.
    /// </summary>
    public static (int SameDirection, int Oncoming) CarsFor(TrafficDensity density) => density switch
    {
        TrafficDensity.None => (0, 0),
        TrafficDensity.Light => (3, 2),
        TrafficDensity.Heavy => (10, 7),
        TrafficDensity.RushHour => (24, 18),
        _ => (5, 3),
    };

    /// <summary>On a busier road than the usual one the drones keep off this much of it (m) when a credit begins, from behind the start to well ahead of it.</summary>
    private const float ClearAtStart = 350f;

    /// <param name="heavies">
    /// Whether trucks and the bus take part. A truck is the second of the drones going the player's way (the first
    /// drives just ahead of the start, where a slow, broad vehicle would block the first seconds of a credit) and every
    /// fifth after it. The bus is the first of the oncoming ones, so that it passes on the start straight, which both routes
    /// share; on a busier road every fifth from the fourth is a truck (0.102).
    /// </param>
    public Traffic(TrackGeometry track, int sameDirection, int oncoming, int seed = 11, bool heavies = false)
    {
        _track = track;
        var random = new Random(seed);
        var loop = LoopLength;
        // Spread each group evenly round the loop, starting well ahead of the start line so the first
        // seconds of a credit are clear.
        for (var i = 0; i < sameDirection; i++)
        {
            var s = 260f + (sameDirection > 5 ? loop - ClearAtStart : loop) * i / MathF.Max(sameDirection, 1);
            var kind = heavies && i % 5 == 1 && sameDirection >= FewestWithTruck ? TrafficKind.Truck : TrafficKind.Car;
            var cruise = Cruise(kind, 20f, 4f, (float)random.NextDouble());
            var car = new TrafficCar { Kind = kind, Oncoming = false, LaneOffset = LaneOffset, Speed = cruise, CruiseSpeed = cruise, Colour = i % 3 };
            Place(car, s % loop);
            _cars.Add(car);
        }
        for (var i = 0; i < oncoming; i++)
        {
            // On a busier road the start lies halfway between two of them, so that none stands beside the car when a credit begins.
            var apart = loop / MathF.Max(oncoming, 1);
            var s = oncoming > 3 ? apart * (MathF.Floor(700f / apart) + 0.5f + i) : 700f + loop * i / MathF.Max(oncoming, 1);
            var kind = !heavies || oncoming < FewestWithBus ? TrafficKind.Car : i == 0 ? TrafficKind.Bus : i % 5 == 3 ? TrafficKind.Truck : TrafficKind.Car;
            var cruise = Cruise(kind, 21f, 5f, (float)random.NextDouble());
            var car = new TrafficCar { Kind = kind, Oncoming = true, LaneOffset = -LaneOffset, Speed = cruise, CruiseSpeed = cruise, Colour = (i + 1) % 3 };
            Place(car, s % loop);
            _cars.Add(car);
        }
    }

    /// <summary>
    /// A drone's speed on an empty road: a car's between <paramref name="slowest"/> and <paramref name="spread"/> m/s more,
    /// a heavy one's from its own, narrower range at the cars' lower end. Drones do not overtake each other, so a truck much
    /// slower than the cars would gather all of them behind it within a credit.
    /// </summary>
    private static float Cruise(TrafficKind kind, float slowest, float spread, float share)
    {
        if (kind == TrafficKind.Car) return slowest + share * spread;
        var body = TrafficBody.Of(kind);
        return body.SlowestCruise + share * body.CruiseSpread;
    }

    public IReadOnlyList<TrafficCar> Cars => _cars;

    /// <summary>Driving distance of the traffic loop: start straight, speed route, final stretch.</summary>
    public float LoopLength => _track.Common.Length + _track.Speed.Length + _track.Final.Length;

    public void Step(float dt) => Step(dt, null);

    /// <summary>
    /// Moves the drones on by <paramref name="dt"/>. Each keeps to its cruising speed unless something is in its lane
    /// ahead within <see cref="TrafficBody.Lookahead"/> metres of road: the player's car (<paramref name="player"/>) or a slower
    /// drone; then it slows to keep its distance (<see cref="Follow"/>), braking at up to 7 m/s^2 (a driver's firm
    /// stop; the heavy ones 5), and picks up again at 1.6 m/s^2 (the heavy ones at half of that or less). Distances are
    /// measured along the road, so a bend does not hide a car. At the level crossing each lets the train go first
    /// (0.102, <see cref="ForTheTrain"/>).
    /// </summary>
    public void Step(float dt, RoadUser? player)
    {
        var loop = LoopLength;
        foreach (var car in _cars)
        {
            var body = car.Body;
            var target = car.CruiseSpeed;
            var here = LoopPosition(car.Path, car.Distance);
            if (player is { } p && !float.IsNaN(LoopPosition(p.Path, p.Distance)) && MathF.Abs(p.Lateral - car.LaneOffset) < body.HalfWidth + 0.85f)
            {
                var gap = Ahead(car, here, LoopPosition(p.Path, p.Distance), loop, HalfLength);
                if (gap < body.Lookahead) target = MathF.Min(target, Follow(body, gap, Vector3.Dot(p.Velocity, car.Forward)));
            }
            foreach (var other in _cars)
            {
                if (ReferenceEquals(other, car) || other.Oncoming != car.Oncoming) continue;
                var gap = Ahead(car, here, LoopPosition(other.Path, other.Distance), loop, other.Body.HalfLength);
                if (gap < body.Lookahead) target = MathF.Min(target, Follow(body, gap, other.Speed));
            }
            target = MathF.Min(target, ForTheTrain(car));
            car.Speed = MathUtil.MoveToward(car.Speed, target, (target < car.Speed ? body.Braking : body.Accelerating) * dt);
        }
        foreach (var car in _cars)
        {
            if (car.Oncoming)
            {
                car.Distance -= car.Speed * dt;
                while (car.Distance < 0f)
                {
                    car.Path = Previous(car.Path);
                    car.Distance += car.Path.Length;
                }
            }
            else
            {
                car.Distance += car.Speed * dt;
                while (car.Distance > car.Path.Length)
                {
                    car.Distance -= car.Path.Length;
                    car.Path = Next(car.Path);
                }
            }
            Pose(car);
        }
    }

    /// <summary>
    /// The speed at which a drone comes up to the level crossing: anything while no train is near, and otherwise one from which it stops
    /// at the line, unless the train comes into sight when it is too near for that; then it goes on over the rails before the train. Until
    /// 0.101 the drones knew nothing of the train and drove through its wagons, seldom seen with eight of them on the road.
    /// </summary>
    private float ForTheTrain(TrafficCar car)
    {
        if (_track.Train is not { } train || car.Path.Kind != PathKind.Speed) return float.MaxValue;
        var body = car.Body;
        var rails = car.Oncoming ? car.Distance - _track.CrossingDistance : _track.CrossingDistance - car.Distance;
        var ahead = rails - body.HalfLength - StopLine;
        if (!(ahead > -StopLine && ahead < CrossingSight)) return float.MaxValue;
        // From a standstill it is over the rails at a walking pace's speed, not at its own.
        var over = (rails + body.HalfLength + 3f) / MathF.Max(car.Speed, 6f);
        if (!train.Blocks(over)) return float.MaxValue;
        var room = MathF.Max(ahead, 0f);
        var there = train.Running && train.HeadOffset > -10f;
        return !there && car.Speed * car.Speed > 2f * body.Braking * 0.8f * room && car.Speed > 1f ? float.MaxValue : MathF.Sqrt(2f * body.ComfortBraking * room);
    }

    /// <summary>
    /// A knock from the player's car: <paramref name="impulse"/> (N s) changes the drone's speed by its share along the
    /// drone's way (it cannot leave its lane, so the rest is lost), never below a standstill. A loaded truck hardly feels it.
    /// </summary>
    public static void Knock(TrafficCar car, Vector3 impulse)
    {
        car.Speed = MathF.Max(car.Speed + Vector3.Dot(impulse, car.Forward) / car.Body.Mass, 0f);
    }

    /// <summary>Distance along the traffic loop (start straight, speed route, final stretch), NaN off it.</summary>
    private float LoopPosition(TrackPath path, float distance) => path.Kind switch
    {
        PathKind.Common => distance,
        PathKind.Speed => _track.Common.Length + distance,
        PathKind.Final => _track.Common.Length + _track.Speed.Length + distance,
        _ => float.NaN,
    };

    /// <summary>The gap (m of road, bumper to bumper) from a drone at loop position <paramref name="here"/> to something half as long as <paramref name="halfLength"/> says at <paramref name="there"/> ahead of it, its way round.</summary>
    private static float Ahead(TrafficCar car, float here, float there, float loop, float halfLength)
    {
        var along = car.Oncoming ? here - there : there - here;
        along %= loop;
        if (along < 0f) along += loop;
        return along - car.Body.HalfLength - halfLength;
    }

    /// <summary>
    /// The speed to drive at behind something moving at <paramref name="speedAhead"/> (negative when it comes this way)
    /// <paramref name="gap"/> metres ahead: no faster than one can still stop from, braking gently, before the standing
    /// gap; and settling over a second and a half to the time gap behind it.
    /// </summary>
    private static float Follow(TrafficBody body, float gap, float speedAhead)
    {
        var room = MathF.Max(gap - StandingGap, 0f);
        var stopping = speedAhead + MathF.Sqrt(2f * body.ComfortBraking * room);
        var settling = speedAhead + (gap - StandingGap - body.Headway * MathF.Max(speedAhead, 0f)) / 1.5f;
        return MathF.Max(MathF.Min(stopping, settling), 0f);
    }

    /// <summary>Moves every car that sits within <paramref name="radius"/> metres of a point further down its road, so a respawn is never into a bonnet.</summary>
    public void ClearAround(Vector3 point, float radius)
    {
        foreach (var car in _cars)
        {
            // Measured from a car's nose: a bus reaches three metres further than a car does.
            if (Vector3.Distance(car.Position, point) > radius + car.Body.HalfLength - HalfLength) continue;
            var shift = radius * 1.5f;
            car.Distance += car.Oncoming ? -shift : shift;
            if (car.Oncoming)
            {
                while (car.Distance < 0f)
                {
                    car.Path = Previous(car.Path);
                    car.Distance += car.Path.Length;
                }
            }
            else
            {
                while (car.Distance > car.Path.Length)
                {
                    car.Distance -= car.Path.Length;
                    car.Path = Next(car.Path);
                }
            }
            Pose(car);
        }
    }

    private void Place(TrafficCar car, float loopDistance)
    {
        var s = loopDistance;
        if (s < _track.Common.Length)
        {
            car.Path = _track.Common;
            car.Distance = s;
        }
        else if (s < _track.Common.Length + _track.Speed.Length)
        {
            car.Path = _track.Speed;
            car.Distance = s - _track.Common.Length;
        }
        else
        {
            car.Path = _track.Final;
            car.Distance = MathUtil.Clamp(s - _track.Common.Length - _track.Speed.Length, 0f, _track.Final.Length);
        }
        Pose(car);
    }

    private TrackPath Next(TrackPath path) => path.Kind switch
    {
        PathKind.Common => _track.Speed,
        PathKind.Speed => _track.Final,
        _ => _track.Common,
    };

    private TrackPath Previous(TrackPath path) => path.Kind switch
    {
        PathKind.Final => _track.Speed,
        PathKind.Speed => _track.Common,
        _ => _track.Final,
    };

    /// <summary>A drone's pose at a distance along a path (0.35: the replay runs the drones on past their last recorded pose).</summary>
    public static (Vector3 Position, Quaternion Orientation) PoseAlong(TrackPath path, float distance, float laneOffset, bool oncoming)
    {
        var frame = path.FrameAt(MathUtil.Clamp(distance, 0f, path.Length));
        var forward = oncoming ? -frame.Tangent : frame.Tangent;
        return (frame.Origin + frame.Lateral * laneOffset + frame.Normal * RideHeight, LookRotation(forward, frame.Normal));
    }

    private void Pose(TrafficCar car)
    {
        var frame = car.Path.FrameAt(car.Distance);
        car.Frame = frame;
        var body = car.Body;
        if (body.FrontAxle <= 0f)
        {
            car.Position = frame.Origin + frame.Lateral * car.LaneOffset + frame.Normal * RideHeight;
            car.Forward = car.Oncoming ? -frame.Tangent : frame.Tangent;
            car.Orientation = LookRotation(car.Forward, frame.Normal);
            return;
        }
        // A long vehicle stands on its axles. Posed at its middle like a car, its front wheels, over four metres ahead of
        // that, would hang over a crest's far side or sink into the foot of a hill.
        var (front, frontUp) = LaneAt(car, body.FrontAxle);
        var (rear, rearUp) = LaneAt(car, -body.RearAxle);
        var forward = Vector3.Normalize(front - rear);
        var up = frontUp + rearUp;
        up = Vector3.Normalize(up - forward * Vector3.Dot(up, forward));
        car.Forward = forward;
        car.Position = rear + forward * body.RearAxle + up * RideHeight;
        car.Orientation = LookRotation(forward, up);
    }

    /// <summary>The middle of a drone's lane on the road's surface, <paramref name="ahead"/> metres on along its way, and the road's normal there.</summary>
    private (Vector3 Position, Vector3 Normal) LaneAt(TrafficCar car, float ahead)
    {
        var path = car.Path;
        var distance = car.Distance + (car.Oncoming ? -ahead : ahead);
        if (distance < 0f)
        {
            path = Previous(path);
            distance += path.Length;
        }
        else if (distance > path.Length)
        {
            distance -= path.Length;
            path = Next(path);
        }
        var frame = path.FrameAt(distance);
        return (frame.Origin + frame.Lateral * car.LaneOffset, frame.Normal);
    }

    /// <summary>Orientation with the given forward (+Z) and up (+Y) axes, as the simulation's car uses them.</summary>
    public static Quaternion LookRotation(Vector3 forward, Vector3 up)
    {
        var right = Vector3.Normalize(Vector3.Cross(up, forward));
        var m = new Matrix4x4(
            right.X, right.Y, right.Z, 0f,
            up.X, up.Y, up.Z, 0f,
            forward.X, forward.Y, forward.Z, 0f,
            0f, 0f, 0f, 1f);
        return Quaternion.Normalize(Quaternion.CreateFromRotationMatrix(m));
    }
}

/// <summary>
/// The player's car as the drones see it: the road it is on, how far along it (m), how far right of the centre line
/// (m, as the drones' lane offsets), and its velocity.
/// </summary>
public readonly record struct RoadUser(TrackPath Path, float Distance, float Lateral, Vector3 Velocity);

/// <summary>How busy the road is, the menu's TRAFFIC line (0.102).</summary>
public enum TrafficDensity
{
    None,
    Light,
    /// <summary>Five cars the player's way and three the other, as it was until 0.101.</summary>
    Normal,
    Heavy,
    RushHour,
}

/// <summary>What a drone is.</summary>
public enum TrafficKind
{
    /// <summary>One of the everyday cars; which one, the view decides.</summary>
    Car,
    /// <summary>A two-axle tipper of the 1980s with a load of gravel, as the 1989 original had one.</summary>
    Truck,
    /// <summary>A North American school bus.</summary>
    Bus,
}

/// <summary>
/// A kind of drone as the simulation needs it: its size (m, from the middle of its length; the height over the road),
/// its wheels' rolling radius (m), its mass (kg), its range of cruising speeds (m/s) and how it is driven.
/// </summary>
/// <param name="Lookahead">How far ahead it looks for something in its lane (m).</param>
/// <param name="Headway">Its time gap (s) behind something that moves.</param>
/// <param name="ComfortBraking">The deceleration its driver plans a stop with (m/s^2).</param>
/// <param name="Braking">The hardest it brakes (m/s^2): air brakes on a loaded truck do about two thirds of a car's.</param>
/// <param name="Accelerating">How it picks up speed again (m/s^2).</param>
/// <param name="FrontAxle">How far ahead of its middle the front axle is (m); 0 for a car, which is posed at its middle.</param>
/// <param name="RearAxle">How far behind its middle the rear axle is (m).</param>
public sealed record TrafficBody(float HalfLength, float HalfWidth, float Height, float WheelRadius, float Mass, float SlowestCruise, float CruiseSpread,
    float Lookahead, float Headway, float ComfortBraking, float Braking, float Accelerating, float FrontAxle = 0f, float RearAxle = 0f)
{
    /// <summary>The figures every drone had until 0.92.</summary>
    public static readonly TrafficBody Car = new(Traffic.HalfLength, Traffic.HalfWidth, 1.4f, 0.33f, Traffic.Mass, 20f, 4f, 70f, 1.2f, 4f, 7f, 1.6f);
    /// <summary>6.67 m from bumper to tailgate, 2.42 m over the tipper body, 11.5 t with its load (unreal/Scripts/world/heavy_truck.py draws it to these).</summary>
    public static readonly TrafficBody Truck = new(3.335f, 1.21f, 2.74f, 0.505f, 11500f, 19f, 1.5f, 100f, 1.8f, 2.8f, 5f, 0.7f, 2.41f, 2.06f);
    /// <summary>10.73 m from bumper to bumper, 2.45 m wide, 10.5 t half full (heavy_bus.py).</summary>
    public static readonly TrafficBody Bus = new(5.365f, 1.225f, 3.09f, 0.505f, 10500f, 19.5f, 1.5f, 100f, 2f, 2.5f, 5f, 0.6f, 4.44f, 1.86f);

    public static TrafficBody Of(TrafficKind kind) => kind switch
    {
        TrafficKind.Truck => Truck,
        TrafficKind.Bus => Bus,
        _ => Car,
    };
}

/// <summary>One drone: where it is on the road graph and its pose for rendering and collision.</summary>
public sealed class TrafficCar
{
    /// <summary>Car, truck or bus; it stays what it was made as.</summary>
    public TrafficKind Kind { get; init; }
    /// <summary>The size, weight and manners of its kind.</summary>
    public TrafficBody Body => TrafficBody.Of(Kind);
    public TrackPath Path = null!;
    public float Distance;
    /// <summary>Speed along its way now, m/s.</summary>
    public float Speed;
    /// <summary>The speed it keeps on an empty road.</summary>
    public float CruiseSpeed;
    public float LaneOffset;
    public bool Oncoming;
    /// <summary>Paint index for the view (0..2).</summary>
    public int Colour;
    public Vector3 Position;
    public Vector3 Forward;
    public Quaternion Orientation = Quaternion.Identity;
    public RoadFrame Frame;
}
