// The valley's wind on a plant: gusts that travel over the country, the whole plant leaning by the square of its height, leaves trembling on their stalks.
//
// Inputs: Position (cm, before the offset), Vertex (x random per blade, y height share, z thinness), T (seconds), Stiffness (1 grass .. 9 a tree), Tall (cm).
struct FGlpWind
{
    float Hash(float2 p)
    {
        float3 p3 = frac(float3(p.xyx) * 0.1031);
        p3 += dot(p3, p3.yzx + 33.33);
        return frac((p3.x + p3.y) * p3.z);
    }
    float Value(float2 p)
    {
        float2 i = floor(p);
        float2 f = frac(p);
        float2 u = f * f * (3.0 - 2.0 * f);
        return lerp(lerp(Hash(i), Hash(i + float2(1, 0)), u.x), lerp(Hash(i + float2(0, 1)), Hash(i + float2(1, 1)), u.x), u.y);
    }
};
FGlpWind W;
const float2 Dir = float2(-0.944, -0.330);
float2 p = Position.xy / 100.0;
float2 across = float2(-Dir.y, Dir.x);
float along = dot(p, Dir) - 4.5 * 1.3 * T;
float side = dot(p, across);
float n = W.Value(float2(along / 24.0, side / 70.0)) * 0.65 + W.Value(float2(along / 8.0, side / 18.0) + 17.0) * 0.35;
float gust = smoothstep(0.38, 0.82, n);
float phase = Vertex.x * 6.283;
float flutter = sin(T * 6.3 + phase + dot(p, float2(1.7, 2.3))) * (0.3 + 0.7 * gust);
float lean = (0.05 + 0.20 * gust + 0.06 * flutter) / max(Stiffness, 0.1);
float h = Vertex.y;
float3 sway = float3(Dir, -0.35 * lean) * (lean * h * h * Tall);
// A leaf turns on its stalk, a blade shivers: a centimetre at most, more in a gust.
float tremble = Vertex.z * h * (0.25 + 0.75 * gust) * min(0.012 * Tall, 1.1);
sway += float3(sin(T * 9.1 + phase * 3.0), cos(T * 8.3 + phase * 5.0), sin(T * 10.7 + phase * 7.0)) * tremble;
return sway;
