// Leaves, blades, stems and petals of every plant (dress.py plant_material): colour from the package's palette, light through thin parts.
//
// Inputs: Tone (the palette's coordinate: x the individual, y the species' row), Vertex (x random per blade, y height share, z thinness, w the plant's own
// occlusion), Position (cm), Chance (random per instance), Palette, Plan (wet, sage, bare, shade), Noise, Dryness (how far the plan's dryness moves a plant
// along its row), Wetness, Brightness, Sheer, Afar
// (how much darker a crown is where the shadows between its twigs are too fine for the shadow maps: its hollows more, its outer leaves less), Distance (cm from the eye), LeafLight (GlpLook.h: how much of a
// midday sun's way through the leaves the hour's light finds; under a low sun and a grey sky the leaves stand in each other's way, which no shadow map this fine shows),
// Even, Stand, StandRow (the grasses: how far a distant blade takes its stand's hue, and where in the palette that lies).
// Outputs: base colour; Through (light sent through), Roughness, Occlusion.
float2 m = Position.xy * 0.01;
float2 plan = (m + 1100.5) / 2201.0;
float inside = step(max(abs(m.x), abs(m.y)), 1095.0);
float4 mid = Noise.SampleLevel(NoiseSampler, m / 31.0, 2.0);
float4 broad = Noise.SampleLevel(NoiseSampler, m / 211.0, 2.0);
float wetGround = lerp(0.36, Plan.SampleLevel(PlanSampler, plan, 1.0).r, inside);
// July: even the damp ground's grass has begun to turn (a photograph of the park road's verge: red and green equal, blue a third of them).
// The drift from green to straw runs over stands of some thirty metres and, wider, over whole slopes of two hundred.
float shift = Dryness * (0.80 - 0.60 * wetGround + 0.8 * (mid.r - 0.5) + 1.6 * (broad.g - 0.5)) + 0.16 * (Chance - 0.5) + 0.10 * (Vertex.x - 0.5);
float3 tone = Palette.SampleLevel(PaletteSampler, float2(clamp(Tone.x + shift, 0.008, 0.992), Tone.y), 0.0).rgb;
// No two blades and no two stands reflect alike.
float share = 1.0 + 0.30 * (Vertex.x - 0.5) + 0.24 * (Chance - 0.5) + 0.35 * (mid.g - 0.5) + 0.60 * (broad.r - 0.5);
tone *= share * Brightness;
// Some sixty metres off a blade is finer than a pixel, and the pixel gets the colour of the one that the simplified mesh has kept there. Green leaves and dead straw lie far apart in hue (they are
// different rows of the palette, so no shift along a row brings them together): the meadow was a lime field strewn with pale pips. In photographs the grain of a far meadow is light and dark, and
// the hue belongs to the stand: a drift some tens of metres wide is tawny, russet or green as a whole. So a blade keeps its light and takes the hue of its stand, which the slow part of
// the drift above gives.
float metres = Distance * 0.01;
if (Even > 0.0 && metres > 60.0)
{
    float away = Even * smoothstep(60.0, 160.0, metres);
    float4 slowMid = Noise.SampleLevel(NoiseSampler, m / 31.0, 5.0);
    float4 slowBroad = Noise.SampleLevel(NoiseSampler, m / 211.0, 4.0);
    float at = Stand + Dryness * (0.80 - 0.60 * wetGround + 0.8 * (slowMid.r - 0.5) + 1.6 * (slowBroad.g - 0.5));
    float3 stand = Palette.SampleLevel(PaletteSampler, float2(clamp(at, 0.008, 0.992), StandRow), 0.0).rgb;
    stand *= lerp(float3(1.0, 1.0, 1.0), float3(1.18, 0.88, 0.92), 0.6 * smoothstep(0.50, 0.62, 0.6 * slowBroad.b + 0.4 * slowMid.b));
    const float3 LIGHT = float3(0.2126, 0.7152, 0.0722);
    tone = lerp(tone, stand * dot(tone, LIGHT) / max(dot(stand, LIGHT), 0.001), away);
    // Out there no shadow map draws the shade between the blades: under the high sun the meadow had nine tenths of the light of the rock behind it, in photographs it has six or seven.
    tone *= 1.0 - 0.22 * away * LeafLight;
}
float open = Vertex.w;
Occlusion = lerp(0.25, 1.0, open);
// The light that reaches a blade deep in the stand has passed other leaves; what it sends back is darker and yellower than its own colour. The shadow maps are too coarse
// for the shade between blades: measured against photographs of the valley a meadow without this was an even lawn, half as bright again as the sky over it.
tone *= lerp(float3(0.34, 0.33, 0.26), float3(1.0, 1.0, 1.0), smoothstep(0.0, 0.85, open));
tone *= lerp(1.0, 0.80, Wetness);
tone *= 1.0 - Afar * smoothstep(35.0, 190.0, Distance * 0.01) * lerp(1.7, 0.5, open);
// A leaf sends about as much light through as back; the engine's two-sided model gives 0.45 of that at the usual angles, so it is asked for twice as much.
// Sheer: the small hairy leaves of sagebrush scatter far more of it on than one leaf of their thickness would.
Through = tone * float3(1.05, 1.06, lerp(0.55, 0.90, saturate(Sheer - 1.0))) * 2.1 * Vertex.z * Sheer * LeafLight;
Roughness = lerp(lerp(0.72, 0.52, Vertex.z), 0.34, Wetness * 0.7);
return tone * (0.55 + 0.45 * LeafLight);
