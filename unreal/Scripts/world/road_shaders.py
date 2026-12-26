"""The road's look as code, once: COMMON is the mathematics (plain float and float3 arithmetic, which HLSL and OSL both read), ROAD_HLSL, SHOULDER_HLSL and
PAINT_HLSL feed it inside Unreal's Custom nodes (road_materials.py), osl_*() inside the Cycles preview. So the preview shows what the engine draws, and one
number changed here changes both. Only in the engine's code: the far road's stones, the road's age and the dust on its edges (FGlpRoad's Coarse, Aged, Dusted).

Coordinates, metres: x across the road, right positive, 0 at the centre line; s along it (UV0.y of all four meshes); d outward from the asphalt's edge (|x| - 5.5).
Heights in millimetres. Bumps are slopes along x (or d) and s: the bent normal is up - x_axis * bump.x - s_axis * bump.y.

The maps (road_maps.py, road_detail.py, road_gravel.py):
  sections       2 arrays of 6, 1024 x 8192 for 11 x 88 m: colour + loose cover; roughness, height (-24 to 8 mm), tar (0.5 +- 3 cm), paint left
  grain          2 textures for 2.35 x 2.35 m: albedo over its mean / 3 + height; slopes x and s (0.5 +- 0.5), roughness, occlusion
  stones         2 arrays of 4 (loose a, loose b, packed, soil with straw), 4 x 4 m: albedo + height; slopes, the stone's lot, occlusion
  noise          4 independent tiling noises, mean 0.5, features of an eighth of the tile and finer
"""

SECTION, HALF_WIDTH, HEAP, STONE_TILE, GRAIN_TILE = 88.0, 5.5, 2.3, 4.0, 2.35
# Across the road: the lanes' mat out to SEAM (road_maps.py), on it the white line from LINE on (road_fork.py), outside it the old road as a paved shoulder with a broken rim.
SEAM, LINE = 4.47, 4.10

COMMON = r"""
float Even(float a, float b, float t)     // smoothstep that also takes a > b
{
    float k = saturate((t - a) / (b - a));
    return k * k * (3.0 - 2.0 * k);
}
float Grey(float3 c)
{
    return c.r * 0.2126 + c.g * 0.7152 + c.b * 0.0722;
}

// Which of the six sections lies at s, mirrored or not (mu), turned round or not (mv), and the place in it (0..1). Every six
// sections all six come up, and a new round starts elsewhere, so that no two equal ones stand within 260 m of each other.
// span: how long a section lies on this path: 88 m stretched or pressed by a few per cent so that the path ends where a section ends. There every map runs out into the same
// plain profile; until 0.92 the last path stopped in mid-section, and a ruled cut lay across the road beside the car at START.
void Section(float s, float span, float seed, out float number, out float mu, out float mv, out float place)
{
    float n = floor(s / span);
    float f = s / span - n;
    n = n + 5.0 * seed + 6.0;
    float turn = floor(n / 6.0);
    number = fmod(5.0 - (n - 6.0 * turn) + 2.0 * turn, 6.0);
    mu = step(0.5, frac(n * 0.618034 + 0.13));
    mv = step(0.5, frac(n * 0.754878 + 0.41));
    place = lerp(f, 1.0 - f, mv);
}

// The aggregate's two copies: turned, sized and shifted differently.
void GrainPlace(float x, float s, float which, out float a, out float b, out float c1, out float s1, out float size)
{
    float angle = lerp(0.35, -1.12, which);
    c1 = cos(angle);
    s1 = sin(angle);
    size = lerp(2.35, 2.85, which);
    a = (c1 * x - s1 * s) / size + 0.37 * which;
    b = (s1 * x + c1 * s) / size + 0.61 * which;
}

// The gravel never repeats: along the road it lies in heaps a little over two metres long, each a cutting from one of two
// scans, turned and shifted its own way. n: the heap; a, b: where in the scan; loose: which of the two.
void Heap(float n, float side, float d, float s, out float a, out float b, out float c1, out float s1, out float loose)
{
    float m = n + side * 211.0;
    float angle = frac(m * 0.754878 + 0.2) * 6.2831853;
    c1 = cos(angle);
    s1 = sin(angle);
    float x = d - 1.3;
    float y = s - n * 2.3;
    a = (c1 * x - s1 * y) / 4.0 + frac(m * 0.569840 + 0.1);
    b = (s1 * x + c1 * y) / 4.0 + frac(m * 0.381966 + 0.7);
    loose = step(0.5, frac(m * 0.618034 + 0.35));
}

// The lower stones of one layer vanish under the higher ones of the other. want: 0 all a, 1 all b.
float Over(float want, float ha, float hb)
{
    return Even(-0.09, 0.09, (want - 0.5) * 1.5 + 0.60 * (hb - ha));
}
// The same where a pixel may be wider than the stones (foot: the metres it spans): what cannot be told apart is mixed, or patches with sharp borders would stand on the far shoulder.
float Mixed(float want, float ha, float hb, float foot)
{
    float soft = lerp(0.09, 0.75, Even(0.006, 0.040, foot));
    return Even(-soft, soft, (want - 0.5) * 1.5 + 0.60 * (hb - ha));
}

// What wheels, rain and years have made of the painted stones at one place. One tint at one strength from end to end is what gives a road away beside a photograph: paint
// wears off, dust and soil wash over it, and only here and there do the stones lie as they were tipped. The noises run from about -1 to 1: near has features of a hand's breadth to a metre, mid of two to
// three metres, far of six to eight; driving past, nothing smaller than half a metre is left of all this, so mid and far carry it.
// lane: 1 where wheels have ground the stones beside the asphalt to a paler, greyer, closed surface. gravel: stones where it is well above a half, the country's soil below. bare: the share of the
// stones that have lost their paint. damp: 1 where the ground holds water. deep: the paint's own tone, from 0, burnt orange, to 1, rust brown. d: metres from the asphalt; away: the same as the
// meadow counts them, which comes nearer to the road in one place than in another.
void Years(float d, float away, float near1, float near2, float near4, float mid1, float mid2, float mid3, float mid4, float far1, float far2, float far3, float far4,
           out float lane, out float gravel, out float bare, out float damp, out float deep)
{
    lane = Even(0.45, -0.10, d - 0.52 - 0.24 * far2 - 0.26 * mid1 - 0.10 * near2) * saturate(0.76 + 0.32 * far1 + 0.20 * mid2);
    lane = max(lane, 0.75 * Even(0.32, 0.02, d + 0.16 * near1 + 0.10 * mid2));       // the first hand's breadth is dusty everywhere, or the asphalt ends at a ruled orange line
    gravel = 1.00 - 0.30 * Even(0.7, 2.3, away) - 0.62 * Even(1.9, 4.2, away) + 0.16 * near1 + 0.32 * mid2 + 0.14 * far2;
    bare = saturate(0.06 + 0.22 * lane + 0.18 * mid3 + 0.12 * far4 + 0.10 * near4);
    damp = Even(0.35, 1.25, 0.95 * mid4 + 0.55 * far3 + 0.25 * near4) * (1.0 - 0.7 * lane);
    deep = saturate(0.5 + 0.35 * mid4 + 0.30 * far3);
}

// Colour over the stones. lot: the stone's own number, 0 to 1 (road_gravel.py): those whose lot lies below the share of bare ones show their grey rock. foot: the metres a pixel spans, for where
// it is wider than a stone the share itself is mixed. dust: how much lies here besides the lane's; tone: the brightness' drift.
// The owner wants stones painted in a dark burnt orange, never pink. A grey red is pink under a blue sky, and so is orange thinned with a neutral grey: rock and dust are therefore both a
// little yellow.
float3 Weathered(float3 c, float height, float lot, float foot, float lane, float bare, float damp, float deep, float dust, float tone)
{
    float grey = Grey(c);
    float3 face = c * lerp(float3(0.91, 0.84, 0.50), float3(0.72, 0.64, 0.44), deep);
    float soft = lerp(0.05, 0.60, Even(0.003, 0.016, foot));
    float gone = lerp(Even(-soft, soft, bare - lot), bare, Even(0.006, 0.020, foot));
    face = lerp(face, (0.55 * grey + 0.038) * float3(1.62, 1.45, 1.00), gone);
    float lies = saturate((dust + 0.48 * lane) * (1.20 - 0.55 * height));
    face = lerp(face, float3(0.195, 0.143, 0.084) * (0.62 + 4.0 * grey), lies);
    return face * (1.0 + tone) * (1.0 - damp * float3(0.40, 0.42, 0.50));
}

// The country's soil between and beside the stones, a little stained by their dust.
float3 Soil(float3 c, float d, float damp, float deep, float tone)
{
    float stain = 0.30 * Even(4.4, 1.9, d) * (1.4 - 0.8 * deep);
    return lerp(c * float3(0.95, 0.92, 0.86), Grey(c) * float3(1.18, 0.62, 0.30), stain) * (1.0 + tone) * (1.0 - damp * float3(0.32, 0.34, 0.42));
}

// The asphalt of one point from its section's maps, sharper near the eye than their pixel of 11 mm: cracks and tar are cut
// where the height and the distance to the band's edge say so, along the aggregate's own grain.
// hand: the map's colour a hand's breadth round, fist: a fist's, without the pale blots of two to five centimetres that the map's stones become close to the eye (it was
// photographed from the air): there the scan taken at the ground brings the stones. foot: the metres one pixel of the picture spans here.
void Asphalt(float3 map, float3 fist, float3 hand, float rough01, float high01, float tar01, float slopeX, float slopeS,
             float3 grain, float grainHigh, float grainX, float grainS, float grainRough, float grainOpen, float foot,
             out float3 base, out float rough, out float bumpX, out float bumpS, out float open, out float seal, out float mm)
{
    float near = 1.0 - Even(0.010, 0.030, foot);                           // the picture's pixel is then two or three of the map's; a cut let go earlier had rims as soft as breath
    // The stones' own scan reaches much farther than the cuts: from the camera behind the car (11 mm a pixel) the map's pale blots drew the road as brushed felt.
    float stones = 1.0 - Even(0.012, 0.048, foot);
    mm = -24.0 + 32.0 * high01;
    float edge = 1.0 + 500.0 * foot;                                       // half the width of a cut, mm
    float inTar = (tar01 - 0.5) * 60.0;                                    // mm inside the band
    float inCrack = (-mm - 5.0) * 1.5;                                     // mm inside the crack
    float ragged = (grainHigh - 0.5) * 7.0;
    float sealSoft = Even(-7.0, 7.0, inTar);
    float crackSoft = Even(-9.0, 9.0, inCrack);
    seal = lerp(sealSoft, Even(-edge, edge, inTar + ragged), near);
    float crack = lerp(crackSoft, Even(-edge, edge, inCrack + 0.5 * ragged), near) * (1.0 - 0.8 * seal);
    float3 tar = float3(0.060, 0.057, 0.054) + 0.35 * hand;                // two thirds of the road's tone (road_maps.py TAR): grey with dust and worn thin, not fresh and black
    float3 dark = float3(0.022, 0.019, 0.017);
    float3 body = lerp(map, fist, stones * 0.88 * (1.0 - max(sealSoft, crackSoft)));
    base = body + ((seal - sealSoft) * (tar - hand) + (crack - crackSoft * (1.0 - 0.8 * seal)) * (dark - hand)) * near;
    float bare = (1.0 - 0.45 * seal) * (1.0 - crack);
    // The scans were lit by their own sky: neither pink nor pale; photographs of the valley's roads at noon show 90 to 140 of 255, this comes to about 130.
    base = max(base, 0.010 * hand) * lerp(float3(1.0, 1.0, 1.0), grain, bare * lerp(0.58, 0.95, stones)) * float3(0.475, 0.520, 0.550);
    rough = saturate(rough01 + (grainRough - 0.5) * 0.35 * bare);
    // The map's own relief is a pixel of 11 mm wide: true at a crack's lip and along a band of tar, a coarse pudding between them once the sun is low. There the aggregate's scan
    // has the stones.
    float coarse = lerp(0.35, 1.0, max(crackSoft, 4.0 * sealSoft * (1.0 - sealSoft)));
    bumpX = slopeX * coarse + grainX * (0.12 + 0.70 * bare);
    bumpS = slopeS * coarse + grainS * (0.12 + 0.70 * bare);
    open = lerp(1.0, grainOpen, 0.7 * bare) * (1.0 - 0.75 * crack);
}

// Paint on the asphalt. across: 0..1 over the line, wide: its width in metres; left01: what the map says is left of it;
// tone: the mesh's own shade of this dash; streak, blotch: noises -1 to 1. Returns how much of the point is painted.
float Paint(float across, float wide, float left01, float tone, float yellow, float grainHigh, float streak, float blotch, float foot, out float3 colour)
{
    float rim = min(across, 1.0 - across) * wide * 1000.0;                 // mm from the line's edge
    float left = left01 + 0.10 * (tone - 0.85) - 0.55 * (grainHigh - 0.52) + 0.07 * blotch;
    left = left - 0.5 * Even(max(7.0 + 6.0 * streak, 2.0), 0.0, rim);
    left = left - (1.0 - yellow) * 0.22 * Even(max(20.0 + 22.0 * streak, 3.0), 0.0, (1.0 - across) * wide * 1000.0);    // an edge line goes from outside, where the shoulder's grit scours it
    float soft = 0.05 + 14.0 * foot;                                       // far off the wear greys a line and does not cut teeth into it
    float whole = Even(0.46 - soft, 0.46 + soft, left);
    float3 white = float3(0.640, 0.620, 0.575);
    float3 gold = float3(0.500, 0.270, 0.015);
    colour = lerp(white, gold, yellow);
    float worn = saturate(0.36 - 0.70 * (left01 - 0.72) + 0.20 * streak + 0.16 * blotch);
    float3 greyed = lerp(float3(0.345, 0.332, 0.305), float3(0.330, 0.190, 0.035), yellow);
    colour = lerp(colour, greyed, worn) * (0.80 + 0.24 * tone);
    return whole;
}

// Rain: the pores fill and darken, a sheen, mirrors where the puddles stand. porous: 1 bare stone, 0 tar or paint; track: 1 where the water lies as a closed film, 0 where the stones stand out of it
// and shade it (ROAD_HLSL takes some of the mirror's strength away there as well). The whole lane is a blurred mirror, dark at one's feet and bright towards the horizon, two to three times as bright
// under the film as on the open stone, as in photographs. The engine traces no reflection above a roughness of 0.4: with 0.41 between the tracks these alone mirrored, chalk lines on a matt road
// (0.95); one sheen for the whole road is an even pale sheet (0.92, and with 0.33 beside 0.21 again in 0.96).
// damp: the rim round a puddle, where the pores stand full but no water lies over the stones: darker than the wet road and without its sheen.
void Rain(float wetness, float puddle, float damp, float porous, float track, inout float3 base, inout float rough, inout float bumpX, inout float bumpS)
{
    base = base * lerp(1.0, lerp(0.86, 0.43 * lerp(0.74, 1.0, track), porous) * lerp(1.0, 0.76, damp), wetness);
    rough = lerp(rough, lerp(lerp(lerp(0.37, 0.17, track), 0.48, damp), 0.04, puddle), wetness);
    float left = 1.0 - wetness * lerp(lerp(0.45, 0.58, track), 1.0, puddle);
    bumpX = bumpX * left;
    bumpS = bumpS * left;
}
"""

