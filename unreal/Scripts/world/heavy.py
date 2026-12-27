"""The traffic's truck and school bus (dress.py's step heavy): Import/World/Heavy/<key>.glb (heavy_truck.py, heavy_bus.py) into the level under the tags GLP.Truck and GLP.Bus, hidden; the game
makes the traffic's copies of them as it does of the cars (FGlpCarView::FromLevel, Clone).

Their colour, dust and rust included, stands in the vertex colours, their roughness in the alpha; the materials here add what is finer than the mesh, and what the weather does.

GLP_HEAVY=<key,...> limits a run; GLP_HEAVY_SHOW="truck=x,y,z,yaw;bus=..." leaves them visible at a place of the level (centimetres, degrees), for pictures."""
import json
import os

import unreal

import cars
import stale
import ue
from ue import SOURCES, eal, log, mel, scene

TAGS = {"truck": "GLP.Truck", "bus": "GLP.Bus"}
FOLDER = os.path.join(SOURCES, "Heavy")

FACE = """float3 n = normalize(Normal), flat = abs(n);
bool alongX = flat.x > flat.y && flat.x > flat.z, alongY = !alongX && flat.y > flat.z;
float2 side = alongX ? Local.yz : alongY ? Local.xz : Local.xy;
"""
STEPS = """float3 px = ddx(Local), py = ddy(Local);
float2 dx = alongX ? px.yz : alongY ? px.xz : px.xy, dy = alongX ? py.yz : alongY ? py.xz : py.xy;
"""

WEAR_HLSL = """// What years of work leave on paint, finer than the mesh: dents, scratches, places where it has gone, runs of dirt down the walls (the film's streaks, turned).
""" + FACE + """float4 wear = float4(0.0, 0.0, 0.5, 0.5);
float run = 0.5;
#if !RAYHITGROUPSHADER
""" + STEPS + """wear = Wear.SampleGrad(WearSampler, side / 150.0, dx / 150.0, dy / 150.0);
float2 tall = float2(1.0 / 310.0, 1.0 / 130.0);
run = Film.SampleGrad(FilmSampler, side.yx * tall + 0.31, dx.yx * tall, dy.yx * tall).r;
#endif
float wall = 1.0 - flat.z;
float gone = smoothstep(0.0, 0.012, wear.r - lerp(1.03, 0.962, Worn)) * (1.0 - Matt);
float stroke = wear.g * Worn * 0.6 * (1.0 - Matt);
float soil = smoothstep(0.58, 0.98, run) * 0.24 * Runs * wall * (1.0 - 0.8 * Wet);
float3 c = Base * (1.0 + (run - 0.5) * 0.26 * Runs * wall);
c = lerp(c, float3(0.20, 0.165, 0.13), soil);
c = lerp(c, c * 1.3 + 0.025, stroke);
c = lerp(c, frac(wear.r * 61.0) > 0.45 ? float3(0.115, 0.046, 0.020) : float3(0.19, 0.17, 0.155), gone);
Roughness = lerp(Rough, 0.82, max(gone, soil));
Coat = CoatIn * (1.0 - gone) * (1.0 - 0.5 * stroke) * (1.0 - 0.6 * soil);
CoatRoughness = lerp(CoatRough, 0.45, 0.6 * soil + 0.35 * stroke) + 0.06 * Runs;
float2 s = (wear.ba - 0.5) * -0.2 * Dents;
Slope = alongX ? float3(0.0, s) : alongY ? float3(s.x, 0.0, s.y) : float3(s, 0.0);
return c;"""

