"""The cars whose cabins (or bodies) were made again for this version (dress.py's step cars): Import/World/Cars/car_<key>.glb in place of the level's older ones.

Import/Cars/<key>.glb is a car as tools/prepare_car_models.py writes it (CarModel with Body, Wheel0-3, Steering, Eye, Dials, Mirror), its cabin taken out of the
body into nodes Cabin_<part>, whose materials C_<name> say in their extras which surface of Import/Cabin/surfaces.json they are; cars_prepare.py makes the level's
file from it. A surface is a tile that repeats every so many metres on texture coordinates in metres; the mesh's vertex colours carry wear (rgb) and the
occlusion of the cabin round it (alpha). The needles (Needle_<gauge>) and the live pictures (Live_<name>) get the tags the game finds them by.

GLP_CARS=<key,...> limits a run to those cars."""
import json
import os
import zlib

import unreal

import stale
import ue
from ue import SOURCES, eal, log, mel, scene

FACES_SOFT = 0.4       # sizes smaller, of the 0.7 the engine takes off at the 75 % the game draws at (log2 of it, less 0.3); with all of them the small dials' print could not be read at 1080 lines
FACES_HLSL = """// Millimetres of the face under one pixel of the input. Its strokes are about one wide: on a tall or a fine screen they cover pixels enough and stay as sharp as they are drawn.
float pixel = 20.0 * Depth / (View.ViewToClip[1][1] * View.ViewSizeAndInvSize.y);
return Soft * smoothstep(0.50, 0.80, pixel);"""
KEYS = ["flat12", "v8", "hothatch", "five", "turbohatch", "saloon", "estate", "fleet", "458", "bravohgt", "bravo16", "leoncupra", "brz", "clio"]
CABIN = os.path.join(os.path.dirname(SOURCES), "Cabin")

CABIN_HLSL = """// A cabin's surface: the tile under its tint and its wear; what stands round it keeps the light off; a cloth's nap shines where it is seen edge on.
float edge = 1.0 - saturate(abs(dot(normalize(N), normalize(V))));
float3 c = Base * Tint * Vertex.rgb;
c *= 1.0 + Fuzz * 1.8 * edge * edge * edge;
Occlusion = Orm.r * Vertex.a;
Roughness = clamp(Orm.g * Rough, 0.04, 1.0);
Specular = lerp(Shine, 0.18, saturate(Fuzz)) * lerp(0.35, 1.0, Vertex.a);
// A sun a few degrees up lies along lids and pillars. There the engine's lobe rises to its full height for all but the smallest Specular (F_Schlick: 50 x F0 at the grazing end), a rough skin throws it
// back as one broad sheet, and black plastic was brass, twice as light as the road (0.93). Glass as raked as a windscreen lets half of such a sun in, and a real grain stands in its own shadow: a fifth
// is left, a glare near the pane, under the light of the road beside it. The view's own sun and the road's own measure of it (road_shaders.py): by day, by moonlight and under a deck nothing changes.
float low = 1.0 - smoothstep(0.12, 0.50, abs(ResolvedView.AtmosphereLightDirection[0].z));
Specular *= lerp(1.0, 0.2, low);
// What is left of such a sun is three times as red as blue, and the film's curve, which treats each colour by itself, doubles that difference near black: rubber and black plastic came out as brass and
// varnished wood, where a photograph has a dark warm grey. A neutral black gives its body's light back that much cooler, at the same brightness, and leans like a dull skin if it did not already.
float most = max(c.r, max(c.g, c.b)), least = min(c.r, min(c.g, c.b));
float black = low * (1.0 - smoothstep(0.06, 0.12, most)) * (1.0 - smoothstep(0.15, 0.35, 1.0 - least / max(most, 0.0001)));
// Lean: little light comes out of a black skin's body, most of what one sees of it lies on its grain (CABIN_FILL_HLSL). With all of its colour in the body it stood in the sun like clay (0.93).
Body = c * (1.0 - max(Lean, 0.45 * black)) * lerp(float3(1.0, 1.0, 1.0), float3(0.80, 1.05, 1.62), black);
return c;"""


CABIN_FILL_HLSL = """// The daylight that comes in through the windows (MPC_Weather's AirLight; a: the share of the light outside that reaches a cabin): mostly from above and the
// sides, less in the gaps and the footwell (the vertex colours' occlusion).
float3 day = Colour * Air.a * lerp(0.3, 1.0, saturate(N.z * 0.5 + 0.5));
// Sheen: the sky on a black grained skin that faces up, of which the engine's reflections find next to nothing in here (0.93). The flatter the skin is seen the more it gives back: a band of light
// along the glass, dark towards the driver; N has the grain, whose slopes break it. up: how steeply the mirrored ray climbs, from the bright sky over the land to the darker one above it, to the
// header and the roof at last, or down onto the bonnet.
float3 v = normalize(V);
float facing = dot(N, v), up = 2.0 * facing * N.z - v.z, glance = pow(1.0 - saturate(facing), 5.0);
float sky = glance / (1.0 + 2.5 * glance) * smoothstep(0.35, 0.85, N.z) * smoothstep(-0.25, 0.15, up) * lerp(1.35, 0.45, smoothstep(0.12, 0.60, up)) * (1.0 - smoothstep(0.65, 0.95, up));
// Panes: a satin metal gives nothing back as a dull thing does. It shows the windows, blurred: bright where the mirrored ray leaves over the sill, less under the roof, dark towards seats and floor. The
// engine finds none of that in here, and pods of metallic paint were one even grey, like clay, however they were curved.
day *= lerp(1.0, lerp(0.35, 1.5, smoothstep(-0.30, 0.45, up)) * (1.0 - 0.5 * smoothstep(0.60, 0.95, up)) / lerp(0.3, 1.0, saturate(N.z * 0.5 + 0.5)), Panes);
// Cool: how blue that light is; bluer than this a black dashboard looks painted blue, for the picture's white is the sun's, not the sky's (0.93).
// Under a low sun the lids do without the engine's reflection of the sky too (CABIN_HLSL): here they get that part back.
float low = 1.0 - smoothstep(0.12, 0.50, abs(ResolvedView.AtmosphereLightDirection[0].z));
return Shade * Air.rgb * (day + Sheen * (1.0 + 0.6 * low) * sky * 2.0 * min(Air.a, 0.3) * float3(1.0 - Cool, 1.0, 1.0 + Cool));"""