# ---- Unreal -----------------------------------------------------------------------------------------------

# The strip's outer half and the soil beside it. The terrain's one-metre triangles come up through the strip between 1.3 and 2.1 m from the asphalt, and while each side drew its own gravel that line
# was a ruler's: coarse stones here, smooth clay there. Now both draw this, from the world's metres and the distance to the asphalt alone, and the line cannot be seen (0.96). It needs the members Stones,
# StonesSurface and Noise and COMMON's functions; the strip has them in FGlpRoad, the ground (shaders/ground.hlsl) in FGlpVerge.
OUTSIDE = r"""
    // One layer of the stones over the country without its repeat: every few strides another cutting, turned its own way, and where two meet the higher stones lie on top. at: metres, x east, y south.
    void Scan(float layer, float2 at, float2 dx, float2 dy, float step, out float4 colour, out float4 surface)
    {
        float l = step * 7.0;
        float n = floor(l);
        float f = l - n;
        float4 c[2];
        float4 t[2];
        c[0] = c[1] = 0.0;
        t[0] = t[1] = 0.0;
        [unroll] for (int i = 0; i < 2; i++)
        {
            [branch] if (i == 0 ? f < 0.80 : f > 0.20)
            {
                float k = n + i;
                float angle = frac(k * 0.754878 + 0.31) * 6.2831853;
                float c1 = cos(angle);
                float s1 = sin(angle);
                float3 uv = float3(float2(c1 * at.x - s1 * at.y, s1 * at.x + c1 * at.y) / 4.0 + frac(k * float2(0.569840, 0.381966)), layer);
                float2 gx = float2(c1 * dx.x - s1 * dx.y, s1 * dx.x + c1 * dx.y) / 4.0;
                float2 gy = float2(c1 * dy.x - s1 * dy.y, s1 * dy.x + c1 * dy.y) / 4.0;
                c[i] = Stones.SampleGrad(StonesSampler, uv, gx, gy);
                float4 r = StonesSurface.SampleGrad(StonesSurfaceSampler, uv, gx, gy);
                float2 e = r.xy * 2.0 - 1.0;
                t[i] = float4(c1 * e.x + s1 * e.y, c1 * e.y - s1 * e.x, r.zw);
            }
        }
        float w = f <= 0.20 ? 0.0 : f >= 0.80 ? 1.0 : Even(0.40, 0.60, f + 0.25 * (c[1].a - c[0].a));
        colour = lerp(c[0], c[1], w);
        surface = lerp(t[0], t[1], w);
    }

    float Foot(float2 dx, float2 dy)
    {
        return sqrt(min(dot(dx, dx), dot(dy, dy)) * 0.5 + 0.5 * abs(dx.x * dy.y - dx.y * dy.x));
    }

    // From some ten metres on a pixel is wider than a stone and the scans fade to one even tone: felt. Real gravel stays grainy there, for it lies in heaps and gaps of all sizes. The same stones read
    // four and fifteen times their size stand for those, and only there; their mean is 1 and moves no tone.
    float Clumps(float2 at, float2 dx, float2 dy, float foot)
    {
        float some = Even(0.004, 0.016, foot);
        float lot = 1.0;
        [branch] if (some > 0.0)
        {
            float2x2 turn = float2x2(0.7986, -0.6018, 0.6018, 0.7986);
            float2 q = mul(turn, at);
            float2 qx = mul(turn, dx);
            float2 qy = mul(turn, dy);
            lot = lerp(1.0, Grey(Stones.SampleGrad(StonesSampler, float3(q / 17.0, 0.0), qx / 17.0, qy / 17.0).rgb) / 0.0851, 0.55 * some)
                * lerp(1.0, Grey(Stones.SampleGrad(StonesSampler, float3(q.yx / 61.0, 1.0), qx.yx / 61.0, qy.yx / 61.0).rgb) / 0.0766, 0.45 * Even(0.010, 0.050, foot));
        }
        return lot;
    }

    // Years from its three noises. years: lane, gravel, bare, damp. tones: deep, dust, tone, and a noise of a hand's breadth to a metre by which the callers fray their borders.
    void Told(float4 near, float4 mid, float4 far, float d, float away, out float4 years, out float4 tones)
    {
        Years(d, away, near.x, near.y, near.w, mid.x, mid.y, mid.z, mid.w, far.x, far.y, far.z, far.w, years.x, years.y, years.z, years.w, tones.x);
        tones.y = 0.03 + 0.12 * near.y + 0.10 * far.x;
        tones.z = 0.12 * far.x + 0.10 * near.y + 0.10 * mid.x;
        tones.w = near.y;
    }

    // The middle noise comes round every 21 m, and a patch that comes again gives the road away: it is read askew and pulled about by the far one.
    float4 Middle(float2 at, float2 dx, float2 dy, float2 far)
    {
        float2x2 turn = float2x2(0.8, -0.6, 0.6, 0.8);
        return Noise.SampleGrad(NoiseSampler, mul(turn, at) / 21.0 + 0.35 * far, mul(turn, dx) / 21.0, mul(turn, dy) / 21.0) * 4.0 - 2.0;
    }

    // The years at a place of the country: at in metres, x east, y south, d metres from the asphalt. turns: the steps by which Scan changes its cuttings, and how near the plants come here, 0 to 1:
    // scatter.py's own formula of the place, so that soil lies under the tufts and seedlings it sets on the shoulder and the stones are closed where it leaves them bare.
    void Abroad(float2 at, float2 dx, float2 dy, float d, out float4 years, out float4 tones, out float3 turns)
    {
        float4 near = Noise.SampleGrad(NoiseSampler, at / 6.3, dx / 6.3, dy / 6.3);
        float4 far = Noise.SampleGrad(NoiseSampler, at / 47.0, dx / 47.0, dy / 47.0);
        float4 mid = Middle(at, dx, dy, far.xy);
        float4 waves = sin(float4(0.231 * at.x + 0.118 * at.y + 1.3, -0.137 * at.x + 0.262 * at.y + 4.1, 0.071 * at.x - 0.049 * at.y + 0.4, 0.43 * at.x + 0.31 * at.y + 2.2));
        float green = Even(-0.10, 1.00, dot(waves, float4(1.0, 0.8, 0.7, 0.45)));
        turns = float3(far.w * 3.0 + near.z, far.y * 3.0 + near.w, green);
        Told(near * 4.0 - 2.0, mid, far * 4.0 - 2.0, d, d + 1.4 * green - 0.5, years, tones);
    }

    // Stones and soil at that place. slope: along x and y of the world.
    void Outside(float2 at, float2 dx, float2 dy, float d, float4 years, float4 tones, float3 turns, out float3 base, out float rough, out float2 slope, out float open, out float height)
    {
        float foot = Foot(dx, dy);
        float4 c, t;
        Scan(0.0, at + float2(1.7, 0.9), dx, dy, turns.y, c, t);
        base = Weathered(c.rgb, c.a, t.z, foot, years.x, years.z, years.w, tones.x, tones.y, tones.z);
        [branch] if (years.y < 1.05)
        {
            float4 s, q;
            Scan(3.0, at, dx, dy, turns.x, s, q);
            float k = Mixed(years.y, s.a, c.a, foot);
            base = lerp(Soil(s.rgb, d + 0.5 * tones.w, years.w, tones.x, tones.z), base, k);
            t = lerp(q, t, k);
            c.a = lerp(s.a, c.a, k);
        }
        base *= Clumps(at, dx, dy, foot);
        slope = t.xy;
        rough = 0.9;
        open = t.w;
        height = c.a;
    }
"""

