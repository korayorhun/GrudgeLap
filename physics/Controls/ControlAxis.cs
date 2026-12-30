namespace GrudgeLap.Physics.Controls;

/// <summary>
/// How one axis of a controller is read: from the raw number the device reports to the position of a control, -1 to 1
/// for a wheel and 0 to 1 for a pedal. Knows nothing of a game engine or a kind of device, so the same sums serve a
/// pad's little wheel and a real set, and can be tested without either.
/// </summary>
/// <param name="Rest">The raw reading with the control let go. Not always nought: a wheel can stand a little off its middle, and many a pedal reads full scale while no foot is on it.</param>
/// <param name="Full">The raw reading at the control's end: a pedal pressed home, a wheel turned right to its stop. Below <paramref name="Rest"/> for an axis that runs backwards.</param>
/// <param name="Opposite">The raw reading at the other end (a wheel turned left); the same as <paramref name="Rest"/> for a pedal, which has one direction.</param>
/// <param name="DeadZone">The share of the travel next to <paramref name="Rest"/> that counts as rest, 0 to 0.9; the travel past it still starts from nought and still reaches the end.</param>
/// <param name="Exponent">The curve: 1 is a straight line, above 1 finer near the rest.</param>
/// <param name="Gain">How much of the control the full travel gives: 1 all of it at the end, 1.5 all of it at two thirds, 0.5 half of it at the end.</param>
/// <remarks>
/// Two pedals on one axis (many older sets report the gas as one half and the brake as the other) are two of these on the
/// same reading, resting in the middle, each with its own end.
/// </remarks>
public readonly record struct ControlAxis(float Rest, float Full, float Opposite, float DeadZone = 0f, float Exponent = 1f, float Gain = 1f)
{
    /// <summary>A wheel or a stick: two directions from its middle.</summary>
    public static ControlAxis Wheel(float centre = 0f, float left = -1f, float right = 1f, float deadZone = 0f, float gain = 1f) => new(centre, right, left, deadZone, 1f, gain);

    /// <summary>A pedal: one direction from its rest.</summary>
    public static ControlAxis Pedal(float rest, float full, float deadZone = 0f) => new(rest, full, rest, deadZone);

    /// <summary>The control's position at a raw reading: 0 at rest, 1 at <see cref="Full"/>, -1 at <see cref="Opposite"/>, never beyond.</summary>
    public float Read(float raw)
    {
        var off = raw - Rest;
        float side, travel;
        if (off * (Full - Rest) > 0f) (side, travel) = (1f, off / (Full - Rest));
        else if (off * (Opposite - Rest) > 0f) (side, travel) = (-1f, off / (Opposite - Rest));
        else return 0f;   // at rest, pushed past the rest of a pedal, or no number at all (NaN compares false)

        var dead = MathUtil.Clamp(DeadZone, 0f, 0.9f);
        travel = MathF.Min(travel, 1f);
        if (travel <= dead) return 0f;
        travel = (travel - dead) / (1f - dead);
        if (Exponent > 0f && Exponent != 1f) travel = MathF.Pow(travel, Exponent);
        return side * MathUtil.Clamp01(travel * Gain);
    }
}
