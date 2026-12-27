using System.Numerics;
using GrudgeLap.Physics.Vehicle;

namespace GrudgeLap.Physics.Track;

/// <summary>
/// Ground height everywhere off the road. The undisturbed ground rolls gently (value noise); near every
/// road built on earth the ground is pulled to the road's edge height, so hills get embankments, dips get
/// cuttings and the car rolls over the same surface the view draws. Bridges, ramps and the loop are
/// structures and leave the ground alone. The same field drives the physics probe, the prop placement
/// and the terrain mesh, which is why it lives in the simulation library.
/// </summary>
public sealed class TerrainField
{
    private const float CellSize = 32f;
    /// <summary>Metres beyond the shoulder over which a road at ground level stops shaping the terrain.</summary>
    private const float MinFalloff = 9f;
    /// <summary>Metres of falloff per metre of height difference (an embankment slope of about 1 in 2.5).</summary>
    private const float FalloffPerMetre = 2.5f;
    private const float Shoulder = 1.3f;
    /// <summary>
    /// Metres of verge past the shoulder, on the road's cross slope, before an embankment or cutting starts. A mesh
    /// of the ground (2 m triangles along the roads) then meets its first change of slope away from the gravel:
    /// where a cutting began right at the shoulder edge, the triangles across that crease bulged through it.
    /// </summary>
    private const float Verge = 2f;
    /// <summary>
    /// Metres along the road the pull of the last earthwork frame of a run reaches past it, where a bridge, a ramp
    /// or the loop takes over (the frames lie half a metre apart, so inside a run every point is within a quarter of
    /// a metre of one). Beyond that the pull fades out over the falloff instead of running on along the tangent:
    /// until 0.9.1 the embankment continued as a shelf under the bridge decks and the ramps. Only a run's ends are
    /// clamped, never every frame. On a circuit without natural hills the ends of the paths themselves stay free: a hill
    /// where roads meet is then the projection of those roads, and clamping it cut a seven-metre notch between the branches.
    /// A circuit with natural hills has all its ends clamped, because the hill itself fills that notch.
    /// </summary>
    private const float AlongReach = 0.75f;
    private const byte ClampAhead = 1;    // the run ends after this frame
    private const byte ClampBehind = 2;   // the run starts with this frame

    private readonly Dictionary<(int, int), List<int>> _cells = new();
    /// <summary>Every cell within the two-cell reach of a cell that holds a frame: Height looks no further from any other.</summary>
    private readonly HashSet<(int, int)> _near = new();
    private readonly List<RoadFrame> _frames = new();
    // The decks (0.73: the bridges, the drawbridge's ramps, the loop), by cell: DeckHeight.
    private readonly Dictionary<(int, int), List<RoadFrame>> _deckCells = new();
    /// <summary>How far the ground keeps under a deck's surface (0.73): the asphalt's wear and the ground mesh's chord.</summary>
    private const float DeckClearance = 0.12f;
    // The decks' spans (0.77, DeckCeiling), by every cell their footprint widened by DeckReach touches.
    private readonly List<DeckSpan> _deckSpans = new();
    private readonly Dictionary<(int, int), List<int>> _deckSpanCells = new();
    /// <summary>Metres past a deck's asphalt and past its open ends over which its ceiling still rises 1 in 1 (DeckCeiling).</summary>
    private const float DeckReach = 2f;
    private readonly List<int> _pathOfFrame = new();
    private readonly List<byte> _clampOfFrame = new();
    private readonly List<SkidPad> _pads;
    /// <summary>Flat ground under the buildings (<see cref="AddFlat"/>): a disc at the building's height, fading into the plain.</summary>
    private readonly List<SkidPad> _flats = new();
    private readonly int _seed;
    private readonly IReadOnlyList<Rise> _rises;
    private readonly Vector3 _centre;
    private float _minX = float.MaxValue, _maxX = float.MinValue, _minZ = float.MaxValue, _maxZ = float.MinValue;

    /// <summary>
    /// A natural hill of the undisturbed ground (0.90), a rounded rise with its own width to the west, to the east and
    /// across, for a crest the roads climb: the fork's was nothing but the roads' own embankment, a bank beside the
    /// climb with a five-metre wall at its end.
    /// </summary>
    public readonly record struct Rise(float X, float Z, float Height, float West, float East, float Across);