VERGE_HLSL = r"""struct FGlpVerge
{
    Texture2DArray Stones; SamplerState StonesSampler;
    Texture2DArray StonesSurface; SamplerState StonesSurfaceSampler;
    Texture2D Noise; SamplerState NoiseSampler;
""" + COMMON + OUTSIDE + r"""
};
"""

STRUCT_HLSL = r"""struct FGlpRoad
{
    Texture2DArray Maps; SamplerState MapsSampler;
    Texture2DArray Data; SamplerState DataSampler;
    Texture2D Grain; SamplerState GrainSampler;
    Texture2D GrainSurface; SamplerState GrainSurfaceSampler;
    Texture2DArray Stones; SamplerState StonesSampler;
    Texture2DArray StonesSurface; SamplerState StonesSurfaceSampler;
    Texture2D Noise; SamplerState NoiseSampler;
    float Seed;
    float Span;
    float PathLength;
    float4 Ends;
    float4 DecksA;
    float4 DecksB;
    float Moves;         // pixels by which the point under this one moves over the picture from one frame to the next, by the camera's own way
""" + COMMON + OUTSIDE + r"""
    // One layer of the shoulder at one point: the heap it belongs to and, near the heap's end, the next one's stones among its own.
    void Lay(float layer, float n, float f, float side, float2 at, float2 dx, float2 dy, out float4 colour, out float4 surface)
    {
        float4 c[2];
        float4 t[2];
        c[0] = c[1] = 0.0;
        t[0] = t[1] = 0.0;
        [unroll] for (int i = 0; i < 2; i++)
        {
            [branch] if (i == 0 ? f < 0.74 : f > 0.26)
            {
                float a, b, c1, s1, loose;
                Heap(n + i, side, at.x, at.y, a, b, c1, s1, loose);
                float slice = layer < 0.0 ? loose : layer;
                float2 gx = float2(c1 * dx.x - s1 * dx.y, s1 * dx.x + c1 * dx.y) / 4.0;
                float2 gy = float2(c1 * dy.x - s1 * dy.y, s1 * dy.x + c1 * dy.y) / 4.0;
                c[i] = Stones.SampleGrad(StonesSampler, float3(a, b, slice), gx, gy);
                float4 r = StonesSurface.SampleGrad(StonesSurfaceSampler, float3(a, b, slice), gx, gy);
                float2 slope = r.xy * 2.0 - 1.0;
                t[i] = float4(c1 * slope.x + s1 * slope.y, c1 * slope.y - s1 * slope.x, r.zw);
            }
        }
        float w = f <= 0.26 ? 0.0 : f >= 0.74 ? 1.0 : Even(0.44, 0.56, f + 0.22 * (c[1].a - c[0].a));
        colour = lerp(c[0], c[1], w);
        surface = lerp(t[0], t[1], w);
    }

    // The years beside the road, at d metres outside the asphalt's edge and s metres along it (at): the asphalt's broken rim knows no other place. side: 1 right, -1 left. turn: the heaps' own shift.
    void Along(float2 at, float side, float2 dx, float2 dy, out float4 years, out float4 tones, out float turn)
    {
        float4 near = Noise.SampleGrad(NoiseSampler, (at + float2(0.0, 37.0 * side)) / 7.0, dx / 7.0, dy / 7.0) * 4.0 - 2.0;
        float4 far = Noise.SampleGrad(NoiseSampler, (at + float2(0.0, 91.0 * side)) / 61.0, dx / 61.0, dy / 61.0);
        float4 mid = Middle(at + float2(0.0, 53.0 * side), dx, dy, far.xy);
        Told(near, mid, far * 4.0 - 2.0, at.x, at.x, years, tones);
        turn = 0.31 * near.z;
    }

    // The strip's own stones, in heaps along the road.
    void Gravel(float2 at, float side, float2 dx, float2 dy, float4 years, float4 tones, float turn, out float3 base, out float rough, out float2 bump, out float open, out float height)
    {
        float foot = Foot(dx, dy);
        float l = at.y / 2.3 + turn + 0.5;
        float n = floor(l);
        float f = l - n;
        float4 c, t;
        Lay(-1.0, n, f, side, at, dx, dy, c, t);
        // The packed scan, which is paler, wins everywhere above a half where the picture is too coarse for single stones (Mixed): a smooth, tan ribbon with a sharp border ran beside the asphalt.
        float packed = 0.62 * years.x;
        [branch] if (packed > 0.07)
        {
            float4 c2, t2;
            Lay(2.0, n, f, side, at, dx, dy, c2, t2);
            float k = Mixed(packed, c.a, c2.a, foot);
            c = lerp(c, c2, k);
            t = lerp(t, t2, k);
        }
        base = Weathered(c.rgb, c.a, t.z, foot, years.x, years.z, years.w, tones.x, tones.y, tones.z);
        [branch] if (years.y < lerp(0.86, 1.05, Even(0.006, 0.040, foot)))
        {
            float4 s, q;
            Lay(3.0, n, f, side, at, dx, dy, s, q);
            float k = Mixed(years.y, s.a, c.a, foot);
            base = lerp(Soil(s.rgb, at.x + 0.5 * tones.w, years.w, tones.x, tones.z), base, k);
            t = lerp(q, t, k);
            c.a = lerp(s.a, c.a, k);
        }
        base *= Clumps(at, dx, dy, foot);
        rough = 0.9;
        bump = t.xy;
        open = t.w;
        height = c.a;
    }

    // The shoulder d metres outside the asphalt's edge (negative: gravel lying on the asphalt). side: 1 right, -1 left.
    void Shoulder(float d, float s, float side, float2 dx, float2 dy, out float3 base, out float rough, out float2 bump, out float open, out float height)
    {
        float4 years, tones;
        float turn;
        Along(float2(d, s), side, dx, dy, years, tones, turn);
        Gravel(float2(d, s), side, dx, dy, years, tones, turn, base, rough, bump, open, height);
    }

    // The aggregate's scan 2^octave times as large as the stones are and drawn times as long along the road, for the far road (Road). crisp: how many times over what is finer than two pixels is
    // added; the scan's own blotches keep their strength.
    float3 Coarse(float2 at, float2 dx, float2 dy, float octave, float drawn, float pixel, float crisp)
    {
        float2x2 turn = float2x2(0.9394, -0.3429, 0.3429, 0.9394);
        float2 size = exp2(-octave) / float2(2.35, 2.35 * drawn);
        float2 uv = mul(turn, at * size) + float2(0.37, 0.61) * octave;
        float3 c = Grain.SampleGrad(GrainSampler, uv, mul(turn, dx * size), mul(turn, dy * size)).rgb;
        [branch] if (crisp > 0.01)
        {
            float broad = 2.0 * pixel * size.x;
            c += crisp * (c - Grain.SampleGrad(GrainSampler, uv, float2(broad, 0.0), float2(0.0, broad)).rgb);
        }
        return c;
    }

    // The noise in deviations from its mean, channel by channel (measured in T_Road_Noise.png).
    float4 Unit(float4 n)
    {
        return (n - float4(0.493, 0.483, 0.497, 0.506)) / float4(0.137, 0.173, 0.157, 0.185);
    }

    // The same for the strip along the tile's rim, where the means are others: Dusted reads nothing else.
    float4 AtRim(float4 n)
    {
        return (n - float4(0.378, 0.433, 0.505, 0.426)) / float4(0.084, 0.146, 0.153, 0.162);
    }

    // 1 on a bridge or a ramp, from 0 over the three metres before and after it.
    float On(float s, float2 structure)
    {
        return structure.y > structure.x ? Even(-3.0, 0.0, min(s - structure.x, structure.y - s)) : 0.0;
    }

    // What years and traffic have made of the road's tone, a factor without a tint: over the sections' maps, which come round again and are one grey on the whole. It drifts paler and darker over
    // tens of metres; the wheels' paths are dark here and hardly to be seen there, and so is the oil in the lanes' middle; in every other reach of 190 m lies a stretch from another year,
    // both lanes or one, with a sealed joint across the road. The mean stays 1. At a path's ends all of it is still, or the next path would begin with a step. which: Road's noise of 5.3 m.
    // mat: 1 on the lanes' newer asphalt, 0 on the old shoulder, which no crew has touched.
    float Aged(float x, float s, float2 dx, float2 dy, float high, float4 which, float deck, float mat)
    {
        float4 slow = Unit(Noise.SampleGrad(NoiseSampler, float2(x + 11.0 + 31.0 * Seed, s + 97.0 * Seed) / float2(45.0, 330.0), dx / float2(45.0, 330.0), dy / float2(45.0, 330.0))) * Inside(s, 45.0);
        float4 fine = Unit(Noise.SampleGrad(NoiseSampler, float2(x + 0.7, s) / float2(1.9, 11.0), dx / float2(1.9, 11.0), dy / float2(1.9, 11.0)));
        float3 off = abs(x) - float3(1.95, 3.52, 2.72) - float3(0.04, 0.04, 0.0) * slow.x;
        float3 on = exp(-off * off / float3(0.073, 0.073, 0.090));
        float tone = 1.026 * (1.0 + 0.085 * clamp(slow.z, -2.0, 2.0));
        tone *= 1.0 - (on.x + on.y) * clamp(0.09 + 0.06 * slow.y + 0.02 * fine.y, 0.0, 0.26);
        tone *= 1.0 - on.z * clamp(0.07 + 0.06 * slow.w + 0.05 * fine.z, 0.0, 0.28);
        float n = floor(s / 190.0);
        float4 lot = frac((n + 7.0 * Seed) * float4(0.754878, 0.569840, 0.381966, 0.819173) + float4(0.31, 0.77, 0.53, 0.05));
        float start = n * 190.0 + 20.0 + 60.0 * lot.x;
        float end = start + 35.0 + 70.0 * lot.y;
        float lane = lot.z < 0.40 ? 1.0 : (lot.z < 0.72 ? x : -x);
        [branch] if (frac((n + 7.0 * Seed) * 0.618034 + 0.12) < 0.62 && start > 30.0 && end < PathLength - 30.0 && lane > 0.0)
        {
            // The joint is a little askew and ragged by a stone or two.
            float inside = min(s - start, end - s) + (s - start < end - s ? 0.016 : -0.016) * x + 0.05 * (which.y - 0.43) + 0.016 * (high - 0.5);
            float soft = max(0.006, 0.7 * length(float2(dx.y, dy.y)));
            float other = lot.w < 0.62 ? 0.83 + 0.18 * lot.w : 0.98 + 0.20 * lot.w;
            tone *= lerp(1.0, other, saturate(inside / soft + 0.5) * (1.0 - deck) * mat);
            tone *= 1.0 - 0.42 * saturate((0.016 + 0.5 * soft - abs(inside)) / soft) * min(1.0, 0.032 / soft) * Even(0.30, 0.45, which.z) * (1.0 - deck) * mat;
        }
        return tone;
    }

    // How much of the shoulder's finest cinder lies on the asphalt, 0 to 1: in tongues, which are the shoulder's own running on (the same two noises, read on across the edge), over a hand's
    // breadth on the straight and up to a metre where wheels drag it in: drag, 0 to 1 for the right and the left edge, is in the mesh's colours (road_asphalt.py). In the stones' hollows first.
    // grit: the gravel in the maps round about; where the rim is eaten away the dust begins there and not at the mesh's edge.
    float Dusted(float x, float s, float2 drag, float2 dx, float2 dy, float high, float grit)
    {
        float side = x < 0.0 ? -1.0 : 1.0;
        float d = min(abs(x) - 5.5, 0.0);
        float pulled = side > 0.0 ? drag.x : drag.y;
        float2 ex = dx * float2(side, 1.0);
        float2 ey = dy * float2(side, 1.0);
        float4 near = AtRim(Noise.SampleGrad(NoiseSampler, float2(d, s + 37.0 * side) / 7.0, ex / 7.0, ey / 7.0));
        float4 far = AtRim(Noise.SampleGrad(NoiseSampler, float2(d, s + 91.0 * side) / 61.0, ex / 61.0, ey / 61.0));
        float reach = max(0.19 + 0.10 * far.x + 0.07 * near.x + 0.33 * pulled, 0.04);
        float lies = saturate(0.50 + 0.24 * far.y + 0.20 * near.y + 0.45 * pulled) * Inside(s, 5.0) * max(exp(d / reach) + 0.10 * exp(d / 0.55), 0.80 * Even(0.02, 0.45, grit));
        return Even(0.06, 0.62, lies + 0.55 * (0.5 - high) * saturate(4.0 * lies));
    }

    // The asphalt x metres right of the centre line, with the gravel lying in its broken edge. paint: what is left of a line crossing here. drag: Dusted's, negative where neither years nor dust
    // have been (the skid pad); dusty: the dust that lies here, for the line painted over it.
    void Road(float x, float s, float2 drag, float2 dx, float2 dy, out float3 base, out float rough, out float2 bump, out float open, out float porous, out float mm, out float paint, out float grainHigh, out float dusty)
    {
        float number, mu, mv, place;
        Section(s, Span, Seed, number, mu, mv, place);
        float2 turn = float2(1.0 - 2.0 * mu, 1.0 - 2.0 * mv);
        // On bridges and ramps there is no old shoulder and nothing crumbles into gravel: the lanes' own mat widens there to the kerb, on a slant from two and a half metres before the deck to half
        // a metre before it. The maps know nothing of bridges, so the half metre of them inside the joint is folded outwards there, twice.
        float deck = max(max(On(s, DecksA.xy), On(s, DecksA.zw)), max(On(s, DecksB.xy), On(s, DecksB.zw)));
        bool wide = deck > lerp(0.05, 0.92, saturate((abs(x) - 4.42) / 1.08));
        float mat = wide ? 1.0 : saturate((SEAM - abs(x)) / max(0.012, abs(dx.x) + abs(dy.x)) + 0.5);
        float across = turn.x * x;
        [branch] if (wide && abs(x) > 4.42)
        {
            float k = (abs(x) - 4.42) / 0.52;
            float other = k < 1.0 || k >= 2.0 ? -1.0 : 1.0;
            across *= (4.42 - 0.52 * (other < 0.0 ? frac(k) : 1.0 - frac(k))) / abs(x);
            turn.x *= other;
        }
        // The maps wrap along the road; across it the last column is held, or the far edge's pixels cut a dark line into this one.
        float2 uv = float2(clamp(across / 11.0 + 0.5, 0.0010, 0.9980), place);
        float2 gx = dx * turn / float2(11.0, Span);
        float2 gy = dy * turn / float2(11.0, Span);
        float4 map = Maps.SampleGrad(MapsSampler, float3(uv, number), gx, gy);
        float4 k = Data.SampleGrad(DataSampler, float3(uv, number), gx, gy);
        float foot = sqrt(min(dot(dx, dx), dot(dy, dy)) * 0.5 + 0.5 * abs(dx.x * dy.y - dx.y * dy.x));
        float2 slope = 0.0;
        float3 hand = map.rgb;
        float3 fist = map.rgb;
        float grit = map.a;                                                // how much gravel lies within a hand's breadth or two
        [branch] if (foot < 0.05)
        {
            // One texel is 10.74 mm; a step of the height's 32 mm range over it.
            float hx = Data.SampleGrad(DataSampler, float3(uv + float2(1.0 / 1024.0, 0.0), number), gx, gy).g;
            float hs = Data.SampleGrad(DataSampler, float3(uv + float2(0.0, 1.0 / 8192.0), number), gx, gy).g;
            slope = float2(hx - k.g, hs - k.g) * turn * (32.0 / 10.742);
            float4 round = Maps.SampleLevel(MapsSampler, float3(uv, number), 5.0);
            hand = round.rgb;
            grit = round.a;
            fist = Maps.SampleLevel(MapsSampler, float3(uv, number), 2.8).rgb;
        }
        float4 which = Noise.SampleGrad(NoiseSampler, float2(x, s) / 5.3, dx / 5.3, dy / 5.3);
        float4 g[2];
        float4 r[2];
        [unroll] for (int i = 0; i < 2; i++)
        {
            float a, b, c1, s1, size;
            GrainPlace(x, s, i, a, b, c1, s1, size);
            float2 hx = float2(c1 * dx.x - s1 * dx.y, s1 * dx.x + c1 * dx.y) / size;
            float2 hy = float2(c1 * dy.x - s1 * dy.y, s1 * dy.x + c1 * dy.y) / size;
            g[i] = Grain.SampleGrad(GrainSampler, float2(a, b), hx, hy);
            float4 q = GrainSurface.SampleGrad(GrainSurfaceSampler, float2(a, b), hx, hy);
            float2 e = q.xy * 2.0 - 1.0;
            r[i] = float4(c1 * e.x + s1 * e.y, c1 * e.y - s1 * e.x, q.zw);
        }
        float w = Even(0.40, 0.60, which.x + 0.25 * (g[1].a - g[0].a));
        float4 grain = lerp(g[0], g[1], w);
        float4 surface = lerp(r[0], r[1], w);
        grainHigh = grain.a;
        float seal;
        Asphalt(map.rgb, fist, hand, k.r, k.g, k.b, slope.x, slope.y, grain.rgb * 3.0, grain.a, surface.x, surface.y, surface.z, surface.w, foot,
                base, rough, bump.x, bump.y, open, seal, mm);
        // A pixel ten metres off spans a dozen stones, and their mean is one grey: from there on the road was brushed felt, where a photograph shows salt and pepper out to thirty metres. So
        // the scan is read again at the size at which its stones come out about two pixels wide; each time the distance has doubled the next larger one has taken over.
        // The breadth and the length of what the pixel covers: on a banked bend the road lies askew in the picture, and neither of the two derivatives is one of them.
        float both = dot(dx, dx) + dot(dy, dy), face = abs(dx.x * dy.y - dx.y * dy.x);
        float longer = sqrt(0.5 * (both + sqrt(max(both * both - 4.0 * face * face, 0.0))));
        float pixel = face / max(longer, 0.00001);
        [branch] if (pixel > 0.0025)
        {
            float octave = max(log2(pixel / 0.0036), 0.0);
            float next = frac(octave);
            octave -= next;
            next = next * next * (3.0 - 2.0 * next);
            // An eye that looks along the road sees each pixel drawn out many times along it, and stones drawn out three times stand for that. Looking across it, the same stones were strokes of a
            // brush on metal: there they keep their shape. Two fixed scans, for one that turned with the view would swim.
            float ahead = Even(0.9, 1.6, length(float2(dx.y, dy.y)) / max(length(float2(dx.x, dy.x)), 0.00001));
            // Once the picture moves, the upscaler averages what is a pixel wide away, and the near road was felt: its finest stones are drawn so much stronger that something is left of them.
            float crisp = STIRRED * Even(0.05, 0.60, Moves) * (1.0 - Even(0.012, 0.030, pixel));
            float3 speck = 0.0;
            [branch] if (ahead > 0.001)
            {
                speck = ahead * lerp(Coarse(float2(x, s), dx, dy, octave, 3.0, pixel, crisp), Coarse(float2(x, s), dx, dy, octave + 1.0, 3.0, pixel, crisp), next);
            }
            [branch] if (ahead < 0.999)
            {
                speck += (1.0 - ahead) * lerp(Coarse(float2(x, s), dx, dy, octave, 1.0, pixel, crisp), Coarse(float2(x, s), dx, dy, octave + 1.0, 1.0, pixel, crisp), next);
            }
            speck = speck * 3.0 - 1.0;
            // Two scans half and half have less contrast than one alone.
            speck *= SPECK * Even(0.0025, 0.007, pixel) / sqrt((next * next + (1.0 - next) * (1.0 - next)) * (ahead * ahead + (1.0 - ahead) * (1.0 - ahead)));
            // Hundreds of stones to a pixel are an even grey: at full strength the road on the next rise wore pale scales.
            speck *= lerp(1.0, 0.30, Even(0.014, 0.060, pixel));
            // Seen flat a pixel is a dozen times as long as it is broad and takes the mean of several stones; looked at more squarely it holds one, whose whole contrast makes cobbles of the road.
            speck *= clamp(sqrt(longer / (12.0 * pixel)), 0.5, 1.0);
            base *= max(1.0 + speck * (1.0 - 0.45 * seal), 0.15);
        }
        porous = 1.0 - 0.5 * seal;                                         // thin and dusty as it is, it darkens in the rain too, or the lines would stand pale on the wet road
        paint = k.a;
        dusty = 0.0;
        [branch] if (drag.x >= 0.0)
        {
            base *= Aged(x, s, dx, dy, grain.a, which, deck, mat);
            [branch] if (abs(x) > 4.1)
            {
                dusty = Dusted(x, s, drag, dx, dy, grain.a, grit) * (1.0 - deck);
                base = lerp(base, float3(0.172, 0.108, 0.058) * (0.6 + 4.3 * Grey(base)), 0.62 * dusty);
                bump *= 1.0 - 0.5 * dusty;
                open = lerp(open, 1.0, 0.4 * dusty);
            }
        }
        [branch] if (map.a > 0.35)
        {
            float3 c;
            float2 b;
            float q, o, h;
            float side = x < 0.0 ? -1.0 : 1.0;
            Shoulder(abs(x) - 5.5, s, side, dx * float2(side, 1.0), dy * float2(side, 1.0), c, q, b, o, h);
            // Single stones decide where the gravel ends: the map's cover rises over a hand's breadth outside the break, the tallest stones lie on its lowest part, and between them the
            // break's black crumbs show. There the gravel lies in the asphalt's shade; the stones that have rolled up on the asphalt lie in the light.
            float lies = Even(-0.03 - 2.0 * foot, 0.03 + 2.0 * foot, map.a - 0.72 + 0.90 * (h - 0.5));
            c *= 1.0 - 0.40 * Even(0.64, 0.72, map.a) * (1.0 - Even(0.72, 0.97, map.a));
            base = lerp(base, c, lies);
            rough = lerp(rough, q, lies);
            bump = lerp(bump, b * float2(side, 1.0), lies);
            open = lerp(open, o, lies);
            porous = lerp(porous, 1.0, lies);
            paint *= 1.0 - lies;
        }
    }

    // What the sections' maps say is left of a line at x metres from the centre line.
    float Worn(float x, float s, float2 dx, float2 dy)
    {
        float number, mu, mv, place;
        Section(s, Span, Seed, number, mu, mv, place);
        float2 turn = float2(1.0 - 2.0 * mu, 1.0 - 2.0 * mv);
        return Data.SampleGrad(DataSampler, float3(turn.x * x / 11.0 + 0.5, place, number), dx * turn / float2(11.0, Span), dy * turn / float2(11.0, Span)).a;
    }

    // Where the wheels run, x metres from the centre line: 1 in a track's middle. wide: 0.12 as the tyres' puddles know it (RoadWater.cs), 0.06 for the film one sees.
    float Track(float x, float wide)
    {
        x = abs(x);
        return saturate(exp(-(x - 1.95) * (x - 1.95) / wide) + exp(-(x - 3.55) * (x - 3.55) / wide));
    }

    // Rain on standing water: every drop sends out a ring, gone after half a second. Slopes along x and s. Two layers of cells, in each cell one drop about every 0.9 s.
    float2 Rings(float2 at, float time)
    {
        float2 slope = 0.0;
        [unroll] for (int k = 0; k < 2; k++)
        {
            float size = k == 0 ? 0.24 : 0.17;
            float2 q = at / size + 17.3 * k;
            float2 cell = floor(q);
            float turn = time / 0.9 + frac(sin(dot(cell, float2(127.1, 311.7))) * 43758.5453);
            float n = fmod(floor(turn), 512.0);
            float age = frac(turn) * 0.9;
            float2 fell = 0.28 + 0.44 * frac(sin(float2(dot(float3(cell, n), float3(269.5, 183.3, 74.7)), dot(float3(cell, n), float3(113.5, 271.9, 246.1)))) * 43758.5453);
            float2 d = (frac(q) - fell) * size;
            float r = length(d);
            float e = (r - 0.25 * age) / 0.009;
            slope += d / max(r, 0.0005) * (-e * exp(-0.5 * e * e)) * exp(-5.0 * age) * step(age, 0.5) * smoothstep(0.5 * size, 0.36 * size, r);
        }
        return slope * 0.55;
    }

    // 0 where a path ends and the next one begins, 1 from reach metres on. The puddles close there: the noises that shape them count each path's metres from its own start, and where two paths
    // met a pool was cut off with a ruler. A tyre is told how far along its path it is and not which path it is on (physics/Race/RoadWater.cs keeps the same rule): so the water draws back
    // round all four paths' lengths, on every one of them.
    float Inside(float s, float reach)
    {
        float4 away = abs(Ends - s);
        return Even(0.0, reach, min(min(s, min(away.x, away.y)), min(away.z, away.w)));
    }

    // Where water stands: in what the wheels have worn down and along the edges, where the road's crown sends it, here and there more and less; in the hollows and the open
    // cracks first, and never on the stones' tops. (A mask that came again every nine metres lay across the wet road like the rungs of a ladder.)
    // film: the water that lies in the wheel tracks between the puddles, in ragged patches, torn by stones and joints, coming and going along the road (0.93; a smooth curve over
    // the whole lap mirrored the sky as four airbrushed ribbons).
    // slope: the road's fall in metres a metre. Down a hill the water runs: no puddle stands there, only the film. physics/Race/RoadWater.cs keeps the same rule for the tyres.
    float Puddle(float2 at, float2 dx, float2 dy, float mm, float high, float slope, out float film, out float damp)
    {
        // The noises lie across the road at odd angles: along it they do not come round again.
        float2x2 one = float2x2(0.825, -0.565, 0.565, 0.825) / 67.0;
        float2x2 two = float2x2(0.454, 0.891, -0.891, 0.454) / 19.0;
        float4 wide = Noise.SampleGrad(NoiseSampler, mul(one, at), mul(one, dx), mul(one, dy));
        float4 fine = Noise.SampleGrad(NoiseSampler, mul(two, at), mul(two, dx), mul(two, dy));
        float4 streak = Noise.SampleGrad(NoiseSampler, float2((at.x + 0.043 * at.y) / 4.3 + 0.37, at.y / 41.0), float2((dx.x + 0.043 * dx.y) / 4.3, dx.y / 41.0), float2((dy.x + 0.043 * dy.y) / 4.3, dy.y / 41.0));
        // Down a hill it runs in all the tracks alike; on the level it lies in some stretches and not in others.
        float hill = Even(0.015, 0.05, slope);
        float lot = lerp(Even(0.25, 0.80, 0.52 + 1.1 * (wide.w - 0.5) + 0.9 * (streak.w - 0.5) + 0.5 * (fine.w - 0.5)), 0.62, hill);
        // Drawn out along the road by the wheels and the fall, a hand wide and some nine metres long; the stones' tops, the joints and the cracks tear it. Shorter waves, or stronger ones, move the
        // film's rim to and fro: seen flat a straight track became a zigzag, a vapour trail in the wind. It thins out and thickens instead.
        float4 flow = Noise.SampleGrad(NoiseSampler, float2(at.x / 1.3 + 0.2 * wide.z, at.y / 70.0), float2(dx.x / 1.3, dx.y / 70.0), float2(dy.x / 1.3, dy.y / 70.0));
        film = Track(at.x + 0.35 * (wide.z - 0.5) + 0.12 * (fine.y - 0.5) + 0.05 * (flow.z - 0.5), 0.06) * lot * lerp(0.62, 1.0, Even(0.28, 0.66, wide.y));
        film = max(film, 0.62 * Even(0.40, 0.75, fine.w));
        film = Even(0.05, 0.95, film + (0.20 + film) * (0.5 * (flow.x - 0.5) + 0.35 * (flow.y - 0.5)) - (0.15 + 0.6 * film) * (high - 0.5) - 0.025 * clamp(mm, -6.0, 2.0) - 0.02);
        // The tracks are the smaller part of it. An old road holds its water in long shallow reaches a stride or two wide and tens of metres long, wherever it has settled, and between them the stones
        // stand open and dark: these are what a driver sees from the seat, one after the other.
        float4 reach = Noise.SampleGrad(NoiseSampler, float2((at.x + 0.021 * at.y) / 13.0 + 0.13, at.y / 200.0), float2((dx.x + 0.021 * dx.y) / 13.0, dx.y / 200.0), float2((dy.x + 0.021 * dy.y) / 13.0, dy.y / 200.0));
        film = Even(0.15, 0.85, 0.5 + 1.3 * (reach.x - 0.493) + 0.5 * (fine.x - 0.493) + 0.5 * (streak.y - 0.483) + 0.12 * film - 0.30 * (high - 0.52) - 0.012 * clamp(mm, -6.0, 2.0));
        // Every path counts its metres from its own start. Where two of them meet the noises do not: a ruled edge lay across the wet road at the start line, the fork and the
        // merge. There the film is the same on both sides.
        film = lerp(0.45, film, Even(0.0, 14.0, min(at.y, PathLength - at.y)));
        // On the crest ahead a whole reach is a few pixels, and at full strength they drifted over it like smoke.
        film = lerp(0.5, film, 1.0 - 0.45 * Even(0.04, 0.12, min(length(dx), length(dy))));
        float x = abs(at.x);
        float rut = Track(x, 0.12);
        float field = 0.95 * (wide.x - 0.5) + 0.75 * (fine.y - 0.5) + 0.35 * (fine.z - 0.5) + 0.15 * rut + 0.20 * Even(4.3, 4.9, x) - 0.45 * Even(5.05, 5.4, x);
        // The edge runs out over a few centimetres of damp stone: cut off hard, a puddle was a piece of paper on the road (0.92).
        field = field - 0.25 - 0.012 * clamp(mm, -6.0, 2.0) - 0.06 * (high - 0.5) - 0.7 * (1.0 - Inside(at.y, 8.0));
        float level = 1.0 - Even(0.015, 0.04, slope);
        float stands = saturate(field * 18.0) * level;
        damp = saturate((field + 0.085) * 12.0) * level * (1.0 - stands);
        // Over its first foot or so the water is shallow and the stones still show in it: the mirror closes towards the middle. (Two thirds of it closed at the rim, a pool was cut out of paper.)
        return level * (0.35 * saturate(field * 18.0) + 0.65 * saturate(field * 4.0));
    }

    // The step between two pixels of the picture, in the surface's metres. At a mesh's rim the next pixel belongs to another mesh and tells of other coordinates: the maps were then
    // read metres wide, at their mean, and a grey thread ran along the gravel. No step is longer than the way between the two points themselves (0.92).
    float2 Step(float2 d, float3 way)
    {
        return d * min(1.0, 0.014 * length(way) / max(length(d), 1e-6));
    }

    // Unit vectors on the surface along the first and the second of the coordinates whose screen derivatives are dx and dy, whichever way the mesh is wound.
    void Axes(float3 relative, float3 up, float2 dx, float2 dy, out float3 first, out float3 second)
    {
        float3 px = ddx(relative);
        float3 py = ddy(relative);
        float turn = dx.x * dy.y - dx.y * dy.x;
        turn = turn < 0.0 ? -1.0 : 1.0;
        first = (px * dy.y - py * dx.y) * turn;
        second = (py * dx.x - px * dy.x) * turn;
        first -= up * dot(first, up);
        second -= up * dot(second, up);
        first *= rsqrt(max(dot(first, first), 1e-12));
        second *= rsqrt(max(dot(second, second), 1e-12));
    }
};
FGlpRoad R;
R.Maps = Maps; R.MapsSampler = MapsSampler;
R.Data = Data; R.DataSampler = DataSampler;
R.Grain = Grain; R.GrainSampler = GrainSampler;
R.GrainSurface = GrainSurface; R.GrainSurfaceSampler = GrainSurfaceSampler;
R.Stones = Stones; R.StonesSampler = StonesSampler;
R.StonesSurface = StonesSurface; R.StonesSurfaceSampler = StonesSurfaceSampler;
R.Noise = Noise; R.NoiseSampler = NoiseSampler;
R.Seed = Seed;
R.Span = Span;
R.PathLength = PathLength;
R.Ends = Ends;
R.DecksA = DecksA;
R.DecksB = DecksB;
float3 went = (View.PrevPreViewTranslationHigh - View.PreViewTranslationHigh) + (View.PrevPreViewTranslationLow - View.PreViewTranslationLow);
R.Moves = length(cross(went, Relative)) / max(dot(Relative, Relative), 1.0) * 0.5 * View.ViewSizeAndInvSize.x * View.ViewToClip[0][0];
float3 up = normalize(Up);
// The picture is drawn small and scaled up (DLSS). The engine's own texture reads take a sharper level for that; a read with derivatives of its own has to ask for it.
float sharp = View.MaterialTextureDerivativeMultiply;
"""

