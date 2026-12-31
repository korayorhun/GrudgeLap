using System.Numerics;
using GrudgeLap.Physics.Track;
using GrudgeLap.Physics.Vehicle;

namespace GrudgeLap.Physics.Race;

/// <summary>
/// A simple automatic driver: pure-pursuit steering along its lane that catches a slide with opposite lock and
/// keeps the wheel still in the air, a speed plan that reads the curvature ahead (crests and braking distance in
/// mind) and the stunt windows (64 mph for the bridge and the loop), and
/// enough traffic sense to follow a slower drone and overtake it when the other lane is clear. Used by the
/// headless tests and by the game's attract mode / screenshot automation, so both exercise the same code.
/// </summary>
public sealed class ScriptedDriver
{
    private const float RoadFriction = 1.08f;
    private const float CornerMargin = 0.68f;       // fraction of the tyre limit the driver is happy to use
    private const float BrakingDecel = 4.5f;        // m/s^2 assumed when planning where to slow down (leaves grip for turning)
    private const float PlanHorizon = 160f;         // metres of road inspected ahead
    private const float Lane = 2.4f;                // metres right of the centre line on two-way roads
    private const float FollowGap = 24f;            // metres behind a slower drone before matching its speed
    private const float FollowSight = 90f;          // metres behind a slower drone at which the driver begins to reckon with it
    private const float FollowDecel = 3f;           // m/s^2 at which the driver comes down to the speed of a drone it cannot pass
    private const float OvertakeGap = 55f;          // metres behind a slower drone at which the pass is set up
    // Metres of empty opposite lane needed to start a pass. Out, past and back takes up to seven seconds, and a
    // drone coming the other way closes at about 60 m/s: with 340 m the attract driver met one on its way back.
    private const float OncomingClearance = 480f;
    private const float UrgentReturnGap = 250f;     // an oncoming drone closer than this hurries the car back to its lane
    private const float AbortClearance = 150f;      // an oncoming drone closer than this ends a pass in progress
    private const float SlipDeadband = 5f * MathUtil.Deg2Rad;  // body slip the car carries in a fast bend before the driver steers into it
    private const float SlideSlip = 8f * MathUtil.Deg2Rad;     // body slip at which the driver is off the pedals until it gathers up
    private int _lastGear;
    private float _lastElapsed = -1f;
    private float _lastSteer;
    private float _oncomingGap = float.MaxValue;
    private float _lane = Lane;
    private float _openRoad;                        // the speed the road ahead allows, whoever drives on it
    private TrafficCar? _passing;

    /// <summary>
    /// Whether the driver takes the stunt route at the fork; a car that cannot make the loop (<see cref="LoopRunUp"/>) takes
    /// the speed route whatever this says, as a driver who knows the car would (0.19; up to 0.18 the attract mode drove
    /// the 1.4 estate off the top of the loop every lap and set it down 26 m short of it, from where nothing makes it).
    /// </summary>
    public bool PreferStunt { get; set; } = true;
    private bool _stunt = true;
    public float CruiseMph { get; set; } = 80f;
    /// <summary>Target speed chosen during the last call, for HUD/debug.</summary>
    public float PlannedMph { get; private set; }
    /// <summary>Lane offset the driver is steering for, for debug.</summary>
    public float LaneOffset => _lane;