def daylight(m, colour, shade, x, y, sheen=None, panes=None):
    """The light a cabin's surface gives back of the day outside, cd/m2: the engine's own bounced light hardly finds its way in. sheen: how much of the sky a dark skin mirrors (none without); panes: how far a
    satin metal shows the windows."""
    air = scene.node(m, unreal.MaterialExpressionCollectionParameter, x, y, collection=eal.load_asset("/Game/GrudgeLap/Materials/MPC_Weather"), parameter_name="AirLight")
    # Below 0: a little warm. The engine's own reflection of the sky on the same skin is blue, and the two together have to come out grey.
    cool = scene.node(m, unreal.MaterialExpressionConstant, x, y + 400, r=0.0) if sheen is None else ue.scalar(m, "Cool", -0.12, x, y + 400)
    if sheen is None:
        sheen = scene.node(m, unreal.MaterialExpressionConstant, x, y + 300, r=0.0)
    if panes is None:
        panes = scene.node(m, unreal.MaterialExpressionConstant, x, y + 500, r=0.0)
    return ue.custom(m, CABIN_FILL_HLSL, {"Colour": colour, "Shade": shade, "Air": air, "N": scene.node(m, unreal.MaterialExpressionPixelNormalWS, x, y + 100), "V": scene.node(m, unreal.MaterialExpressionCameraVectorWS, x, y + 200),
                                          "Sheen": sheen, "Cool": cool, "Panes": panes}, {}, x=x + 300, y=y, description="Daylight in the cabin")


def both(m, a, b, x, y):
    made = scene.node(m, unreal.MaterialExpressionAdd, x, y)
    mel.connect_material_expressions(a, "", made, "A")
    mel.connect_material_expressions(b, "", made, "B")
    return made


def lamps_on(m, x, y):
    """1 while the car's lamps are lit (dusk to dawn), else 0: the dials' own light goes with them."""
    return scene.node(m, unreal.MaterialExpressionCollectionParameter, x, y, collection=eal.load_asset("/Game/GrudgeLap/Materials/MPC_Night"), parameter_name="LampOn")


def shining(m, light, x, y):
    """A glow given as a share of the screen's white, whatever the exposure (build_scene.screen_material)."""
    screen = scene.node(m, unreal.MaterialExpressionEyeAdaptationInverse, x, y)
    mel.connect_material_expressions(light, "", screen, "")
    return screen


LIVE_HLSL = """// A picture's glow, a share of the screen's white. Plate: how light the printed display round it is painted, which its lamps do not shine through (cabin_master's Lit).
float most = max(Panel.r, max(Panel.g, Panel.b));
// No glare of a sun a few degrees up on it, as there is none on the faces round it (CABIN_HLSL): these pictures alone stood there as pale patches.
Specular = Shine * lerp(1.0, 0.2, 1.0 - smoothstep(0.12, 0.50, abs(ResolvedView.AtmosphereLightDirection[0].z)));
return Panel * saturate((most - Plate) / max(most, 0.0001)) * lerp(Day, Night, On);"""

# The digital clocks (0.98) stand among the printed words of a display, so they look as those do, or each shows as a patch: ink and ground as the display's sheet has them (Picture in cabin_<key>.py), "digital"
# for the squared figures; then what the sheet's surface has round the clock: the occlusion in its vertices, its roughness, how it is lit at night (done(lit=...)) and how light its plate is painted (ground).
CLOCKS = {"458": ("10151b-c9ced4", 0.43, 0.17, 0.90, 0.0026), "brz": ("dfe8f0-16202e", 0.94, 0.22, 0.90, 0.0074), "clio": ("ff9a2e-1a0f06-digital", 0.69, 0.18, 0.95, 0.0039),
          "v8": ("f2f4f6-0a0b0d", 0.87, 0.14, 0.85, 0.0043), "flat12": ("ff4a26-160605-digital", 0.68, 0.12, 0.50, 0.0043)}