# CALM: what is left of the slopes when the sun stands on the horizon. There a normal map's slopes are either full in the light or turned away from it, and no stone throws light back into its
# neighbour's shade as on a real road: gold ridges and blue troughs, hammered leather, twice the contrast of the photographs (0.92). At noon nothing changes.
FINISH_HLSL = r"""
float low = 1.0 - smoothstep(0.12, 0.50, abs(View.AtmosphereLightDirection[0].z));
WorldNormal = normalize(up - (first * bump.x + second * bump.y) * Relief * lerp(1.0, CALM, low));
Roughness = saturate(rough);
Occlusion = saturate(open);
return max(base, 0.0) * Tint.rgb;"""
FINISH_ROAD, FINISH_GRAVEL = FINISH_HLSL.replace("CALM", "0.42"), FINISH_HLSL.replace("CALM", "0.70")
# SPECK: how strong the far road's stones are, 1 = the scan's own contrast. Standing still they then stand out more than in a photograph, at the speed of driving about as much.
STRUCT_HLSL = STRUCT_HLSL.replace("SPECK", "0.75").replace("STIRRED", "1.8").replace("SEAM", f"{SEAM}")

ROAD_HLSL = STRUCT_HLSL + r"""
float2 at = float2((UV.x - 0.5) * 11.0, UV.y);
float2 dx = R.Step(ddx(at), ddx(Relative)) * sharp;
float2 dy = R.Step(ddy(at), ddy(Relative)) * sharp;
float3 first, second;
R.Axes(Relative, up, dx, dy, first, second);
float3 base;
float2 bump;
float rough, open, porous, mm, paint, high, dusty;
R.Road(at.x, at.y, saturate(Vertex.rg), dx, dy, base, rough, bump, open, porous, mm, paint, high, dusty);
float film = 0.0, damp = 0.0, puddle = 0.0;
[branch] if (Wetness > 0.001)
{
    puddle = R.Puddle(at, dx, dy, mm, high, length(up.xy), film, damp);
    damp *= 1.0 - saturate(Raining);   // while it falls everything round a pool is as wet as its rim
}
rough = max(rough, 0.80);   // a low sun ran along every smoother patch and tyre mark like spilled paint
R.Rain(Wetness, puddle, damp, porous, film, base, rough, bump.x, bump.y);
// Every pixel below a roughness of 0.4 sends out a ray. Looked down on steeply, at the lower edge of a following camera's picture, water gives back a few hundredths of the sky and nothing one could
// make out in it: there only the pools keep their rays. A third of the road's pixels lie there.
rough = lerp(rough, max(rough, 0.42), R.Even(0.40, 0.48, abs(dot(normalize(Relative), up))) * (1.0 - puddle) * saturate(Wetness));
// While it rains no puddle lies still; where a ring is finer than a pixel the water only mirrors less sharply for it.
[branch] if (Raining * puddle > 0.004)
{
    float foot = sqrt(min(dot(dx, dx), dot(dy, dy)) * 0.5 + 0.5 * abs(dx.x * dy.y - dx.y * dy.x));
    float seen = 1.0 - R.Even(0.010, 0.040, foot);
    bump += R.Rings(at, View.GameTime) * (seen * puddle * saturate(Raining));
    // Gusts ruffle the water in patches of a metre or so, which mirror less of the sky than the still ones: a puddle is not one flat tone. Seen flat it leans only so far that no mirrored
    // ray dips under the horizon.
    float2 blown = at + float2(0.35, 0.60) * View.GameTime;
    float4 gust = Noise.SampleGrad(NoiseSampler, blown / 9.0, dx / 9.0, dy / 9.0);
    float2 wave = 0.30 * (gust.xy - 0.5) + 0.16 * (Noise.SampleGrad(NoiseSampler, blown / 1.1, dx / 1.1, dy / 1.1).yx - 0.5);
    bump += wave * (puddle * saturate(Raining) * min(1.0, 2.0 * abs(dot(normalize(Relative), up))));
    rough = lerp(rough, max(rough, 0.30), R.Even(0.42, 0.66, gust.z) * puddle * saturate(Raining));
    rough = lerp(rough, max(rough, 0.16), (1.0 - seen) * puddle * saturate(Raining));
}
// Dry stone hardly mirrors: with a wet road's share a low sun's sheen outshone the lines and the asphalt alike, a sheet of gold sand (0.92). Water has its own; under falling drops a pool is
// never still and does not give the whole sky back (below 0.25 the engine holds the grazing end of the mirror down).
// Where the stones stand out of the water they shade it for a flat eye: that share is taken off the mirror there.
Shine = lerp(0.10, lerp(lerp(0.15, 0.25, max(film, puddle)), 0.20, puddle * saturate(Raining)), saturate(Wetness));
""" + FINISH_ROAD

