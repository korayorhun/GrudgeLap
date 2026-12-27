// What a small wide-angle camera behind a windscreen makes of the finished picture (0.98, the setting LENS: DASHCAM; world/lens.py). After the tone curve, on the display's own numbers, in one pass:
// the lens (barrel, colour fringes, a soft and dark rim, the glow of a dusty glass round what burns out), the sensor (it opens up for what is dark, so that a bright sky burns out), and what its
// electronics do to every frame: noise, a noise reduction that eats faint texture, colour kept at a quarter of the picture's size, and a sharpening that draws a thin rim along every hard edge.
// Unit: one line of a camera of 1080 lines, in pixels of this picture: on a finer screen the camera stays as coarse as it is.
struct FGlpDash
{
    float3 At(float2 uv)
    {
#if POST_PROCESS_MATERIAL
        // The guard: build_scene.py, WINDSCREEN_HLSL, Behind().
        uv = ClampSceneTextureUV(ViewportUVToSceneTextureUV(clamp(uv, 0.0005, 0.9995), PPI_PostProcessInput0), PPI_PostProcessInput0);
        return Texture2DSampleLevel(PostProcessInput_0_Texture, PostProcessInput_BilinearSampler, uv, 0).rgb;
#else
        return float3(0.0, 0.0, 0.0);
#endif
    }
    float Hash(float2 p)
    {
        float3 q = frac(float3(p.xyx) * 0.1031);
        q += dot(q, q.yzx + 33.33);
        return frac((q.x + q.y) * q.z);
    }
    float Grain(float2 p)
    {
        float2 i = floor(p), f = frac(p);
        return lerp(lerp(Hash(i), Hash(i + float2(1.0, 0.0)), f.x), lerp(Hash(i + float2(0.0, 1.0)), Hash(i + float2(1.0, 1.0)), f.x), f.y) - 0.5;
    }
};
FGlpDash Dash;
#if !POST_PROCESS_MATERIAL
return Scene.rgb;
#else
float2 uv = GetViewportUV(Parameters), size = PostProcessInput_0_ViewportSize;
float unit = sqrt(size.x * size.y / (1920.0 * 1080.0));
// Barrel: a place of the picture comes from a little farther out the farther out it lies; the corners stay where they are, so nothing is asked for from beyond the picture. The game's camera is
// opened by as much as the middle is enlarged (AGlpGame::LensOpened): the middle keeps its size, and the rim shows more than the eye's picture does.
float2 v = uv * 2.0 - 1.0, half_size = size / length(size);
float r2 = dot(v * half_size, v * half_size);
float2 from = v * (1.0 + Lens.x * r2) / (1.0 + Lens.x);
float fringe = Lens.y * r2;
float2 at = from * 0.5 + 0.5, px = unit / size;
float3 mid = Dash.At(at);
float3 split = float3(Dash.At(from * (1.0 + fringe) * 0.5 + 0.5).r - mid.r, 0.0, Dash.At(from * (1.0 - fringe) * 0.5 + 0.5).b - mid.b);
float3 ring = 0.0, wide = 0.0, halo = 0.0;
[unroll] for (int i = 0; i < 4; i++)
    ring += Dash.At(at + px * 1.05 * float2((i & 1) != 0 ? 1.0 : -1.0, (i & 2) != 0 ? 1.0 : -1.0)) * 0.25;
[unroll] for (int k = 0; k < 8; k++)
{
    float2 way; sincos(6.2831853 * (k + 0.5) / 8.0, way.y, way.x);
    wide += Dash.At(at + px * 3.0 * way) / 12.0;
}
[unroll] for (int g = 0; g < 6; g++)
{
    float2 way; sincos(6.2831853 * g / 6.0, way.y, way.x);
    halo += max(Dash.At(at + px * 10.0 * way) - 0.82, 0.0) / 6.0;
}
float3 near = ring * 0.75 + mid * 0.25;
wide += near / 3.0;
const float3 LUMA = float3(0.2126, 0.7152, 0.0722);
float yn = dot(near, LUMA), yw = dot(wide, LUMA);
// Faint texture goes (Sensor.y: how faint), what stands out stays and gets its rim (Sensor.z).
float fine = dot(mid * 0.62 + ring * 0.38, LUMA) - yn;
float kept = sign(fine) * max(abs(fine) - Sensor.y, 0.0) + 0.35 * clamp(fine, -Sensor.y, Sensor.y);
float soft = Lens.z * pow(saturate(r2), 1.5);
float drawn = lerp(yn + kept + Sensor.z * (yn - yw), yw, soft);
// Colour: what is bright pales (Colour.x of it below, Colour.y above), a bright blue sky most of all (Colour.z).
float pale = smoothstep(0.66, 0.92, yn), sky = saturate(4.0 * (wide.b - wide.r)) * smoothstep(0.38, 0.62, yn);
float3 made = max(drawn + (wide - yw) * min(lerp(Colour.x, Colour.y, pale), lerp(1.0, Colour.z, sky)) + split * 0.8, 0.0);
// The sensor, in the light's own numbers. Light: how far it opens up for the dark, its noise there in levels of 255, the veil over black, how much of the noise has a colour.
made = (pow(made, 2.2) * (1.0 - Lens.w * pow(saturate(r2), 1.4)) + halo * 0.13) * Sensor.x + Light.z;
made = pow(saturate((1.0 - exp(-Light.x * made)) / (1.0 - exp(-Light.x))), 1.0 / 2.2);
made = saturate((made - 0.03) / 0.955);
made = lerp(made, made * made * (3.0 - 2.0 * made), Sensor.w);
float2 spot = uv * size / unit;
float shine = dot(made, LUMA), shade = 1.0 - shine;
float noise = Light.y / (255.0 * 0.2245) * (0.45 + 0.75 * shade * shade) * clamp(shine / 0.075, 0.25, 1.0);
made += noise * (Dash.Grain(spot / 1.25 + Seed * float2(913.0, 571.0)) + 0.6 * Dash.Grain(spot / 2.6 + Seed * float2(317.0, 749.0)));
float red = Dash.Grain(spot / 5.0 + Seed * float2(433.0, 211.0)), blue = Dash.Grain(spot / 5.0 + Seed * float2(127.0, 653.0) + 71.0);
made += noise * Light.w * 1.5 * float3(red, -0.35 * (red + blue), blue);
return lerp(Scene.rgb, saturate(made), Amount);
#endif