def live_master():
    """The quads whose picture the game draws (an odometer's drums, a display): Day is the share of the screen's white it glows with by day, Night with the lamps lit."""
    m = ue.new_material("Cars", "M_CabinLive")
    node = scene.node
    panel = node(m, unreal.MaterialExpressionTextureSampleParameter2D, -900, 0, parameter_name="Panel", texture=eal.load_asset("/Engine/EngineResources/DefaultTexture"))
    light = ue.custom(m, LIVE_HLSL, {"Panel": (panel, "RGB"), "Day": ue.scalar(m, "Day", 0.0, -900, 250), "Night": ue.scalar(m, "Night", 0.35, -900, 330), "On": lamps_on(m, -900, 410), "Plate": ue.scalar(m, "Plate", 0.0, -900, 490),
                                     "Shine": ue.scalar(m, "Shine", 0.4, -900, 570)}, {"Specular": 1}, description="Live")
    shade = ue.scalar(m, "Shade", 0.8, -900, 650)
    day = daylight(m, (panel, "RGB"), shade, -900, 750)
    return ue.finish(m, usages=("nanite",), base=(panel, "RGB"), roughness=ue.scalar(m, "Rough", 0.32, -400, 200), occlusion=shade, specular=(light, "Specular"), emissive=both(m, shining(m, light, -150, 300), day, 50, 300))


def cabin_master(name="M_Cabin", bones=False):
    """bones: a copy for the driver's arms (arms()); a mesh with bones needs shaders of its own, which the cabins' surfaces are spared."""
    m = ue.new_material("Cars", name)
    if bones:
        mel.set_material_usage(m, unreal.MaterialUsage.MATUSAGE_SKELETAL_MESH)
    node = scene.node
    uv = node(m, unreal.MaterialExpressionMultiply, -1300, 0)
    mel.connect_material_expressions(node(m, unreal.MaterialExpressionTextureCoordinate, -1500, 0), "", uv, "A")
    mel.connect_material_expressions(ue.scalar(m, "Repeats", 1.0, -1500, 100), "", uv, "B")
    reads = {}
    for i, (name, kind, stand_in) in enumerate((("Base", "opaque", "plain_white"), ("Orm", "mask", "plain_masks"), ("Normal", "normal", "plain_normal"))):
        default = ue.texture("Built", f"T_{stand_in}", os.path.join(SOURCES, "Built", f"{stand_in}.png"), kind)
        reads[name] = node(m, unreal.MaterialExpressionTextureSampleParameter2D, -1050, 250 * i, parameter_name=name, texture=default, sampler_type=ue.KIND[kind][2])
        mel.connect_material_expressions(uv, "", reads[name], "UVs")
        if name == "Base":
            reads[name].set_editor_property("mip_value_mode", unreal.TextureMipValueMode.TMVM_MIP_BIAS)
            soft = ue.custom(m, FACES_HLSL, {"Soft": ue.scalar(m, "Soft", 0.0, -1500, 180), "Depth": node(m, unreal.MaterialExpressionPixelDepth, -1500, 280)}, {}, x=-1250, y=180, size=1, description="Soft")
            mel.connect_material_expressions(soft, "", reads[name], "Bias")
    vertex = scene.linear_vertex_colour(m, -1050, -500)
    raw = node(m, unreal.MaterialExpressionVertexColor, -1050, -350)
    rgba = node(m, unreal.MaterialExpressionAppendVector, -800, -450)
    mel.connect_material_expressions(vertex, "", rgba, "A")
    mel.connect_material_expressions(raw, "A", rgba, "B")
    made = ue.custom(m, CABIN_HLSL, {"Base": (reads["Base"], "RGB"), "Orm": (reads["Orm"], "RGB"), "Vertex": rgba, "Tint": ue.vector(m, "Tint", (1.0, 1.0, 1.0, 1.0), -1050, 800),
                                     "Rough": ue.scalar(m, "Rough", 1.0, -1050, 950), "Fuzz": ue.scalar(m, "Fuzz", 0.0, -1050, 1030), "Shine": ue.scalar(m, "Shine", 0.5, -1200, 1030), "N": node(m, unreal.MaterialExpressionVertexNormalWS, -1050, 1100),
                                     "V": node(m, unreal.MaterialExpressionCameraVectorWS, -1050, 1200), "Lean": ue.scalar(m, "Lean", 0.0, -1200, 1110)}, {"Occlusion": 1, "Roughness": 1, "Specular": 1, "Body": 3}, description="Cabin")
    metal = node(m, unreal.MaterialExpressionMultiply, -700, 1000)
    mel.connect_material_expressions(reads["Orm"], "B", metal, "A")
    mel.connect_material_expressions(ue.scalar(m, "Metal", 0.0, -1050, 1300), "", metal, "B")
    bump = ue.custom(m, "return normalize(float3(Normal.xy * Bump, max(Normal.z, 0.05)));", {"Normal": (reads["Normal"], "RGB"), "Bump": ue.scalar(m, "Bump", 1.0, -1050, 1380)}, {}, y=500, description="Bump")
    # Times the vertex colour (a glow that fades, a red print among white ones); it holds no occlusion, which would eat the numerals: that is its alpha. The lamps shine through the print, not through
    # the plate it stands on: Lit's fourth number is how light that plate is painted, and is taken off, in proportion, so that a stroke thinner than a pixel keeps its share.
    lit = ue.custom(m, "float most = max(Base.r, max(Base.g, Base.b)); return Base * saturate((most - Lit.a) / max(most, 0.0001)) * Vertex.rgb * Lit.rgb * On;", {"Base": (reads["Base"], "RGB"), "Vertex": rgba, "Lit": (ue.vector(m, "Lit", (0.0, 0.0, 0.0, 0.0), -1050, 1500), "RGBA"), "On": lamps_on(m, -1050, 1650)}, {}, y=1500, description="Lit")
    return ue.finish(m, usages=("nanite",), base=(made, "Body"), normal=bump, roughness=(made, "Roughness"), occlusion=(made, "Occlusion"), specular=(made, "Specular"), metallic=metal,
                     emissive=both(m, shining(m, lit, -150, 1500), daylight(m, (made, "return"), (made, "Occlusion"), -600, 1750, ue.scalar(m, "Sheen", 0.0, -900, 1900), ue.scalar(m, "Panes", 0.0, -900, 1980)), 50, 1500))


