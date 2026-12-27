// The share of the sky that a car takes from the ground at this place (0.98; GlpCarShade, world/shade.py): the form factors of a box that hangs over the ground and of four tyres that stand on it,
// for light from the whole sky. UV: the decal's own, x along the car towards its nose, y across it to the right. Everything in metres.
// Box: half the decal's length and width. Body: half the car's width and length, how high its underside hangs, how high its sides go. Axles: half the track, how far before the middle the front
// wheels stand and the rear ones, the tyres' radius.
struct FGlpShade
{
    // A level rectangle's corner (u, v) at height h, as a level point under it sees it.
    float Lid(float u, float v, float h)
    {
        float p = sqrt(h * h + u * u), q = sqrt(h * h + v * v);
        return (u / p * atan(v / p) + v / q * atan(u / q)) * 0.15915494;
    }
    float Side(float d, float t, float h)
    {
        float r = sqrt(d * d + h * h);
        return (atan(t / d) - d / r * atan(t / r)) * 0.15915494;
    }
    // A wall d metres away (none for a point behind it), s off its middle, half as long as a, from h0 up to h1.
    float Wall(float d, float s, float a, float h0, float h1)
    {
        float e = max(d, 0.001);
        float seen = Side(e, a - s, h1) - Side(e, a - s, h0) + Side(e, a + s, h1) - Side(e, a + s, h0);
        return d > 0.0 ? seen : 0.0;
    }
    // A tyre that touches the ground c metres away: a ball as round as the tyre along the car and as narrow as its tread across it.
    float Tyre(float2 c, float radius, float half_width)
    {
        float3 to = float3(c.x * radius / half_width, c.y, radius);
        float far2 = dot(to, to);
        return saturate(radius * radius / far2) * radius / sqrt(far2);
    }
};
FGlpShade Shade;
float2 along_across = (UV * 2.0 - 1.0) * Box.xy;
float x = along_across.y, y = along_across.x;
float a = Body.x, b = Body.y, low = Body.z, high = Body.w;
float taken = Shade.Lid(a - x, b - y, low) + Shade.Lid(a + x, b - y, low) + Shade.Lid(a - x, b + y, low) + Shade.Lid(a + x, b + y, low);
taken += Shade.Wall(y - b, x, a, low, high) + Shade.Wall(-y - b, x, a, low, high) + Shade.Wall(x - a, y, b, low, high) + Shade.Wall(-x - a, y, b, low, high);
float open = 1.0 - saturate(taken);
[unroll] for (int i = 0; i < 4; i++)
{
    float2 hub = float2((i & 1) != 0 ? Axles.x : -Axles.x, (i & 2) != 0 ? Axles.y : Axles.z);
    open *= 1.0 - 0.96 * Shade.Tyre(hub - float2(x, y), Axles.w, 0.115);
}
// Nothing at the decal's rim, and nothing on what lies well above or below the ground the wheels stand on: a car in the air takes its shade with it.
float2 rim = saturate((Box.xy - abs(along_across)) / 0.6);
float off = abs(Parameters.LightVector.z * 2.0 - 1.0);   // DeferredDecal.usf: the way along the decal's own axis, 0 to 1
// Rest: what of the occlusion the engine's own light does not already have.
return saturate((1.0 - pow(saturate(open), Rest)) * Strength) * smoothstep(0.0, 1.0, rim.x) * smoothstep(0.0, 1.0, rim.y) * (1.0 - smoothstep(0.45, 0.95, off));
