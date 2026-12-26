using System.Numerics;
using GrudgeLap.Physics.Track;

namespace GrudgeLap.Physics.Race;

/// <summary>
/// The car against a bridge's or a drawbridge ramp's deck. On it the kerb and the rail along its edge hold the car (0.34). Beside it, on the ground,
/// its flank is a wall (0.95): until then a car that came out of the field was taken for one on the deck whose rail moves it back in, and drove on inside
/// the concrete with its roof sticking out of the asphalt.
/// </summary>
public sealed partial class RaceSession
{
    /// <summary>The kerb's face stands this far outside the road's edge (m).</summary>
    private const float Kerb = 0.2f;
    /// <summary>The deck's outer face stands this far outside the road's edge (m), its underside this far under the road (Scripts/world/steel_overpass.py: EDGE, BOT).</summary>
    private const float DeckFace = 0.45f, Soffit = 1.2f;
    /// <summary>A car whose tyres are less than this under a deck's road (m) is level with it: so much a landing may press its springs together.</summary>
    private const float LevelWithDeck = 0.45f;

    /// <summary>
    /// The car is beside the road or under its deck, not on it: told where it last was clear of the edge, because a rail holds a car on the side it
    /// comes from. One that comes on to a bridge at an angle, half on the verge, is still a car on the road.
    /// </summary>
    private bool _besideDeck;

    /// <summary>The height of the plane its tyres stand on when the car stands (NativeApi.CarSpec's cg_height under the reference point).</summary>
    private float TyresHeight()
    {
        var spec = Car.Spec;
        return Car.Position.Y - (spec.SuspensionRest + spec.WheelRadius - spec.HubHeight - spec.MassKg * MathUtil.Gravity / 4f / spec.SuspensionStiffness);
    }

