"""The crash scene and the damage in the level (T5, T6): the sheets of fire, smoke, dust and steam (crash_fluid.py, crash_sheets.py), the paint that shows what it took, the
windscreen's web of cracks, splinters and sparks, and every car's crash file (crash_prepare.py), which the game (GlpCrash, GlpDamage) finds by the tag this step puts on the car.

The meshes hang on no actor of the level: the game loads the crash file of the car that is driven, by the names in the tag GLP.Crash=<folder>|<mesh>,<mesh>,...
"""
import json
import os

import unreal

import cars
import heavy
import stale
import ue
from ue import SAMPLER, SOURCES, eal, log, mel, scene

FOLDER = os.path.join(SOURCES, "Crash")
SHEETS = ("burst", "engine", "puff", "dirt", "steam")

SHEET_HLSL = """// One moment of a simulated fire, smoke or dust (crash_fluid.py), between two of its pictures.
float n = max(Pictures, 1.0);
float first = floor(Frame.x), f = Frame.x - first;
float second = fmod(first + 1.0, n);
const float cell = 0.125;
// The window a picture was taken through grows with what it shows (crash_sheets.py, NARROW), from the middle of the lower edge.
float2 from_foot = float2(Frame.y > 0.0 ? UV.x - 0.5 : 0.5 - UV.x, 1.0 - UV.y);
float r0 = lerp(Narrow, 1.0, pow(saturate(first / max(n - 1.0, 1.0)), 0.85)), r1 = lerp(Narrow, 1.0, pow(saturate(second / max(n - 1.0, 1.0)), 0.85));
float2 v0 = float2(0.5, 1.0) + float2(from_foot.x, -from_foot.y) / r0, v1 = float2(0.5, 1.0) + float2(from_foot.x, -from_foot.y) / r1;
float in0 = all(abs(v0 - 0.5) < 0.5), in1 = all(abs(v1 - 0.5) < 0.5);
float2 dx = ddx(UV) * cell / r0, dy = ddy(UV) * cell / r0;
float2 at0 = float2(fmod(first, 8.0), floor(first * cell)) * cell, at1 = float2(fmod(second, 8.0), floor(second * cell)) * cell;
// How the gas moved across the picture, metres a second, as a share of the picture between two of them: each picture is carried towards the moment and the two are mixed.
float4 c0 = Texture2DSampleGrad(Turn, TurnSampler, at0 + clamp(v0, 0.006, 0.994) * cell, dx, dy), c1 = Texture2DSampleGrad(Turn, TurnSampler, at1 + clamp(v1, 0.006, 0.994) * cell, dx, dy);
float2 way0 = (c0.xy * 2.0 - 1.004) * Motion / float2(Wide, -Tall) / Rate / r0, way1 = (c1.xy * 2.0 - 1.004) * Motion / float2(Wide, -Tall) / Rate / r1;
// A flame has tongues finer than the simulation's cells; without them the ball before the driver's eyes was wax. A square of noise (crash_sheets.py, flames) goes along with the gas, two copies
// of it in turn, each for a fifth of a second: in the long run the flow would pull it to threads. Fine: the card's width and height in metres, and how much of the noise shows.
// Frame.y: by its sign whether the picture is mirrored, by its size how much of the cloud has come, or is left.
float tongues = 1.0, torn = 0.5, uneven = 0.5, thick = min(abs(Frame.y), 1.0);
float2 bend = 0.0;
if (Fine.z > 0.0)
{
	float lives = max(round(n / Rate * 5.0), 1.0), life = Frame.x / n * lives;
	float2 age = float2(frac(life), frac(life + 0.5)) - 0.5, which = fmod(floor(float2(life, life + 0.5)), lives);
	float other = abs(age.x) * 2.0;
	const float2 grain = float2(0.988, -0.618);      // once in 1.28 m, drawn out upwards
	float2 metres = from_foot * Fine.xy, flow = (c0.xy * 2.0 - 1.004) * Motion * Fine.y / Tall * n / Rate / lives;
	float2 px = ddx(metres) * grain, py = ddy(metres) * grain, start = Begins * float2(3.71, 5.23);
	float3 w0 = Texture2DSampleGrad(Flames, FlamesSampler, (metres - flow * age.x) * grain + start + which.x * float2(0.39, 0.61), px, py).rgb;
	float3 w1 = Texture2DSampleGrad(Flames, FlamesSampler, (metres - flow * age.y) * grain + start + which.y * float2(0.39, 0.61) + 0.37, px, py).rgb;
	float3 wisp = lerp(w0, w1, other);
	float bright = saturate(0.5 + (wisp.b - 0.5) / length(float2(other, 1.0 - other)));      // two noises mixed are greyer than one
	torn = bright;
	uneven = saturate(0.5 + 1.5 * (wisp.r - 0.5) + 0.15 * (wisp.b - 0.5));
	tongues = pow(0.08 + 2.6 * pow(bright, 1.7), Fine.z);
	bend = (wisp.rg - 0.5) * float2(0.096, -0.096) / Fine.xy;
}
float2 u0 = clamp(v0 + bend / r0 - way0 * f, 0.004, 0.996), u1 = clamp(v1 + bend / r1 + way1 * (1.0 - f), 0.004, 0.996);
float4 a0 = Texture2DSampleGrad(Seen, SeenSampler, at0 + u0 * cell, dx, dy), a1 = Texture2DSampleGrad(Seen, SeenSampler, at1 + u1 * cell, dx, dy);
float4 b = lerp(Texture2DSampleGrad(Lit, LitSampler, at0 + u0 * cell, dx, dy), Texture2DSampleGrad(Lit, LitSampler, at1 + u1 * cell, dx, dy), f);
float2 c = lerp(Texture2DSampleGrad(Turn, TurnSampler, at0 + u0 * cell, dx, dy).zw, Texture2DSampleGrad(Turn, TurnSampler, at1 + u1 * cell, dx, dy).zw, f);
a0.rg *= in0;
a1.rg *= in1;
float cover = lerp(a0.r, a1.r, f);
// The black body's light, red as it is stored, green by its ratio, blue as such a body's follows from that.
float2 red = float2(a0.g, a1.g);
red *= red;
red *= red * Glow;
float2 ratio = float2(a0.b, a1.b) * 0.5;
float3 glow = lerp(red.x * float3(1.0, ratio.x, saturate(ratio.x - 0.16) * 0.42), red.y * float3(1.0, ratio.y, saturate(ratio.y - 0.16) * 0.42), f) * Heat * tongues * thick;
// The sun's share by the side it comes from, the sky's and the land's from all of them. b: from the right, left, above, below; c: from behind, from the eye's side.
float3 s = Towards * Towards;
float sun = (Towards.x > 0.0 ? b.x : b.y) * s.x + (Towards.y > 0.0 ? b.z : b.w) * s.y + (Towards.z > 0.0 ? c.y : c.x) * s.z;
float around = (b.x + b.y + c.x + c.y) * 0.5;
float3 light = Sun.rgb * 0.53 * sun + (Sky.rgb * (b.z + around) + Ground.rgb * (b.w + around)) * 0.177;
light += Fire.rgb * Flame * (b.w * 0.55 + around * 0.22);
light *= Light * Tint;
// A fire that comes or goes grows thicker or thinner: a whole shape dimmed evenly was a pane of blue glass. It goes unevenly, by the noise's broad part (its fine one left black lace in the air),
// and its soot has ragged rims. Where that is thin it is grey-brown before the sky, which without light of its own it only made a darker blue. Dust, steam and the many thin puffs of smoke dim
// evenly: thinned like this a puff of dust stood solid to its last moment.
float left = cover * thick;
if (Fine.z > 0.0)
{
	left = 1.0 - pow(1.0 - 0.985 * cover, thick * pow(2.0 * uneven + 0.04, 0.8 * (1.0 - thick)));
	// Its rim is cut by the noise. While the cloud is young its simulated edge falls from full to nothing over a cell or two, and a step on top of that was a jigsaw piece laid on the sky: there the
	// step is a long slope, and the pale rim, which is for old smoke, stays out.
	float young = Narrow < 0.99 ? (1.0 - smoothstep(0.5, 1.3, Frame.x / Rate - Begins)) * thick : 0.0;      // the ball's picture grows (Narrow), the engine's fire goes round and round
	left *= saturate((left - (0.05 + 0.22 * (1.0 - torn)) * thick * (1.0 - 0.6 * young)) / lerp(0.30, 0.85, young));
	light += (Sky.rgb * 0.5 + Sun.rgb * 0.15) * float3(1.0, 0.9, 0.76) * cover * (1.0 - left) * (1.0 - 0.85 * young);
}
light *= left / max(cover, 0.02);
// Soft where it meets the ground or the car, and gone before it touches the eye.
float whole = Alpha * saturate((Behind - Depth) / Soft) * saturate((Depth - 45.0) / (90.0 - 45.0 * Fine.z));
// The flames' foot runs out raggedly: the picture's lower border was a ruler laid on the bonnet.
whole *= Fine.z > 0.0 ? smoothstep(0.0, 0.08, from_foot.y - 0.07 * (1.0 - torn)) : 1.0;
Cover = saturate(left * whole);
// Film before a flame: it gives way first (by night the light is a thousand times too strong), then its layers fill up one after the other, the red one first: that is why a flame's middle is
// yellow on a photograph and its edges red, where the engine's own curve would bleach both to peach. Each layer sees a little of its neighbour's light, more of it in a picture taken by the sun
// (Sun is next to nothing at night): there a petrol fire is yellow-orange, its green four tenths of its red. Sun.a: the picture's white.
// A flame thinner than the daylight behind it is not seen at all: without that step every rim laid a violet veil over the blue sky and a pink one over the clouds.
float3 seen = glow / Sun.a;
float most = max(seen.r, max(seen.g, seen.b)), faint = most * most;
seen *= faint / (faint + 0.05);
most = max(seen.r, max(seen.g, seen.b));
// Where the finer flames are drawn the film is harder: dark between the tongues, bright in them.
seen *= pow(max(most, 1e-4), 0.3 * Fine.z);
most = max(seen.r, max(seen.g, seen.b));
seen *= most > 1e-3 ? log(1.0 + most) / most : 1.0;
seen = float3(seen.r, seen.g + (0.02 + 0.09 * saturate(Sun.r / Sun.a)) * seen.r, seen.b + 0.05 * seen.g);
glow = 1.3 * Sun.a * (1.0 - exp(-seen / 1.3));
// Hot soot shines, it is not lit: with the sun and the sky on it as well the petrol's orange was salmon by day. The dark places between the tongues keep that light, or they are a leopard's spots.
light *= Fine.z > 0.0 ? 1.0 - 0.92 * saturate(3.5 * most) : 1.0;
return (light + glow) * whole;"""