    public DriverInputs Next(RaceSession session)
    {
        if (session.Phase == SessionPhase.StartEngine)
        {
            return new DriverInputs { Gear = DriverInputs.NoGearChange, Ignition = true };
        }
        if (session.Phase != SessionPhase.Driving) return DriverInputs.Idle;

        var car = session.Car;
        _stunt = PreferStunt && session.CanMakeTheLoop;
        var path = car.Cursor.Path;
        // The cursor stands on the nearest of the road's frames, a metre apart. Aimed from there the point ahead jumped by a metre each time the car passed one, and the wheel and the
        // driver's hands with it, sixteen times a second: the car's own place between two frames is added. Half a metre nearer than that, since with the whole look-ahead the light
        // coupe slid off at the fork in the rain's puddles.
        var distance = car.Cursor.Distance + MathUtil.Clamp(Vector3.Dot(car.Position - car.Cursor.Frame.Origin, car.Cursor.Frame.Tangent), -3f, 3f) - 0.5f;
        // The two branches share their first metres, so the cursor may sit on the wrong one just after the
        // fork; until the geometry has clearly separated we keep aiming at the preferred branch.
        var branchUndecided = path.Kind == PathKind.Common;
        if (path.Kind is PathKind.Speed or PathKind.Stunt && distance < 45f)
        {
            var preferred = _stunt ? PathKind.Stunt : PathKind.Speed;
            if (path.Kind != preferred)
            {
                path = session.Track.Paths.First(p => p.Kind == preferred);
            }
        }

        _openRoad = PlanSpeed(car, branchUndecided);
        var trafficLimit = MathF.Min(PlanTraffic(session, path, distance, out var laneTarget), PlanCrossing(session, path, distance));
        // The driver is asked once a frame at whatever rate the game runs (20 to 90 fps, 60 in the tests); the
        // session clock gives the time since the last call, so the lane change takes the same time at any rate.
        var dt = _lastElapsed < 0f ? 1f / 60f : MathUtil.Clamp(session.Elapsed - _lastElapsed, 0f, 0.1f);
        _lastElapsed = session.Elapsed;
        // A lane change takes three seconds; back out of the oncoming lane with a drone coming, it takes half that.
        var hurry = _oncomingGap < UrgentReturnGap && _lane < laneTarget;
        _lane = MathUtil.MoveToward(_lane, laneTarget, (hurry ? 3.2f : 1.6f) * dt);

        var lookAhead = MathF.Max(8f, MathF.Abs(car.Speed) * 0.7f);
        var ahead = FrameAlong(path, distance + lookAhead, branchUndecided);
        var target = ahead.Origin + ahead.Lateral * _lane;
        var toTarget = target - car.Position;
        var angle = MathF.Atan2(Vector3.Dot(toTarget, car.Right), MathF.Max(Vector3.Dot(toTarget, car.Forward), 0.1f));
        // Lane error from the road being followed: just past the fork the cursor may still sit on the other branch,
        // whose centre line is metres away, and measured from it the correction steered the wrong way.
        var here = FrameAlong(path, distance, branchUndecided);
        angle -= (Vector3.Dot(car.Position - here.Origin, here.Lateral) - _lane) * 0.015f;
        // Catch a slide the way a driver does: steer toward where the car is going. Body slip beyond the deadband
        // is added to the lock (in a right-hander whose tail steps out the slip is to the left: less right lock,
        // then opposite lock), and in a real slide both pedals stay off until the car has gathered up.
        var slip = MathF.Atan2(Vector3.Dot(car.Velocity, car.Right), MathF.Max(MathF.Abs(Vector3.Dot(car.Velocity, car.Forward)), 1f));
        if (MathF.Abs(slip) > SlipDeadband) angle += slip - MathF.CopySign(SlipDeadband, slip);
        var sliding = MathF.Abs(slip) > SlideSlip && MathF.Abs(car.Speed) > 6f;
        var steer = MathUtil.Clamp(angle / car.MaxSteerAngleAt(car.Speed), -1f, 1f);
        // In the air the wheels steer nothing; winding on lock there only lands the car with it.
        if (car.Airborne) steer = _lastSteer;
        _lastSteer = steer;

        var targetSpeed = MathF.Min(_openRoad, trafficLimit);
        // Behind a car that stands at the level crossing: the foot stays on the brake.
        var waits = targetSpeed < 0.5f && MathF.Abs(car.Speed) < 2f;
        PlannedMph = targetSpeed * MathUtil.MphPerMps;
        var error = targetSpeed - car.Speed;
        var gear = car.Drivetrain.Gear;
        var automatic = car.Drivetrain.Mode == TransmissionMode.Automatic;
        if (gear == 0 && !automatic)
        {
            _lastGear = 1;
            return new DriverInputs { Gear = 1, Steer = steer, Throttle = 0.3f };
        }
        var redline = car.Spec.Engine.RedlineRpm;
        // Not in the air: the driven wheels over-rev with nothing to push against, and the car lands a gear too tall.
        var grounded = !car.Airborne && DrivenWheelsDown(car);
        var shiftUp = !automatic && grounded && car.Drivetrain.Engine.Rpm > redline * 0.9f && car.Drivetrain.ClutchLocked && gear == _lastGear && gear < car.Spec.ForwardGearCount;
        // Down when the revs sag, or a gear early when there is speed to gather and the gear below pulls harder.
        var shiftDown = !automatic && grounded && car.Drivetrain.ClutchLocked && gear == _lastGear && gear > 1 && error > 0f
                        && (car.Drivetrain.Engine.Rpm < redline * 0.377f || (error > 2.5f && car.Drivetrain.KickDownPullsHarder()));
        _lastGear = gear;

        return new DriverInputs
        {
            Steer = steer,
            Throttle = sliding || waits ? 0f : FeatherThrottle(car, MathUtil.Clamp01(error * 0.5f + 0.1f)),
            // Braking in the air only locks the wheels; wait for the landing.
            Brake = car.Airborne || sliding ? 0f : waits ? 0.5f : FeatherBrake(car, MathUtil.Clamp01(-error * 0.4f - 0.3f)),
            Gear = DriverInputs.NoGearChange,
            ShiftUp = shiftUp,
            ShiftDown = shiftDown,
        };
    }

