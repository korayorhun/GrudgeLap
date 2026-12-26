using System.Numerics;

namespace GrudgeLap.Physics.Race;

/// <summary>What stands beside the road and gives way to the car, poles and trees excepted.</summary>
public enum RoadsideKind
{
    /// <summary>A marker post: a flexible strip that lies down.</summary>
    Marker,
    /// <summary>A letter box on its wooden post.</summary>
    Mailbox,
    /// <summary>One bay of barbed wire: a post and the strands to the next one.</summary>
    WireFence,
    /// <summary>One bay of a buck fence: lodgepole rails on an X of poles.</summary>
    RailFence,
    /// <summary>A field gate on its hinges.</summary>
    Gate,
    /// <summary>A power pole: it stands whatever hits it.</summary>
    Pole,
    /// <summary>The foot of a tree, its trunk alone: it stands like a pole.</summary>
    Tree,
}

/// <summary>
/// One thing beside the road, as the host's level has it: <paramref name="Start"/> is the foot of what stands on one post, or one
/// end of a fence's bay or a gate on the ground, and <paramref name="End"/> its other end (<paramref name="Start"/> again for a post).
/// </summary>
public readonly record struct RoadsideThing(RoadsideKind Kind, Vector3 Start, Vector3 End);

/// <summary>
/// A thing that gave way: its index into <see cref="Roadside.Things"/>, where the car touched it (on the thing, at the height of
/// the car's centre of gravity) and the car's velocity there before it lost any.
/// </summary>
public readonly record struct RoadsideHit(int Index, Vector3 Point, Vector3 Velocity);

/// <summary>
/// What a kind of thing is to the car: the energy (J) it takes to break, the damage the car takes from breaking it, how high it
/// stands (m) and half its thickness in the plan (m).
/// </summary>
public readonly record struct RoadsideStrength(float Energy, float Damage, float Height, float HalfWidth);

/// <summary>
/// The things beside the road that the car may strike: marker posts, letter boxes, fences, gates, poles and trees, some 7000 of them,
/// from the host's own level (the track does not know them). Finds the ones the car's plan touches, and remembers which are broken.
/// </summary>
public sealed class Roadside
{
    /// <summary>Edge of a cell of the grid (m): longer than a car and than a bay, so that a search looks into four cells at most and a bay lies in one or two.</summary>
    private const float CellSize = 8f;
    /// <summary>Ends of bays and gates this close (m) are one post: the fence goes on there.</summary>
    private const float JoinReach = 0.6f;
    /// <summary>Cosine of the turn a fence may take at a post and still go on: past it the post is a corner, and either bay ends there.</summary>
    private const float StraightOn = 0.64f;
    /// <summary>The longest bay taken (m). A slip in the host's units would otherwise fill the grid with one fence across the country.</summary>
    private const float LongestBay = 50f;

    private static readonly RoadsideStrength[] Strengths =
    [
        new(150f, 0f, 1.1f, 0.06f),             // Marker
        new(1500f, 0.015f, 1.2f, 0.1f),         // Mailbox
        new(5000f, 0.02f, 1.3f, 0.125f),        // WireFence
        new(14000f, 0.05f, 1.3f, 0.125f),       // RailFence
        new(8000f, 0.04f, 1.4f, 0.125f),        // Gate
        new(float.PositiveInfinity, 0f, 10f, 0.15f),   // Pole
        new(float.PositiveInfinity, 0f, 8f, 0.15f),    // Tree
    ];

    private readonly RoadsideThing[] _things;
    private readonly Bay[] _bays;
    private readonly bool[] _broken;
    private readonly Dictionary<(int, int), List<int>> _cells = new();
    /// <summary>The last search that met each thing: one that lies in two cells is looked at once.</summary>
    private readonly int[] _met;
    private int _search;

    /// <summary>The plan of a bay or a gate, and what carries its line on past either end (-1: nothing). A post has no length.</summary>
    private readonly record struct Bay(Vector2 From, Vector2 Along, float Length, int Before, int After);