    public TerrainField(IReadOnlyList<TrackPath> paths, IReadOnlyList<SkidPad> pads, int seed = 1989, IReadOnlyList<Rise>? rises = null)
    {
        _pads = [.. pads];
        _seed = seed;
        _rises = rises ?? [];
        var sum = Vector3.Zero;
        var count = 0;
        for (var p = 0; p < paths.Count; p++)
        {
            var frames = paths[p].Frames;
            for (var i = 0; i < frames.Count; i++)
            {
                var f = frames[i];
                sum += f.Origin;
                count++;
                _minX = MathF.Min(_minX, f.Origin.X); _maxX = MathF.Max(_maxX, f.Origin.X);
                _minZ = MathF.Min(_minZ, f.Origin.Z); _maxZ = MathF.Max(_maxZ, f.Origin.Z);
                if (IsDeck(f))
                {
                    var deckKey = CellOf(f.Origin.X, f.Origin.Z);
                    if (!_deckCells.TryGetValue(deckKey, out var decks)) _deckCells[deckKey] = decks = new List<RoadFrame>();
                    decks.Add(f);
                }
                if (!IsEarthwork(f)) continue;
                var index = _frames.Count;
                _frames.Add(f);
                _pathOfFrame.Add(p);
                // A run of earthwork ends where a structure follows or precedes it on the same path. A path's own
                // ends join other paths and keep projecting, unless the circuit has natural hills (below).
                byte clamp = 0;
                if (i + 1 < frames.Count && !IsEarthwork(frames[i + 1])) clamp |= ClampAhead;
                if (i > 0 && !IsEarthwork(frames[i - 1])) clamp |= ClampBehind;
                // With natural hills (0.90) every path's ends are clamped as well, at the fork, at the merge and at the start
                // bridge: the hill fills the notch between the branches, and an end that kept projecting pulled the ground
                // beside the climb up to the crest's height as far back as the search reaches. The drawn country, the bridges'
                // concrete and everything placed beside the roads were made on this ground.
                if (_rises.Count > 0 && i == 0) clamp |= ClampBehind;
                if (_rises.Count > 0 && i == frames.Count - 1) clamp |= ClampAhead;
                _clampOfFrame.Add(clamp);
                var key = CellOf(f.Origin.X, f.Origin.Z);
                if (!_cells.TryGetValue(key, out var list)) _cells[key] = list = new List<int>();
                list.Add(index);
            }
            AddDeckSpans(frames);
        }
        foreach (var (kx, kz) in _cells.Keys)
        {
            for (var dz = -2; dz <= 2; dz++)
            {
                for (var dx = -2; dx <= 2; dx++) _near.Add((kx + dx, kz + dz));
            }
        }
        _centre = count > 0 ? sum / count : Vector3.Zero;
        PathCount = paths.Count;
    }

    public int PathCount { get; }
    public IReadOnlyList<SkidPad> Pads => _pads;
    /// <summary>Amplitude of the rolling ground, metres. Zero makes the world flat (test tracks).</summary>
    public float RollingAmplitude { get; init; } = 2.2f;
    /// <summary>Height of the hills that ring the circuit beyond the outermost road, metres.</summary>
    public float HillAmplitude { get; init; } = 40f;
    /// <summary>
    /// The ring is open towards the mountains (0.98): the plain runs to their foot, as it does in the valley. Until 0.97 invented hills
    /// under a closed wood stood there and hid between a third and a half of the range. The opening is a sector seen from the circuit's
    /// middle: its direction (the range fills 107 degrees, its highest peak stands eleven degrees from the middle of them), the cosines
    /// of the angles within which the ring is gone (54 degrees) and from which it stands whole (71), and the share of its height that
    /// stays as swells, because a plain as flat as a table shows nothing of its depth.
    /// </summary>
    private const float OpenX = 0.899f, OpenZ = -0.438f, OpenWithin = 0.588f, OpenUntil = 0.326f, OpenSwell = 0.1f;

    /// <summary>
    /// Flattens the ground under a building (0.13): a disc of <paramref name="radius"/> at <paramref name="centre"/>'s
    /// height that fades into the rolling plain over eight metres, so a barn on a swell stands on a levelled pad rather
    /// than with a corner in the air and another buried. Props placed before the call should take their height again.
    /// </summary>
    public void AddFlat(Vector3 centre, float radius) => _flats.Add(new SkidPad(centre, radius));