    private static bool DrivenWheelsDown(VehicleSim car)
    {
        foreach (var w in car.Wheels)
        {
            if (car.Spec.Drives(w.IsFront) && !w.InContact) return false;
        }
        return true;
    }

    /// <summary>
    /// The throttle a competent driver actually holds when asking for <paramref name="throttle"/>: eased in proportion
    /// to how far a driven wheel spins past what its tyre can use, the way a driver feels the tail squirm or the front
    /// scrabble and feeds the power in. Since 0.18 the tyre's force falls once it spins past its peak (to about three
    /// quarters at full wheelspin), so a launch on the stop and a second-gear exit lose more than they did on the old
    /// tyre, which kept almost all of its force however fast the wheel spun. Used by the scripted driver and by the
    /// tests' magazine-style launches.
    /// </summary>
    public static float FeatherThrottle(VehicleSim car, float throttle)
    {
        var spec = car.Spec;
        var excess = 0f;
        foreach (var w in car.Wheels)
        {
            if (spec.Drives(w.IsFront)) excess = MathF.Max(excess, Excess(w));
        }
        return throttle * MathUtil.Clamp(1f - excess / (1.5f + 0.1f * MathF.Abs(car.Speed)), 0.2f, 1f);

        float Excess(WheelState w)
        {
            if (!w.InContact) return 0f;
            var slipSpeed = w.AngularVelocity * spec.WheelRadius - w.GroundSpeed;
            // A tenth of the road speed and half a metre a second: about the slip at the tyre's peak, a little over.
            return MathF.Max(0f, slipSpeed - (0.12f * MathF.Abs(w.GroundSpeed) + 0.5f));
        }
    }

    /// <summary>
    /// The brake pedal a driver actually holds when asking for <paramref name="brake"/> in a car without anti-lock
    /// brakes: eased as a wheel slides past the tyre's peak slip, so the car stops near its best and keeps some steering
    /// (cadence braking, as drivers were taught). Since 0.18 a locked tyre brakes with only about three quarters of its
    /// peak and steers not at all, which a key or the scripted driver's hard stop would otherwise get every time.
    /// </summary>
    public static float FeatherBrake(VehicleSim car, float brake)
    {
        if (car.Spec.AntiLockBrakes || brake <= 0f) return brake;
        var worst = 0f;
        foreach (var w in car.Wheels)
        {
            if (!w.InContact || MathF.Abs(w.GroundSpeed) < 3f) continue;
            var peak = TireModel.PeakSlipRatio(w.Friction);
            worst = MathF.Max(worst, -w.SlipRatio * MathF.Sign(w.GroundSpeed) / MathF.Max(peak, 0.02f));
        }
        // Up to 1.5 times the peak slip the foot stays; by four times it has come off to half.
        return brake * MathUtil.Clamp(1f - (worst - 1.5f) * 0.2f, 0.5f, 1f);
    }