def level_materials():
    """What build_scene.car_materials made for the older cars, as it stands in the level's content."""
    at = lambda name: eal.load_asset(f"/Game/GrudgeLap/Materials/{name}")
    return {"paint": at("M_CarPaint"), "paint_solid": at("M_CarPaintSolid"), "paint_textured": at("M_CarPaintTextured"), "brake": at("M_BrakeLamp"), "glass": at("M_Glass"), "glass_inside": at("M_GlassInside"),
            "mirror": at("M_Mirror"), "cabin": at("M_CabinTriplanar"), "cabin_instances": {}}


def surfaces(package, path, master, worn=None):
    """The instances of M_Cabin a car's file asks for: material name -> instance. worn (name -> instance): only those of them whose numbers are not the file's any more."""
    table = json.load(open(os.path.join(CABIN, "surfaces.json"), encoding="utf-8"))
    _, doc = ue.glb_names(path)
    made = {}
    for entry in doc.get("materials", []):
        name, extras = entry.get("name", ""), entry.get("extras", {})
        if not name.startswith("C_") or "surface" not in extras or worn is not None and name not in worn:
            continue
        row = table[extras["surface"]]
        pbr = entry.get("pbrMetallicRoughness", {})
        scalars = {"Repeats": 1.0 / (row["metres"] * extras.get("size", 1.0)), "Rough": pbr.get("roughnessFactor", 1.0), "Metal": pbr.get("metallicFactor", 0.0), "Fuzz": extras.get("fuzz", row.get("fuzz", 0.0)), "Bump": extras.get("bump", row.get("bump", 1.0)),
                   "Shine": extras.get("specular", row.get("specular", 0.5)), "Lean": extras.get("lean", 0.0), "Sheen": extras.get("sheen", 0.0), "Panes": extras.get("panes", 0.0),
                   # A drawn face (one metre to the sheet) with less of the engine's own bias: under the upscaler it reads every texture 0.7 sizes sharper than its input has pixels, strokes thinner than such a pixel
                   # come and go with the jitter, and on the move, where nothing settles, a 200 read 260, 300 and 380 within half a second.
                   "Soft": FACES_SOFT if row["metres"] == 1.0 and row.get("base") else 0.0}
        if worn is not None and all(abs(mel.get_material_instance_scalar_parameter_value(worn[name], key) - value) < 1e-3 for key, value in scalars.items()):
            continue
        maps = {}
        for parameter, key, kind in (("Base", "base", "opaque"), ("Orm", "orm", "mask"), ("Normal", "normal", "normal")):
            if row.get(key):
                file = os.path.join(CABIN, row[key])
                # A drawn face (one metre to the sheet) is read by the driver from the first frame on: it stays whole in memory.
                maps[parameter] = ue.texture("Cabin", "T_" + os.path.splitext(os.path.basename(file))[0], file, kind, flip_green=kind == "normal", stay=key == "base" and row["metres"] == 1.0)
        tint = tuple(pbr.get("baseColorFactor", (1.0, 1.0, 1.0, 1.0)))
        # Lit: a face or a legend that shines at night, its colour (linear) as a share of the screen's white.
        light = tuple(extras.get("lit", row.get("lit", (0.0, 0.0, 0.0))))[:3] + (extras.get("ground", 0.0),)
        made[name] = ue.instance(package, f"MI_{name}", master, scalars=scalars, vectors={"Tint": tint, "Lit": light}, textures=maps)
    return made


def again(key, car, master):
    """A car that stays as it was imported takes its surfaces' numbers from its cabin's own file (Import/Cars/parts) once more: a change of those alone costs no import."""
    path = os.path.join(os.path.dirname(SOURCES), "Cars", "parts", f"{key}.glb")
    worn = {}
    for component in scene.mesh_components(car):
        for look in map(component.get_material, range(component.get_num_materials())):
            if isinstance(look, unreal.MaterialInstanceConstant) and look.get_name().startswith("MI_C_"):
                worn[look.get_name().removeprefix("MI_")] = look
    if worn and os.path.exists(path):
        soften_faces(worn, path)
        package = next(iter(worn.values())).get_path_name().removeprefix(f"{ue.GAME}/").split("/Materials/")[0]
        if changed := surfaces(package, path, master, worn):
            log(f"cars: {key} stays, {len(changed)} surface(s) with other numbers: {', '.join(sorted(changed))}")