    /// <summary>
    /// Frames of roads built on earth; the ground is pulled to their edges. The loop's first and last metres, where its
    /// deck lies level on the ground, count too (0.34): left out, the ground fell away from the deck's foot and the
    /// loop stood on a step.
    /// </summary>
    public static bool IsEarthwork(in RoadFrame f) =>
        (f.Kind is SegmentKind.Straight or SegmentKind.Curve or SegmentKind.Hill or SegmentKind.Dip or SegmentKind.BankedCurve or SegmentKind.Spline
         || f.Kind == SegmentKind.Loop && f.Normal.Y > 0.96f)
        && f.Surface == SurfaceType.Road;

    /// <summary>
    /// Frames of a deck the ground keeps under (0.73): the bridges, the drawbridge's ramps and the loop where its deck faces
    /// up, its feet on the earthworks included: the earthworks' plane is level along each frame, so on the feet's climb of
    /// up to 15 degrees the ground stood up to 13 cm over the asphalt between the frames (0.34-0.72).
    /// </summary>
    private static bool IsDeck(in RoadFrame f) =>
        f.Surface == SurfaceType.Road && f.Normal.Y > 0.5f && f.Kind is SegmentKind.Overpass or SegmentKind.RampUp or SegmentKind.RampDown or SegmentKind.Loop;

    /// <summary>Ground height at a point.</summary>
    public float Height(float x, float z) => Height(x, z, out _);

    /// <summary>
    /// The surface height of the lowest deck (a bridge, a drawbridge ramp, the loop) whose footprint, widened by
    /// <paramref name="margin"/> on each side, covers (x, z); NaN where none does (0.73). The roads on earth answer
    /// through Height's roadWeight; a deck never did, so nothing kept the meadow, the tufts or the fences off a deck
    /// that runs low over the ground, as the stunt route's return-leg bridge does for 60 of its 90 m.
    /// </summary>
    public float DeckHeight(float x, float z, float margin)
    {
        var best = float.NaN;
        var (cx, cz) = CellOf(x, z);
        for (var dz = -1; dz <= 1; dz++)
        {
            for (var dx = -1; dx <= 1; dx++)
            {
                if (!_deckCells.TryGetValue((cx + dx, cz + dz), out var list)) continue;
                foreach (var f in list)
                {
                    // The point in the frame's plan axes (the tangent and the lateral, solved as the probe does).
                    var det = f.Tangent.X * f.Lateral.Z - f.Tangent.Z * f.Lateral.X;
                    if (MathF.Abs(det) < 0.2f) continue;
                    var ddx = x - f.Origin.X;
                    var ddz = z - f.Origin.Z;
                    var along = (ddx * f.Lateral.Z - ddz * f.Lateral.X) / det;
                    var lateral = (f.Tangent.X * ddz - f.Tangent.Z * ddx) / det;
                    if (MathF.Abs(along) > 0.6f || MathF.Abs(lateral) > f.HalfWidth + margin) continue;
                    var y = f.Origin.Y + along * f.Tangent.Y + MathUtil.Clamp(lateral, -f.HalfWidth, f.HalfWidth) * f.Lateral.Y;
                    if (float.IsNaN(best) || y < best) best = y;
                }
            }
        }
        return best;
    }