HURT_HLSL = """// What a blow leaves of the paint (GlpDamage writes the car's vertex colours: red how sharply the sheet is creased, green whether something scraped it, blue soot, alpha how far the
// sheet is strained): scuffed clear coat, then primer in chips along the creases, then the bare steel in scores along the way the car went.
float3 n = normalize(Normal);
float3 w = n * n;
w *= w;
w *= w;
w /= w.x + w.y + w.z;
float3 p = Local / 60.0;
float2 a = float2(p.y, -p.z), b = float2(p.x, -p.z), c = float2(p.y, p.x);
float4 t = float4(0.5, 0.5, 0.502, 0.502);
#if !RAYHITGROUPSHADER
float2 ax = ddx(a), ay = ddy(a), bx = ddx(b), by = ddy(b), cx = ddx(c), cy = ddy(c);
t = w.x * Hurt.SampleGrad(HurtSampler, a, ax, ay) + w.y * Hurt.SampleGrad(HurtSampler, b, bx, by) + w.z * Hurt.SampleGrad(HurtSampler, c, cx, cy);
// The dents of a strained sheet are broad, planes as wide as a hand is long that go on mirroring calmly: from the same picture at 0.38 of its scale, a tile of 160 cm. On the chips' own tile of 60 a wing
// was wrapped in cling film (0.98). The folds between the planes are the mesh's own.
const float wide = 0.38;
t.ba = (w.x * Hurt.SampleGrad(HurtSampler, a * wide, ax * wide, ay * wide) + w.y * Hurt.SampleGrad(HurtSampler, b * wide, bx * wide, by * wide) + w.z * Hurt.SampleGrad(HurtSampler, c * wide, cx * wide, cy * wide)).ba;
#endif
float out_ = 1.0 - Lined;
float crease = Took.r * out_, contact = Took.g * out_, soot = saturate(Took.b * 1.15 - 0.12 * t.g) * out_, strain = saturate(TookA) * out_;
float scuffed = smoothstep(0.0, 0.25, contact * 1.35 - t.r);
// Along a fold the paint holds, but for a chip here and there: with more of it every ridge carried a dashed white line.
float chipped = smoothstep(0.0, 0.05, max(contact * 1.05, crease * 0.55) - 0.34 - 0.60 * t.g);
float bare = smoothstep(0.0, 0.05, max(contact * 1.08, crease * 0.48) - 0.40 - 0.66 * t.r);
float2 bend = (t.ba * 2.0 - 1.004) * 0.12 * max(strain, contact);
Slope = w.x * float3(0.0, bend.x, -bend.y) + w.y * float3(bend.x, 0.0, -bend.y) + w.z * float3(bend.y, bend.x, 0.0);
float3 colour = lerp(Colour, Colour * 0.82 + 0.05, scuffed * 0.7);
colour = lerp(colour, float3(0.235, 0.228, 0.215), chipped);
colour = lerp(colour, float3(0.47, 0.455, 0.43) * (0.75 + 0.4 * t.r), bare);
Metallic = lerp(lerp(Metal, 0.0, chipped), 0.92, bare);
Roughness = lerp(lerp(lerp(Rough, 0.58, scuffed), 0.72, chipped), 0.34 + 0.22 * t.g, bare);
Specular = lerp(Shine, 0.4, max(chipped, bare));
float left = (1.0 - chipped) * (1.0 - bare);
Coat = CoatWas * left * (1.0 - 0.75 * scuffed);
CoatRoughness = CoatRough + (0.35 * scuffed + 0.10 * strain) * left;
// Soil and torn grass on what went through the meadow with the nose down: low on it, in splashes.
float soil = smoothstep(0.08, 0.40, contact) * smoothstep(0.42, 0.66, 1.0 - t.g) * (0.15 + 0.75 * smoothstep(15.0, -25.0, Local.z));
colour = lerp(colour, float3(0.100, 0.077, 0.051) * (0.75 + 0.6 * t.r), soil);
Metallic *= 1.0 - soil;
Roughness = lerp(Roughness, 0.93, soil);
Coat *= 1.0 - soil;
// The belly is black underseal with a little of the road's dirt on it, darker than the tyres. A car on its roof shows it, and the paint's own dust, laid on from the side, drew planks there.
float under = smoothstep(0.40, 0.72, -n.z) * out_;
colour = lerp(colour, lerp(float3(0.029, 0.028, 0.027), float3(0.082, 0.072, 0.058), t.g * t.g), under);
Metallic *= 1.0 - under;
Roughness = lerp(Roughness, 0.88, under);
Specular = lerp(Specular, 0.30, under);
Coat *= 1.0 - under;
colour = lerp(colour, float3(0.011, 0.0105, 0.010), soot * 0.97);
Metallic *= 1.0 - soot;
Roughness = lerp(Roughness, 0.95, soot);
Specular = lerp(Specular, 0.12, soot);
Coat *= 1.0 - soot;
return colour;"""