# A windscreen's real wipers (nodes Wiper_L, Wiper_R): how far each turns about its spindle over a sweep, degrees, clockwise seen from outside, and how much
# longer it is than its model, whose driver's blade stopped six degrees under the horizon; GlpWindscreen::Blades has the fans they clear. All but the flat12's are car_wipers.py's, which
# prints these rows and those.
WIPERS = {"flat12": {"L": (-80.0, 1.36), "R": (40.0, 1.20)}, "v8": {"L": (89.0, 1.0), "R": (75.0, 1.0)}, "hothatch": {"L": (86.0, 1.0), "R": (84.0, 1.0)}, "five": {"L": (82.0, 1.0), "R": (92.0, 1.0)},
          "458": {"L": (92.0, 1.0), "R": (76.0, 1.0)}, "clio": {"L": (82.0, 1.0), "R": (88.0, 1.0)}, "turbohatch": {"L": (82.0, 1.0), "R": (89.0, 1.0)},
          "estate": {"L": (91.0, 1.0), "R": (93.0, 1.0)}, "fleet": {"L": (88.0, 1.0), "R": (87.0, 1.0)}, "brz": {"L": (88.0, 1.0), "R": (76.0, 1.0)}}


def gauges(key, package, car, path, live):
    """The tags of the needles, the live pictures and the seat (cars_prepare.py puts <key>.json into the level file); returns what was found."""
    _, doc = ue.glb_names(path)
    said = doc.get("asset", {}).get("extras", {}).get("glp", {})
    parts = list(scene.descendants(car))
    def part(name):
        return next((a for a in parts if a.get_actor_label() == name), None) or next((a for a in parts if a.get_actor_label().startswith(name + "_") and not a.get_actor_label().startswith("Mdl_")), None)
    found = []
    for gauge, scale in said.get("needles", {}).items():
        actor = part(f"Needle_{gauge}")
        if actor is None:
            log(f"cars: {key} has no node Needle_{gauge}")
            continue
        scene.tag(actor, f"GLP.Needle.{gauge}=" + ",".join(f"{v:g}:{d:g}" for v, d in scale))
        found.append(gauge)
    for side, (degrees, longer) in WIPERS.get(key, {}).items():
        actor = part(f"Wiper_{side}")
        if actor is None:
            log(f"cars: {key} has no node Wiper_{side}")
            continue
        scene.tag(actor, f"GLP.Needle.wiper_{side.lower()}=0:0,1:{degrees:g}")
        scene.tag(actor, "GLP.Exterior")   # the copies in the traffic and the ghost have them too
        actor.set_actor_relative_scale3d(unreal.Vector(longer, longer, longer))
        found.append(f"wiper {side}")
    for name, colour in said.get("live", {}).items():
        holder = part(f"Live_{name}")
        if holder is None:
            log(f"cars: {key} has no node Live_{name}")
            continue
        scalars = {"Day": 0.0 if name in ("odo", "trip") or colour == "dark" else 0.30, "Night": 0.35}
        if name == "clock" and key in CLOCKS:
            colour, shade, rough, lit, plate = CLOCKS[key]
            scalars = {"Day": 0.0, "Night": lit, "Plate": plate, "Rough": rough, "Shade": shade, "Shine": 0.5 * (0.35 + 0.65 * shade)}
        look = ue.instance(package, f"MI_Live_{name}", live, scalars=scalars)
        for actor in [holder] + list(scene.descendants(holder)):
            for component in actor.get_components_by_class(unreal.StaticMeshComponent):
                component.set_material(0, look)
                scene.tag(actor, f"GLP.Live.{name}" + (f".{colour}" if colour else ""))
        found.append("live " + name)
    if said.get("seat"):
        scene.tag(car, f"GLP.Seat={said['seat']}")
    return found


def arms_file(key):
    return os.path.join(os.path.dirname(SOURCES), "Cars", "driver", f"arms_{key}.glb")