    /// <summary>
    /// The lowest deck of a bridge or a ramp (not the loop's) whose footprint, widened by <paramref name="margin"/> on each side, covers (x, z) (0.95): its frame
    /// beside the point, how far the point is to the right of its middle, and the height of its road there, that of its edge for a point beside it.
    /// </summary>
    internal bool DeckBy(float x, float z, float margin, out RoadFrame frame, out float lateral, out float height)
    {
        (frame, lateral, height) = (default, 0f, float.MaxValue);
        var (cx, cz) = CellOf(x, z);
        for (var dz = -1; dz <= 1; dz++)
        {
            for (var dx = -1; dx <= 1; dx++)
            {
                if (!_deckCells.TryGetValue((cx + dx, cz + dz), out var list)) continue;
                foreach (var f in list)
                {
                    var det = f.Tangent.X * f.Lateral.Z - f.Tangent.Z * f.Lateral.X;
                    if (f.Kind == SegmentKind.Loop || MathF.Abs(det) < 0.2f) continue;
                    var ddx = x - f.Origin.X;
                    var ddz = z - f.Origin.Z;
                    var along = (ddx * f.Lateral.Z - ddz * f.Lateral.X) / det;
                    var aside = (f.Tangent.X * ddz - f.Tangent.Z * ddx) / det;
                    if (MathF.Abs(along) > 0.6f || MathF.Abs(aside) > f.HalfWidth + margin) continue;
                    var y = f.Origin.Y + along * f.Tangent.Y + MathUtil.Clamp(aside, -f.HalfWidth, f.HalfWidth) * f.Lateral.Y;
                    if (y < height) (frame, lateral, height) = (f, aside, y);
                }
            }
        }
        return height < float.MaxValue;
    }

    /// <summary>
    /// A span of a deck for <see cref="DeckCeiling"/>: two consecutive frames, the clearance the ground keeps under each
    /// (none at a road on earth) and whether the ceiling carries on past either end (where no deck span adjoins it).
    /// </summary>
    private readonly record struct DeckSpan(RoadFrame A, RoadFrame B, float ClearanceA, float ClearanceB, bool OpenBehind, bool OpenAhead);

    /// <summary>
    /// The spans of a path's decks (0.77): every pair of consecutive deck frames, and the pair that joins a structure to a
    /// road on earth, over which the clearance fades out. The loop's feet are on the earthworks themselves, so its decks
    /// start and end there without such a pair: the helix turns its cross-section 10.5 degrees within that metre, and the
    /// span would fold over at the asphalt's edge. Spans next to the drawbridge's gap end at the deck's lip.
    /// </summary>
    private void AddDeckSpans(IReadOnlyList<RoadFrame> frames)
    {
        var count = Math.Max(frames.Count - 1, 0);
        var isSpan = new bool[count];
        for (var i = 0; i < count; i++)
        {
            var a = frames[i];
            var b = frames[i + 1];
            isSpan[i] = IsDeck(a) && IsDeck(b)
                || IsDeck(a) && !IsEarthwork(a) && IsEarthwork(b)
                || IsDeck(b) && !IsEarthwork(b) && IsEarthwork(a);
        }
        for (var i = 0; i < count; i++)
        {
            if (!isSpan[i]) continue;
            var a = frames[i];
            var b = frames[i + 1];
            var index = _deckSpans.Count;
            _deckSpans.Add(new DeckSpan(a, b, IsDeck(a) ? DeckClearance : 0f, IsDeck(b) ? DeckClearance : 0f, i == 0 || !isSpan[i - 1], i + 1 >= count || !isSpan[i + 1]));
            // The footprint widened by the reach, across and along, in the cells it touches.
            var minX = float.MaxValue; var maxX = float.MinValue; var minZ = float.MaxValue; var maxZ = float.MinValue;
            foreach (var f in new[] { a, b })
            {
                foreach (var side in new[] { -1f, 1f })
                {
                    var corner = f.Origin + f.Lateral * (side * (f.HalfWidth + DeckReach));
                    minX = MathF.Min(minX, corner.X); maxX = MathF.Max(maxX, corner.X);
                    minZ = MathF.Min(minZ, corner.Z); maxZ = MathF.Max(maxZ, corner.Z);
                }
            }
            var (fromX, fromZ) = CellOf(minX - DeckReach, minZ - DeckReach);
            var (toX, toZ) = CellOf(maxX + DeckReach, maxZ + DeckReach);
            for (var cz = fromZ; cz <= toZ; cz++)
            {
                for (var cx = fromX; cx <= toX; cx++)
                {
                    if (!_deckSpanCells.TryGetValue((cx, cz), out var list)) _deckSpanCells[(cx, cz)] = list = new List<int>();
                    list.Add(index);
                }
            }
        }
    }