MATT_HLSL = """// Rubber, castings, chassis, bright metal: the mesh's own colour and roughness (alpha) under the road's film, which rain takes off.
""" + FACE + """float2 film = float2(0.5, 0.0);
#if !RAYHITGROUPSHADER
""" + STEPS + """film = Film.SampleGrad(FilmSampler, side / 120.0, dx / 120.0, dy / 120.0).rg;
#endif
// The origin is 61 cm over the road; a wheel's turns with it, so its dust lies evenly.
float low = Turns > 0.5 ? 0.52 : saturate(1.0 - (Local.z + 61.0) / 80.0);
float lies = saturate(Dust * (low * low * (0.50 + 0.55 * film.x) + 0.04 * film.x + (0.05 + 0.4 * low) * film.y)) * (1.0 - 0.75 * Wet);
// Grime sits deepest in what is dark: Deep takes the dark ones further down and keeps their hue.
float3 c = Vertex * pow(max(max(Vertex.r, max(Vertex.g, Vertex.b)), 0.001), Deep) * lerp(0.84, 1.16, film.x);
c = lerp(c, float3(0.27, 0.225, 0.175), lies * 0.7);
c *= 1.0 - 0.35 * Wet * (1.0 - Metal);
// Where the bright metal is rusty or dusty the mesh says so by its roughness.
Metallic = Metal * (1.0 - smoothstep(0.50, 0.80, Rough)) * (1.0 - lies);
Roughness = clamp(lerp(Rough * lerp(0.86, 1.14, film.x), 0.88, lies), 0.03, 1.0);
Roughness = lerp(Roughness, min(Roughness, 0.28 + 0.25 * Roughness), 0.8 * Wet);
return c;"""

LAMP_HLSL = "return Colour * Shine * On;"

SIGNS_HLSL = """// Sign-writing: lines of a sheet of letters, each thrown at right angles onto the paint in front of its place.
TABLE
#if !RAYHITGROUPSHADER
float3 px = ddx(Local) * View.MaterialTextureDerivativeMultiply, py = ddy(Local) * View.MaterialTextureDerivativeMultiply;   // before any branch
#endif
float3 n = normalize(Normal);
int hit = -1;
float2 place = 0.0;
for (int i = 0; i < COUNT; i++)
{
    float3 d = Local - At[i];
    float2 q = float2(dot(d, Right[i]), dot(d, Up[i])) / Size[i].xy;
    if (abs(q.x) < 1.0 && abs(q.y) < 1.0 && abs(dot(d, Out[i])) < Size[i].z && dot(n, Out[i]) > 0.35)
    {
        hit = i;
        place = q;
    }
}
if (hit < 0)
{
    return Vertex;
}
float2 grow = float2(0.5, -0.5) * Cell[hit].zw;
float2 uv = Cell[hit].xy + 0.5 * Cell[hit].zw + place * grow;
#if RAYHITGROUPSHADER
float ink = Letters.SampleLevel(LettersSampler, uv, 2.0).r;
#else
grow /= Size[hit].xy;
float ink = Letters.SampleGrad(LettersSampler, uv, float2(dot(px, Right[hit]), dot(px, Up[hit])) * grow, float2(dot(py, Right[hit]), dot(py, Up[hit])) * grow).r;
#endif
// A little of the paint's own dust and wear stays on the letters.
return lerp(Vertex, Ink[hit] * 0.96 + Vertex * 0.02, ink);"""


def frame(m, kind, x, y):
    """The place, the eye and the normal in the vehicle's own frame."""
    node = scene.node
    if kind == "normal":
        made = node(m, unreal.MaterialExpressionTransform, x, y, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_WORLD, transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_LOCAL)
        source = node(m, unreal.MaterialExpressionVertexNormalWS, x - 200, y)
    else:
        made = node(m, unreal.MaterialExpressionTransformPosition, x, y, transform_source_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD,
                    transform_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_LOCAL)
        source = node(m, unreal.MaterialExpressionWorldPosition if kind == "place" else unreal.MaterialExpressionCameraPositionWS, x - 200, y)
    mel.connect_material_expressions(source, "", made, "")
    return made


def numbers(m, folder, stem, x, y):
    picture = scene.number_map(folder, stem, os.path.join(SOURCES, folder, f"{stem}.png"))
    if folder == "Heavy" and not picture.get_editor_property("never_stream"):
        # Thrown on in the vehicle's own frame, not by the mesh's coordinates, so the streaming cannot tell how large it stands in the picture: it left the lettering a blur at ten metres.
        picture.set_editor_property("never_stream", True)
        eal.save_loaded_asset(picture)
    return scene.node(m, unreal.MaterialExpressionTextureObject, x, y, texture=picture, sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)


