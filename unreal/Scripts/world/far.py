"""The far land in the level (dress.py's step range): the Teton range and the valley beyond the circuit's own ground, from range_mesh.py's tiles."""
import json
import math
import os
import re

import unreal

import ue
from ue import SOURCES, log, mel, scene

RANGE_HLSL = """// The land from three to sixty kilometres off: its colours as range_colour.py freed them from the light of the day they were photographed in.
// Vertex: R how much of the sky the place sees (an open slope arrives as about 0.5, for the importer hands the colours over decoded and linear_vertex_colour decodes them again), G how much
// of it is wood, B June's snow. Near and Wide are the same picture some levels of detail up: its means over about five and thirty of the screen's pixels, whatever the distance and the lens.
// LeafLight (GlpLook.h) tells the clear day from all other hours. Under the high sun a wood seen from the valley is the shade between its crowns; a low sun behind the eye shines into it and a grey
// sky lights all of it alike.
float day = saturate((LeafLight - 0.4) / 0.6);
const float3 LIGHT = float3(0.2126, 0.7152, 0.0722);
float3 grey = max(float3(dot(Colour, LIGHT), dot(Near, LIGHT), dot(Wide, LIGHT)), 0.001);
// Beside a snow patch the mean is the snow's: the rock there is no crack.
float fine = max(log2(grey.x / grey.y), -1.0);
// What the circuit's middle sees of the range comes from photographs taken there (range_photo.py): the land's own colours again, laid out by azimuth and by rise over run. The aerial picture has a few
// texels for a whole wall, and what they hold lay on it as smears; this one has a texel for every pixel of the driver's. Share: where that eye sees the land, and squarely enough.
float2 from = Position.xy * 0.01;
float run = length(from);
float2 uv = float2((atan2(from.y, from.x) - AZIMUTH_0) / (AZIMUTH_1 - AZIMUTH_0), (RISE_1 - (Position.z * 0.01 - EYE) / run) / (RISE_1 - RISE_0));
float2 dx = ddx(uv) * View.MaterialTextureDerivativeMultiply, dy = ddy(uv) * View.MaterialTextureDerivativeMultiply;
float3 photo = Colour;
if (Share > 0.004)
    photo = Texture2DSampleGrad(Valley, ValleySampler, uv, dx, dy).rgb;
// Their snow is June's, with hard edges, and lies where they are bright. Where none of them looks, the vertices hold it: its edge is one half of the byte, before the decoding above, and the ground's own
// light and dark frays it. What is white in the aerial picture stays.
float lying = smoothstep(0.465, 0.535, pow(max(Vertex.b, 0.0001), 1.0 / 2.2) + 0.2 * fine);
float white = max(lying, smoothstep(0.42, 0.62, Colour.g));
float snow = lerp(white, smoothstep(0.20, 0.36, photo.g), Share);
// At its true albedo it lies on the film's shoulder under the high sun: one white without form. By day it is therefore darker than June's, and its shades are deeper.
photo *= lerp(1.0, SNOW * pow(max(dot(photo, LIGHT), 0.001) / 0.51, SNOW_SHADE), snow);
float wet = Wetness * (1.0 - snow);
// The satellite looks down on lit crowns and into sunlit brush. From the valley the slopes' plants stand one behind the other, hide the pale ground between them and show their shade: in
// photographs the flanks under the rock are one dark mass. So a slope is wood where its surroundings are green, not texel by texel, which left pale blotches in it.
float2 green = float2(Near.g, Wide.g) - 0.5 * float2(Near.r + Near.b, Wide.r + Wide.b);
// The Tetons stand to the game's +x. The hills across the valley are half wood, half open sage and pasture: by day only what is wood is dark there (0.96: all of it had become navy cloth).
float dense = max(smoothstep(1000.0, 5000.0, Position.x * 0.01), 1.0 - day);
float2 plants = saturate(lerp(GREEN_HILLS, GREEN, dense) * green / max(float2(Near.g, Wide.g), 0.001));
float wood = max(Vertex.g, max(plants.x, plants.y));
// The air before the range and the film's shoulder take more than half of the rock's contrast: at its true albedo it stood there as pale marble. A camera shows grey granite split by nearly
// black cracks. The picture's own detail is therefore raised, what is darker than its surroundings more than what is lighter; its broad patches are raised less in the rock and evened out in the woods.
float broad = log2(grey.y / grey.z);
float crack = fine > 0.0 ? FINE_LIGHT * fine : fine;
float detail = lerp(FINE_ROCK * crack + BROAD_ROCK * (broad > 0.0 ? FINE_LIGHT * broad : broad), FINE_WOOD * crack - BROAD_WOOD * broad, wood);
// A cleft lies in its own shade at noon, and that shade is finer than the mesh: what sees little of the sky is darker.
float cleft = pow(min(Vertex.r / 0.5, 1.3), lerp(CLEFT_ROCK, CLEFT_WOOD, wood));
// Meadow, scree and rock between the trees are told from them by their light: they part a wooded slope into strips and single trees, as in photographs. By day alone, for the numbers of the other
// hours were found with all of a green slope as dark as its trees. The mean over some texels decides: a single texel's light took every sunlit crown for meadow, and the crowns became pale worms.
float tree = lerp(1.0, 1.0 - smoothstep(TREE_DARK, TREE_LIGHT, grey.y), day);
// Nothing of this for the snow and for the flats below, which keep their colour.
float high = smoothstep(30.0, 140.0, Position.z * 0.01);
float slope = high * (1.0 - white);
// The satellite's red of a wood is the dry ground between the trees; the trees seen from the side have less of it.
float3 seen = exp2(clamp(detail, -2.2, 0.9)) * cleft * lerp(float3(ROCK, ROCK, ROCK), lerp(lerp(MEADOW_HILLS, MEADOW, dense) * float3(0.92, 1.0, 1.0), lerp(WOOD_HILLS * float3(0.92, 1.0, 1.0), WOOD * float3(WOOD_RED, 1.0, 1.0), dense), tree), wood);
float3 ground = lerp(Colour * lerp(float3(1.0, 1.0, 1.0), seen, slope), float3(0.50, 0.51, 0.53) * SNOW, lying);
// The photographs stand as the clear day shows them. At the other hours the land is as much lighter, its detail as much deeper and its clefts as dark as the aerial picture's are made there.
float others = OTHERS * cleft * pow(max(dot(photo, LIGHT), 0.001) / 0.07, 0.2);
ground = lerp(ground, photo * lerp(lerp(1.0, others, high * (1.0 - snow)), 1.0, day), Share) * lerp(1.0, HAZE, high);
Occlusion = Vertex.r;
Roughness = lerp(lerp(0.92, 0.62, snow), 0.55, wet * 0.6);
// A wood keeps light between its trees; its crowns have no sheen. Nor has anything on the hills across the valley: they stand before the noon sun and are seen flat, and there even this little
// gave back twice the light of their own colour, white and as rough as the crowns' roof: the wooded mountain at the road's end was grey, crumpled hide.
float crowns = max(Vertex.g, wood * slope);
Specular = lerp(0.30, 0.12, crowns) * lerp(1.0, dense * (1.0 - crowns), day);
return ground * lerp(1.0, 0.66, wet);"""
# How strongly, worked out on the processor against photographs from the valley (Grand Teton at the same size in both): the rock's contrast over one, two, four and eight pixels, its darkest
# fiftieth, the woods' colour. A pair: at the other hours, on the clear day. By day dress.py's thin air lets so much more contrast through that the rock's broad folds and clefts, raised as they
# must be at dusk, would make crumpled foil of it. HAZE: at the other hours the fog stands for the air (GlpLook.h), and what the thin air no longer takes from the range is taken here.
# (0.98) By day the picture alone has a photograph's contrast at every size. Its broad patches raised and its clefts darkened a second time doubled that at four and eight pixels, where a photograph
# is weakest: the rock looked kneaded. So by day only the finest detail is raised a little, and the rock's own brightness goes down with what the clefts no longer take from it.
RANGE_DETAIL = {"GREEN": 5.0, "GREEN_HILLS": 2.0, "FINE_ROCK": (1.9, 0.5), "BROAD_ROCK": (1.0, 0.0), "FINE_WOOD": (2.2, 0.5), "BROAD_WOOD": (0.3, 0.0), "FINE_LIGHT": (0.7, 0.8), "CLEFT_ROCK": (1.2, 0.3),
                "CLEFT_WOOD": 0.25, "ROCK": (0.88, 0.63), "WOOD": (0.45, 0.30), "WOOD_HILLS": 0.80, "WOOD_RED": (1.0, 0.75), "MEADOW": (0.45, 0.38), "MEADOW_HILLS": 0.55, "TREE_DARK": 0.040, "TREE_LIGHT": 0.085, "HAZE": (0.92, 1.0), "OTHERS": 1.4,
                "SNOW": (1.0, 0.72), "SNOW_SHADE": (0.0, 0.4)}