def arms(key, package, car):
    """The driver's arms with bones in them (driver_arms.py) on the car's root, tagged GLP.Arms: the game turns the hands with the steering wheel (GlpArms.cpp). Returns what the log says."""
    path = arms_file(key)
    if not os.path.exists(path):
        return "none"
    figure = [part.get_actor_label() for part in scene.descendants(car) if part.get_actor_label().startswith("Mdl_Driver")]
    if figure and not any(label.startswith("Mdl_DriverArms") for label in figure):
        return "none, the figure in the car's file is of one piece with its arms (cars_prepare.py makes that file anew)"
    folder = f"{ue.GAME}/{package}/Arms"
    params = unreal.ImportAssetParameters()
    params.is_automated = True
    params.override_pipelines = [scene.pipeline("/Interchange/Pipelines/DefaultGLTFAssetsPipeline", "ArmsAssets", {"create_physics_asset": False}), scene.GLTF_MATERIALS]
    manager = unreal.InterchangeManager.get_interchange_manager_scripted()
    manager.import_asset(folder, unreal.InterchangeManager.create_source_data(path), params)
    manager.wait_until_all_tasks_done(False)
    mesh = next((m for m in map(eal.load_asset, eal.list_assets(folder, recursive=True)) if isinstance(m, unreal.SkeletalMesh)), None)
    if mesh is None:
        raise RuntimeError(f"{path}: no mesh with bones came of it, only {eal.list_assets(folder, recursive=True)}")
    actor = ue.actor_sub.spawn_actor_from_class(unreal.SkeletalMeshActor, unreal.Vector(0, 0, 0))
    actor.set_actor_label("Arms")
    component = actor.get_component_by_class(unreal.SkeletalMeshComponent)
    component.set_mobility(unreal.ComponentMobility.MOVABLE)
    component.set_skeletal_mesh_asset(mesh)
    snap = unreal.AttachmentRule.SNAP_TO_TARGET
    actor.attach_to_actor(car, "", snap, snap, snap, False)
    master = cabin_master("M_CabinArms", True)
    looks, dressed = surfaces(f"{package}/Arms", path, master), 0
    for slot in range(component.get_num_materials()):
        worn = component.get_material(slot)
        name = worn.get_name().removeprefix("MI_") if worn else ""
        if name in looks:
            component.set_material(slot, looks[name])
            dressed += 1
    settle_spares(f"{package}/Arms", master)
    scene.tag(actor, "GLP.Arms")
    if knob := ue.glb_names(path)[1].get("asset", {}).get("extras", {}).get("knob"):
        # The gear lever's, for the right hand: from the file's axes (y up, z back, metres) to the car's in the level (y back, z up, cm).
        right, up, back = (float(v) * 100 for v in knob.split(","))
        scene.tag(actor, f"GLP.Knob={right:.1f},{back:.1f},{up:.1f}")
    # The figure's own arms, seen from outside: where the moving ones stand in for them the game leaves them out.
    for part in scene.descendants(car):
        if part.get_actor_label().startswith("Mdl_DriverArms"):
            scene.tag(part, "GLP.StillArms")
    return f"{mesh.get_name()}, {dressed} surface(s) of {len(looks)}"


def room(key):
    """A folder of its own for this import. A car comes in as a whole scene, actors and assets together; where another level had the same car made before, its
    assets are in the way and cannot be made twice at one path."""
    n = 1
    while eal.does_directory_exist(f"{ue.GAME}/Cars/{key}/v{n}"):
        n += 1
    return f"Cars/{key}/v{n}"


def bring(package, path):
    """The file's car into the level, as build_scene.import_car does it: its root actor."""
    scene_actors = ue.actor_sub
    before = {a.get_path_name() for a in scene_actors.get_all_level_actors() if a is not None}
    source = unreal.InterchangeManager.create_source_data(path)
    params = unreal.ImportAssetParameters()
    params.is_automated = True
    params.override_pipelines = [scene.pipeline("/Interchange/Pipelines/DefaultGLTFSceneAssetsPipeline", "TrackAssets", {"collision": False}), scene.GLTF_MATERIALS,
                                 unreal.SoftObjectPath("/Interchange/Pipelines/DefaultSceneLevelPipeline.DefaultSceneLevelPipeline")]
    manager = unreal.InterchangeManager.get_interchange_manager_scripted()
    manager.import_scene(f"{ue.GAME}/{package}/", source, params)
    manager.wait_until_all_tasks_done(False)
    added = [a for a in scene_actors.get_all_level_actors() if a is not None and a.get_path_name() not in before]
    root = next((a for a in added if a.get_actor_label().startswith("PlayerCar")), None)
    if root is None:
        raise RuntimeError(f"{path}: no PlayerCar among {len(added)} imported actors")
    return root


def close_stand_in(mesh):
    """Rays meet the surface the eye sees: the ray-traced stand-in within a thousandth of the part's size (a dashboard's vents and lips stay), where the engine's own
    choice for a whole car was 25 to 31 mm off."""
    settings = mesh.get_editor_property("nanite_settings").copy()                    # a copy: ue.nanite_settings
    settings.generate_fallback = unreal.NaniteGenerateFallback.ENABLED
    settings.fallback_target = unreal.NaniteFallbackTarget.RELATIVE_ERROR
    settings.fallback_relative_error = 0.1
    mesh.modify()
    mesh.set_editor_property("nanite_settings", settings)
    eal.save_loaded_asset(mesh, False)


def ready(car, copies):
    """The file's own materials on a car, still on the engine's glTF parents, move to the level's copies of those (build_scene.vertex_colour_parent): they have the
    usage flags the parts need, without which the game draws the engine's default material, and the vertex colours."""
    moved = set()
    for component in scene.mesh_components(car):
        for slot in range(component.get_num_materials()):
            worn = component.get_material(slot)
            if not isinstance(worn, unreal.MaterialInstanceConstant) or worn.get_base_material().get_path_name().startswith("/Game/"):
                continue
            mel.set_material_instance_parent(worn, scene.vertex_colour_parent(worn.get_editor_property("parent"), copies))
            mel.update_material_instance(worn)
            eal.save_loaded_asset(worn)
            moved.add(worn.get_name())
    return moved