def lettered(m, key, colour, local, facing):
    """The paint's colour with the vehicle's sign-writing on it (heavy_lib.Vehicle.write): signs_<key>.json has every line's place, its axes and its cell of the sheet; they stand in the shader."""
    path = os.path.join(FOLDER, f"signs_{key}.json")
    if not os.path.exists(path):
        return colour
    with open(path, encoding="utf-8") as f:
        made = json.load(f)
    lines = made["signs"]
    size = [(*s["half"], s["reach"]) for s in lines]
    row = lambda name, rows: f"static const float{len(rows[0])} {name}[{len(rows)}] = {{ " + ", ".join(f"float{len(r)}(" + ", ".join(f"{v:.5f}" for v in r) + ")" for r in rows) + " };\n"
    table = "".join(row(name, rows) for name, rows in (("At", [s["at"] for s in lines]), ("Right", [s["right"] for s in lines]), ("Up", [s["up"] for s in lines]), ("Out", [s["out"] for s in lines]),
                                                        ("Size", size), ("Ink", [s["ink"] for s in lines]), ("Cell", [s["cell"] for s in lines])))
    return ue.custom(m, SIGNS_HLSL.replace("TABLE", table).replace("COUNT", str(len(lines))), {"Vertex": colour, "Local": local, "Normal": facing, "Letters": numbers(m, "Heavy", made["sheet"], -900, 3700)},
                     {}, x=-700, y=350, description="Sign-writing")


def paint_master(key):
    """The cars' own clear coat (its waves, its film of dust, its beads of rain) with the colour from the mesh and the vehicle's sign-writing, and a working life on top. Where the mesh is rough the coat has gone chalky."""
    m = ue.new_material("Heavy", f"M_HeavyPaint_{key}")
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_FROM_MATERIAL_EXPRESSION)      # a solid paint has one skin (build_scene.py, ONE_SKIN_HLSL)
    m.set_editor_property("use_material_attributes", True)
    node = scene.node
    attributes = node(m, unreal.MaterialExpressionMakeMaterialAttributes, 400, 0)
    mel.connect_material_property(attributes, "", unreal.MaterialProperty.MP_MATERIAL_ATTRIBUTES)
    local, camera, facing = frame(m, "place", -900, 0), frame(m, "eye", -900, 100), frame(m, "normal", -900, 200)
    raw = node(m, unreal.MaterialExpressionVertexColor, -1100, 500)
    matt = ue.custom(m, "return 0.9 * smoothstep(0.45, 0.85, Alpha);", {"Alpha": (raw, "A")}, {}, x=-900, y=500, size=1, description="Chalky")
    finish = {"Metallic": ue.scalar(m, "Metallic", 0.0, -900, 1500), "Roughness": (ue.custom(m, "return max(Alpha, 0.30);", {"Alpha": (raw, "A")}, {}, x=-900, y=600, size=1, description="Rough"))}
    coat = scene.clear_coat(m, local, camera, facing, lettered(m, key, scene.linear_vertex_colour(m, -900, 350), local, facing), matt, finish)
    made = ue.custom(m, WEAR_HLSL, {"Local": local, "Normal": facing, "Base": coat["BaseColor"], "Rough": coat["Roughness"], "CoatIn": coat["ClearCoat"], "CoatRough": coat["ClearCoatRoughness"], "Matt": matt,
                                    "Wear": numbers(m, "Heavy", "wear", -900, 2700), "Film": numbers(m, "Cars", "film", -900, 2900), "Wet": scene.car_wet(m, -900, 3100), "Worn": ue.scalar(m, "Worn", 0.3, -900, 3300),
                                    "Runs": ue.scalar(m, "Runs", 0.6, -900, 3400), "Dents": ue.scalar(m, "Dents", 0.5, -900, 3500)},
                     {"Roughness": 1, "Coat": 1, "CoatRoughness": 1, "Slope": 3}, x=0, y=2700, description="Work")
    turned = node(m, unreal.MaterialExpressionTransform, 150, 2900, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL,
                  transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_TANGENT)
    mel.connect_material_expressions(made, "Slope", turned, "")
    normal = ue.custom(m, "return normalize(float3(Coat.xy / max(Coat.z, 0.2) + Turned.xy, 1.0));", {"Coat": coat["Normal"], "Turned": turned}, {}, x=250, y=2900, description="Dents")
    for pin, (source, output) in scene.one_skin(m, {**coat, "BaseColor": (made, "return"), "Roughness": (made, "Roughness"), "ClearCoat": (made, "Coat"), "ClearCoatRoughness": (made, "CoatRoughness"), "Normal": (normal, "")}).items():
        if not mel.connect_material_expressions(source, output, attributes, pin):
            raise RuntimeError(f"M_HeavyPaint: {pin} was not connected")
    return ue.finish(m, usages=("nanite",))