SHOULDER_HLSL = STRUCT_HLSL + r"""
float2 at = float2(UV.x * Width, UV.y);
float2 dx = R.Step(ddx(at), ddx(Relative)) * sharp;
float2 dy = R.Step(ddy(at), ddy(Relative)) * sharp;
float3 first, second;
R.Axes(Relative, up, dx, dy, first, second);
// Outwards times onwards points up on the left of the road and down on its right (Unreal's axes are left-handed).
float side = dot(cross(first, second), up) > 0.0 ? -1.0 : 1.0;
float2 place = Position.xy * 0.01;
float2 placeX = R.Step(ddx(place), ddx(Relative)) * sharp;
float2 placeY = R.Step(ddy(place), ddy(Relative)) * sharp;
float3 base = 0.0;
float2 bump = 0.0;
float rough = 0.9, open = 1.0, height = 0.5;
// The bank of the banked bend is the strip's own to its foot: read from above, the soil's pictures would run down it in streaks.
float level = R.Even(0.90, 0.975, up.z);
bool own = at.x < 1.30 || level < 1.0;
bool common = at.x > 0.10 && level > 0.0;
float4 years = 0.0, tones = 0.0;
float3 turns = 0.0;
float turn = 0.0;
[branch] if (own)
{
    R.Along(at, side, dx, dy, years, tones, turn);
}
// Two readings of the same years: they become one before either layer of stones asks for them, or each would stand beside the other with a border of its own.
[branch] if (common)
{
    float4 y, t;
    R.Abroad(place, placeX, placeY, at.x, y, t, turns);
    float k = R.Even(0.35, 1.15, at.x) * level;
    years = lerp(years, y, k);
    tones = lerp(tones, t, k);
}
[branch] if (own)
{
    R.Gravel(at, side, dx, dy, years, tones, turn, base, rough, bump, open, height);
}
[branch] if (common)
{
    float3 b;
    float2 slope;
    float q, o, h;
    R.Outside(place, placeX, placeY, at.x, years, tones, turns, b, q, slope, o, h);
    float k = own ? R.Mixed(R.Even(0.20, 0.95, at.x + 0.20 * tones.w) * level * 1.4 - 0.2, height, h, R.Foot(dx, dy)) : 1.0;
    base = lerp(base, b, k);
    rough = lerp(rough, q, k);
    bump = lerp(bump, float2(dot(slope, first.xy), dot(slope, second.xy)), k);
    open = lerp(open, o, k);
    // Strip and terrain lean apart by some five degrees where they cross, which draws the line again in light and shade: both stand more upright there.
    up = normalize(lerp(up, float3(0.0, 0.0, 1.0), 0.7 * R.Even(0.85, 1.40, at.x) * R.Even(0.985, 0.998, up.z)));
}
// Wet stones are deeper in colour, not only darker, and each mirrors another piece of the sky: from the road the shoulder keeps its burnt orange (it went grey
// and pink under a sheet of mirrored cloud).
base = pow(max(base, 0.0001), 1.0 + 0.22 * Wetness) * lerp(1.0, 0.82, Wetness);
rough = lerp(rough, max(rough, 0.72), Wetness);
bump *= 1.0 - 0.3 * Wetness;
// What the stones send back of the car's lamps (road_materials.py lamplight) ends before the terrain, which sends nothing back, comes up through the strip.
Sent = max(base, 0.0) * (1.0 - level * R.Even(0.7, 1.7, at.x));
""" + FINISH_GRAVEL