CRACK_HLSL = """// The web in the windscreen (crash_sheets.py, glass): laid on the pane round the place it was struck. A crack is a gap a hair wide between two
// rough faces: it throws the light of the sky and of the sun every way, a white line on every photograph, and is a little brighter where it stands right for the sun. (With a sharp glint and
// nothing beside it only pieces of the web lit up, like straws in the air.)
float3 off = Local - Hit;
float2 at = 0.5 + float2(off.x, -(off.y * 0.86 + off.z * 0.51)) / 170.0;
float2 dx = ddx(at), dy = ddy(at);
if (any(at < 0.0) || any(at > 1.0)) { Cover = 0.0; return 0.0; }
float4 t = Texture2DSampleGrad(Web, WebSampler, at, dx, dy);
float crushed = t.b;
// Red falls to nothing 2.5 mm beside a crack: near by a line of a millimetre is drawn from it, over the pixel's own width; where a pixel is wider than that, what the picture has on the average.
float pixel = max(850.0 * (length(dx) + length(dy)), 0.05), off_mm = (1.0 - t.r) * 2.5;
float crack = lerp(min(saturate((0.15 + 0.5 * pixel - off_mm) / pixel), 1.0 / pixel), t.r * 1.6, smoothstep(2.5, 5.0, pixel));
// The way it runs, from twice its angle in the pane, whose upper edge lies back; and how much light this stretch throws.
float2 twice = t.ga * 2.0 - 1.004;
crack *= saturate(length(twice) * 1.6);
float level = saturate(0.5 + 0.5 * twice.x / max(length(twice), 1e-3));
float3 along = float3(sqrt(level), (twice.y < 0.0 ? 1.0 : -1.0) * sqrt(1.0 - level) * float2(0.86, 0.51));
float across = dot(along, normalize(normalize(Eye) + normalize(Towards)));
float glint = pow(saturate(1.0 - across * across), 5.0);
crack *= lerp(0.35, 1.0, saturate(0.6 * level * level + glint));      // cords of one width and one white: most of a crack is a faint line
// On a photograph from outside the pane round the star is white with a crackle; the driver, half a metre behind it, looks through between the cracks, and the picture is drawn for him. So from the distance of
// a replay (a pixel over 2.5 mm) cells are laid round the star that grow as they lie farther from it, their edges white lines.
float afar = smoothstep(2.5, 5.0, pixel);
if (afar > 0.0)
{
	float2 from = (at - 0.5) * 1700.0;
	float away = max(length(from), 12.0), turn = atan2(from.y, from.x);
	float2 cell = float2(log(away * 0.001) * 6.0, (turn / 6.2831853 + 0.5) * 38.0), home = floor(cell), within = cell - home;
	float first = 9.0, second = 9.0;
	[unroll] for (int i = -1; i <= 1; i++)
	{
		[unroll] for (int k = -1; k <= 1; k++)
		{
			float2 its = float2(home.x + i, home.y + k - 38.0 * floor((home.y + k) / 38.0));
			float2 lies = 0.1 + 0.8 * frac(sin(dot(its, float2(127.1, 311.7)) + float2(74.7, 149.4)) * 43758.5453);
			float apart = length(float2(i, k) + lies - within);
			second = min(second, max(first, apart));
			first = min(first, apart);
		}
	}
	float edge_mm = (second - first) * away / 12.0;
	float ragged = away * (1.0 + 0.35 * sin(3.0 * turn + 1.0) + 0.20 * sin(7.0 * turn));
	crack += afar * 1.5 * saturate((0.9 + 0.5 * pixel - edge_mm) / pixel) * min(1.0, 1.8 / pixel) * (1.0 - smoothstep(190.0, 560.0, ragged));
}
// Not on the pane's rim, which stands across it: there every ray ended in a white tooth on the dashboard.
float3 face = cross(ddx(Local), ddy(Local));
float flat_on = smoothstep(0.35, 0.60, abs(dot(face, float3(0.0, -0.51, 0.86))) / max(length(face), 1e-9));
crack *= flat_on;
crushed *= flat_on;
float3 light = Sky.rgb * (0.42 + 0.28 * level) + Sun.rgb * (0.20 + 0.24 * glint) + Fire.rgb * (0.02 + 0.06 * level);
light = lerp(light, Sky.rgb * 0.75 + Sun.rgb * 0.26, saturate(crushed * 1.3));
Cover = saturate(crack * 0.90 + crushed * 0.80);
return light;"""