    /// <summary>
    /// Traffic sense on the two-way roads: keep to the right lane, hold station behind a slower drone, and
    /// move to the other lane to pass when nothing is coming. Returns the speed limit the traffic imposes.
    /// </summary>
    private float PlanTraffic(RaceSession session, TrackPath path, float distance, out float laneTarget)
    {
        laneTarget = path.Kind == PathKind.Stunt ? 0f : Lane;
        _oncomingGap = float.MaxValue;
        var traffic = session.Traffic;
        if (traffic is null || path.Kind == PathKind.Stunt) return float.MaxValue;

        var track = session.Track;
        var loop = traffic.LoopLength;
        var here = LoopDistance(track, path, distance);
        var limit = float.MaxValue;

        TrafficCar? slower = null;
        var slowerGap = float.MaxValue;
        var oncomingGap = float.MaxValue;
        foreach (var drone in traffic.Cars)
        {
            var gap = (LoopDistance(track, drone.Path, drone.Distance) - here + loop) % loop;
            if (drone.Oncoming)
            {
                if (gap < oncomingGap) oncomingGap = gap;
            }
            else if (gap < FollowSight && gap < slowerGap)
            {
                slower = drone;
                slowerGap = gap;
            }
        }
        _oncomingGap = oncomingGap;

        if (_passing is not null)
        {
            // Stay in the passing lane until the drone is clearly behind; give up (and drop back) when something
            // comes the other way, or when the drone is nowhere near any more (a respawn, for instance).
            // How much further a truck or a bus reaches than a car, before and behind.
            var longer = _passing.Body.HalfLength - Traffic.HalfLength;
            var passedBy = (here - LoopDistance(track, _passing.Path, _passing.Distance) + loop) % loop;
            var stillBehind = passedBy > loop - 80f;
            if ((passedBy > 12f + longer && passedBy < 600f) || !(stillBehind || passedBy <= 12f + longer))
            {
                _passing = null;
            }
            else if (stillBehind && oncomingGap < AbortClearance)
            {
                // Alongside the drone (our nose within a car's length of its tail), moving back over would put us
                // into its side: brake behind it first, in the passing lane, and drop back once it is clear ahead.
                if (passedBy > loop - 6f - longer)
                {
                    laneTarget = -Lane;
                    return MathF.Max(_passing.Speed - 3f, 5f);
                }
                _passing = null;
            }
            else
            {
                laneTarget = -Lane;
                return limit;
            }
        }

        if (slower is null) return limit;
        // Nobody passes at a level crossing: the cars that slow there wait for the train.
        var toRails = path.Kind == PathKind.Speed ? track.CrossingDistance - distance : float.NaN;
        if (oncomingGap > MathF.Max(OncomingClearance, RoadToPass(session.Car, slower, slowerGap)) && !(toRails > -20f && toRails < 250f))
        {
            if (slowerGap < OvertakeGap)
            {
                _passing = slower;
                laneTarget = -Lane;
            }
            return limit;
        }
        // Cannot pass: come down to the drone's speed on the way to it. Braked for at once, a truck a third slower than
        // the cars locked the wheels in the bend before it, and at 20 frames a second the car ran off the road.
        // Behind one that has nearly stopped (at the level crossing, 0.102) the gap closes to four metres between the bumpers, and there the driver stops too.
        var gapKept = MathUtil.Lerp(2f * Traffic.HalfLength + 4f, FollowGap, MathUtil.Clamp01(slower.Speed / 12f));
        var room = slowerGap - (slower.Body.HalfLength - Traffic.HalfLength) - gapKept;
        return (slower.Speed > 6f ? MathF.Max(slower.Speed - 1f, 5f) : MathF.Max(slower.Speed - 0.5f, 0f)) + MathF.Sqrt(2f * FollowDecel * MathF.Max(room, 0f));
    }

