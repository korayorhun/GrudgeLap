// Leaves, blades, stems and petals of every plant (dress.py plant_material): colour from the package's palette, light through thin parts.
//
// Inputs: Tone (the palette's coordinate: x the individual, y the species' row), Vertex (x random per blade, y height share, z thinness, w the plant's own
// occlusion), Position (cm), Chance (random per instance), Palette, Plan (wet, sage, bare, shade), Noise, Dryness (how far the plan's dryness moves a plant
// along its row), Wetness, Brightness, Sheer, Afar
// (how much darker a crown is where the shadows between its twigs are too fine for the shadow maps: its hollows more, its outer leaves less), Distance (cm from the eye), LeafLight (GlpLook.h: how much of a
// midday sun's way through the leaves the hour's light finds; under a low sun and a grey sky the leaves stand in each other's way, which no shadow map this fine shows),
// Deep (grass, weeds, flowers: how much of the shade between the blades is drawn here, from the openness in Vertex.w),
// Lift (trees that the traced light sees: this share of the stored shade is left to it, or it is counted twice and a crown against the sun is a black hole), Even, Stand, StandRow (the grasses: how far a distant blade takes its stand's hue, and where in the palette that lies),
// Drift (the grasses: how far the kind of grass that stands at a place colours it: blue-green wheatgrass and brome, russet cheatgrass and redtop), Foot (the lowest share of the plant's height that stands in its own
// shade: for what grows singly on gravel, where no neighbour shades it), Dull (how much of its colour dust and drought have taken), Needles (conifers: near by a lance is a sheath of thin needles),
// Side (1 on a leaf's upper face, -1 on its lower one), Under (broad leaves with a waxed upper face: how much lighter the dull lower one is), Gloss (specular), Leaf (across and along the blade).
// Outputs: base colour; Through (light sent through), Roughness, Occlusion, Shine (specular).
float2 m = Position.xy * 0.01;
float2 plan = (m + 1100.5) / 2201.0;
float inside = step(max(abs(m.x), abs(m.y)), 1095.0);
float4 mid = Noise.SampleLevel(NoiseSampler, m / 31.0, 2.0);
float4 broad = Noise.SampleLevel(NoiseSampler, m / 211.0, 2.0);
float wetGround = lerp(0.36, Plan.SampleLevel(PlanSampler, plan, 1.0).r, inside);
// July: even the damp ground's grass has begun to turn (a photograph of the park road's verge: red and green equal, blue a third of them).
// The drift from green to straw runs over stands of some thirty metres and, wider, over whole slopes of two hundred.
float shift = Dryness * (0.80 - 0.60 * wetGround + 0.8 * (mid.r - 0.5) + 1.6 * (broad.g - 0.5)) + 0.16 * (Chance - 0.5) + 0.10 * (Vertex.x - 0.5);
// A meadow is a patchwork of kinds: in photographs of the valley the hues lie thirty degrees apart from one stand to the next, fresh green brome and blue-green wheatgrass beside tawny fescue beside russet
// cheatgrass, each stand ten to sixty metres wide and strewn with tufts of its neighbours. scatter.py deals out the patches' builds by the same pictures of the same noise.
const float3 LIGHT = float3(0.2126, 0.7152, 0.0722);
float blue = 0.0, rust = 0.0;
float3 fresh = 1.0;
if (Drift > 0.0)
{
    float4 stands = Noise.SampleLevel(NoiseSampler, m / 211.0, 3.0);
    float4 fields = Noise.SampleLevel(NoiseSampler, m / 760.0, 2.0);
    blue = smoothstep(0.47, 0.63, 0.55 * stands.a + 0.45 * fields.r + 0.08 * (Vertex.x - 0.5));
    rust = smoothstep(0.50, 0.66, 0.55 * stands.b + 0.45 * fields.g + 0.08 * (Vertex.x - 0.5)) * (1.0 - blue);
    blue *= 1.0 - 0.75 * smoothstep(0.55, 0.68, mid.a);
    rust *= 1.0 - 0.75 * smoothstep(0.52, 0.65, mid.b);
    // The green blades of the photographs, light taken out: red to green 0.60 to 0.75, blue to green 0.20 in the brome and 0.45 in the wheatgrass with its bloom of wax. All of one middle blue they looked like mint.
    // They are also a good fifth lighter than the palette's dry kinds beside them: a stand of green brome is the bright part of a July meadow, and at the same light it was its dark one.
    float waxed = saturate(0.42 + 1.8 * (fields.b - 0.5) + 0.9 * (Vertex.x - 0.5));
    fresh = lerp(float3(0.83, 1.41, 0.41), float3(0.87, 1.36, 0.80), waxed);
    shift -= 0.16 * blue * Drift;
}
// Tufts and small colonies, half a metre to a metre wide: what is left to see of a meadow once its blades are finer than a pixel and the picture moves.
float metres = Distance * 0.01;
float tuft = 0.0;
if (Deep > 0.0 && Sheer <= 1.0 && metres < 110.0)      // not the bushes, which would be blotched with straw
{
    float4 colony = Noise.SampleLevel(NoiseSampler, m / 7.3, 0.0);
    float seen = Deep * (1.0 - smoothstep(50.0, 110.0, metres));
    tuft = 1.10 * seen * (colony.r - 0.5);
    shift += 0.70 * seen * (colony.b - 0.5);
}
float3 tone = Palette.SampleLevel(PaletteSampler, float2(clamp(Tone.x + shift, 0.008, 0.992), Tone.y), 0.0).rgb;
// No two blades and no two stands reflect alike.
float share = 1.0 + (Even > 0.0 ? 0.70 : 0.30) * (Vertex.x - 0.5) + 0.24 * (Chance - 0.5) + 0.35 * (mid.g - 0.5) + 0.60 * (broad.r - 0.5) + tuft;
tone *= share * Brightness;
if (Drift > 0.0)
{
    float light = dot(tone, LIGHT);
    float green = saturate(5.0 * (tone.g - tone.r) / max(tone.g, 0.001));
    tone = lerp(tone, light * fresh, 0.80 * Drift * blue * green);
    tone = lerp(tone, light * float3(1.51, 0.975, 0.50), Drift * rust * lerp(0.62, 0.26, green));      // a little lighter than the green, as the tops of cheatgrass are
}
tone = lerp(tone, dot(tone, LIGHT) * float3(0.98, 1.03, 0.76), Dull);
// Some sixty metres off a blade is finer than a pixel, and the pixel gets the colour of the one that the simplified mesh has kept there. Green leaves and dead straw lie far apart in hue (they are
// different rows of the palette, so no shift along a row brings them together): the meadow was a lime field strewn with pale pips. In photographs the grain of a far meadow is light and dark, and
// the hue belongs to the stand: a drift some tens of metres wide is tawny, russet or green as a whole. So a blade keeps its light and takes the hue of its stand, which the slow part of
// the drift above gives.
// All of it is there before the far patches take over at 96 m (dress.py, begin): with a quarter of it the change of the meshes was a line that ran before the car, pale straw behind it, green before (0.97).
if (Even > 0.0 && metres > 45.0)
{
    float away = Even * smoothstep(45.0, 95.0, metres);
    float4 slowMid = Noise.SampleLevel(NoiseSampler, m / 31.0, 5.0);
    float4 slowBroad = Noise.SampleLevel(NoiseSampler, m / 211.0, 4.0);
    float at = Stand + Dryness * (0.80 - 0.60 * wetGround + 0.8 * (slowMid.r - 0.5) + 1.6 * (slowBroad.g - 0.5));
    float3 stand = Palette.SampleLevel(PaletteSampler, float2(clamp(at, 0.008, 0.992), StandRow), 0.0).rgb;
    stand = lerp(stand, fresh * dot(stand, LIGHT), 0.75 * Drift * blue);
    stand = lerp(stand, float3(1.51, 0.975, 0.50) * dot(stand, LIGHT), 0.62 * Drift * rust);
    tone = lerp(tone, stand * dot(tone, LIGHT) / max(dot(stand, LIGHT), 0.001), away);
}
// A crash replay's lens and a car in the bushes stand among the leaves: there a broad leaf has a pale midrib and veins that leave it, or it is a piece of cut paper.
if (Under > 0.0 && Vertex.z > 0.4 && metres < 12.0)
{
    float aside = abs(Leaf.x * 2.0 - 1.0);
    float vein = frac(7.0 * Leaf.y - 2.0 * aside);
    float drawn = 0.60 * (1.0 - smoothstep(0.03, 0.11, aside)) + 0.14 * (1.0 - smoothstep(0.05, 0.22, abs(vein - 0.5))) * (1.0 - aside);
    tone = lerp(tone, dot(tone, float3(0.2126, 0.7152, 0.0722)) * float3(1.95, 1.85, 1.10), drawn * (1.0 - smoothstep(5.0, 12.0, metres)));
}
// A pine's mesh has a lance of a third to one centimetre where a sheath of thin needles grows; a lens beside it, or a crash replay's, saw flat green cards (0.97). There each lance is drawn as three needles, one lighter
// than the next, with the dark of the twig between them.
if (Needles > 0.0 && metres < 9.0)
{
    float across = saturate((Leaf.x - 0.5) / max(1.0 - Leaf.y, 0.04) + 0.5) * 3.0;
    float gap = smoothstep(0.52, 0.86, abs(frac(across) - 0.5) * 2.0);
    float one = frac(sin(floor(min(across, 2.99)) * 37.1 + Vertex.x * 91.7) * 43.17);
    tone *= lerp(1.0, lerp(1.24 + 0.60 * one, 0.38, gap), Needles * (1.0 - smoothstep(4.5, 9.0, metres)));      // a little over one in the mean: the dark lines take more light out of the picture than out of the sum
}
// Within a stone's throw the traced light finds the shade inside a conifer's crown by itself; the stored shade on top of it made a young pine before the lens a black hole.
float open = lerp(Vertex.w, 1.0, Needles > 0.0 ? lerp(1.0, Lift, smoothstep(6.0, 28.0, metres)) : Lift);
// A seedling on gravel has the open sky over every leaf, by its stored openness; without a dark foot it glowed on the stones like a lamp where photographs show the darker spot (0.97).
if (Foot > 0.0)
{
    open = min(open, lerp(0.30, 1.0, smoothstep(0.15, 1.0, Vertex.y / Foot)));
}
// No shadow map draws the shade between the blades, from some metres off: without this the meadow under the high sun has nine tenths of the light of the rock behind it, where photographs show six or
// seven, and nearer by it lies there as pale felt. A path tracer gives this very grass half to two thirds of what its leaves alone would send back, the tips nearly all of it, the feet a quarter.
// What of that is still missing from the picture changes with the distance; the pairs for 14, 50 and 160 m are set by pictures of the drive: the median of sunlit grass at 0.20 to 0.26 of white, as
// in photographs of the valley, and banks seen from above not black.
if (Deep > 0.0)
{
    float middle = smoothstep(14.0, 50.0, metres), distant = smoothstep(60.0, 160.0, metres);
    float feet = lerp(lerp(0.36, 0.50, middle), 0.30, distant);
    float tips = lerp(lerp(lerp(1.04, 0.82, smoothstep(3.0, 14.0, metres)), 0.92, middle), 0.86, distant);
    tone *= lerp(1.0, lerp(feet, tips, smoothstep(0.28, 1.0, open)), Deep * smoothstep(1.5, 10.0, metres) * LeafLight);
}
Occlusion = lerp(0.25, 1.0, open);
// The light that reaches a blade deep in the stand has passed other leaves; what it sends back is darker and yellower than its own colour. The shadow maps are too coarse
// for the shade between blades: measured against photographs of the valley a meadow without this was an even lawn, half as bright again as the sky over it.
tone *= lerp(float3(0.34, 0.33, 0.26), float3(1.0, 1.0, 1.0), smoothstep(0.0, 0.85, open));
tone *= lerp(1.0, 0.80, Wetness);
tone *= 1.0 - Afar * smoothstep(35.0, 190.0, Distance * 0.01) * lerp(1.7, 0.5, open);
// A leaf sends about as much light through as back; the engine's two-sided model gives 0.45 of that at the usual angles, so it is asked for twice as much.
// Sheer: the small hairy leaves of sagebrush scatter far more of it on than one leaf of their thickness would.
Through = tone * float3(1.05, 1.06, lerp(0.55, 0.90, saturate(Sheer - 1.0))) * 2.1 * Vertex.z * Sheer * LeafLight;
// A bush is a dark hollow under a thin silver rim: only its outer tips pass the sun on (with all of its leaves doing so sagebrush was pale foam from twenty metres on, 0.97). Trees have no Deep.
Through *= Deep > 0.0 && Sheer > 1.0 ? smoothstep(0.15, 0.75, open) : 1.0;
// Of a crown in the sun one sees dark leaves, white glints on some of them and here and there the pale lower face of one the wind has turned: that, and not one middle green, is its texture.
// Beyond some sixty metres a leaf is finer than a pixel, and of a hundred the simplified mesh keeps a few, blown up to plates: one that mirrors the sun or shows its pale face is a white speck. There
// every leaf gets what the crown's leaves have in common: half of the pale face, and a dull shine.
float afield = Under > 0.0 ? smoothstep(60.0, 200.0, metres) : 0.0;
float below = lerp(step(Side, 0.0), 0.45, afield) * Under;
tone = lerp(tone, dot(tone, float3(0.2126, 0.7152, 0.0722)) * float3(1.00, 1.02, 0.86), 0.5 * saturate(below)) * (1.0 + below);
float waxed = Under > 0.0 ? (Side > 0.0 ? 0.42 : 0.62) : 0.52;
Roughness = lerp(lerp(0.72, waxed, Vertex.z), 0.34, Wetness * 0.7);
Shine = Under > 0.0 ? lerp(min(Gloss, 0.2), Gloss * (Side > 0.0 ? 1.0 : 0.4), Vertex.z) : Gloss;
Shine *= lerp(1.0, 0.3, afield);
Roughness = lerp(Roughness, 0.66, afield * (1.0 - Wetness));
return tone * (0.55 + 0.45 * LeafLight);