    /// <summary>
    /// The highest the ground may stand at (x, z) for the decks over it, or <see cref="float.MaxValue"/> where none reaches
    /// (0.77). Under a deck's asphalt, between its frames as at them, the ground keeps <see cref="DeckClearance"/> under the
    /// surface; the clearance rolls off 1 in 1 over the asphalt's last 12 cm and fades out over the span that joins a
    /// structure to a road on earth, and past the asphalt's edge and a deck's open ends the ceiling climbs 1 in 1 from the
    /// surface. So the ground beside a deck and on the road it joins is never asked to sink below the road's plane: the
    /// windows of 0.73, a hard rectangle about every frame 1.2 m along and the shoulder's 1.3 m past the asphalt on the
    /// frame's slope, cut notches of up to 24 cm with steps into ground that met the road flush, beside the decks' low
    /// ends, past the landing ramp's foot, beside the loop's feet and back onto the straight before the loop.
    /// </summary>
    internal float DeckCeiling(float x, float z)
    {
        if (!_deckSpanCells.TryGetValue(CellOf(x, z), out var list)) return float.MaxValue;
        var best = float.MaxValue;
        foreach (var index in list)
        {
            var span = _deckSpans[index];
            var a = span.A;
            var b = span.B;
            // The cross-section through the point: the frames' origins and laterals interpolated by t, solved from
            // cross(p - O(t), L(t)) = 0 in plan. A projection on the chord would leave wedges at the edges of a deck that
            // turns between its frames (a bridge on a curve; the loop's helix, a third of a degree a frame); where the
            // laterals are parallel, as on the straight bridges and ramps, the equation is linear.
            var ex = b.Origin.X - a.Origin.X;
            var ez = b.Origin.Z - a.Origin.Z;
            var mx = b.Lateral.X - a.Lateral.X;
            var mz = b.Lateral.Z - a.Lateral.Z;
            var dx = x - a.Origin.X;
            var dz = z - a.Origin.Z;
            var c0 = dx * a.Lateral.Z - dz * a.Lateral.X;
            var c1 = dx * mz - dz * mx - (ex * a.Lateral.Z - ez * a.Lateral.X);
            var c2 = ez * mx - ex * mz;
            if (MathF.Abs(c2) < 1e-6f)
            {
                if (MathF.Abs(c1) > 1e-9f) best = MathF.Min(best, SpanCeiling(span, -c0 / c1, x, z));
                continue;
            }
            var disc = c1 * c1 - 4f * c2 * c0;
            if (disc < 0f) continue;
            // Both roots: past the point where the cross-sections cross a span folds over, and the lower ceiling holds.
            var q = -0.5f * (c1 + MathF.CopySign(MathF.Sqrt(disc), c1));
            best = MathF.Min(best, SpanCeiling(span, q / c2, x, z));
            if (MathF.Abs(q) > 1e-9f) best = MathF.Min(best, SpanCeiling(span, c0 / q, x, z));
        }
        return best;
    }

    /// <summary>The ceiling one span puts at (x, z), which lies on its cross-section at <paramref name="t"/>.</summary>
    private static float SpanCeiling(in DeckSpan span, float t, float x, float z)
    {
        // Past an end the next span answers, unless the deck ends there; a point on the frame between two spans is both's
        // (a millimetre of slack, or float rounding lost it to both).
        if (t < -1e-3f && !span.OpenBehind || t > 1f + 1e-3f && !span.OpenAhead) return float.MaxValue;
        var a = span.A;
        var b = span.B;
        var ex = b.Origin.X - a.Origin.X;
        var ez = b.Origin.Z - a.Origin.Z;
        var at = MathUtil.Clamp01(t);
        var beyondAlong = MathF.Abs(t - at) * MathF.Sqrt(ex * ex + ez * ez);
        var ox = a.Origin.X + t * ex;
        var oz = a.Origin.Z + t * ez;
        var lx = a.Lateral.X + t * (b.Lateral.X - a.Lateral.X);
        var ly = a.Lateral.Y + t * (b.Lateral.Y - a.Lateral.Y);
        var lz = a.Lateral.Z + t * (b.Lateral.Z - a.Lateral.Z);
        // Metres across the deck along its own lateral, which tilts (the loop's by up to 0.17 where its deck is steep: there
        // the asphalt spans 8 cm less of the plan than its width) and is shorter than a unit between frames that turn.
        var length = MathF.Max(MathF.Sqrt(lx * lx + ly * ly + lz * lz), 1e-3f);
        var lateral = length * ((x - ox) * lx + (z - oz) * lz) / MathF.Max(lx * lx + lz * lz, 1e-6f);
        var halfWidth = MathUtil.Lerp(a.HalfWidth, b.HalfWidth, at);
        var beyondLateral = MathF.Abs(lateral) - halfWidth;
        if (beyondAlong > DeckReach || beyondLateral > DeckReach) return float.MaxValue;
        // For a point past an end, the surface of the end frame: its height and its lateral's rise per metre across.
        var rise = t < 0f ? a.Lateral.Y : t > 1f ? b.Lateral.Y : ly / length;
        var surface = MathUtil.Lerp(a.Origin.Y, b.Origin.Y, at) + MathUtil.Clamp(lateral, -halfWidth, halfWidth) * rise;
        var clearance = MathUtil.Lerp(span.ClearanceA, span.ClearanceB, MathUtil.SmoothStep(at));
        // The clearance under the asphalt, rolled off 1 in 1 to nothing at its edge; past the edge and an open end the
        // ceiling climbs 1 in 1 from the surface, the rule the roads' own ceiling keeps.
        return surface + MathF.Max(beyondLateral, -clearance) + beyondAlong;
    }