def matt_master(inside=False):
    """The mesh's colours as they come: the engine's glTF importer (5.8) stores them linear. scene.linear_vertex_colour decodes them once more, which deepens them; the paints' colours in
    heavy_truck.py and heavy_bus.py were matched to photographs through it and need it, rubber, castings, lenses and the cab would only turn black and red."""
    m = ue.new_material("Heavy", "M_HeavyInside" if inside else "M_HeavyMatt")
    raw = scene.node(m, unreal.MaterialExpressionVertexColor, -900, 500)
    made = ue.custom(m, MATT_HLSL, {"Local": frame(m, "place", -900, 0), "Normal": frame(m, "normal", -900, 200), "Vertex": raw, "Rough": (raw, "A"), "Deep": ue.scalar(m, "Deep", 0.6, -900, 350), "Film": numbers(m, "Cars", "film", -900, 700),
                                    "Wet": ue.scalar(m, "Dry", 0.0, -900, 900) if inside else scene.car_wet(m, -900, 900), "Metal": ue.scalar(m, "Metal", 0.0, -900, 1100), "Dust": ue.scalar(m, "Dust", 0.0 if inside else 0.6, -900, 1200),
                                    "Turns": ue.scalar(m, "Turns", 0.0, -900, 1300)}, {"Metallic": 1, "Roughness": 1}, description="Working metal and rubber")
    more = {}
    if inside:
        more["emissive"] = cars.daylight(m, (made, "return"), ue.scalar(m, "Windows", 1.0, -900, 1600), -900, 1500)
    return ue.finish(m, usages=("nanite",), base=(made, "return"), metallic=(made, "Metallic"), roughness=(made, "Roughness"), specular=0.45, **more)


def lamp_master():
    """Clearance and marker lamps: they burn with the vehicle's lamps. (No parameter called Glow: the game takes every material with one for a brake lamp.)"""
    m = ue.new_material("Heavy", "M_HeavyLamp")
    colour = ue.vector(m, "Colour", (0.62, 0.15, 0.006, 1.0), -900, 0)
    lit = ue.custom(m, LAMP_HLSL, {"Colour": colour, "Shine": ue.scalar(m, "Shine", 1.2, -900, 200), "On": cars.lamps_on(m, -900, 300)}, {}, description="Marker lamp")
    return ue.finish(m, usages=("nanite",), base=colour, roughness=0.16, specular=0.5, emissive=cars.shining(m, lit, -100, 200))