    /// <summary>
    /// Metres of empty opposite lane a pass takes (0.102), by what the car's engine still has to give at its speed: with a small estate at the pace of
    /// the traffic it is ten seconds and more, and the clearance that serves the quick cars ended in the radiator of the school bus.
    /// </summary>
    private float RoadToPass(VehicleSim car, TrafficCar slower, float gap)
    {
        const float step = 0.25f, longest = 16f, comingAt = 25f;
        var most = MathF.Max(_openRoad, car.Speed);
        var grip = 4f * WeatherModel.Grip(car.Weather, SurfaceType.Road);
        var left = gap + 14f + slower.Body.HalfLength - Traffic.HalfLength;
        var (speed, time, road) = (car.Speed, 0f, 0f);
        for (; left > 0f && time < longest; time += step)
        {
            // Half the engine's best power, in the gear it happens to be in, less what the air and the tyres take, and never more than the tyres hold.
            var pull = 0.5f * car.Spec.Engine.PeakPower / (car.Spec.MassKg * MathF.Max(speed, 8f)) - 0.0004f * speed * speed - 0.15f;
            speed = MathF.Min(speed + MathUtil.Clamp(pull, 0f, grip) * step, most);
            left -= (speed - slower.Speed) * step;
            road += (speed + comingAt) * step;
        }
        return time < longest ? road + 60f : float.MaxValue;
    }

    /// <summary>
    /// The level crossing: when the train is on its run or due within the time it takes to get there, the
    /// driver stops short of the crossing and waits for it to clear.
    /// </summary>
    private static float PlanCrossing(RaceSession session, TrackPath path, float distance)
    {
        var train = session.Track.Train;
        if (train is null || path.Kind != PathKind.Speed) return float.MaxValue;
        var ahead = session.Track.CrossingDistance - distance;
        if (ahead < -20f || ahead > 160f) return float.MaxValue;
        var speed = MathF.Max(session.Car.Speed, 1f);
        var arrival = ahead / speed;
        // Close: approaching from within 250 m, or still crossing (the last wagon clears at about 70 m past).
        var trainClose = train.Running && train.HeadOffset > -250f && train.HeadOffset < 72f;
        var due = train.SecondsToCrossing() < arrival + 6f;
        if (!trainClose && !due) return float.MaxValue;
        if (ahead < 0f) return float.MaxValue;   // already on it: keep going
        // Brake to a stop 14 m before the crossing.
        var stopIn = MathF.Max(ahead - 14f, 0f);
        var limit = MathF.Sqrt(2f * BrakingDecel * WeatherModel.Grip(session.Car.Weather, SurfaceType.Road) * stopIn);
        // Too near to stop when the lights begin to flash, with the train still far: over it, as a driver does. Until 0.93 the
        // small estate locked its wheels here in the rain, slid across the road and stood on the rails when the train came.
        // Not once it is there (0.102): the driver who had stopped a metre past his mark drove into the wagons as soon as the locomotive was over.
        return speed > limit * 1.1f && !due && train.HeadOffset < -30f ? float.MaxValue : limit;
    }

    /// <summary>Distance round the traffic loop (start straight, speed route, final stretch).</summary>
    private static float LoopDistance(TrackGeometry track, TrackPath path, float distance) => path.Kind switch
    {
        PathKind.Common => distance,
        PathKind.Speed => track.Common.Length + distance,
        PathKind.Final => track.Common.Length + track.Speed.Length + distance,
        _ => track.Common.Length + distance,
    };

    /// <summary>
    /// Frame at a distance along the path, following the path graph: the preferred branch at a fork, the
    /// only successor elsewhere. Clamps at the end of the graph (never happens on a closed circuit).
    /// </summary>
    private RoadFrame FrameAlong(TrackPath path, float distance, bool chooseBranch)
    {
        for (var hops = 0; hops < 4; hops++)
        {
            if (distance <= path.Length || path.Next.Count == 0) return path.FrameAt(MathF.Min(distance, path.Length));
            var next = chooseBranch && path.Kind == PathKind.Common
                ? path.Next.FirstOrDefault(p => p.Kind == (_stunt ? PathKind.Stunt : PathKind.Speed)) ?? path.Next[0]
                : path.Next[0];
            distance -= path.Length;
            path = next;
        }
        return path.FrameAt(MathF.Min(distance, path.Length));
    }

