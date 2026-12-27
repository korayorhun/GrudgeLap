// The wild animals (animals.py, animals_make.py): the clock of one beast and what it does to its points and to their direction. GLP_BEAST picks the use: 0 a vertex's offset, 1 a pixel's normal, 2 the other
// attitude's normal in the beast's own frame.
//
// The mesh holds the attitude the beast keeps most of the time. Way (metres, its own frame) leads to the other one, Bow makes an arc of it: at T the point is P + Way T + Bow 4T(1 - T). Every beast
// has a period of its own, 13 to 37 seconds; once in it, not in every one, it lifts its head, looks for some seconds and grazes on. Seconds is the material's time node, so the engine works the last
// frame's place out by itself and the motion vectors are right.
struct FGlpBeast
{
    // Dice of whole numbers. The two rasterisers, the shadows and the pixels are different programs that round differently; with a hash of broken numbers each had a period of its own, and after some
    // minutes one half of a beast had its head up while the other half still grazed.
    float Dice(uint a, uint b)
    {
        uint h = a * 374761393u + b * 668265263u;
        h = (h ^ (h >> 13)) * 1274126177u;
        return float((h ^ (h >> 16)) & 0xFFFFu) / 65536.0;
    }
    uint Number(float own)
    {
        return uint(own * 8191.0 + 0.5);
    }
    // A swing between -1 and 1 that goes round so many times; only the broken part counts, so that it is as fine after hours as at the start.
    float Swing(float turns)
    {
        return sin(6.2831853 * frac(turns));
    }
    float Lift(float seconds, uint id)
    {
        float period = lerp(13.0, 37.0, Dice(id, 1u));
        float t = seconds / period + 8.0 * Dice(id, 2u);
        float at = frac(t) * period;
        uint turn = uint(floor(t)) * 8u + 16u;
        float chance = Dice(id, turn), stay = lerp(1.5, 4.0, Dice(id, turn + 1u));
        float up = lerp(0.8, period - stay - 3.0, Dice(id, turn + 2u));
        float raised = smoothstep(up, up + 0.8, at) * (1.0 - smoothstep(up + 0.8 + stay, up + 2.1 + stay, at)) * step(0.18, chance);
        // It does not freeze in between: the muzzle goes along the grass, a hand's breadth to and fro.
        float browse = 0.022 * (Swing(seconds * 0.132 + Dice(id, 3u)) + Swing(seconds * 0.304 + Dice(id, 4u))) + 0.030;
        return lerp(max(browse, 0.0), 1.0, raised);
    }
    float3 Unfold(float2 e)
    {
        float3 n = float3(e, 1.0 - abs(e.x) - abs(e.y));
        if (n.z < 0.0) n.xy = (1.0 - abs(n.yx)) * float2(n.x >= 0.0 ? 1.0 : -1.0, n.y >= 0.0 ? 1.0 : -1.0);
        return normalize(n);
    }
};
FGlpBeast B;
#if GLP_BEAST == 2
return B.Unfold(U3);
#else
uint Id = B.Number(Own);
float T = B.Lift(Seconds, Id);
#if GLP_BEAST == 1
return normalize(lerp(normalize(Parameters.TangentToWorld[2]), normalize(Second), T));
#else
float3 way = float3(U0, U1.x), bow = float3(U1.y, U2);
float3 move = way * T + bow * (4.0 * T * (1.0 - T));
// An ear turns on its root against the flies, twice in quick succession, every few seconds; the tail swings.
float ear = saturate(1.0 - 2.0 * Flick), tail = saturate(2.0 * Flick - 1.0);
float beat = frac(Seconds / lerp(3.1, 6.7, B.Dice(Id, 5u)) + B.Dice(Id, 6u));
move += float3(-0.05, 0.015, -0.02) * (ear * saturate(1.0 - abs(frac(beat * 24.0) * 2.0 - 1.0)) * step(beat, 2.0 / 24.0));
move.y += tail * (0.20 * B.Swing(Seconds * 0.334 + B.Dice(Id, 7u)) * smoothstep(0.2, 0.8, B.Swing(Seconds * 0.059 + B.Dice(Id, 8u)) * 0.5 + 0.5) + 0.03 * B.Swing(Seconds * 0.207 + B.Dice(Id, 9u)));
return mul(move * 100.0, DFToFloat3x3(GetInstanceToWorldDF(Parameters)));
#endif
#endif
