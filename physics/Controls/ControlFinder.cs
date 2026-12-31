namespace GrudgeLap.Physics.Controls;

/// <summary>
/// Finds out which axis of a controller a player has just moved, and how it reads, from nothing but its readings:
/// "turn the wheel to the left", "press the gas and let it go". No make of wheel or pedals is known here.
/// </summary>
/// <remarks>
/// <para>What real sets do, and why the plain "largest change" is not enough: a pedal can read full scale at rest and
/// run backwards; two pedals can share an axis, resting in its middle; and until it is first touched a pedal can report
/// a number that is not its own (a driver that has heard nothing yet says "the middle"). So a pedal counts as found
/// when it has gone away from where it now stands and come back to it, and its rest is what it reads afterwards, not
/// what it read when the question was put.</para>
/// <para>Readings are -1 to 1 over the device's whole range. One finder serves one question.</para>
/// </remarks>
public sealed class ControlFinder
{
    /// <summary>How far a pedal has to go, of the range's 2: an eighth. Two pedals on one axis have half of it each, and a stiff brake is seldom pressed home.</summary>
    private const float LeastPedal = 0.25f;

    /// <summary>How far a wheel has to turn, of the half range: some 65 degrees of a 900 degree wheel.</summary>
    private const float LeastTurn = 0.14f;

    /// <summary>A change of direction smaller than this is a trembling hand or a worn potentiometer.</summary>
    private const float Tremble = 0.04f;

    /// <summary>How long a control has to be still to count as let go or held.</summary>
    private const float StillSeconds = 0.35f;

    private readonly List<float>[] _turns;   // each axis's turning points, the last one its present reading
    private readonly float[] _anchor;        // the reading its stillness is counted from
    private readonly float[] _still;
    private readonly float[] _last;

    public ControlFinder(int axes)
    {
        ArgumentOutOfRangeException.ThrowIfNegative(axes);
        _turns = new List<float>[axes];
        for (var i = 0; i < axes; i++) _turns[i] = [];
        _anchor = new float[axes];
        _still = new float[axes];
        _last = new float[axes];
    }

    /// <summary>The readings of a moment, <paramref name="seconds"/> after the last ones.</summary>
    public void Feed(ReadOnlySpan<float> raw, float seconds)
    {
        for (var i = 0; i < _turns.Length && i < raw.Length; i++)
        {
            var now = raw[i];
            if (!float.IsFinite(now)) continue;
            _last[i] = now;
            var turns = _turns[i];
            if (turns.Count == 0)
            {
                turns.Add(now);
                turns.Add(now);
                _anchor[i] = now;
                continue;
            }

            // The last leg grows while it goes on its way; a step back larger than a tremble begins another.
            var (from, to) = (turns[^2], turns[^1]);
            if ((now - to) * (to - from) >= 0f) turns[^1] = now;
            else if (MathF.Abs(now - to) > Tremble) turns.Add(now);

            if (MathF.Abs(now - _anchor[i]) > Tremble) (_anchor[i], _still[i]) = (now, 0f);
            else _still[i] += seconds;
        }
    }

    /// <summary>
    /// The wheel that was turned to the left and is held there: its axis, or -1 while there is none. Its ends are the
    /// range's, which a wheel's driver spreads over the turn set in it, so the player need not turn it from stop to stop.
    /// </summary>
    public int FindWheel(out ControlAxis axis)
    {
        axis = default;
        var found = -1;
        var most = LeastTurn;
        for (var i = 0; i < _turns.Length; i++)
        {
            if (_turns[i].Count == 0 || _still[i] < StillSeconds) continue;
            var turned = _last[i] - _turns[i][0];
            if (MathF.Abs(turned) < most) continue;
            most = MathF.Abs(turned);
            found = i;
            axis = turned < 0f ? ControlAxis.Wheel() : ControlAxis.Wheel(left: 1f, right: -1f);
        }
        return found;
    }

    /// <summary>
    /// The pedal that was pressed and let go: its axis, or -1 while there is none.
    /// <paramref name="taken"/> holds for every axis what has been given away of it already: 0 nothing, 1 the part above
    /// its rest, -1 the part below, 2 all of it.
    /// </summary>
    public int FindPedal(ReadOnlySpan<int> taken, out ControlAxis axis)
    {
        axis = default;
        var found = -1;
        var most = LeastPedal;
        for (var i = 0; i < _turns.Length; i++)
        {
            if (_turns[i].Count == 0 || _still[i] < StillSeconds) continue;
            var had = i < taken.Length ? taken[i] : 0;
            if (had == 2) continue;
            var rest = _last[i];
            if (!WentAndCameBack(_turns[i], rest, out var full)) continue;
            var travel = MathF.Abs(full - rest);
            if (travel < most || had == MathF.Sign(full - rest)) continue;
            most = travel;
            found = i;
            axis = ControlAxis.Pedal(rest, rest + (full - rest) * Reach, RestZone);
        }
        return found;
    }

    /// <summary>A found pedal's dead zone: a foot that rests on it, and a spring that does not come back to the same reading twice.</summary>
    private const float RestZone = 0.03f;

    /// <summary>The share of its travel that counts as pressed home: no foot finds the very last of it every time.</summary>
    private const float Reach = 0.97f;

    // The far point is where it went. That it had stood near its rest before tells a pedal let go from one still held down.
    private static bool WentAndCameBack(List<float> turns, float rest, out float far)
    {
        far = rest;
        var at = 0;
        for (var i = 0; i < turns.Count; i++)
        {
            if (MathF.Abs(turns[i] - rest) <= MathF.Abs(far - rest)) continue;
            far = turns[i];
            at = i;
        }
        var near = MathF.Abs(far - rest) * 0.2f;
        for (var i = 0; i < at; i++)
        {
            if (MathF.Abs(turns[i] - rest) <= near) return true;
        }
        return false;
    }
}