# The skid pad: the same asphalt, rolled in lanes of 8.6 m (as much as the maps have of the road's mat), a painted ring at 28.7 m, the black rings its visitors leave, and a rim that crumbles into gravel.
PAD_HLSL = STRUCT_HLSL + r"""
float2 q = Position.xy * 0.01 - Centre.xy;
float2 qx = ddx(q) * sharp;
float2 qy = ddy(q) * sharp;
float lane = floor(q.y / 8.6);
float2 at = float2((frac(q.y / 8.6) - 0.5) * 8.6, q.x + 400.0 + lane * 137.0);
float3 first = normalize(float3(0.0, 1.0, 0.0) - up * up.y);
float3 second = normalize(float3(1.0, 0.0, 0.0) - up * up.x);
float3 base;
float2 bump;
float rough, open, porous, mm, paint, high, dusty;
R.Road(at.x, at.y, float2(-1.0, -1.0), qx.yx, qy.yx, base, rough, bump, open, porous, mm, paint, high, dusty);
float foot = sqrt(min(dot(qx, qx), dot(qy, qy)) * 0.5 + 0.5 * abs(qx.x * qy.y - qx.y * qy.x));
float r = length(q);
float4 wear = Noise.SampleGrad(NoiseSampler, q / 3.1, qx / 3.1, qy / 3.1) * 4.0 - 2.0;
float4 slow = Noise.SampleGrad(NoiseSampler, q / 23.0, qx / 23.0, qy / 23.0) * 2.0 - 1.0;
// Donuts: pairs of tyre lines on circles of 5 to 22 m, each driven part of the way round, blackest where the tyre bit.
float black = 0.0;
[loop] for (int i = 0; i < 16; i++)
{
    float4 k = frac(float4(0.7548, 0.5698, 0.6180, 0.3819) * (i + 1.7) + float4(0.1, 0.4, 0.7, 0.3));
    float2 c = (k.xy * 2.0 - 1.0) * 24.0;
    float2 e = q - c;
    float radius = 5.0 + 17.0 * k.z * k.z;
    // A sliding car's circle is not round, but it has no kinks either: two slow waves on the turn.
    float turn = atan2(e.y, e.x);
    float off = length(e) + 0.35 * sin(2.0 * turn + 6.28 * k.x) + 0.20 * sin(3.0 * turn + 6.28 * k.y) - radius;
    float around = frac(turn / 6.2831853 + k.w);
    float reach = smoothstep(0.0, 0.08, around) * smoothstep(0.35 + 0.6 * k.y, 0.25 + 0.6 * k.y, around);
    // A line is as wide as the tyre's tread; where a pixel is wider than that it pales instead of widening.
    float soft = max(0.03, 1.5 * foot);
    float wide = max(0.085, 0.5 * soft);
    float2 lines = saturate((wide - abs(float2(off, off - 1.42 - 0.08 * sin(turn + 6.28 * k.z)))) / soft + 0.5) * (0.085 / wide);
    black = max(black, (lines.x + 0.8 * lines.y) * reach * (0.45 + 0.4 * k.x + 0.25 * wear.x));
}
black = saturate(black) * (0.75 + 0.5 * high);
base *= lerp(1.0, 0.30, black);
rough = lerp(rough, 0.68, 0.6 * black);
// The ring.
float3 colour;
float whole = R.Paint(saturate((r - 28.6) / 0.2), 0.2, saturate(0.62 + 0.10 * wear.y), 0.8, 0.0, high, wear.x * 0.5, wear.z * 0.5, foot, colour) * (abs(r - 28.7) < 0.1 ? 1.0 : 0.0);
base = lerp(base, colour * (1.0 - 0.5 * black), whole);
rough = lerp(rough, 0.72, whole);
// The rim.
float3 c3;
float2 b3;
float q3, o3, h3;
R.Shoulder(max(r - 48.3, -0.4) + 0.35, atan2(q.y, q.x) * 48.3 + 700.0, 1.0, float2(dot(qx, q) / max(r, 1.0), dot(qx, float2(-q.y, q.x)) / max(r, 1.0)), float2(dot(qy, q) / max(r, 1.0), dot(qy, float2(-q.y, q.x)) / max(r, 1.0)), c3, q3, b3, o3, h3);
float lies = smoothstep(0.35, 0.65, (r - 48.0) * 1.1 + 0.30 * wear.x + 0.45 * slow.z + 0.4 * (h3 - 0.5));
base = lerp(base, c3, lies);
rough = lerp(rough, q3, lies);
bump *= 1.0 - lies;
open = lerp(open, o3, lies);
float2 ground = Position.xy / 900.0;
float puddle = saturate((Puddles.SampleGrad(PuddlesSampler, ground, ddx(ground), ddy(ground)).r - 0.62 - 0.012 * clamp(mm, -6.0, 2.0) - 0.20 * (high - 0.5)) * 25.0) * (1.0 - lies);
R.Rain(Wetness, puddle, 0.0, porous * (1.0 - whole), 0.45, base, rough, bump.x, bump.y);
Shine = lerp(0.10, 0.25, saturate(Wetness));
""" + FINISH_ROAD