def dress(package, vehicle, masters):
    """The materials by their names in the file: the paints, the matt and the bright ones, the lamps."""
    looks = {"H_Paint": ("paint", dict(Worn=0.30, Runs=0.55, Dents=0.45, Dust=0.60, Waves=0.6)), "H_Worn": ("paint", dict(Worn=1.0, Runs=1.0, Dents=1.0, Dust=0.85, Waves=0.6)),
             "H_Matt": ("matt", dict(Metal=0.0, Dust=0.20, Deep=0.60)), "H_Metal": ("matt", dict(Metal=1.0, Dust=0.55, Deep=0.30)), "H_Inside": ("inside", dict(Deep=0.35)), "H_Amber": ("lamp", {}), "H_Red": ("lamp", {})}
    lamps = {"H_Amber": (0.62, 0.150, 0.006, 1.0), "H_Red": (0.42, 0.006, 0.004, 1.0)}
    dressed, missed = 0, set()
    for component in scene.mesh_components(vehicle):
        turns, up = False, component.get_owner()
        while up is not None and up != vehicle:
            turns, up = turns or up.get_actor_label().startswith("Wheel"), up.get_attach_parent_actor()
        for slot in range(component.get_num_materials()):
            worn = component.get_material(slot)
            name = worn.get_name().removeprefix("MI_") if worn else ""
            name = next((k for k in looks if name == k or name.startswith(k + "_")), None)
            if name is None:
                missed.add(worn.get_name() if worn else "none")
                continue
            master, values = looks[name]
            if master == "matt" and turns:
                # A tyre stays darker than the road it dusts itself on.
                values = {**values, "Turns": 1.0, **({"Deep": 0.90, "Dust": 0.20} if name == "H_Matt" else {})}
            component.set_material(slot, ue.instance(package, f"MI_{name}{'_turning' if turns else ''}", masters[master], scalars=values, vectors={"Colour": lamps[name]} if name in lamps else {}))
            dressed += 1
    return dressed, missed


def heavy():
    only = [k for k in os.environ.get("GLP_HEAVY", "").split(",") if k]
    show = {k: [float(v) for v in at.split(",")] for k, _, at in (e.partition("=") for e in os.environ.get("GLP_HEAVY_SHOW", "").split(";") if e)}
    files = {key: os.path.join(FOLDER, f"{key}.glb") for key in TAGS}
    files = {key: path for key, path in files.items() if os.path.exists(path) and (not only or key in only)}
    if not files:
        log("heavy: neither the truck nor the bus is made yet")
        return
    masters = {"matt": matt_master(), "inside": matt_master(inside=True), "lamp": lamp_master()}
    copies = {}
    for key, path in files.items():
        tag, mark = TAGS[key], f"GLP.Stamp={stale.stamp(path)}"
        old = next((a for a in ue.actor_sub.get_all_level_actors() if a is not None and a.actor_has_tag(tag)), None)
        if old is not None and old.actor_has_tag(mark) and key not in show:
            # The same model: only its surfaces are made again, without another copy of its meshes.
            mesh = next(c.get_editor_property("static_mesh") for c in scene.mesh_components(old) if c.get_editor_property("static_mesh"))
            package = "/".join(mesh.get_path_name().split("/")[3:6])                   # /Game/World/Cars/<key>/v<n>/...
            log(f"heavy: {key} stands already ({package}), {dress(package, old, {**masters, 'paint': paint_master(key)})[0]} surface(s) dressed again")
            continue
        package = cars.room(key)
        vehicle = cars.bring(package, path)
        vehicle.set_actor_label(f"Heavy_{key}")
        home, scene.GAME = scene.GAME, f"{ue.GAME}/{package}"
        try:
            scene.dress_car(vehicle, cars.level_materials())
        finally:
            scene.GAME = home
        dressed, missed = dress(package, vehicle, {**masters, "paint": paint_master(key)})
        scene.rig_car(vehicle, tag)
        if key in show:
            x, y, z, yaw = show[key]
            vehicle.set_actor_location_and_rotation(unreal.Vector(x, y, z), unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw), False, True)
        else:                                                                  # hidden with the cars, where they stand
            car = next((a for a in ue.actor_sub.get_all_level_actors() if a is not None and a.actor_has_tag("GLP.Car1")), None)
            if car is not None:
                vehicle.set_actor_transform(car.get_actor_transform(), False, True)
        vehicle.set_editor_property("tags", list(vehicle.get_editor_property("tags")) + [unreal.Name(mark)])
        for actor in [vehicle] + list(scene.descendants(vehicle)):
            actor.set_actor_hidden_in_game(key not in show)
        if old is not None:
            scene.destroy_with_children(old)
        cars.ready(vehicle, copies)
        spares = cars.settle_spares(package, masters["matt"])
        log(f"heavy: {key} ({tag}), {dressed} surface(s) dressed, left as they came: {', '.join(sorted(missed)) or 'none'}; {spares} spare(s)")