    /// <summary>Ground height at a point; <paramref name="roadWeight"/> is 1 at a road's edge and fades to 0 away from it.</summary>
    public float Height(float x, float z, out float roadWeight)
    {
        roadWeight = 0f;
        var baseHeight = Base(x, z);

        // Nearest earthwork frame of every path within reach; each pulls the ground toward its edge height.
        Span<float> bestDistance = stackalloc float[PathCount];
        Span<int> bestFrame = stackalloc int[PathCount];
        for (var p = 0; p < PathCount; p++)
        {
            bestDistance[p] = float.MaxValue;
            bestFrame[p] = -1;
        }
        var (cx, cz) = CellOf(x, z);
        // Most of the ground lies far from every road (the terrain mesh samples 180,000 points of it at the start):
        // one lookup tells that all 25 cells here are empty, instead of 25 (U3, 0.31.0).
        var near = _near.Contains((cx, cz));
        for (var dz = -2; near && dz <= 2; dz++)
        {
            for (var dx = -2; dx <= 2; dx++)
            {
                if (!_cells.TryGetValue((cx + dx, cz + dz), out var list)) continue;
                foreach (var index in list)
                {
                    var o = _frames[index].Origin;
                    var ddx = o.X - x;
                    var ddz = o.Z - z;
                    var d2 = ddx * ddx + ddz * ddz;
                    var p = _pathOfFrame[index];
                    if (d2 < bestDistance[p])
                    {
                        bestDistance[p] = d2;
                        bestFrame[p] = index;
                    }
                }
            }
        }

        var weightSum = 0f;
        var weightMax = 0f;
        var offsetSum = 0f;
        // The ground never rises through a road it runs beside: under a road, its shoulders and verges it stays at or
        // below the road, and beyond them it climbs no steeper than 1 in 1. Blending alone let a second road nearby pull
        // it up through the first (where the routes part at the crest at different heights: up to 2.6 m over the
        // asphalt); a single road's own embankments and cuttings are gentler than the limit and keep their shape.
        var ceiling = float.MaxValue;
        for (var p = 0; p < PathCount; p++)
        {
            if (bestFrame[p] < 0) continue;
            var f = _frames[bestFrame[p]];
            var delta = new Vector3(x - f.Origin.X, 0f, z - f.Origin.Z);
            // The road, its shoulders (built along the same tilted lateral axis) and the verge form one plane across
            // the ground; the ground follows it out to the verge's edge. On a banked road the axis is tilted: the
            // road spans less ground than its width and climbs Lateral.Y per metre along the axis, more per metre of
            // ground. Measured along the axis and kept level past the road edge, the field put the ground 0.4 m over
            // the inner edge of the banked curve and over the shoulder that continues the bank downward.
            var flat = new Vector3(f.Lateral.X, 0f, f.Lateral.Z);
            var flatLength = MathF.Max(flat.Length(), 1e-4f);
            var flatLateral = flatLength > 1e-3f ? flat / flatLength : Vector3.UnitX;
            var lateral = Vector3.Dot(delta, flatLateral);
            var halfExtent = (f.HalfWidth + Shoulder) * flatLength + Verge;
            var clamped = MathUtil.Clamp(lateral, -halfExtent, halfExtent);
            var edgeHeight = f.Origin.Y + clamped * f.Lateral.Y / flatLength;
            var beyond = MathF.Max(MathF.Abs(lateral) - halfExtent, 0f);
            var clamp = _clampOfFrame[bestFrame[p]];
            if (clamp != 0)
            {
                var flatTangent = new Vector3(f.Tangent.X, 0f, f.Tangent.Z);
                var along = flatTangent.LengthSquared() > 1e-6f ? Vector3.Dot(delta, Vector3.Normalize(flatTangent)) : 0f;
                if ((clamp & ClampAhead) != 0) beyond = MathF.Max(beyond, along - AlongReach);
                if ((clamp & ClampBehind) != 0) beyond = MathF.Max(beyond, -along - AlongReach);
            }
            ceiling = MathF.Min(ceiling, edgeHeight + beyond);
            var falloff = MathF.Max(MinFalloff, FalloffPerMetre * MathF.Abs(edgeHeight - baseHeight));
            var w = 1f - MathUtil.SmoothStep(beyond / falloff);
            if (w <= 0f) continue;
            weightSum += w;
            weightMax = MathF.Max(weightMax, w);
            offsetSum += w * (edgeHeight - baseHeight);
        }

        // Skid pads are flat discs that fade into the ground over a few metres; the building pads the same, more quickly.
        foreach (var pad in _pads)
        {
            var dx = x - pad.Centre.X;
            var dz = z - pad.Centre.Z;
            var beyond = MathF.Max(MathF.Sqrt(dx * dx + dz * dz) - pad.Radius - 2f, 0f);
            var w = 1f - MathUtil.SmoothStep(beyond / 14f);
            if (w <= 0f) continue;
            weightSum += w;
            weightMax = MathF.Max(weightMax, w);
            offsetSum += w * (pad.Centre.Y - baseHeight);
        }
        foreach (var flat in _flats)
        {
            var dx = x - flat.Centre.X;
            var dz = z - flat.Centre.Z;
            var beyond = MathF.Max(MathF.Sqrt(dx * dx + dz * dz) - flat.Radius, 0f);
            var w = 1f - MathUtil.SmoothStep(beyond / 8f);
            if (w <= 0f) continue;
            weightSum += w;
            weightMax = MathF.Max(weightMax, w);
            offsetSum += w * (flat.Centre.Y - baseHeight);
        }

        roadWeight = weightMax;
        // Never above a deck (0.73): the decks are no road to the weights above, and on the stunt route's low return-leg
        // bridge the ground came up through the asphalt by up to 1.8 cm.
        ceiling = MathF.Min(ceiling, DeckCeiling(x, z));
        if (weightSum <= 0f) return MathF.Min(baseHeight, ceiling);
        return MathF.Min(baseHeight + weightMax * (offsetSum / weightSum), ceiling);
    }