RANGE_LEVELS = {"Near": 2, "Wide": 5}      # levels of detail above the card's own choice


def range_material(valley, sight):
    """valley: the range as the circuit's middle sees it (range_valley.png), or None; sight: from where and how far round it is seen (range.json)."""
    m = ue.new_material("Range", "M_Range")
    node = scene.node
    white = ue.texture("Built", "T_plain_white", os.path.join(SOURCES, "Built", "plain_white.png"), "opaque")

    def picture(y, **level):
        return node(m, unreal.MaterialExpressionTextureSampleParameter2D, -900, y, parameter_name="Picture", texture=white, sampler_type=ue.KIND["opaque"][2], **level)
    reads = {"Colour": (picture(0), "RGB")}
    for i, (name, bias) in enumerate(RANGE_LEVELS.items()):
        reads[name] = (picture(-300 * (i + 1), mip_value_mode=unreal.TextureMipValueMode.TMVM_MIP_BIAS, const_mip_value=bias), "RGB")
    def number(value):
        return f"{value:.4g}" if value % 1 else f"{value:.1f}"
    code = RANGE_HLSL
    (a0, a1), (r0, r1), eye = sight["azimuth"], sight["rise"], sight["eye"][1]
    for name, value in {"AZIMUTH_0": math.radians(a0), "AZIMUTH_1": math.radians(a1), "RISE_0": r0, "RISE_1": r1, "EYE": eye}.items():
        code = re.sub(rf"\b{name}\b", f"({value:.7f})", code)
    for name, value in RANGE_DETAIL.items():
        code = re.sub(rf"\b{name}\b", f"lerp({number(value[0])}, {number(value[1])}, day)" if isinstance(value, tuple) else number(value), code)
    vertex = scene.linear_vertex_colour(m, -900, 300)
    share = (node(m, unreal.MaterialExpressionVertexColor, -900, 450), "A") if valley else node(m, unreal.MaterialExpressionConstant, -900, 450, r=0.0)
    made = ue.custom(m, code, {**reads, "Valley": ue.texture_object(m, valley or white, "colour" if valley else "opaque", -900, 850), "Vertex": vertex, "Share": share, "Wetness": ue.weather(m, "Wetness", -900, 600), "LeafLight": ue.weather(m, "LeafLight", -900, 675),
                                     "Position": node(m, unreal.MaterialExpressionWorldPosition, -900, 750)}, {"Occlusion": 1, "Roughness": 1, "Specular": 1}, description="Range")
    return ue.finish(m, usages=("nanite",), base=(made, "return"), occlusion=(made, "Occlusion"), roughness=(made, "Roughness"), specular=(made, "Specular"))