    /// <exception cref="ArgumentException">A thing of an unknown kind, with a coordinate that is no place, or a bay longer than <see cref="LongestBay"/>.</exception>
    public Roadside(IReadOnlyList<RoadsideThing> things)
    {
        _things = [.. things];
        _bays = new Bay[_things.Length];
        _broken = new bool[_things.Length];
        _met = new int[_things.Length];
        for (var i = 0; i < _things.Length; i++)
        {
            var thing = _things[i];
            if (!Enum.IsDefined(thing.Kind)) throw new ArgumentException($"roadside thing {i} is of an unknown kind, {(int)thing.Kind}", nameof(things));
            if (!Somewhere(thing.Start) || !Somewhere(thing.End)) throw new ArgumentException($"roadside thing {i} stands nowhere: {thing.Start} to {thing.End}", nameof(things));
            var from = new Vector2(thing.Start.X, thing.Start.Z);
            var line = StandsOnOne(thing.Kind) ? Vector2.Zero : new Vector2(thing.End.X, thing.End.Z) - from;
            var length = line.Length();
            if (length > LongestBay) throw new ArgumentException($"roadside thing {i} is {length:F0} m long", nameof(things));
            _bays[i] = length > 1e-3f ? new Bay(from, line / length, length, -1, -1) : new Bay(from, Vector2.UnitX, 0f, -1, -1);
            var half = Strength(thing.Kind).HalfWidth;
            var low = Vector2.Min(from, from + line) - new Vector2(half);
            var high = Vector2.Max(from, from + line) + new Vector2(half);
            for (var cz = Cell(low.Y); cz <= Cell(high.Y); cz++)
            {
                for (var cx = Cell(low.X); cx <= Cell(high.X); cx++)
                {
                    if (!_cells.TryGetValue((cx, cz), out var list)) _cells[(cx, cz)] = list = [];
                    list.Add(i);
                }
            }
        }
        for (var i = 0; i < _things.Length; i++)
        {
            if (IsPost(i)) continue;
            var bay = _bays[i];
            _bays[i] = bay with { Before = Next(i, bay.From, -bay.Along), After = Next(i, bay.From + bay.Along * bay.Length, bay.Along) };
        }
    }

    public IReadOnlyList<RoadsideThing> Things => _things;

    public static RoadsideStrength Strength(RoadsideKind kind) => Strengths[(int)kind];

    /// <summary>What a kind of thing is by itself: on one post, whatever its other end says.</summary>
    private static bool StandsOnOne(RoadsideKind kind) => kind is RoadsideKind.Marker or RoadsideKind.Mailbox or RoadsideKind.Pole or RoadsideKind.Tree;

    /// <summary>Whether a thing is a post in the plan, a square without a direction of its own (a bay without a length is one too).</summary>
    public bool IsPost(int index) => _bays[index].Length <= 0f;

    /// <summary>Whether the car has broken this one; it is then out of the way.</summary>
    public bool IsBroken(int index) => _broken[index];

    internal void Break(int index) => _broken[index] = true;

    /// <summary>The plan of a thing: a bay's line with its thickness; a post's square, turned with the car that is looked for (<paramref name="car"/>).</summary>
    public Footprint Plan(int index, in Footprint car)
    {
        var bay = _bays[index];
        var half = Strength(_things[index].Kind).HalfWidth;
        return IsPost(index)
            ? new Footprint(bay.From, car.Axis, half, half)
            : new Footprint(bay.From + bay.Along * (bay.Length * 0.5f), bay.Along, bay.Length * 0.5f, half);
    }

    /// <summary>The ground a thing stands on, at its nearest to <paramref name="at"/>.</summary>
    private float Foot(int index, Vector2 at)
    {
        var bay = _bays[index];
        var thing = _things[index];
        if (IsPost(index)) return thing.Start.Y;
        return MathUtil.Lerp(thing.Start.Y, thing.End.Y, MathUtil.Clamp01(Vector2.Dot(at - bay.From, bay.Along) / bay.Length));
    }

    /// <summary>
    /// The standing things that <paramref name="car"/> touches, a car whose tyres stand at <paramref name="tyres"/> and whose roof
    /// reaches to <paramref name="roof"/> (m, world): not from a deck above them, nor in a jump that clears them, nor on a road below.
    /// Fills <paramref name="touched"/> as far as it goes and returns how many it has put there.
    /// </summary>
    public int Touched(in Footprint car, float tyres, float roof, Span<int> touched)
    {
        if (_things.Length == 0) return 0;
        _search++;
        var reach = new Vector2(
            car.HalfLength * MathF.Abs(car.Axis.X) + car.HalfWidth * MathF.Abs(car.Axis.Y),
            car.HalfLength * MathF.Abs(car.Axis.Y) + car.HalfWidth * MathF.Abs(car.Axis.X));
        var low = car.Centre - reach;
        var high = car.Centre + reach;
        var count = 0;
        for (var cz = Cell(low.Y); cz <= Cell(high.Y); cz++)
        {
            for (var cx = Cell(low.X); cx <= Cell(high.X); cx++)
            {
                if (!_cells.TryGetValue((cx, cz), out var list)) continue;
                foreach (var i in list)
                {
                    if (_met[i] == _search) continue;
                    _met[i] = _search;
                    if (_broken[i]) continue;
                    var foot = Foot(i, car.Centre);
                    if (tyres > foot + Strength(_things[i].Kind).Height || roof < foot) continue;
                    if (!car.Overlaps(Plan(i, car), out _, out _, out _)) continue;
                    if (count == touched.Length) return count;
                    touched[count++] = i;
                }
            }
        }
        return count;
    }