    /// <summary>
    /// Allowed speed now: the lowest of cruise, the stunt windows, and for every point ahead the corner speed
    /// raised by what braking distance still permits.
    /// </summary>
    private float PlanSpeed(VehicleSim car, bool chooseBranch)
    {
        var path = car.Cursor.Path;
        var here = car.Cursor.Distance;
        if (path.Kind is PathKind.Speed or PathKind.Stunt && here < 45f)
        {
            var preferred = _stunt ? PathKind.Stunt : PathKind.Speed;
            if (path.Kind != preferred) path = car.Track.Paths.First(p => p.Kind == preferred);
        }
        var allowed = CruiseMph / MathUtil.MphPerMps;
        var currentKind = car.BodyHit.Frame.Kind;
        if (IsStunt(currentKind)) allowed = MathF.Min(allowed, 64f / MathUtil.MphPerMps);

        const float step = 6f;
        var previous = FrameAlong(path, here, chooseBranch);
        for (var d = step; d <= PlanHorizon; d += step)
        {
            var frame = FrameAlong(path, here + d, chooseBranch);
            float limit;
            if (IsStunt(frame.Kind))
            {
                limit = 64f / MathUtil.MphPerMps;
            }
            else if (frame.Kind == SegmentKind.Hill)
            {
                limit = 55f / MathUtil.MphPerMps;
            }
            else if (frame.Kind == SegmentKind.Dip)
            {
                limit = 78f / MathUtil.MphPerMps;
            }
            else
            {
                // Horizontal curvature from the heading change between successive samples.
                var h0 = MathF.Atan2(previous.Tangent.X, previous.Tangent.Z);
                var h1 = MathF.Atan2(frame.Tangent.X, frame.Tangent.Z);
                var curvature = MathF.Abs(MathUtil.WrapAngle(h1 - h0)) / step;
                if (curvature < 1e-4f) limit = float.MaxValue;
                else
                {
                    var radius = 1f / curvature;
                    // Banking raises the limit: v^2 = g R (tan b + mu) / (1 - mu tan b).
                    var bank = MathF.Asin(MathUtil.Clamp(MathF.Abs(frame.Normal.X * frame.Tangent.Z - frame.Normal.Z * frame.Tangent.X), 0f, 1f));
                    var tanB = MathF.Tan(bank);
                    var mu = RoadFriction * car.Spec.TireGrip * WeatherModel.Grip(car.Weather, SurfaceType.Road) * CornerMargin;
                    var k = (tanB + mu) / MathF.Max(1f - mu * tanB, 0.2f);
                    // Over a crest the road falls away under the car and takes weight off the tyres: with g reduced
                    // by v^2 times the vertical curvature, v^2 = g R k / (1 + crest R k). The stunt route's curve off
                    // the fork hill starts on the crest; taken at the flat-road speed, the tail stepped out there.
                    var crest = MathF.Max(0f, (MathF.Asin(previous.Tangent.Y) - MathF.Asin(frame.Tangent.Y)) / step);
                    limit = MathF.Sqrt(MathUtil.Gravity * radius * k / (1f + crest * radius * k));
                }
            }
            // What we may do now so that braking at BrakingDecel brings us to `limit` by that point.
            var reachable = MathF.Sqrt(limit * limit + 2f * BrakingDecel * WeatherModel.Grip(car.Weather, SurfaceType.Road) * MathF.Max(d - 8f, 0f));
            allowed = MathF.Min(allowed, reachable);
            previous = frame;
        }
        return allowed;

        static bool IsStunt(SegmentKind k) => k is SegmentKind.Loop or SegmentKind.RampUp or SegmentKind.Gap or SegmentKind.RampDown;
    }
}