    /// <summary>Unit normal of the ground at a point, from central differences.</summary>
    public Vector3 Normal(float x, float z)
    {
        const float h = 0.5f;
        var dx = Height(x + h, z) - Height(x - h, z);
        var dz = Height(x, z + h) - Height(x, z - h);
        return Vector3.Normalize(new Vector3(-dx / (2f * h), 1f, -dz / (2f * h)));
    }

    /// <summary>
    /// The ground with no roads: a broad swell and three octaves of rolling value noise around the circuit (the swell
    /// since 0.13, when the plain was given the relief of real farmland: long rises of a few metres over a few hundred,
    /// smaller undulations on them), and beyond the outermost road a ring of hills that rises over half a kilometre
    /// and fades again before the far plane, open towards the mountains (<see cref="Openness"/>).
    /// </summary>
    public float Base(float x, float z)
    {
        if (RollingAmplitude <= 0f) return 0f;
        var dx = x - _centre.X;
        var dz = z - _centre.Z;
        var distance = MathF.Sqrt(dx * dx + dz * dz);
        var envelope = 1f - MathUtil.SmoothStep((distance - 900f) / 600f);
        var rolling = 0f;
        if (envelope > 0f)
        {
            var n = ValueNoise(x / 620f, z / 620f, _seed + 3) * 0.46f
                  + ValueNoise(x / 230f, z / 230f, _seed) * 0.38f
                  + ValueNoise(x / 95f, z / 95f, _seed + 7) * 0.12f
                  + ValueNoise(x / 38f, z / 38f, _seed + 13) * 0.04f;
            rolling = n * RollingAmplitude * envelope;
        }
        foreach (var rise in _rises)
        {
            var along = (x - rise.X) / (x < rise.X ? rise.West : rise.East);
            var across = (z - rise.Z) / rise.Across;
            var squared = along * along + across * across;
            if (squared < 25f) rolling += rise.Height * MathF.Exp(-0.5f * squared);
        }
        return Outside(x, z) <= 0f ? rolling : rolling + (Ring(x, z) - Cleared(x, z));
    }