    /// <summary>
    /// How the car's plan presses on a bay: <paramref name="Normal"/> is the way from the car into it, <paramref name="Depth"/> how far the car's outline
    /// reaches past the bay's face that way, <paramref name="Point"/> where, on the bay's line, and <paramref name="Width"/> how much of the
    /// outline lies on the bay there (m).
    /// </summary>
    internal readonly record struct Pressure(Vector2 Normal, float Depth, Vector2 Point, float Width);

    /// <summary>
    /// The car's plan against a bay from the side <paramref name="from"/> lies on. The point is the middle of all that lies within
    /// <paramref name="give"/> of the deepest: the middle of a front that meets the bay squarely, the corner of one that does not. With
    /// <paramref name="run"/> metres it is taken over the standing bays that carry the fence on past either post as well, as one wall: a car
    /// stopped at a post by the two bays that meet there is held by its middle, not turned by the one that is looked at first.
    /// </summary>
    internal bool Press(int index, in Footprint car, Vector2 from, float run, float give, out Pressure pressure)
    {
        pressure = default;
        var bay = _bays[index];
        var across = new Vector2(bay.Along.Y, -bay.Along.X);
        var normal = Vector2.Dot(from - bay.From, across) >= 0f ? -across : across;
        Span<Vector2> outline = stackalloc Vector2[4];
        Outline(car, bay.From, bay.Along, normal, outline);
        Span<Vector2> cut = stackalloc Vector2[8];
        Span<Vector2> part = stackalloc Vector2[8];
        var count = Clip(outline, cut, -Vector2.UnitX, 0f);
        count = Clip(cut[..count], part, Vector2.UnitX, bay.Length);
        if (count == 0) return false;
        var deepest = Reach(part[..count], Vector2.UnitY);
        var depth = deepest + Strength(_things[index].Kind).HalfWidth;
        if (depth <= 0f) return false;
        if (run > 0f)
        {
            count = Clip(outline, cut, -Vector2.UnitX, Onward(index, bay.Before, run));
            count = Clip(cut[..count], part, Vector2.UnitX, bay.Length + Onward(index, bay.After, run));
            deepest = Reach(part[..count], Vector2.UnitY);
        }
        count = Clip(part[..count], cut, -Vector2.UnitY, give - deepest);
        var pressed = cut[..count];
        pressure = new Pressure(normal, depth, bay.From + bay.Along * Middle(pressed).X, Reach(pressed, Vector2.UnitX) + Reach(pressed, -Vector2.UnitX));
        return true;
    }

    /// <summary>
    /// The car's plan against an end of a bay, the first or the <paramref name="last"/>, along its line; false where the fence goes on
    /// past that end, or where the car does not reach out past it.
    /// </summary>
    internal bool PressEnd(int index, in Footprint car, bool last, out Pressure pressure)
    {
        pressure = default;
        var bay = _bays[index];
        var normal = last ? -bay.Along : bay.Along;
        var point = last ? bay.From + bay.Along * bay.Length : bay.From;
        var next = last ? bay.After : bay.Before;
        if (next >= 0 && !_broken[next]) return false;
        // The outline measured from this end along the bay, and cut down to the bay's thickness.
        Span<Vector2> outline = stackalloc Vector2[4];
        Outline(car, point, new Vector2(normal.Y, -normal.X), normal, outline);
        var half = Strength(_things[index].Kind).HalfWidth;
        Span<Vector2> cut = stackalloc Vector2[8];
        Span<Vector2> part = stackalloc Vector2[8];
        var count = Clip(outline, cut, -Vector2.UnitX, half);
        count = Clip(cut[..count], part, Vector2.UnitX, half);
        if (count == 0) return false;
        pressure = new Pressure(normal, Reach(part[..count], Vector2.UnitY), point, 0f);
        return pressure.Depth > 0f && Reach(part[..count], -Vector2.UnitY) > 0f;
    }