# The lines lie 12 mm over the road: what is drawn on them is looked up where the eye's ray meets the asphalt, so that a crack runs on under the paint.
PAINT_HLSL = STRUCT_HLSL + r"""
float2 local = float2(UV.x, UV.y);
float3 first, second;
R.Axes(Relative, up, ddx(local), ddy(local), first, second);
// The centre line's u runs to the right, an edge line's outwards. On which side of the road it runs is in the points' green (road_asphalt.py): worked out from the picture's derivatives it came out
// wrong here and there on the strip's last pixel, where the next one belongs to the asphalt, and the wear was read off the road's other edge: bright threads along a worn line.
float side = Edge > 0.5 && Vertex.g < 0.5 * Vertex.r ? -1.0 : 1.0;
float x = Edge > 0.5 ? side * (LINE + 0.15 * UV.x) : (UV.x - 0.5) * 0.16;
float2 at = float2(x, UV.y);
float3 lateral = first * side;
float3 eye = normalize(Relative);
float down = max(-dot(eye, up), 0.03);
at += float2(dot(eye, lateral), dot(eye, second)) * (min(0.012 / down, 0.15));
float2 dx = R.Step(ddx(at), ddx(Relative)) * sharp;
float2 dy = R.Step(ddy(at), ddy(Relative)) * sharp;
// What one pixel spans, from the distance alone and not from the neighbours, for the same reason: foot as Road works it out, reach along the longer way.
float pixel = length(Relative) * 0.02 / (View.ViewSizeAndInvSize.x * View.ViewToClip[0][0]) * sharp;
float foot = pixel * sqrt(0.5 + 0.5 / down);
float reach = 1.5 * pixel / down;
dx *= min(1.0, reach / max(length(dx), 1e-6));
dy *= min(1.0, reach / max(length(dy), 1e-6));
float3 base;
float2 bump;
float rough, open, porous, mm, paint, high, dusty;
R.Road(at.x, at.y, Edge > 0.5 ? saturate(Vertex.bb) : float2(0.0, 0.0), dx, dy, base, rough, bump, open, porous, mm, paint, high, dusty);
// The map's line is as wide as the mesh's, so at its rims the map already tells of the bare asphalt beside it (nothing worn there): both rims of a worn line stood as thin
// dotted threads. The wear is read two centimetres and a half inside them.
paint = R.Worn(Edge > 0.5 ? side * clamp(abs(at.x), LINE + 0.025, LINE + 0.125) : clamp(at.x, -0.055, 0.055), at.y, dx, dy);
float4 wear = Noise.SampleGrad(NoiseSampler, at / float2(0.5, 3.0), dx / float2(0.5, 3.0), dy / float2(0.5, 3.0)) * 4.0 - 2.0;
float3 colour;
float tone = max(Vertex.r, Vertex.g) / 0.87;
float whole = R.Paint(UV.x, Edge > 0.5 ? 0.15 : 0.16, paint, tone, 1.0 - Edge, high, wear.x, wear.y, foot, colour);
base = lerp(base, lerp(colour, float3(0.215, 0.135, 0.072), 0.62 * dusty), whole);
rough = lerp(max(rough, 0.80), 0.76, whole);
bump *= lerp(1.0, 0.55, whole);
open = lerp(open, 1.0, 0.6 * whole);
porous *= 1.0 - whole;
Whole = whole;
// The water stands on the paint as it does on the road round it.
float film = 0.0, damp = 0.0, puddle = 0.0;
[branch] if (Wetness > 0.001)
{
    puddle = R.Puddle(at, dx, dy, mm, high, length(up.xy), film, damp);
    damp *= 1.0 - saturate(Raining);
}
R.Rain(Wetness, puddle, damp, porous, film, base, rough, bump.x, bump.y);
first = lateral;
""".replace("LINE", f"{LINE:.2f}") + FINISH_ROAD

# ---- Cycles (OSL) -----------------------------------------------------------------------------------------

OSL_HEAD = """#include "stdosl.h"
#define float3 color
#define lerp(a, b, t) mix(a, b, t)
#define saturate(x) clamp(x, 0.0, 1.0)
#define frac(x) ((x) - floor(x))
#define out output
#define inout output
""" + COMMON

# Cycles' OSL cannot read pictures on the graphics card; its Image Texture nodes can. So one script says where to read (…_places), the nodes read, and a
# second script does the rest (…_look). Blender's pictures count v upwards from the bottom row.
OSL_PLACES = OSL_HEAD + r"""
// Kind: 0 road, 1 shoulder, 2 centre line, 3 edge line. T: the mesh's UV0; Side: 1 right, -1 left.
shader road_places(point T = 0, float Kind = 0, float Side = 1, float Wide = 2.6, point Cam = 0, vector Lateral = vector(1, 0, 0), vector Onward = vector(0, 1, 0), float Seed = 0,
    output point Map = 0, output point MapX = 0, output point MapS = 0, output point G0 = 0, output point G1 = 0, output point Mix = 0,
    output point Near = 0, output point Far = 0, output point Wear = 0, output float X = 0, output float S = 0)
{
    X = (T[0] - 0.5) * 11.0;
    S = T[1];
    if (Kind == 1.0) X = Side * (5.5 + T[0] * Wide);
    if (Kind == 2.0) X = (T[0] - 0.5) * 0.16;
    if (Kind == 3.0) X = Side * (4.10 + 0.15 * T[0]);
    if (Kind >= 2.0)
    {
        vector eye = normalize(P - Cam);
        float reach = min(0.012 / max(-dot(eye, N), 0.03), 0.15);
        X = X + dot(eye, Lateral) * reach;
        S = S + dot(eye, Onward) * reach;
    }
    float d = abs(X) - 5.5;
    float side = X < 0.0 ? -1.0 : 1.0;
    float number, mu, mv, place;
    Section(S, 88.0, Seed, number, mu, mv, place);
    float across = clamp((1.0 - 2.0 * mu) * X / 11.0 + 0.5, 0.0005, 0.9995);
    Map = point((number + across) / 6.0, 1.0 - clamp(place, 0.0001, 0.9999), 0.0);
    MapX = Map + vector(1.0 / 6144.0, 0.0, 0.0);
    MapS = Map - vector(0.0, 1.0 / 8192.0, 0.0);
    float a, b, c1, s1, size;
    GrainPlace(X, S, 0.0, a, b, c1, s1, size);
    G0 = point(a, -b, 0.0);
    GrainPlace(X, S, 1.0, a, b, c1, s1, size);
    G1 = point(a, -b, 0.0);
    Mix = point(X / 5.3, -S / 5.3, 0.0);
    Near = point(d / 7.0, -(S + 37.0 * side) / 7.0, 0.0);
    Far = point(d / 61.0, -(S + 91.0 * side) / 61.0, 0.0);
    Wear = point(X / 0.5, -S / 3.0, 0.0);
}
"""