    /// <summary>Metres beyond the ground that belongs to the roads: their box and 140 m round it.</summary>
    private float Outside(float x, float z) =>
        MathF.Max(MathF.Max(_minX - 140f - x, x - _maxX - 140f), MathF.Max(_minZ - 140f - z, z - _maxZ - 140f));

    /// <summary>Height of the ring of hills at a point were it closed, metres.</summary>
    private float Ring(float x, float z)
    {
        var outside = Outside(x, z);
        if (outside <= 0f || HillAmplitude <= 0f) return 0f;
        var ramp = MathUtil.SmoothStep(outside / 550f);
        var fade = 1f - MathUtil.SmoothStep((outside - 1500f) / 700f);
        var h = ValueNoise(x / 520f, z / 520f, _seed + 31) * 0.6f + ValueNoise(x / 180f, z / 180f, _seed + 37) * 0.25f + 0.55f;
        return MathF.Max(h, 0f) * HillAmplitude * ramp * fade;
    }

    /// <summary>
    /// How far the ring is open at a point: 1 over the plain towards the mountains, 0 where the hills stand. It begins ten metres out,
    /// past the last hedge of the farms, so that nothing the simulation knows changes its height.
    /// </summary>
    public float Openness(float x, float z)
    {
        var (dx, dz) = (x - _centre.X, z - _centre.Z);
        var cosine = (dx * OpenX + dz * OpenZ) / MathF.Max(MathF.Sqrt(dx * dx + dz * dz), 1f);
        return MathUtil.SmoothStep((cosine - OpenUntil) / (OpenWithin - OpenUntil)) * MathUtil.SmoothStep((Outside(x, z) - 10f) / 50f);
    }

    /// <summary>Metres of hill the opening takes away at a point: with them the ground is the closed ring's again.</summary>
    public float Cleared(float x, float z) => Ring(x, z) * (1f - OpenSwell) * Openness(x, z);

    private static (int, int) CellOf(float x, float z) => ((int)MathF.Floor(x / CellSize), (int)MathF.Floor(z / CellSize));

    /// <summary>Smooth value noise in [-1, 1] on an integer lattice, deterministic for a seed.</summary>
    private static float ValueNoise(float x, float z, int seed)
    {
        var x0 = (int)MathF.Floor(x);
        var z0 = (int)MathF.Floor(z);
        var tx = x - x0;
        var tz = z - z0;
        // Quintic fade keeps the second derivative continuous, so the normals stay smooth.
        tx = tx * tx * tx * (tx * (tx * 6f - 15f) + 10f);
        tz = tz * tz * tz * (tz * (tz * 6f - 15f) + 10f);
        var a = Hash(x0, z0, seed);
        var b = Hash(x0 + 1, z0, seed);
        var c = Hash(x0, z0 + 1, seed);
        var d = Hash(x0 + 1, z0 + 1, seed);
        return MathUtil.Lerp(MathUtil.Lerp(a, b, tx), MathUtil.Lerp(c, d, tx), tz);
    }

    private static float Hash(int x, int z, int seed)
    {
        unchecked
        {
            var h = (uint)(x * 374761393 + z * 668265263 + seed * 2246822519);
            h = (h ^ (h >> 13)) * 1274126177u;
            h ^= h >> 16;
            return (h & 0xFFFFFF) / (float)0x7FFFFF - 1f;
        }
    }
}

/// <summary>A flat asphalt disc off the road: the hidden practice area of the original, for donuts.</summary>
public readonly record struct SkidPad(Vector3 Centre, float Radius);
