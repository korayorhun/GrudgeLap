using System.Numerics;

namespace GrudgeLap.Physics;

/// <summary>
/// Where water stands on the road that the Unreal version draws (0.93): the same field as its road shader's
/// (unreal/Scripts/world/road_shaders.py, <c>Puddle</c>), so the tyres meet the puddles the driver sees. Two noises of
/// 67 and 19 metres lie across the road at odd angles; what the wheels have worn down and the edges, where the crown
/// sends it, gather more, and none stays where the road falls away or where one path ends and the next begins. Left out
/// are the shader's last centimetres, the asphalt's own hollows and stones: a tyre's patch covers them.
/// </summary>
/// <remarks>The noise (road-water.bin, 256 x 256 texels of three channels) is the road material's own T_Road_Noise.png at
/// half its size; unreal/Scripts/world/road_water.py writes it again when that changes.</remarks>
public sealed class RoadWater : PuddleMap
{
    private const int Size = 256;
    private const int Channels = 3;

    /// <summary>
    /// The lengths of the common, the speed, the stunt and the final path, metres. The field counts each path's metres from
    /// its own start, so a pool that reached a path's end would stop there as if cut off; round these four distances the
    /// water draws back. A tyre says how far along its path it is and not which path that is: hence all four on every path,
    /// in the shader (<c>Inside</c>) as here.
    /// </summary>
    internal static readonly float[] Ends = [238.39967f, 2976.9875f, 2200.9924f, 165.07219f];

    private readonly float[] _noise;

    private RoadWater(float[] noise) => _noise = noise;

    /// <summary>The one road there is; made on first use.</summary>
    public static RoadWater Road => _road ??= Load();

    private static RoadWater? _road;

    private static RoadWater Load()
    {
        using var stream = typeof(RoadWater).Assembly.GetManifestResourceStream("road-water.bin")
            ?? throw new InvalidOperationException("the road's water is not in the library");
        var bytes = new byte[Size * Size * Channels];
        stream.ReadExactly(bytes);
        var noise = new float[bytes.Length];
        for (var i = 0; i < bytes.Length; i++) noise[i] = bytes[i] / 255f;
        return new RoadWater(noise);
    }

    /// <inheritdoc/>
    public override float At(float lateral, float halfWidth, float distance)
    {
        var wide = Tap(0, (0.825f * lateral - 0.565f * distance) / 67f, (0.565f * lateral + 0.825f * distance) / 67f);
        var u = (0.454f * lateral + 0.891f * distance) / 19f;
        var v = (-0.891f * lateral + 0.454f * distance) / 19f;
        var x = MathF.Abs(lateral);
        var track = MathF.Min(Bell(x - 1.95f) + Bell(x - 3.55f), 1f);
        // The shader's edges stand 5.05 to 5.4 m from the middle of a road 5.5 m wide each side.
        var beyond = x + 5.5f - halfWidth;
        var field = 0.95f * (wide - 0.5f) + 0.75f * (Tap(1, u, v) - 0.5f) + 0.35f * (Tap(2, u, v) - 0.5f)
            + 0.15f * track + Even(4.3f, 4.9f, beyond) * (0.05f + 0.65f * (Tap(2, lateral / 5.3f, distance / 23f) - 0.5f)) - 0.45f * Even(5.05f, 5.4f, beyond);
        return Math.Clamp((field - 0.25f - 0.7f * (1f - Inside(distance))) * 18f, 0f, 1f);
    }

    /// <summary>0 at a path's start and at its end, 1 from eight metres on.</summary>
    private static float Inside(float distance)
    {
        var away = distance;
        foreach (var end in Ends) away = MathF.Min(away, MathF.Abs(end - distance));
        return Even(0f, 8f, away);
    }

    /// <inheritdoc/>
    public override float At(float lateral, float halfWidth, float distance, Vector3 normal)
    {
        var level = Level(normal);
        return level > 0f ? level * At(lateral, halfWidth, distance) : 0f;
    }

    /// <summary>
    /// What is left of a puddle where the road falls away, lengthwise or across: all of it up to 1.5 in a hundred, nothing
    /// from 4 in a hundred on (the shader's <c>level</c>). The film of rain on the hill stays: it is the weather's.
    /// </summary>
    private static float Level(Vector3 normal) => 1f - Even(0.015f, 0.04f, MathF.Sqrt(normal.X * normal.X + normal.Z * normal.Z));

    private static float Bell(float x) => MathF.Exp(-x * x / 0.12f);

    private static float Even(float a, float b, float t)
    {
        var k = Math.Clamp((t - a) / (b - a), 0f, 1f);
        return k * k * (3f - 2f * k);
    }

    /// <summary>One channel between its texels, wrapping round the tile's edges, as the graphics card reads it.</summary>
    private float Tap(int channel, float u, float v)
    {
        var x = (u - MathF.Floor(u)) * Size - 0.5f;
        var y = (v - MathF.Floor(v)) * Size - 0.5f;
        var i = (int)MathF.Floor(x);
        var j = (int)MathF.Floor(y);
        var fx = x - i;
        var fy = y - j;
        var top = Texel(channel, i, j) + (Texel(channel, i + 1, j) - Texel(channel, i, j)) * fx;
        var bottom = Texel(channel, i, j + 1) + (Texel(channel, i + 1, j + 1) - Texel(channel, i, j + 1)) * fx;
        return top + (bottom - top) * fy;
    }

    private float Texel(int channel, int i, int j) => _noise[((j & (Size - 1)) * Size + (i & (Size - 1))) * Channels + channel];
}
