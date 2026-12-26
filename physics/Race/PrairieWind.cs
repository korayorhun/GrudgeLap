using System.Numerics;

namespace GrudgeLap.Physics;

/// <summary>
/// The prairie's wind (0.61 in the Godot version's view, here since 0.93 so that every host has it): 6 m/s on average, a
/// Wyoming day's, towards the west-north-west, gusting from a third of that to half again over seconds in three slow
/// waves, none a multiple of another. A function of time alone, so a credit driven the same way ends the same way.
/// </summary>
public static class PrairieWind
{
    /// <summary>The mean speed, m/s.</summary>
    public const float Mean = 6f;

    /// <summary>The way it blows, level, of length one: x east, z north.</summary>
    public static readonly Vector3 Way = new(-0.944f, 0f, 0.330f);

    /// <summary>How hard it blows <paramref name="time"/> seconds into the credit, as a share of the mean.</summary>
    public static float Gust(float time) => MathF.Max(
        1f + 0.35f * MathF.Sin(time * 0.9f) + 0.2f * MathF.Sin(time * 2.3f + 1f) + 0.15f * MathF.Sin(time * 0.37f + 2f), 0.3f);

    /// <summary>The air's velocity, m/s (<see cref="Vehicle.VehicleSim.Wind"/>).</summary>
    public static Vector3 At(float time) => Way * (Mean * Gust(time));
}
