// The ground of the plain (dress.py ground_material): five scanned soils laid by the plan of the country, their borders bent by noise and cut by the
// scans' own heights, and from afar the colour of the plants that stand on it. Everything is read from the world position in metres (x east, y south).
//
// Inputs: Position (cm), Up (the vertex normal), Distance (cm from the eye), PlanA (wet, sage, bare, shade), PlanB (ploughed, stubble, ruts and yards,
// creek margin), PlanC (G: metres from the asphalt, over 6), Stones, StonesSurface and RoadNoise (the shoulder's, for road_shaders.py's FGlpVerge, which stands before this code), PlanFar and PlanOuter (colour from afar, on the plan and over the hills), Noise (four independent tiling noises), Colours (five scans,
// alpha height), Surfaces (their normal xy, roughness, occlusion), Wetness.
// Outputs: base colour; WorldNormal, Roughness, Occlusion.
struct FGlpGround
{
    Texture2DArray Colour;
    SamplerState ColourSampler;
    Texture2DArray Surface;
    SamplerState SurfaceSampler;

    // One scan without its repeat: two copies shifted by a step of the noise and blended where the step changes (after I. Quilez's texture repetition).
    void Sample(int layer, float2 m, float2 dx, float2 dy, float step, out float4 colour, out float4 surface)
    {
        const float size[5] = {2.5, 1.6, 3.0, 1.8, 3.0};   // metres a tile spans
        float2 uv = m / size[layer];
        dx /= size[layer];
        dy /= size[layer];
        float l = step * 9.0;
        float f = frac(l);
        float2 a = sin(float2(3.0, 7.0) * floor(l)) * 5.0;
        float2 b = sin(float2(3.0, 7.0) * (floor(l) + 1.0)) * 5.0;
        float4 ca = Colour.SampleGrad(ColourSampler, float3(uv + a, layer), dx, dy);
        float4 cb = Colour.SampleGrad(ColourSampler, float3(uv + b, layer), dx, dy);
        float t = smoothstep(0.25, 0.75, f + 0.25 * (cb.a - ca.a));
        colour = lerp(ca, cb, t);
        float4 sa = Surface.SampleGrad(SurfaceSampler, float3(uv + a, layer), dx, dy);
        float4 sb = Surface.SampleGrad(SurfaceSampler, float3(uv + b, layer), dx, dy);
        surface = lerp(sa, sb, t);
    }
};
FGlpGround G;
G.Colour = Colours;
G.ColourSampler = ColoursSampler;
G.Surface = Surfaces;
G.SurfaceSampler = SurfacesSampler;

float2 m = Position.xy * 0.01;
// The picture is drawn small and scaled up (DLSS): these reads ask for the sharper level that the engine gives its own.
float2 dx = ddx(m) * View.MaterialTextureDerivativeMultiply;
float2 dy = ddy(m) * View.MaterialTextureDerivativeMultiply;
float metres = Distance * 0.01;

float4 broad = Noise.SampleGrad(NoiseSampler, m / 211.0, dx / 211.0, dy / 211.0);
float4 mid = Noise.SampleGrad(NoiseSampler, m / 31.0, dx / 31.0, dy / 31.0);
float4 fine = Noise.SampleGrad(NoiseSampler, m / 4.3, dx / 4.3, dy / 4.3);

// The plan's cells are a metre wide: their borders are bent before they are read.
float2 bent = m + (mid.rg - 0.5) * 5.0 + (fine.rg - 0.5) * 1.6;
float2 plan = (bent + 1100.5) / 2201.0;
float2 pdx = dx / 2201.0;
float2 pdy = dy / 2201.0;
float inside = 1.0 - smoothstep(1050.0, 1096.0, max(abs(m.x), abs(m.y)) + 30.0 * (mid.b - 0.5));
float4 outer = PlanOuter.SampleGrad(PlanOuterSampler, (bent + 3072.0) / 6144.0, dx / 6144.0, dy / 6144.0);
float4 a = lerp(float4(0.36, 0.5, 0.12, outer.a), PlanA.SampleGrad(PlanASampler, plan, pdx, pdy), inside);
float4 b = PlanB.SampleGrad(PlanBSampler, plan, pdx, pdy) * inside;
float4 afar = lerp(float4(outer.rgb, 1.0), PlanFar.SampleGrad(PlanFarSampler, plan, pdx, pdy), inside);