def fine_normals(car):
    """The windows' normals in 16 bits. In the engine's usual 8 they turn in steps of half a degree, which on paint is nothing; but a window mirrors, and in it straight steel broke at every corner
    of the pane, and the sun on a black printed band fell into flat patches (0.94). Before scene.dress_car, which builds the same meshes without Nanite: Nanite keeps normals its own way."""
    library, done = unreal.EditorStaticMeshLibrary, set()
    for component in scene.mesh_components(car):
        mesh = component.get_editor_property("static_mesh")
        if mesh is None or mesh.get_path_name() in done or not component.get_owner().get_actor_label().startswith("Mdl_Glass"):
            continue
        done.add(mesh.get_path_name())
        settings = library.get_lod_build_settings(mesh, 0)
        settings.use_high_precision_tangent_basis = True
        settings.recompute_normals = False
        mesh.modify()
        library.set_lod_build_settings(mesh, 0, settings)
        eal.save_loaded_asset(mesh, False)
    return len(done)


def soften_faces(looks, path):
    """The drawn faces (dials, radios, screens: one metre to the sheet) from slightly blurred smaller copies, as the number plates have them. From plain ones the fine strokes come and go with the
    upscaler's jitter, and on the move, where it never settles, small print crumbled: double strokes, an 0 like a D. Worked out on the sheets themselves: half the unrest, a tenth less sharp."""
    soft = unreal.TextureMipGenSettings.TMGS_BLUR1
    table = json.load(open(os.path.join(CABIN, "surfaces.json"), encoding="utf-8"))
    drawn = {e.get("name", "") for e in ue.glb_names(path)[1].get("materials", []) if table.get(e.get("extras", {}).get("surface"), {}).get("metres") == 1.0 and table[e["extras"]["surface"]].get("base")}
    changed = 0
    for name in drawn & set(looks):
        picture = mel.get_material_instance_texture_parameter_value(looks[name], "Base")
        if picture is not None and picture.get_editor_property("mip_gen_settings") != soft:
            picture.set_editor_property("mip_gen_settings", soft)
            eal.save_loaded_asset(picture, False)
            changed += 1
    return changed


def soften_plates(car):
    """The number plate stands in the middle of the chase picture, its strokes there a pixel or two wide: from plain mip levels the letters come and go with every frame, from slightly blurred
    ones they hold still. It stays whole in the card's memory: streamed, the Testarossa's was drawn from the smallest level, a grey smear beside the sharp ones of the other cars (0.94)."""
    soft = unreal.TextureMipGenSettings.TMGS_BLUR1
    for component in scene.mesh_components(car):
        for worn in map(component.get_material, range(component.get_num_materials())):
            if not isinstance(worn, unreal.MaterialInstanceConstant) or not worn.get_name().startswith("CarPlate"):
                continue
            picture = mel.get_material_instance_texture_parameter_value(worn, "BaseColorTexture")
            if picture is not None and (picture.get_editor_property("mip_gen_settings") != soft or not picture.get_editor_property("never_stream")):
                picture.set_editor_property("mip_gen_settings", soft)
                picture.set_editor_property("never_stream", True)
                eal.save_loaded_asset(picture, False)


def settle_spares(package, master):
    """The cabin's surfaces are on the car's components; its meshes still name the file's own materials for the same slots, on the engine's glTF parents, which lack the
    flag for Nanite: the packaged game reports each of them as drawn with the engine's default material, among which a real one would go unseen. They go under the
    cabin's master, which has the flag; nothing wears them, so that costs no shader. To be called after ready(), which moves what is worn."""
    spares = 0
    for path in eal.list_assets(f"{ue.GAME}/{package}", recursive=True):
        if "/Materials/" not in path:
            continue
        spare = eal.load_asset(path)
        if isinstance(spare, unreal.MaterialInstanceConstant) and not spare.get_base_material().get_path_name().startswith("/Game/"):
            mel.set_material_instance_parent(spare, master)
            mel.update_material_instance(spare)
            eal.save_loaded_asset(spare)
            spares += 1
    return spares


def under_the_rim(glass, by=0.08):
    """The inner mirror's glass is cut to its housing's opening to a hair, and the housing's positions, rounded and simplified for Nanite, left a seam round it: a row of white dashes against a bright sky.
    `by` cm larger all round it ends under the rim, which stands proud of it."""
    for component in glass.get_components_by_class(unreal.StaticMeshComponent):
        box = component.get_editor_property("static_mesh").get_bounding_box()
        size = [getattr(box.max, axis) - getattr(box.min, axis) for axis in "xyz"]
        glass.set_actor_relative_scale3d(unreal.Vector(*(1 + 2 * by / length if length > 1 else 1 for length in size)))