OSL_HEAPS = OSL_HEAD + r"""
point Atlas(float a, float b, float slice)
{
    float col = fmod(slice, 2.0);
    float row = floor(slice / 2.0);
    float fa = clamp(frac(a), 0.0002, 0.9998);
    float fb = clamp(frac(b), 0.0002, 0.9998);
    return point((col + fa) / 2.0, 1.0 - (row + fb) / 2.0, 0.0);
}
shader road_heaps(float X = 0, float S = 0, color Near = 0.5,
    output point L0 = 0, output point L1 = 0, output point P0 = 0, output point P1 = 0, output point E0 = 0, output point E1 = 0)
{
    float d = abs(X) - 5.5;
    float side = X < 0.0 ? -1.0 : 1.0;
    float n = floor(S / 2.3 + 0.62 * (Near[2] * 2.0 - 1.0) + 0.5);
    float a, b, c1, s1, loose;
    Heap(n, side, d, S, a, b, c1, s1, loose);
    L0 = Atlas(a, b, loose); P0 = Atlas(a, b, 2.0); E0 = Atlas(a, b, 3.0);
    Heap(n + 1.0, side, d, S, a, b, c1, s1, loose);
    L1 = Atlas(a, b, loose); P1 = Atlas(a, b, 2.0); E1 = Atlas(a, b, 3.0);
}
"""

OSL_LOOK = OSL_HEAD + r"""
void Turned(color t, float c1, float s1, output float x, output float s)
{
    float a = t[0] * 2.0 - 1.0;
    float b = t[1] * 2.0 - 1.0;
    x = c1 * a + s1 * b;
    s = c1 * b - s1 * a;
}

// Two heaps of one layer, blended as Lay does.
void Blend(float n, float f, float side, float d, float s, color c0, float h0, color t0, float o0, color c1, float h1, color t1, float o1,
    output color c, output float h, output float x, output float y, output float rough, output float open)
{
    float a, b, ca, sa, loose;
    float x0, y0, x1, y1;
    Heap(n, side, d, s, a, b, ca, sa, loose);
    Turned(t0, ca, sa, x0, y0);
    Heap(n + 1.0, side, d, s, a, b, ca, sa, loose);
    Turned(t1, ca, sa, x1, y1);
    float w = f <= 0.26 ? 0.0 : (f >= 0.74 ? 1.0 : Even(0.44, 0.56, f + 0.22 * (h1 - h0)));
    c = lerp(c0, c1, w); h = lerp(h0, h1, w); x = lerp(x0, x1, w); y = lerp(y0, y1, w);
    rough = lerp(t0[2], t1[2], w); open = lerp(o0, o1, w);
}

shader road_look(point T = 0, float Kind = 0, float X = 0, float S = 0, float Seed = 0, float Pixel = 0.001, point Cam = 0, float Wetness = 0, float Relief = 1, float Puddle = 0,
    vector Lateral = vector(1, 0, 0), vector Onward = vector(0, 1, 0), color Vertex = 1, color Tint = 1,
    color MapC = 0, float MapA = 0, color HandC = 0, color DataC = 0, float DataA = 0, color DataX = 0, color DataS = 0,
    color G0C = 0, float G0A = 0, color G0T = 0, float G0O = 1, color G1C = 0, float G1A = 0, color G1T = 0, float G1O = 1,
    color MixC = 0.5, color NearC = 0.5, color FarC = 0.5, color WearC = 0.5,
    color L0C = 0, float L0A = 0, color L0T = 0, float L0O = 1, color L1C = 0, float L1A = 0, color L1T = 0, float L1O = 1,
    color P0C = 0, float P0A = 0, color P0T = 0, float P0O = 1, color P1C = 0, float P1A = 0, color P1T = 0, float P1O = 1,
    color E0C = 0, float E0A = 0, color E0T = 0, float E0O = 1, color E1C = 0, float E1A = 0, color E1T = 0, float E1O = 1,
    output color Base = 0, output float Roughness = 1, output normal Bent = N, output float Open = 1)
{
    float side = X < 0.0 ? -1.0 : 1.0;
    float d = abs(X) - 5.5;
    float foot = distance(P, Cam) * Pixel * sqrt(0.5 + 0.5 / max(dot(normalize(Cam - P), N), 0.02));    // as the HLSL works it out
    // the shoulder
    float n1 = (NearC[0] * 2.0 - 1.0) * 2.0;
    float n2 = (NearC[1] * 2.0 - 1.0) * 2.0;
    float f1 = (FarC[0] * 2.0 - 1.0) * 2.0;
    float f2 = (FarC[1] * 2.0 - 1.0) * 2.0;
    float f3 = (FarC[2] * 2.0 - 1.0) * 2.0;
    float lane, gravel, bare, damp, deep;
    Years(d, d, n1, n2, 0.0, 0.7 * f1, 0.7 * f2, n1, f3, f1, f2, f3, 0.0, lane, gravel, bare, damp, deep);          // three noises are what this preview reads: the patches of two metres are the far one's here
    float packed = 0.62 * lane;
    float l = S / 2.3 + 0.62 * (NearC[2] * 2.0 - 1.0) + 0.5;
    float n = floor(l);
    float f = l - n;
    color c; float h; float bx; float bs; float q; float o;
    Blend(n, f, side, d, S, L0C, L0A, L0T, L0O, L1C, L1A, L1T, L1O, c, h, bx, bs, q, o);
    color c2; float h2; float x2; float s2; float q2; float o2;
    Blend(n, f, side, d, S, P0C, P0A, P0T, P0O, P1C, P1A, P1T, P1O, c2, h2, x2, s2, q2, o2);
    float k = packed >= 0.93 ? 1.0 : (packed <= 0.07 ? 0.0 : Over(packed, h, h2));
    c = lerp(c, c2, k); h = lerp(h, h2, k); bx = lerp(bx, x2, k); bs = lerp(bs, s2, k); q = lerp(q, q2, k); o = lerp(o, o2, k);
    Blend(n, f, side, d, S, E0C, E0A, E0T, E0O, E1C, E1A, E1T, E1O, c2, h2, x2, s2, q2, o2);
    k = Over(gravel, h2, h);
    float tone = 0.12 * f1 + 0.10 * n2;
    c = lerp(Soil(c2, d + 0.5 * n2, damp, deep, tone), Weathered(c, h, q, foot, lane, bare, damp, deep, 0.03 + 0.12 * n2 + 0.10 * f1, tone), k);
    h = lerp(h2, h, k); bx = lerp(x2, bx, k); bs = lerp(s2, bs, k); o = lerp(o2, o, k);
    q = 0.9;
    color base = c; float rough = q; float bumpX = bx * side; float bumpS = bs; float open = o; float porous = 1.0; float mm = 0.0; float paint = 0.0; float high = 0.5;
    if (Kind != 1.0)
    {
        float number, mu, mv, place;
        Section(S, 88.0, Seed, number, mu, mv, place);
        float tx = 1.0 - 2.0 * mu;
        float ts = 1.0 - 2.0 * mv;
        float slopeX = (DataX[1] - DataC[1]) * tx * (32.0 / 10.742);
        float slopeS = (DataS[1] - DataC[1]) * ts * (32.0 / 10.742);
        float a, b, ca, sa, size, x0, y0, x1, y1;
        GrainPlace(X, S, 0.0, a, b, ca, sa, size);
        Turned(G0T, ca, sa, x0, y0);
        GrainPlace(X, S, 1.0, a, b, ca, sa, size);
        Turned(G1T, ca, sa, x1, y1);
        float w = Even(0.40, 0.60, MixC[0] + 0.25 * (G1A - G0A));
        high = lerp(G0A, G1A, w);
        float seal;
        Asphalt(MapC, MapC, HandC, DataC[0], DataC[1], DataC[2], slopeX, slopeS, lerp(G0C, G1C, w) * 3.0, high, lerp(x0, x1, w), lerp(y0, y1, w), lerp(G0T[2], G1T[2], w), lerp(G0O, G1O, w), foot,
                base, rough, bumpX, bumpS, open, seal, mm);
        porous = 1.0 - 0.9 * seal;
        paint = DataA;
        float lies = MapA > 0.35 ? Even(-0.03 - 2.0 * foot, 0.03 + 2.0 * foot, MapA - 0.72 + 0.90 * (h - 0.5)) : 0.0;
        c = c * (1.0 - 0.40 * Even(0.64, 0.72, MapA) * (1.0 - Even(0.72, 0.97, MapA)));
        base = lerp(base, c, lies); rough = lerp(rough, q, lies); bumpX = lerp(bumpX, bx * side, lies); bumpS = lerp(bumpS, bs, lies); open = lerp(open, o, lies);
        porous = lerp(porous, 1.0, lies);
        paint = paint * (1.0 - lies);
        if (Kind >= 2.0)
        {
            color line_colour;
            float edge_line = Kind == 3.0 ? 1.0 : 0.0;
            float tone = max(Vertex[0], Vertex[1]) / 0.87;
            float whole = Paint(T[0], edge_line > 0.5 ? 0.15 : 0.16, paint, tone, 1.0 - edge_line, high, WearC[0] * 4.0 - 2.0, WearC[1] * 4.0 - 2.0, foot, line_colour);
            base = lerp(base, line_colour, whole);
            rough = lerp(rough, 0.72, whole);
            bumpX = bumpX * lerp(1.0, 0.55, whole);
            bumpS = bumpS * lerp(1.0, 0.55, whole);
            open = lerp(open, 1.0, 0.6 * whole);
            porous = porous * (1.0 - whole);
        }
    }
    Rain(Kind == 1.0 ? Wetness * 0.8 : Wetness, Kind == 1.0 ? 0.0 : Puddle, 0.0, porous, 0.0, base, rough, bumpX, bumpS);
    Base = max(base, color(0.0)) * Tint;
    Roughness = saturate(rough);
    Open = saturate(open);
    vector L = normalize(Lateral - N * dot(Lateral, N));
    vector O = normalize(Onward - N * dot(Onward, N));
    Bent = normalize(N - (L * bumpX + O * bumpS) * Relief);
}
"""
