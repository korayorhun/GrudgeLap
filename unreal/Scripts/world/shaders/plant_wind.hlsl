// The valley's wind on a plant: gusts that travel over the country, the whole plant leaning by the square of its height, leaves trembling on their stalks.
//
// Inputs: Position (cm, before the offset), Vertex (x random per blade, y height share, z thinness), T (seconds), Stiffness (1 grass .. 9 a tree), Tall (cm, from the ground up),
// Own (0..1: how far every blade swings by itself; the rest of the swing belongs to the place, so that neighbours move together. What moves by itself and is thinner than a few pixels cannot be
// followed from frame to frame: with 1 on a tree each leaf flew twelve centimetres to and fro alone, and the crowns were balls of down).
// Yields (0 a tree with a trunk that stops a car, else 1); of the player's car (MPC_Car, AGlpGame::LayPlants): CarAt, the ground under its middle (cm), w half its length; CarAhead, where the
// nose points, w half its width; CarUp, w the room under its floor (cm); CarWake, from the car to where it was a moment ago (cm), w how far plants lie down for it at all.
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
// A tree swings as slowly as its height asks for, and a whole bough of it at once.
float great = smoothstep(150.0, 900.0, Tall);
float swing = T * lerp(6.3, 2.5, great) + dot(p, float2(1.7, 2.3)) * lerp(1.0, 0.3, great);
float flutter = lerp(sin(swing), sin(swing + phase), Own) * (0.3 + 0.7 * gust);
float lean = (0.05 + 0.20 * gust + 0.06 * flutter) / max(Stiffness, 0.1);
float h = Vertex.y;
float3 sway = float3(Dir, -0.35 * lean) * (lean * h * h * Tall);
// A leaf turns on its stalk, a blade shivers: a centimetre at most, more in a gust.
float tremble = Vertex.z * h * (0.25 + 0.75 * gust) * min(0.012 * Tall, 1.1) * lerp(0.5, 1.0, Own);
sway += float3(sin(T * 9.1 + phase * 3.0), cos(T * 8.3 + phase * 5.0), sin(T * 10.7 + phase * 7.0)) * tremble;
// What the car drives over lies down under it, the way it goes, and gets up again behind it, last in its two wheel tracks. Before 0.95 the sagebrush stood through the floor, between the driver
// and the dials, and the grass through the bonnet.
if (CarWake.w * Yields > 0.0)
{
    float3 d = Position.xyz - CarAt.xyz;
    float high = dot(d, CarUp.xyz), ahead = dot(d, CarAhead.xyz);
    float aside = length(d - CarUp.xyz * high - CarAhead.xyz * ahead);
    float press = (1.0 - smoothstep(CarAhead.w - 6.0, CarAhead.w + 20.0, aside)) * (1.0 - smoothstep(CarAt.w - 8.0, CarAt.w + 28.0, abs(ahead)));
    float run = max(length(CarWake.xyz), 1.0);
    float3 back = CarWake.xyz / run;
    float gone = dot(d, back);
    float3 beside = d - back * gone;
    float off = length(beside - CarUp.xyz * dot(beside, CarUp.xyz));
    // A car that slides sweeps up to its length instead of its width.
    float slide = min(abs(dot(back, cross(CarUp.xyz, CarAhead.xyz))), 1.0);
    float wide = CarAhead.w * sqrt(1.0 - slide * slide) + CarAt.w * slide;
    float track = 1.0 - smoothstep(13.0, 34.0, abs(off - (wide - 13.0)));
    // Behind the car a plant lies down by its own height: the plane of the car's floor swings there with the body's pitch, and knows nothing of the slope. And only where the car's way went over
    // the plant's foot: not under a car in the air or on a bridge.
    float own = Vertex.y * Tall * length(mul(float3(0.0, 0.0, 1.0), DFToFloat3x3(GetInstanceToWorldDF(Parameters))));
    float over = smoothstep(-120.0, -60.0, dot(beside, CarUp.xyz) - own);
    high = lerp(own, high, press);
    press = max(press, over * step(0.0, gone) * (1.0 - smoothstep(0.1 * run, run, gone)) * (1.0 - smoothstep(wide - 2.0, wide + 16.0, off)) * lerp(0.5, 1.0, track));
    // A tall bush bends below the roof only: what is higher leans aside unseen.
    press *= CarWake.w * Yields * (1.0 - smoothstep(150.0, 210.0, high));
    // The stems keep their order as they lie, or their faces would fight for one plane.
    float down = press * max(high - CarUp.w * (0.3 + 0.7 * Vertex.y), 0.0);
    sway = sway * (1.0 - press) - CarUp.xyz * down + lerp(CarAhead.xyz, -back, smoothstep(15.0, 90.0, run)) * (0.55 * down);
}
return sway;