SPARK_HLSL = """// A spark's streak: bright along its middle, thinning out towards its tail. Drawn after the picture's blur, where nothing is hidden by itself: it looks whether something stands before it.
if (Far > Behind + 3.0) return 0;
float across = saturate(1.0 - abs(UV.x * 2.0 - 1.0));
float along = smoothstep(0.0, 0.15, UV.y) * smoothstep(0.0, 0.5, 1.0 - UV.y);
float3 made = Colour * across * along * 1.6;
float top = max(made.r, max(made.g, made.b));
return made * min(1.0, 60.0 * Sun.a / max(top, 1e-4));"""


TRACE_HLSL = """// What a wreck leaves on the road and on what it struck (crash_sheets.py, traces). Told: the car's paint, and how much of it is there by now, which only grows (GlpCrash.cpp, MoveTraces).
float4 t = Texture2DSample(Marks, MarksSampler, UV);
// A mark is thrown through a box: what stands in it upright, a tyre or the tower's foot, would take the road's marks as streaks. So by the surface's own slope, which its place on the picture tells.
float level = abs(normalize(cross(ddx(Place), ddy(Place)) + 1e-8).z);
float amount = Told.a, takes = Kind < 3.5 ? smoothstep(0.45, 0.75, level) : 1.0 - smoothstep(0.55, 0.85, level);
Roughness = 0.5;
Cover = 0.0;
if (Kind < 0.5)
{
	// Splinters, each from the moment it has come down, and the dust between them.
	float lies = t.r * smoothstep(t.b - 0.03, t.b + 0.03, amount) * 0.95, dust = t.a * 0.35 * amount;
	float glass = smoothstep(0.62, 0.88, t.g), paint = smoothstep(0.12, 0.38, t.g) * (1.0 - glass);
	float3 piece = lerp(lerp(float3(0.018, 0.018, 0.019), Told.rgb * 0.9, paint), float3(0.74, 0.80, 0.78), glass);
	Cover = max(lies, dust);
	float share = lies / max(Cover, 1e-3);
	Cover *= takes;
	Roughness = lerp(0.85, lerp(0.5, 0.12, glass), share);
	return lerp(float3(0.30, 0.28, 0.25), piece, share);
}
if (Kind < 1.5)
{
	// Water with oil and rust in it: it soaks the stone dark, and stands in the hollows.
	float late = t.r * 1.25, wet = smoothstep(late - 0.05, late + 0.015, amount), deep = saturate((amount - late) * 3.0) * t.g;
	Cover = wet * (0.60 + 0.30 * deep) * takes;
	Roughness = lerp(0.34, 0.08, deep);
	return lerp(float3(0.020, 0.019, 0.017), float3(0.012, 0.016, 0.012), deep);
}
if (Kind < 2.5)
{
	Cover = 0.85 * t.b * amount * takes;
	Roughness = 0.72;
	return 0.014;
}
if (Kind < 3.5)
{
	// Stone ground to powder along the scores.
	Cover = 0.8 * t.a * amount * takes;
	Roughness = 0.75;
	return float3(0.36, 0.345, 0.32);
}
// The band where the front was pressed against it: its paint, the bumper's black, and through to what is under the wall's own paint.
float bare = t.b, black = 0.9 * t.g * (1.0 - bare), rubbed = 0.85 * t.r * (1.0 - bare) * (1.0 - black);
Cover = (bare + black + rubbed) * amount * takes;
Roughness = 0.55;
return (float3(0.22, 0.17, 0.13) * bare + 0.02 * black + Told.rgb * 0.8 * rubbed) / max(bare + black + rubbed, 1e-3);"""