// Metres from the asphalt, at this very point and not at the bent one: beside the strip the ground is what the strip is there.
float beside = 6.0 * PlanC.SampleGrad(PlanCSampler, (m + 1100.5) / 2201.0, pdx, pdy).g;
float spill = 1.0 - smoothstep(2.6, 5.0, beside);

float3 far = afar.rgb * (1.0 + 0.55 * (broad.g - 0.5) + 0.5 * (mid.a - 0.5) + 0.35 * (fine.b - 0.5) * saturate(1.0 - metres / 400.0));
float near = 1.0 - smoothstep(70.0, 330.0, metres);

float3 colour = far;
float3 bump = float3(0.0, 0.0, 0.0);
float roughness = 0.95;
float occlusion = 1.0;
float high = 0.5;
[branch] if (near > 0.002 && beside > 2.0)      // nearer to the asphalt the shoulder's soil (below) covers all of it
{
    float dry = 1.0 - smoothstep(0.30, 0.55, a.r + 0.5 * (fine.b - 0.5));
    float weights[5];
    weights[0] = 0.30 + 0.90 * (1.0 - dry);
    weights[1] = 0.95 * dry + 0.55 * saturate(a.b) + 0.5 * b.a;
    weights[2] = 1.7 * smoothstep(0.12, 0.65, a.a + 0.4 * (fine.g - 0.5));
    weights[3] = 2.6 * b.r;
    weights[4] = 2.4 * smoothstep(0.22, 0.80, b.b + 0.3 * (fine.a - 0.5));
    int first = 0;
    int second = 1;
    if (weights[1] > weights[0]) { first = 1; second = 0; }
    for (int i = 2; i < 5; i++)
    {
        if (weights[i] > weights[first]) { second = first; first = i; }
        else if (weights[i] > weights[second]) { second = i; }
    }
    float4 c1, s1;
    float4 c2 = 0.0;
    float4 s2 = float4(0.5, 0.5, 0.9, 1.0);
    G.Sample(first, m, dx, dy, mid.b, c1, s1);
    float gap = weights[first] - weights[second];
    [branch] if (gap < 0.75)
    {
        G.Sample(second, m, dx, dy, mid.r, c2, s2);
    }
    // The second soil lies in the first one's hollows, and in none of them once the plan is sure of the first.
    float t = smoothstep(-0.12, 0.12, 0.55 * (c2.a - c1.a) - gap * 0.62 + 0.03);
    t = gap < 0.75 ? t : 0.0;
    float4 c = lerp(c1, c2, t);
    float4 s = lerp(s1, s2, t);
    // The country's own colour over the scans: strawy where dry, green where wet, in patches of all sizes.
    float3 patches = 1.0 + 0.40 * (mid.a - 0.5) + 0.45 * (fine.b - 0.5) + 0.35 * (broad.g - 0.5);
    // Close by the soil is soil; its plants' colour belongs to it only where they cannot be told apart from it.
    float3 tint = lerp(float3(1.0, 1.0, 1.0), far / max(dot(far, float3(0.33, 0.34, 0.33)), 0.01) * 0.98, lerp(0.10, 0.40, smoothstep(15.0, 140.0, metres)));
    float3 soil = c.rgb * patches * tint;
    // The finest of the shoulder's dust reaches further than its stones and warms the soil at the grasses' feet.
    soil = lerp(soil, dot(c.rgb, float3(0.33, 0.34, 0.33)) * float3(1.32, 0.92, 0.56) * patches, 0.45 * (1.0 - smoothstep(3.6, 5.9, beside + 1.2 * (fine.a - 0.5))));
    // Under standing grass and brush little light reaches the soil between the stems.
    float cover = afar.a * (1.0 - saturate(b.b)) * (1.0 - spill) * inside;
    soil *= lerp(1.0, 0.72, cover);
    soil *= lerp(1.0, float3(0.55, 0.50, 0.46), b.a);   // the creek's margin is damp
    float2 n = (s.rg * 2.0 - 1.0) * 1.25;
    colour = lerp(far, soil, near);
    bump = float3(n, 0.0) * near;
    roughness = lerp(0.95, lerp(max(s.b, 0.62), 0.5, 0.5 * b.a), near);
    occlusion = lerp(1.0, s.a, near);
    colour *= lerp(1.0, s.a, 0.5 * near);
    high = c.a;
}