    /// <summary>The car against the edge of the deck it is on, or against the deck it is beside; the crash it ends in, or none.</summary>
    private CrashReason KnockDeck()
    {
        var car = Car;
        var spec = car.Spec;
        var hit = car.BodyHit;
        if (!hit.HasSurface || hit.Frame.Kind == SegmentKind.Loop) return CrashReason.None;

        // How the car lies to a road's edge: the corner that leads reaches furthest; its share grows with the angle, so that a flank along the rail touches with its middle.
        var place = new Vector2(car.Position.X, car.Position.Z);
        var ahead = Vector2.Normalize(new Vector2(car.Forward.X, car.Forward.Z));
        (Vector2 Outward, float Turned, float Flank, Vector2 Along) Lies(in RoadFrame road, float lateral)
        {
            var outward = Vector2.Normalize(new Vector2(road.Lateral.X, road.Lateral.Z)) * MathF.Sign(lateral);
            var turned = Vector2.Dot(ahead, outward);
            return (outward, turned, spec.BodyHalfWidth * MathF.Sqrt(MathF.Max(0f, 1f - turned * turned)), ahead - outward * turned);
        }

        // Beside a road, or under it, tells where the car comes from; the deck itself, where there is one, tells better: the nearest road may be another, one that passes beneath
        // or turns off beside the bridge.
        var tyres = TyresHeight();
        void Look(in RoadFrame road, float lateral, float height)
        {
            var off = MathF.Abs(lateral) - road.HalfWidth;      // the car's middle from the road's edge, positive beside it
            var (_, towards, half, _) = Lies(road, lateral);
            if (height - tyres > LevelWithDeck) _besideDeck = true;
            else if (off <= 0f) _besideDeck = false;
            else if (off - half + (towards < 0f ? spec.BodyFront : -spec.BodyRear) * towards > DeckFace) _besideDeck = true;
        }
        Look(hit.Frame, hit.Lateral, hit.Frame.Origin.Y + MathUtil.Clamp(hit.Lateral, -hit.Frame.HalfWidth, hit.Frame.HalfWidth) * hit.Frame.Lateral.Y);
        var isDeck = Track.Terrain.DeckBy(place.X, place.Y, DeckFace + spec.BodyFront + 1f, out var deck, out var side, out var height);
        if (isDeck) Look(deck, side, height);

        if (!_besideDeck)
        {
            var (outward, turned, flank, along) = Lies(hit.Frame, hit.Lateral);
            var beside = MathF.Abs(hit.Lateral) - hit.Frame.HalfWidth;
            if (hit.Frame.Kind is not (SegmentKind.RampUp or SegmentKind.RampDown or SegmentKind.Overpass)) return CrashReason.None;
            // The decks' kerbs and railings (0.34): on a bridge or a drawbridge ramp a car that reaches the deck's edge is held
            // by the kerb and the rail along it, a knock off a wall running with the road (a dent and sparks, a crash only at
            // the crash speed), never a drop off the side of the deck. The loop has no rail: its deck holds the car by itself.
            // At the deck's level (not 18 m out on the grass by a pier), and on it or just over its edge.
            if (hit.Height is <= -0.5f or >= 1.5f || beside >= 1.5f) return CrashReason.None;
            var end = turned > 0f ? spec.BodyFront : -spec.BodyRear;
            var toRail = hit.Frame.HalfWidth + Kerb - MathF.Abs(hit.Lateral);
            var over = flank + end * turned - toRail;
            if (over <= 0f) return CrashReason.None;
            var at = place + outward * toRail + along * (end * MathUtil.Clamp01(8f * MathF.Abs(turned)));
            // The rail begins with the deck, and a car that comes on to it at an angle may already reach far over it: it is moved back over some looks,
            // not thrown sideways in one. Half a metre in each: with a quarter it hung in the rail until its other corner struck as well, and was wrecked
            // far more often.
            return Knock(outward, MathF.Min(over, 0.5f), at, Vector3.Zero, 0f, 1f, Options.ImpactCrashSpeed, KnockKind.Rail, -1, out _, out _)
                ? CrashReason.HitBuilding : CrashReason.None;
        }

        if (!isDeck) return CrashReason.None;
        var apart = MathF.Abs(side) - deck.HalfWidth;
        if (apart > -0.5f)
        {
            // Beside it: the flank is a wall wherever the car does not pass beneath.
            var (outward, turned, flank, along) = Lies(deck, side);
            var end = turned < 0f ? spec.BodyFront : -spec.BodyRear;
            var deep = flank - end * turned - (apart - DeckFace);
            if (deep <= 0f || height - tyres > Soffit + spec.RoofHeight) return CrashReason.None;
            var at = place - outward * (apart - DeckFace) + along * (end * MathUtil.Clamp01(8f * MathF.Abs(turned)));
            return Knock(-outward, MathF.Min(deep, 0.5f), at, Vector3.Zero, 0f, 1f, Options.ImpactCrashSpeed, KnockKind.Rail, -1, out _, out _)
                ? CrashReason.HitBuilding : CrashReason.None;
        }

        // Beneath it, up the bank of the road that passes there: where the car's nose, tail or side finds no room any more under the deck, it stands before the abutment.
        var right = new Vector2(ahead.Y, -ahead.X);
        var (least, tip, roof) = (0f, place, tyres + spec.RoofHeight);
        foreach (var at in new[] { place + ahead * spec.BodyFront, place - ahead * spec.BodyRear, place + right * spec.BodyHalfWidth, place - right * spec.BodyHalfWidth })
        {
            if (Track.Terrain.DeckBy(at.X, at.Y, DeckFace, out _, out _, out var above) && above - Soffit - roof is var room && room < least) (least, tip) = (room, at);
        }
        if (least >= 0f) return CrashReason.None;
        // The way to more room: down the bank, or to where the deck is higher.
        float Clear(float x, float z) => Track.Terrain.DeckBy(tip.X + x, tip.Y + z, DeckFace + 1f, out _, out _, out var above) ? above - Track.Terrain.Height(tip.X + x, tip.Y + z) : float.NaN;
        var opens = new Vector2(Clear(0.5f, 0f) - Clear(-0.5f, 0f), Clear(0f, 0.5f) - Clear(0f, -0.5f));
        var steep = opens.Length();
        if (!(steep > 0.02f)) return CrashReason.None;
        var wrecked = Knock(-opens / steep, MathF.Min(-least / steep, 0.5f), tip, Vector3.Zero, 0f, 1f, Options.ImpactCrashSpeed, KnockKind.Rail, -1, out _, out _);
        // The slab is over it: what the bank had thrown it up with ends there too, or it flew on up through the road.
        if (car.Velocity.Y > 0f) car.SetVelocity(car.Velocity with { Y = 0f });
        return wrecked ? CrashReason.HitBuilding : CrashReason.None;
    }
}