    /// <summary>Metres that standing bays carry a fence on from bay <paramref name="index"/> by way of <paramref name="next"/>, no more than <paramref name="most"/>.</summary>
    private float Onward(int index, int next, float most)
    {
        var length = 0f;
        while (next >= 0 && !_broken[next] && length < most)
        {
            var bay = _bays[next];
            length += bay.Length;
            (index, next) = (next, bay.Before == index ? bay.After : bay.After == index ? bay.Before : -1);
        }
        return MathF.Min(length, most);
    }

    /// <summary>The four corners of a plan in turn, in metres along <paramref name="x"/> and <paramref name="y"/> from <paramref name="origin"/>.</summary>
    private static void Outline(in Footprint plan, Vector2 origin, Vector2 x, Vector2 y, Span<Vector2> corners)
    {
        var middle = plan.Centre - origin;
        var along = plan.Axis * plan.HalfLength;
        var across = plan.Across * plan.HalfWidth;
        ReadOnlySpan<Vector2> at = [middle + along + across, middle + along - across, middle - along - across, middle - along + across];
        for (var i = 0; i < 4; i++) corners[i] = new Vector2(Vector2.Dot(at[i], x), Vector2.Dot(at[i], y));
    }

    /// <summary>The part of a convex outline that lies no further than <paramref name="limit"/> along <paramref name="outward"/>; returns its corners' number, one more than before at most.</summary>
    private static int Clip(ReadOnlySpan<Vector2> outline, Span<Vector2> part, Vector2 outward, float limit)
    {
        var count = 0;
        for (var i = 0; i < outline.Length; i++)
        {
            var a = outline[i];
            var b = outline[(i + 1) % outline.Length];
            var overA = Vector2.Dot(a, outward) - limit;
            var overB = Vector2.Dot(b, outward) - limit;
            if (overA <= 0f) part[count++] = a;
            if (overA < 0f && overB > 0f || overA > 0f && overB < 0f) part[count++] = a + (b - a) * (overA / (overA - overB));
        }
        return count;
    }

    /// <summary>How far an outline reaches along a direction, from the origin it is measured from.</summary>
    private static float Reach(ReadOnlySpan<Vector2> outline, Vector2 direction)
    {
        var reach = float.MinValue;
        foreach (var corner in outline) reach = MathF.Max(reach, Vector2.Dot(corner, direction));
        return reach;
    }

    /// <summary>The middle of an outline's area, or of its corners when it has none to speak of.</summary>
    private static Vector2 Middle(ReadOnlySpan<Vector2> outline)
    {
        var area = 0f;
        var sum = Vector2.Zero;
        var corners = Vector2.Zero;
        for (var i = 0; i < outline.Length; i++)
        {
            // Measured from the first corner: the products of coordinates metres away from the origin would eat the digits of a patch of centimetres.
            var a = outline[i] - outline[0];
            var b = outline[(i + 1) % outline.Length] - outline[0];
            var cross = a.X * b.Y - a.Y * b.X;
            area += cross;
            sum += (a + b) * cross;
            corners += a;
        }
        return outline[0] + (MathF.Abs(area) > 1e-5f ? sum / (3f * area) : corners / MathF.Max(outline.Length, 1));
    }

    /// <summary>The bay or gate that carries a fence's line on from the post at <paramref name="end"/> in the direction <paramref name="onward"/>, the straightest of them, or -1.</summary>
    private int Next(int own, Vector2 end, Vector2 onward)
    {
        var best = -1;
        var straightest = StraightOn;
        for (var cz = Cell(end.Y - JoinReach); cz <= Cell(end.Y + JoinReach); cz++)
        {
            for (var cx = Cell(end.X - JoinReach); cx <= Cell(end.X + JoinReach); cx++)
            {
                if (!_cells.TryGetValue((cx, cz), out var list)) continue;
                foreach (var i in list)
                {
                    var other = _bays[i];
                    if (i == own || other.Length <= 0f) continue;
                    for (var side = 0; side < 2; side++)
                    {
                        // The other's end that may stand at this post, and the way its line runs from there.
                        var at = side == 0 ? other.From : other.From + other.Along * other.Length;
                        var straight = Vector2.Dot(side == 0 ? other.Along : -other.Along, onward);
                        if (straight <= straightest || Vector2.DistanceSquared(at, end) > JoinReach * JoinReach) continue;
                        straightest = straight;
                        best = i;
                    }
                }
            }
        }
        return best;
    }

    private static int Cell(float v) => (int)MathF.Floor(v / CellSize);

    /// <summary>Whether a point is a place in some country: a number, and within a thousand kilometres (the grid counts its cells in integers).</summary>
    private static bool Somewhere(Vector3 v) => MathF.Abs(v.X) < 1e6f && MathF.Abs(v.Y) < 1e6f && MathF.Abs(v.Z) < 1e6f;
}