float wet = Wetness * (0.6 + 0.4 * saturate(1.0 - fine.b));
// Wet soil is dark and dull; smoother, it mirrored the white sky at a flat look and lay beside the wet gravel as a pale band (0.93).
colour *= lerp(1.0, 0.42, wet);
roughness = lerp(roughness, 0.75, wet * 0.8);

float3 up = normalize(Up);
// The shoulder's cinder runs out over the soil. Up to three metres from the asphalt this is all there is, with the strip's own answer to rain and low sun, for there the two surfaces cross.
[branch] if (beside < 5.6)
{
    FGlpVerge V;
    V.Stones = Stones; V.StonesSampler = StonesSampler;
    V.StonesSurface = StonesSurface; V.StonesSurfaceSampler = StonesSurfaceSampler;
    V.Noise = RoadNoise; V.NoiseSampler = RoadNoiseSampler;
    float3 b;
    float2 slope;
    float q, o, h;
    float4 years, tones;
    float3 turns;
    V.Abroad(m, dx, dy, beside, years, tones, turns);
    V.Outside(m, dx, dy, beside, years, tones, turns, b, q, slope, o, h);
    float3 eye = normalize(Position + View.PreViewTranslationHigh + View.PreViewTranslationLow - View.TranslatedWorldCameraOrigin);
    float2 look = eye.xy / max(length(eye.xy), 0.0001);
    float pixel = metres * 2.0 / (View.ViewSizeAndInvSize.x * View.ViewToClip[0][0]);
    b *= V.Light(m, look, look, pixel, pixel / max(-dot(eye, up), 0.015) * View.MaterialTextureDerivativeMultiply, V.Even(0.35, 0.75, years.y) * (1.0 - 0.5 * years.x), 1.0, turns.xy - 2.0);      // the strip's light and grain where it draws no relief
    float want = V.Even(5.0, 3.0, beside + 0.45 * tones.w + 0.9 * turns.z - 0.5);      // the meadow comes in where scatter.py lets it
    float k = V.Even(-0.2, 0.2, (want - 0.5) * 1.8 + 0.5 * (h - high));
    b = pow(max(b, 0.0001), 1.0 + 0.22 * Wetness) * lerp(1.0, 0.82, Wetness);
    colour = lerp(colour, b, k);
    roughness = lerp(roughness, lerp(q, max(q, 0.72), Wetness), k);
    occlusion = lerp(occlusion, o, k);
    float low = 1.0 - smoothstep(0.12, 0.50, abs(View.AtmosphereLightDirection[0].z));
    bump = lerp(bump, -float3(slope, 0.0) * ((1.0 - 0.3 * Wetness) * lerp(1.0, 0.70, low)), k);
    up = normalize(lerp(up, float3(0.0, 0.0, 1.0), 0.7 * V.Even(3.4, 2.4, beside) * V.Even(0.985, 0.998, up.z)));
}
WorldNormal = normalize(up + bump - up * dot(bump, up));
Roughness = roughness;
Occlusion = occlusion;
return max(colour, 0.0);