def mirrors():
    """Over the road in every mirror lies what it sees of its own car (car_mirror_own.py's pictures, M_MirrorView). A glass tells the material which car it is on by its own numbers: 1 the row in
    the pictures, 2 to 4 the paint on the car's side, 5 how far an outer mirror is turned out; number 0, which of the three mirrors it is, comes from the game (AGlpGame::FitOutCockpit)."""
    record, pictures = os.path.join(CABIN, "mirrors.json"), [os.path.join(CABIN, "Textures", f"mirror_{name}.png") for name in ("own", "flank")]
    if not all(os.path.exists(path) for path in (record, *pictures)):
        return
    # Whole in the card's memory at all times ("stay"): the streamer sees a small glass and gave it a small copy, though each car reads but one row of sixteen. For the first half minute of a drive the
    # car's own headrest stood in the inner mirror in torn steps.
    recipe = "|".join([*(stale.stamp(path) for path in pictures), "stay", str(zlib.crc32("".join((scene.MIRROR_HLSL, scene.MIRROR_SOFT_HLSL, scene.MIRROR_LAND_HLSL, scene.MIRROR_OWN_HLSL, scene.MIRROR_FLANK_HLSL, scene.MIRROR_GLASS_HLSL)).encode()))])
    path = "/Game/GrudgeLap/Materials/M_MirrorView"
    if not eal.does_asset_exist(path) or eal.get_metadata_tag(eal.load_asset(path), "GlpMirrors") != recipe:
        glass = scene.mirror_view_material(*(ue.texture("Cabin", f"T_mirror_{name}", file, kind, stay=True) for name, file, kind in zip(("own", "flank"), pictures, ("colour", "linear"))))
        eal.set_metadata_tag(glass, "GlpMirrors", recipe)
        eal.save_loaded_asset(glass, False)
        log("cars: M_MirrorView made again with the cars' own pictures")
    dressed = 0
    for key, entry in json.load(open(record, encoding="utf-8")).items():
        number = KEYS.index(key)
        car = next((a for a in ue.actor_sub.get_all_level_actors() if a is not None and a.actor_has_tag("GLP.Car" + (str(number) if number else ""))), None)
        for actor in scene.descendants(car) if car else ():
            if not (actor.actor_has_tag("GLP.MirrorGlass") or actor.actor_has_tag("GLP.SideMirror")):
                continue
            if actor.actor_has_tag("GLP.MirrorGlass"):
                under_the_rim(actor)
            turn = entry.get("turnR" if "WingGlassR" in actor.get_actor_label() else "turnL", 0.19)
            for component in actor.get_components_by_class(unreal.StaticMeshComponent):
                for i, value in enumerate((entry["row"] + 1, *entry.get("paint", (0.05, 0.05, 0.05)), turn), 1):
                    component.set_default_custom_primitive_data_float(i, float(value))
                dressed += 1
    log(f"cars: {dressed} mirror(s) show their own car")


def cars():
    folder = os.path.join(SOURCES, "Cars")
    files = {key: os.path.join(folder, f"car_{key}.glb") for key in KEYS}
    only = [k for k in os.environ.get("GLP_CARS", "").split(",") if k]
    files = {key: path for key, path in files.items() if os.path.exists(path) and (not only or key in only)}
    if not files:
        log("cars: none made again yet")
        return
    master, live = cabin_master(), live_master()
    copies = {}
    for key, path in files.items():
        tag = "GLP.Car" + (str(KEYS.index(key)) if KEYS.index(key) else "")
        old = next((a for a in ue.actor_sub.get_all_level_actors() if a is not None and a.actor_has_tag(tag)), None)
        mark = "GLP.Stamp=" + "+".join(stale.stamp(p) for p in (path, arms_file(key)) if os.path.exists(p))
        if old is not None and old.actor_has_tag(mark):
            again(key, old, master)
            continue
        if old is None:
            log(f"cars: {tag} ({key}) is not in the level")
            continue
        label, place = old.get_actor_label(), old.get_actor_transform()
        package = room(key)
        car = bring(package, path)
        car.set_actor_label(label)
        car.set_actor_transform(place, False, True)
        fine = fine_normals(car)
        home, scene.GAME = scene.GAME, f"{ue.GAME}/{package}"
        try:
            scene.dress_car(car, level_materials())
        finally:
            scene.GAME = home
        looks = surfaces(package, path, master)
        parts = dressed = 0
        for component in scene.mesh_components(car):
            if component.get_owner().get_actor_label().startswith("Mdl_Cabin_"):
                parts += 1
                close_stand_in(component.get_editor_property("static_mesh"))
            for slot in range(component.get_num_materials()):
                worn = component.get_material(slot)
                name = worn.get_name().removeprefix("MI_") if worn else ""
                if name in looks:
                    component.set_material(slot, looks[name])
                    dressed += 1
        scene.rig_car(car, tag)
        for part in scene.descendants(car):
            # Two men sit in the file: the player's racing driver, and the one in everyday clothes whom the traffic's copies of the car carry (civil_driver.py; GlpCarView.cpp, Clone).
            if part.get_actor_label().startswith("Mdl_Driver"):
                scene.tag(part, "GLP.Civilian" if part.get_actor_label().startswith("Mdl_DriverCivil") else "GLP.Racer")
        dials = gauges(key, package, car, path, live)
        held = arms(key, package, car)
        car.set_editor_property("tags", list(car.get_editor_property("tags")) + [unreal.Name("GLP.Remade"), unreal.Name(mark)])
        hidden = KEYS.index(key) > 0
        for actor in [car] + list(scene.descendants(car)):
            actor.set_actor_hidden_in_game(hidden)
        scene.destroy_with_children(old)
        record = stale.load()
        record[f"Cars/{key}"] = {"source": path, "stamp": stale.stamp(path), "recipe": "car"}
        stale.save(record)
        ready(car, copies)
        soften_plates(car)
        soften_faces(looks, path)
        settle_spares(package, master)
        log(f"cars: {key} as {label} ({tag}), {parts} cabin part(s), {dressed} surface(s) of {len(looks)}, dials: {', '.join(dials) or 'none'}, arms: {held}, {fine} glass mesh(es) with fine normals")
    mirrors()