def collection():
    """MPC_Crash: the light GlpCrash tells the sheets, the sparks and the cracks each frame (cd/m2 of something white; Sun's alpha the luminance that comes out white in the picture, the three
    others' the way to the sun)."""
    path = f"{ue.GAME}/Crash/Materials/MPC_Crash"
    wanted = {"Sun": (21000.0, 20500.0, 20000.0, 13400.0), "Sky": (4300.0, 4600.0, 5100.0, 1.0), "Ground": (3400.0, 3100.0, 2500.0, 1.0), "Fire": (3600.0, 1300.0, 260.0, 1.0)}
    if eal.does_asset_exist(path):
        made = eal.load_asset(path)
        if {str(p.get_editor_property("parameter_name")) for p in made.get_editor_property("vector_parameters")} == set(wanted):
            return made      # its parameters keep the numbers the materials know them by
    else:
        made = ue.tools.create_asset("MPC_Crash", f"{ue.GAME}/Crash/Materials", unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    parameters = []
    for name, value in wanted.items():
        parameter = unreal.CollectionVectorParameter()
        parameter.set_editor_property("parameter_name", name)
        parameter.set_editor_property("default_value", unreal.LinearColor(*value))
        parameters.append(parameter)
    made.set_editor_property("vector_parameters", parameters)
    eal.save_loaded_asset(made, False)
    return made


def told(m, mpc, name, x, y):
    return scene.node(m, unreal.MaterialExpressionCollectionParameter, x, y, collection=mpc, parameter_name=name)


def number_texture(name, path, **options):
    """A picture of numbers. A sheet keeps its whole size, and blocks that keep the channels apart. It stays in the card's memory: nobody knows when the crash comes, and the streamer, which
    goes by how large a texture looks on its mesh, never found the full size of one that is laid on by place."""
    return ue.texture("Crash", f"T_Crash_{name}", path, "linear", limit=0, stay=True, **options)


def picture(m, name, asset, x, y):
    return scene.node(m, unreal.MaterialExpressionTextureObjectParameter, x, y, parameter_name=name, texture=asset, sampler_type=SAMPLER.SAMPLERTYPE_LINEAR_COLOR)


def carried(m, name, index, x, y):
    """Four numbers the game sets on the component."""
    return scene.node(m, unreal.MaterialExpressionVectorParameter, x, y, parameter_name=name, default_value=unreal.LinearColor(0.0, 1.0, 1.0, 1.0), use_custom_primitive_data=True, primitive_data_index=index)


def sheets(mpc):
    clamp = unreal.TextureAddress.TA_CLAMP
    found = {}
    for name in SHEETS:
        if os.path.exists(os.path.join(FOLDER, f"{name}.json")):
            found[name] = (json.load(open(os.path.join(FOLDER, f"{name}.json"))), [number_texture(f"{name}_{part}", os.path.join(FOLDER, f"{name}_{part}.png"), address=clamp) for part in "abc"])
    if not found:
        log("crash: no sheets yet (crash_sheets.py)")
        return
    m = ue.new_material("Crash", "M_CrashSheet", blend_mode=unreal.BlendMode.BLEND_ALPHA_COMPOSITE, shading_model=unreal.MaterialShadingModel.MSM_UNLIT, two_sided=True)
    first = next(iter(found.values()))[1]
    frame, tint, sun, fine = carried(m, "Frame", 0, -1200, 0), carried(m, "Tint", 4, -1200, 200), carried(m, "Towards", 8, -1200, 400), carried(m, "Fine", 12, -1200, 600)
    inputs = {"UV": scene.node(m, unreal.MaterialExpressionTextureCoordinate, -900, -300), "Frame": frame, "Alpha": (frame, "B"), "Heat": (frame, "A"), "Tint": tint, "Soft": (tint, "A"), "Towards": sun, "Flame": (sun, "A"), "Fine": fine, "Begins": (fine, "A"),
              "Seen": picture(m, "Seen", first[0], -900, 600), "Lit": picture(m, "Lit", first[1], -900, 800), "Turn": picture(m, "Turn", first[2], -900, 1000),
              "Flames": picture(m, "Flames", number_texture("flames", os.path.join(FOLDER, "flames.png")), -900, 1100),
              "Behind": scene.node(m, unreal.MaterialExpressionSceneDepth, -900, -200), "Depth": scene.node(m, unreal.MaterialExpressionPixelDepth, -900, -100)}
    for i, (name, value) in enumerate((("Pictures", 64.0), ("Rate", 30.0), ("Wide", 3.0), ("Tall", 3.0), ("Light", 1.0), ("Glow", 60000.0), ("Motion", 12.0), ("Narrow", 1.0))):
        inputs[name] = ue.scalar(m, name, value, -900, 1200 + 80 * i)
    for i, name in enumerate(("Sun", "Sky", "Ground", "Fire")):
        inputs[name] = told(m, mpc, name, -900, 1800 + 100 * i)
    made = ue.custom(m, SHEET_HLSL, inputs, {"Cover": 1}, description="GrudgeLap simulated smoke")
    ue.finish(m, usages=(), emissive=made, opacity=(made, "Cover"))
    for name, (info, textures) in found.items():
        ue.instance("Crash", f"MI_Crash_{name}", m, scalars={"Pictures": info["pictures"], "Rate": info["rate"], "Wide": info["wide"], "Tall": info["tall"], "Light": info["light"], "Glow": info["glow"], "Motion": info["motion"], "Narrow": info["narrow"]},
                    textures=dict(zip(("Seen", "Lit", "Turn"), textures)))
    log(f"crash: sheets {', '.join(found)}")


def hurt_paints():
    """The cars' two paints once more, as M_HurtPaintSolid and M_HurtPaintTextured: the same functions make them (build_scene.py), so whatever the paint becomes there it becomes here, with the
    scrapes laid over its clear coat. Only the crash files wear them, so a sound car's paint costs nothing more."""
    texture = number_texture("hurt", os.path.join(FOLDER, "hurt.png"))
    names = {"M_CarPaintSolid": "M_HurtPaintSolid", "M_CarPaintTextured": "M_HurtPaintTextured"}
    blank, coat = scene.blank_material, scene.clear_coat

    def clear_coat(material, local, camera, facing, colour, lined, *rest):
        pins = coat(material, local, camera, facing, colour, lined, *rest)
        took = scene.node(material, unreal.MaterialExpressionVertexColor, 100, 2600)
        made = ue.custom(material, HURT_HLSL, {"Local": local, "Normal": facing, "Lined": lined, "Took": took, "TookA": (took, "A"), "Colour": pins["BaseColor"], "Metal": pins["Metallic"], "Rough": pins["Roughness"], "Shine": pins["Specular"],
                                               "CoatWas": pins["ClearCoat"], "CoatRough": pins["ClearCoatRoughness"], "Hurt": ue.texture_object(material, texture, "linear", -200, 2700)},
                         {"Slope": 3, "Metallic": 1, "Roughness": 1, "Specular": 1, "Coat": 1, "CoatRoughness": 1}, x=300, y=2400, description="GrudgeLap hurt paint")
        turned = scene.node(material, unreal.MaterialExpressionTransform, 550, 2700, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL,
                            transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_TANGENT)
        mel.connect_material_expressions(made, "Slope", turned, "")
        normal = ue.custom(material, "return normalize(float3(Was.xy + Turned.xy, max(Was.z, 0.2)));", {"Was": pins["Normal"], "Turned": turned}, {}, x=700, y=2700, description="GrudgeLap hurt normal")
        return {"BaseColor": (made, "return"), "Normal": (normal, ""), "Metallic": (made, "Metallic"), "Roughness": (made, "Roughness"), "Specular": (made, "Specular"), "ClearCoat": (made, "Coat"), "ClearCoatRoughness": (made, "CoatRoughness")}

    try:
        scene.blank_material = lambda name: ue.new_material("Crash", names[name])
        scene.clear_coat = clear_coat
        scene.paint_solid_material()
        scene.paint_textured_material()
    finally:
        scene.blank_material, scene.clear_coat = blank, coat


def small_things(mpc):
    web = number_texture("cracks", os.path.join(FOLDER, "cracks.png"), address=unreal.TextureAddress.TA_CLAMP)
    m = ue.new_material("Crash", "M_CrackedGlass", blend_mode=unreal.BlendMode.BLEND_TRANSLUCENT, shading_model=unreal.MaterialShadingModel.MSM_UNLIT, two_sided=True)
    sun, sky, ground, fire = (told(m, mpc, name, -1300, 500 + 100 * i) for i, name in enumerate(("Sun", "Sky", "Ground", "Fire")))
    way = ue.custom(m, "return float3(Sky.a, Ground.a, Fire.a);", {"Sky": sky, "Ground": ground, "Fire": fire}, {}, x=-1100, y=900, description="GrudgeLap way to the sun")
    towards, eye = (scene.node(m, unreal.MaterialExpressionTransform, -900, y, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_WORLD,
                               transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_LOCAL) for y in (900, 1050))
    mel.connect_material_expressions(way, "", towards, "")
    mel.connect_material_expressions(scene.node(m, unreal.MaterialExpressionCameraVectorWS, -1100, 1050), "", eye, "")
    made = ue.custom(m, CRACK_HLSL, {"Local": scene.node(m, unreal.MaterialExpressionLocalPosition, -900, 0), "Hit": ue.vector(m, "Hit", (0.0, -90.0, 40.0, 0.0), -900, 150), "Web": ue.texture_object(m, web, "linear", -900, 300),
                                     "Sun": sun, "Sky": sky, "Fire": fire, "Towards": towards, "Eye": eye}, {"Cover": 1}, description="GrudgeLap cracks")
    ue.finish(m, usages=(), emissive=made, opacity=(made, "Cover"))
    m = ue.new_material("Crash", "M_CrashSpark", blend_mode=unreal.BlendMode.BLEND_ADDITIVE, shading_model=unreal.MaterialShadingModel.MSM_UNLIT, two_sided=True,
                        translucency_pass=unreal.MaterialTranslucencyPass.MTP_AFTER_MOTION_BLUR)
    made = ue.custom(m, SPARK_HLSL, {"UV": scene.node(m, unreal.MaterialExpressionTextureCoordinate, -900, 0), "Colour": scene.node(m, unreal.MaterialExpressionPerInstanceCustomData3Vector, -900, 150, data_index=0),
                                     "Sun": told(m, mpc, "Sun", -900, 300), "Behind": scene.node(m, unreal.MaterialExpressionSceneDepth, -900, 450),
                                     "Far": scene.node(m, unreal.MaterialExpressionPixelDepth, -900, 550)}, {}, description="GrudgeLap spark")
    ue.finish(m, usages=("instances",), emissive=made)
    m = ue.new_material("Crash", "M_CrashBit", two_sided=True)
    ue.finish(m, usages=("instances",), base=scene.node(m, unreal.MaterialExpressionPerInstanceCustomData3Vector, -500, 0, data_index=0), roughness=scene.node(m, unreal.MaterialExpressionPerInstanceCustomData, -500, 200, data_index=3))


def traces():
    """The decals of a wreck: one material, and a look for each kind of mark. The game lays them at a crash; a level has none."""
    pictures = {name: number_texture(name, os.path.join(FOLDER, f"{name}.png"), address=unreal.TextureAddress.TA_CLAMP) for name in ("litter", "spill", "scar")}
    m = ue.new_material("Crash", "M_CrashTrace", material_domain=unreal.MaterialDomain.MD_DEFERRED_DECAL, blend_mode=unreal.BlendMode.BLEND_TRANSLUCENT)
    told = scene.node(m, unreal.MaterialExpressionDecalColor, -900, 300)
    made = ue.custom(m, TRACE_HLSL, {"UV": scene.node(m, unreal.MaterialExpressionTextureCoordinate, -900, 0), "Marks": picture(m, "Marks", pictures["litter"], -900, 150), "Told": (told, "RGBA"),
                                     "Kind": ue.scalar(m, "Kind", 0.0, -900, 450),
                                     "Place": scene.node(m, unreal.MaterialExpressionWorldPosition, -900, 550, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE)}, {"Roughness": 1, "Cover": 1}, description="GrudgeLap wreck's traces")
    ue.finish(m, usages=(), base=made, roughness=(made, "Roughness"), opacity=(made, "Cover"))
    for kind, (name, look) in enumerate((("litter", "litter"), ("spill", "spill"), ("rubber", "spill"), ("scored", "spill"), ("scar", "scar"))):
        ue.instance("Crash", f"MI_Crash_{name}", m, scalars={"Kind": float(kind)}, textures={"Marks": pictures[look]})


def innards_paint():
    """What is under the bonnet: every piece's own colour in its vertices, how much of a metal it is in their alpha, oil and dust over it. As they are written they are the paint of a clean dark part in the
    open; under a bonnet that stands open a hand's breadth the engine's own bounced light finds next to nothing, and the gap was a hole cut out of the picture. So they are lifted here, and get a fifth of
    the hour's light in the air (MPC_Weather), more where they look up."""
    m = ue.new_material("Crash", "M_CrashInnards", two_sided=True)
    vertex = scene.node(m, unreal.MaterialExpressionVertexColor, -900, 0)
    colour = ue.custom(m, "return pow(max(Colour, 1e-4), 0.72);", {"Colour": vertex}, {}, x=-600, description="GrudgeLap innards")
    air = scene.node(m, unreal.MaterialExpressionCollectionParameter, -900, 500, collection=eal.load_asset("/Game/GrudgeLap/Materials/MPC_Weather"), parameter_name="AirLight")
    day = ue.custom(m, "return Colour * Air.rgb * 0.2 * min(Air.a * 12.5, 1.0) * lerp(0.35, 1.0, saturate(N.z * 0.5 + 0.5));", {"Colour": colour, "Air": (air, ""), "N": scene.node(m, unreal.MaterialExpressionPixelNormalWS, -900, 650)}, {}, x=-600, y=500,
                    description="GrudgeLap daylight under the bonnet")
    ue.finish(m, usages=(), emissive=day, base=colour, metallic=(vertex, "A"), roughness=scene.node(m, unreal.MaterialExpressionConstant, -600, 250, r=0.58), specular=scene.node(m, unreal.MaterialExpressionConstant, -600, 350, r=0.35))
    return m


def file(path, innards):
    """A crash file's meshes, for the processor to bend: no Nanite, their vertices kept in memory, normals fine enough for a clear coat's mirror."""
    made = ue.meshes("Crash", path, nanite=False)
    library = unreal.EditorStaticMeshLibrary      # its successor, the subsystem, is not there without the editor's window
    changed = []
    for mesh in made.values():
        settings = library.get_lod_build_settings(mesh, 0)
        fresh = not mesh.get_editor_property("allow_cpu_access")
        if fresh or not settings.use_high_precision_tangent_basis or settings.build_reversed_index_buffer:
            settings.use_high_precision_tangent_basis = True
            settings.build_reversed_index_buffer = False      # only a mirrored mesh draws with it, and it is a quarter of what the crash adds to the package
            settings.recompute_normals = False
            mesh.modify()
            mesh.set_editor_property("allow_cpu_access", True)
            try:
                mesh.set_editor_property("support_ray_tracing", False)
            except Exception as error:
                log(f"crash: {mesh.get_name()}: ray tracing switch: {error}")
            library.set_lod_build_settings(mesh, 0, settings)
            for slot, name in enumerate(ue.slots(mesh)):
                if name == "Crash_Innards":
                    mesh.set_material(slot, innards)
            changed.append(mesh)
    for mesh in changed:
        eal.save_loaded_asset(mesh, False)      # saved at the end: a save waits for its mesh to be built, and they are built side by side
    return made


def bodies():
    """The tags by which the game finds a car's crash file (a truck's, a bus's) and the actors it stands in for."""
    placed = [a for a in ue.actor_sub.get_all_level_actors() if a is not None]
    innards = innards_paint()
    wanted = [(key, "GLP.Car" + (str(index) if index else ""), os.path.join(SOURCES, "Cars", f"car_{key}.glb")) for index, key in enumerate(cars.KEYS)]
    wanted += [(key, tag, os.path.join(SOURCES, "Heavy", f"{key}.glb")) for key, tag in heavy.TAGS.items()]
    for key, tag, model in wanted:
        path = os.path.join(FOLDER, f"crash_{key}.glb")
        car = next((a for a in placed if a.actor_has_tag(tag)), None)
        if car is None or not os.path.exists(path) or key not in os.environ.get("GLP_CRASH_CARS", key).split(","):      # GLP_CRASH_CARS=hothatch,v8: only these, while one works on them
            continue
        if os.path.exists(model) and os.path.getmtime(model) > os.path.getmtime(path):
            unreal.log_warning(f"crash: {key}: the car was made anew after its crash file; run crash_prepare.py {key}, or it changes its looks with the first dent")
        made = file(path, innards)
        folder = next(iter(made.values())).get_path_name().rsplit("/", 1)[0]
        tags = [t for t in car.get_editor_property("tags") if not str(t).startswith("GLP.Crash=")]
        names = sorted(made, key=lambda n: (n not in ("rest", "front", "bonnet", "innards"), n))
        car.set_editor_property("tags", tags + [f"GLP.Crash={folder}|{','.join(names)}"])
        marked = 0
        for actor in scene.descendants(car):
            label = actor.get_actor_label()
            if label.startswith(("Mdl_Body", "Mdl_Blockers", "Mdl_Glass_Body")):
                scene.tag(actor, "GLP.CrashBody")
                marked += 1
        log(f"crash: {key}: {len(made)} meshes, stands in for {marked} actors")


def trees():
    """The conifer a car has run into, as the replay shows it: bare (crash_prepare.py, trees). Its stem wears the bark of its own kind in the level, its broken boughs a dead tree's. No Nanite: the mesh
    comes into the picture with a cut, whole or not at all. Rays need not know it, it stands for seconds."""
    path = os.path.join(FOLDER, "crash_trees.glb")
    if not os.path.exists(path):
        return
    worn = {}
    for actor in ue.actor_sub.get_all_level_actors():
        if actor is None or not actor.get_actor_label().startswith("Plants-tree_"):
            continue
        for rows in actor.get_components_by_class(unreal.InstancedStaticMeshComponent):
            mesh = rows.get_editor_property("static_mesh")
            if mesh is not None and mesh.get_name().startswith("conifer_") and mesh.get_name().endswith("_wood"):
                worn[mesh.get_name()] = rows.get_material(0)
    dead = next((bark for name, bark in sorted(worn.items()) if name.startswith("conifer_dead_")), None)
    dressed = 0
    for name, mesh in ue.meshes("Crash", path, nanite=False).items():
        own = worn.get(name[:-len("_bare")])
        if own is None or dead is None:
            log(f"crash: {name}: no such tree in the level")
            continue
        for slot, kind in enumerate(ue.slots(mesh)):
            mesh.set_material(slot, dead if kind == "W_Conifer_BarkDead" else own)
        mesh.set_editor_property("support_ray_tracing", False)
        eal.save_loaded_asset(mesh, False)
        dressed += 1
    log(f"crash: {dressed} bare conifers for the replay")


def limbs():
    """The rows of the broadleaved trees that have low limbs are told where (crash_prepare.py, limbs): the replay's camera looks past them."""
    path = os.path.join(FOLDER, "limbs.json")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as file:
        told, found = json.load(file), 0
    for actor in ue.actor_sub.get_all_level_actors():
        if actor is None or not actor.get_actor_label().startswith("Plants-tree_"):
            continue
        meshes = {rows.get_editor_property("static_mesh").get_name() for rows in actor.get_components_by_class(unreal.InstancedStaticMeshComponent) if rows.get_editor_property("static_mesh") is not None}
        kept = [t for t in actor.get_editor_property("tags") if not str(t).startswith("GLP.Limbs=")]
        fresh = [unreal.Name(f"GLP.Limbs={name}:{told[name]}") for name in sorted(meshes & set(told))]
        if fresh or len(kept) != len(actor.get_editor_property("tags")):
            actor.set_editor_property("tags", kept + fresh)
            found += len(fresh)
    log(f"crash: {found} rows of trees with low limbs")


def crash():
    mpc = collection()
    sheets(mpc)
    hurt_paints()
    small_things(mpc)
    traces()
    if os.path.exists(os.path.join(FOLDER, "crash_bits.glb")):
        ue.meshes("Crash", os.path.join(FOLDER, "crash_bits.glb"), nanite=False)
    trees()
    limbs()
    bodies()