def far_land():
    folder = os.path.join(SOURCES, "Range")
    about = json.load(open(os.path.join(folder, "range.json")))
    # Clamped at its ends and never streamed: it fills half of the picture's height from the first frame on.
    path = os.path.join(folder, "range_valley.png")
    valley = ue.texture("Range", "T_range_valley", path, "colour", address=unreal.TextureAddress.TA_CLAMP, stay=True) if os.path.exists(path) and "valley" in about else None
    master, looks = range_material(valley, about.get("valley", {"azimuth": (0, 1), "rise": (0, 1), "eye": (0, 0, 0)})), {}
    for name, entry in about["materials"].items():
        stem = os.path.splitext(entry["texture"])[0]
        picture = ue.texture("Range", f"T_{stem}", os.path.join(folder, entry["texture"]), "opaque", address=unreal.TextureAddress.TA_CLAMP, stay=True)
        looks[name] = ue.instance("Range", f"MI_{name}", master, textures={"Picture": picture})
    removed = ue.remove(["Land", "Range_*"])
    placed = triangles = 0
    for file in about["files"]:
        meshes = ue.meshes("Range", os.path.join(folder, file), fallback=0.02)
        for tile in (t for t in about["tiles"] if t["file"] == file):
            x, y, z = tile["centre"]
            actor = ue.spawn(tile["name"], meshes[tile["name"]], (x * 100.0, z * 100.0, y * 100.0), folder="World/Range", default=looks[tile["material"]])
            component = actor.static_mesh_component
            component.set_editor_property("affect_distance_field_lighting", False)
            placed, triangles = placed + 1, triangles + tile["triangles"]
    log(f"range: {placed} tiles, {triangles / 1e6:.1f} million triangles, in place of {removed} actor(s)")
