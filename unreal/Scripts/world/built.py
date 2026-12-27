"""Everything built or cast in the country (dress.py's steps rural, steel, buildings): one surface shader (shaders/hard.hlsl) for all of it, its instances made
from the materials the glTF files name, and the pieces set where the original's stood (place.py writes the tables)."""
import json
import math
import os
import zlib

import unreal

import buildings_lamps
import rural_bays
import steel_barricades
import ue
from ue import SOURCES, eal, log, mel, scene

BUILT = "Built"
NIGHT = "/Game/GrudgeLap/Materials/MPC_Night"
_masters, _looks, _plants = {}, {}, {}


# ---- the surface -----------------------------------------------------------------------------------------

def plain(name, kind):
    """The 8 x 8 stand-ins (place.py writes them) for a map a material does without."""
    return ue.texture(BUILT, f"T_{name}", os.path.join(SOURCES, BUILT, f"{name}.png"), kind)


def surface(m):
    """hard.hlsl on a material: returns the outputs for ue.finish."""
    node = scene.node
    white, masks, flat = plain("plain_white", "opaque"), plain("plain_masks", "mask"), plain("plain_normal", "normal")
    uv = node(m, unreal.MaterialExpressionTextureCoordinate, -1500, 0)
    finer = node(m, unreal.MaterialExpressionMultiply, -1300, 500)
    mel.connect_material_expressions(uv, "", finer, "A")
    mel.connect_material_expressions(ue.scalar(m, "RustScale", 1.0, -1500, 560), "", finer, "B")
    reads = {}
    for i, (name, kind, default, where) in enumerate((("Base", "opaque", white, uv), ("Orm", "mask", masks, uv), ("Normal", "normal", flat, uv),
                                                      ("Rust", "opaque", white, finer), ("RustOrm", "mask", masks, finer), ("RustNormal", "normal", flat, finer))):
        reads[name] = node(m, unreal.MaterialExpressionTextureSampleParameter2D, -1100, 230 * i - 300, parameter_name=name, texture=default, sampler_type=ue.KIND[kind][2])
        mel.connect_material_expressions(where, "", reads[name], "UVs")
    base = node(m, unreal.MaterialExpressionMultiply, -800, -400)
    mel.connect_material_expressions(ue.vector(m, "Tint", (1.0, 1.0, 1.0, 1.0), -1100, -500), "", base, "A")
    mel.connect_material_expressions(reads["Base"], "RGB", base, "B")
    vertex = node(m, unreal.MaterialExpressionVertexColor, -1100, -700)
    rgba = node(m, unreal.MaterialExpressionAppendVector, -800, -700)
    mel.connect_material_expressions(vertex, "", rgba, "A")
    mel.connect_material_expressions(vertex, "A", rgba, "B")
    made = ue.custom(m, ue.shader("hard.hlsl"), {
        "Base": base, "Orm": (reads["Orm"], "RGB"), "Rust": (reads["Rust"], "RGB"), "RustOrm": (reads["RustOrm"], "RGB"), "Vertex": rgba,
        "Rusty": ue.scalar(m, "Rusty", 0.0, -1100, 1100), "Position": node(m, unreal.MaterialExpressionWorldPosition, -1100, 1200),
        "Chance": node(m, unreal.MaterialExpressionPerInstanceRandom, -1100, 1300), "Noise": ue.texture_object(m, eal.load_asset(f"{ue.GAME}/Ground/Textures/T_noise"), "linear", -1100, 1400),
        "Metal": ue.scalar(m, "Metal", 1.0, -1100, 1550), "Rough": ue.scalar(m, "Rough", 1.0, -1100, 1630), "Wetness": ue.weather(m, "Wetness", -1100, 1700),
        "Up": node(m, unreal.MaterialExpressionVertexNormalWS, -1100, 1800)}, {"Roughness": 1, "Metallic": 1, "Occlusion": 1, "Bare": 1}, description="Built")
    bump = node(m, unreal.MaterialExpressionLinearInterpolate, -200, 300)
    for source, pin, target in ((reads["Normal"], "RGB", "A"), (reads["RustNormal"], "RGB", "B"), (made, "Bare", "Alpha")):
        mel.connect_material_expressions(source, pin, bump, target)
    return dict(base=(made, "return"), normal=bump, roughness=(made, "Roughness"), metallic=(made, "Metallic"), occlusion=(made, "Occlusion"))


def returned_light(m, coefficient, lobe, entrance, soft=False):
    """What a retroreflector sends back of the player's two low beams (build_scene.py RETRO_HLSL), cd/m2. soft: a sign's face, whose white ends just under the picture's white and whose green and black
    stay green and black (0.93; held at four thousand times white, letters, ground and arrows all burned out alike)."""
    node = scene.node

    def night(name, y):
        return node(m, unreal.MaterialExpressionCollectionParameter, -1400, y, collection=eal.load_asset(NIGHT), parameter_name=name)
    code = scene.LOW_BEAM_HLSL + scene.RETRO_HLSL.replace("ALPHA0", f"({lobe:.6g})").replace("COEFFICIENT", f"({coefficient:.6g})").replace("ENTRANCE", entrance).replace("EXTRA", "1.0")
    if soft:
        last = "return min(L * Exposure, 4000.0) / max(Exposure, 1e-8);"
        if code.count(last) != 1:
            raise RuntimeError("build_scene.RETRO_HLSL has changed: the signs' soft end must be fitted to it again")
        code = code.replace(last, "float X = L * Exposure;\nreturn 1.5 * X / (1.5 + X) / max(Exposure, 1e-8);")
    return ue.custom(m, code, {
        "P": node(m, unreal.MaterialExpressionWorldPosition, -1400, 2100), "N": node(m, unreal.MaterialExpressionVertexNormalWS, -1400, 2200), "Cam": node(m, unreal.MaterialExpressionCameraPositionWS, -1400, 2300),
        "LampLeft": night("LampLeft", 2400), "LampRight": night("LampRight", 2500), "Forward": night("LampForward", 2600), "Upward": night("LampUp", 2700), "Candela": night("LampCandela", 2800),
        "On": night("LampOn", 2900), "Gain": night("RetroGain", 3000), "Exposure": node(m, unreal.MaterialExpressionEyeAdaptation, -1400, 3100)}, {}, x=-800, y=2400, size=1, description="Retroreflection")


# How a kind of surface differs from the plain one: "retro" (cd per lux per m2, the lobe in degrees), "glow" (a lens lit from behind, its light a parameter),
# "rough" (a share of the scan's roughness), "specular". Sheeting is beads under a clear, glossy film: as rough as the paint it was scanned as, a low sun behind the player veiled the whole
# sign; and the engine's highlight has so long a tail that even the glossy film's lay over the green four degrees beside the sun's mirror image, where a photograph shows none: a fifth of it is left.
# "wire": as thick as it must be to stay a line. "rope": a modelled rope, which ends where it gets thinner than a pixel and a half: the line that lies in it (steel) goes on alone.
KINDS = {"plain": {}, "wire": dict(wire=True), "rope": dict(rope=True), "sheeting": dict(retro=(70.0, 1.5), rough=0.3, specular=0.1, soft=True), "prism": dict(retro=(500.0, 1.5)), "lit": dict(glow=True), "leaf": dict(two_sided=True)}


def wide(m, y):
    """wire.hlsl on the material m; once for its vertices, once for its pixels."""
    return ue.custom(m, ue.shader("wire.hlsl"), {
        "Away": scene.node(m, unreal.MaterialExpressionWorldPosition, -900, y, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE_NO_OFFSETS),
        "Normal": scene.node(m, unreal.MaterialExpressionVertexNormalWS, -900, y + 100), "Radius": ue.scalar(m, "Radius", 0.75, -900, y + 200)},
        {"Cover": 1, "Share": 1}, x=-500, y=y, description="Wire")


def master(kind):
    if kind not in _masters:
        how = KINDS[kind]
        m = ue.new_material(BUILT, "M_Built" + ("" if kind == "plain" else kind.capitalize()), two_sided=how.get("two_sided", False))
        outputs = surface(m)
        if "retro" in how:
            back = scene.node(m, unreal.MaterialExpressionMultiply, -300, 1200)
            mel.connect_material_expressions(outputs["base"][0], outputs["base"][1], back, "A")
            mel.connect_material_expressions(returned_light(m, *how["retro"], "saturate(2.0 * dot(normalize(N), l))", how.get("soft", False)), "", back, "B")
            outputs["emissive"] = back
        if "specular" in how:
            # Under a low sun a tenth of it: with the sun behind the player a sign far ahead stands level with both of them, three degrees beside the sun's mirror image, and its green went blank.
            outputs["specular"] = ue.custom(m, f"return {how['specular']} * lerp(0.1, 1.0, smoothstep(0.12, 0.50, abs(ResolvedView.AtmosphereLightDirection[0].z)));", {}, {}, x=-400, y=700, size=1,
                                            description="Film")
        if how.get("glow"):
            # Its own light by day; at night, when the picture is a thousand times as open, no more than one and a half times white: a signal's lens was a burnt ball of light wider than its housing (0.96).
            outputs["emissive"] = ue.custom(m, "float X = dot(Glow, float3(0.2126, 0.7152, 0.0722)) * Exposure;\nreturn Glow * 1.5 / (1.5 + X);", {
                "Glow": ue.vector(m, "Glow", (0.0, 0.0, 0.0, 0.0), -900, 900), "Exposure": scene.node(m, unreal.MaterialExpressionEyeAdaptation, -900, 1050)}, {}, x=-400, y=900, description="Glow")
        if how.get("wire"):
            m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
            m.set_editor_property("opacity_mask_clip_value", 0.5)
            outputs["offset"] = (wide(m, 2000), "return")
            holes = ue.custom(m, "return Cover + 0.5 - InterleavedGradientNoise(Parameters.SvPosition.xy, View.StateFrameIndexMod8);", {"Cover": (wide(m, 2400), "Cover")}, {}, x=-200, y=2400, size=1, description="Holes")
            outputs["mask"] = holes
        if how.get("rope"):
            # Opaque and thinner than a pixel it broke into dashes on top of its line. Its shadow and the traced rays keep it whole.
            m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
            m.set_editor_property("opacity_mask_clip_value", 0.5)
            outputs["mask"] = ue.custom(m, """if (GetShadowReplaceState() || GetRayTracingQualitySwitch()) return 1.0;
float pixel = 2.0 * length(Away) / (View.ViewToClip[1][1] * View.ViewSizeAndInvSize.y);
return 0.5 + 2.0 * Radius / pixel - lerp(1.3, 1.9, InterleavedGradientNoise(Parameters.SvPosition.xy, View.StateFrameIndexMod8));""", {
                "Away": scene.node(m, unreal.MaterialExpressionWorldPosition, -900, 2000, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE_NO_OFFSETS),
                "Radius": ue.scalar(m, "Radius", 1.27, -900, 2100)}, {}, x=-500, y=2000, size=1, description="Rope")
        _masters[kind] = ue.finish(m, **outputs)
    return _masters[kind]


def line():
    """A power line's conductor: drawn a pixel wide where it is thinner, and as much paler by its opacity (0.93). With holes in its mask it stood before the sky as a beaded rope and before the woods
    as a pale one, six to twenty times too strong: no opaque line is right before both. Old aluminium is dark (0.96): as pale as new metal three wires were one strip of tape before the hills and
    gone before the sky, the reverse of every photograph."""
    if "line" not in _masters:
        # Out of the front layer of the translucent things, which gets traced reflections of its own: one line in the picture would set off that whole pass.
        # It writes its motion and depth, down to the faintest pixel (the clip value): without them the upscaler took the wires' past from where the sky behind them had been, and in every bend each wire broke up into
        # rows of dashes.
        m = ue.new_material(BUILT, "M_BuiltLine", blend_mode=unreal.BlendMode.BLEND_TRANSLUCENT, translucency_lighting_mode=unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING,
                            allow_front_layer_translucency=False, output_translucent_velocity=True, opacity_mask_clip_value=0.02)
        # Outward: for a line close behind the loop's grating (ropes) the way out of the loop there, nothing for any other. Looked at that way it shows only as far as the grating lets through.
        outward = ue.vector(m, "Outward", (0.0, 0.0, 0.0, 0.0), -900, 2700)
        outward.set_editor_property("use_custom_primitive_data", True)
        outward.set_editor_property("primitive_data_index", 0)
        share = ue.custom(m, "float o = dot(normalize(Away), Outward.xyz); return Share * (o > 0.0 ? 0.78 * saturate((o - 0.45) / 0.55) : 1.0);", {
            "Away": scene.node(m, unreal.MaterialExpressionWorldPosition, -900, 2800, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE_NO_OFFSETS),
            "Outward": outward, "Share": (wide(m, 2400), "Share")}, {}, x=-200, y=2400, size=1, description="Behind the grating")
        _masters["line"] = ue.finish(m, usages=("instances",), base=ue.vector(m, "Tint", (0.095, 0.095, 0.10, 1.0), -400, 0), roughness=0.6, specular=0.3,
                                     offset=(wide(m, 2000), "return"), opacity=share)
    return _masters["line"]


def pane():
    """A window's glass: dark and smooth; the room behind it is the mesh's own."""
    if "pane" not in _masters:
        m = ue.new_material(BUILT, "M_Pane", blend_mode=unreal.BlendMode.BLEND_TRANSLUCENT, translucency_lighting_mode=unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
        _masters["pane"] = ue.finish(m, usages=("instances",), base=ue.vector(m, "Tint", (0.02, 0.028, 0.026, 1.0), -400, 0), roughness=ue.scalar(m, "Rough", 0.05, -400, 200), specular=0.5,
                                     opacity=ue.scalar(m, "Opacity", 0.32, -400, 300))
    return _masters["pane"]


# Slots whose surface is not the plain one; everything else follows from the file's own material.
SURFACES = {"W_Rural_Wire": "wire", "W_Rural_Barb": "rope", "W_Rural_Reflector": "prism", "W_Rural_Sign": "sheeting", "W_Steel_SignFace": "sheeting", "W_Steel_GuideFace": "sheeting", "W_Steel_WayFace": "sheeting", "W_Steel_LampGreen": "lit", "W_Steel_Rope": "rope", "W_Steel_Rod": "rope"}
RADII = {"W_Rural_Barb": 0.58}      # cm, where it is not the rope's own: a strand of barbed wire is thinner, but its barbs shall be seen as far as they can be, from about six metres


def looks(package, path, plant=None):
    """The materials of a .glb by slot name, as instances of the surface above. plant: makes the package's leaf material for slots drawn from its palette."""
    _, doc = ue.glb_names(path)
    images, textures = doc.get("images", []), doc.get("textures", [])
    made = {}
    for entry in doc.get("materials", []):
        name = entry["name"]
        if name in _looks:
            made[name] = _looks[name]
            continue
        pbr = entry.get("pbrMetallicRoughness", {})
        extras = entry.get("extras", {})

        def file(texture):
            return os.path.normpath(os.path.join(os.path.dirname(path), images[textures[texture["index"]]["source"]]["uri"])) if texture else None
        base = pbr.get("baseColorTexture")
        if base and base.get("texCoord") == 1:
            made[name] = _looks[name] = plant(package, file(base))
            continue
        maps = {}
        for parameter, source, kind in (("Base", file(base), "opaque"), ("Orm", file(pbr.get("metallicRoughnessTexture")), "mask"), ("Normal", file(entry.get("normalTexture")), "normal")):
            if source:
                maps[parameter] = ue.texture(package, "T_" + os.path.splitext(os.path.basename(source))[0].removeprefix("T_"), source, kind, flip_green=kind == "normal")
        scalars = {"Metal": pbr.get("metallicFactor", 1.0), "Rough": pbr.get("roughnessFactor", 1.0)}
        if "rust" in extras:
            stem = os.path.normpath(os.path.join(os.path.dirname(path), extras["rust"]))
            for parameter, ending, kind in (("Rust", "_BC.jpg", "opaque"), ("RustOrm", "_ORM.jpg", "mask"), ("RustNormal", "_N.jpg", "normal")):
                maps[parameter] = ue.texture(package, "T_" + os.path.basename(stem).removeprefix("T_") + ending[:-4], stem + ending, kind, flip_green=kind == "normal")
            scalars.update(Rusty=1.0, RustScale=extras.get("rustScale", 1.0))
        vectors = {"Tint": tuple(pbr.get("baseColorFactor", (1.0, 1.0, 1.0, 1.0)))}
        kind = SURFACES.get(name, "leaf" if entry.get("doubleSided") else "plain")
        scalars["Rough"] *= KINDS[kind].get("rough", 1.0)
        if name in RADII:
            scalars["Radius"] = RADII[name]
        if kind == "lit":
            gain = extras.get("emissive", 1.0) * 1000.0
            vectors["Glow"] = tuple(c * gain for c in entry.get("emissiveFactor", (0.0, 0.0, 0.0))) + (0.0,)
        made[name] = _looks[name] = ue.instance(package, "MI_" + name.removeprefix("W_"), master(kind), scalars=scalars, vectors=vectors, textures=maps)
    return made


# ---- the pieces ------------------------------------------------------------------------------------------

def rows(name):
    path = os.path.join(SOURCES, "Scatter", f"{name}.f32")
    return ue.floats(path, 9) if os.path.exists(path) else []


def world_props(*kinds):
    """The simulation's props of some kinds (world.json): label, position in Unreal's centimetres, yaw."""
    for p in json.load(open(os.path.join(SOURCES, "Data", "world.json")))["props"]:
        if p["kind"] in kinds:
            x, y, z = p["position"]
            yield p["kind"], p["label"], (x * 100.0, -z * 100.0, y * 100.0), p["yaw"]


def export_actors():
    """The export's own things: what hangs directly from its root."""
    for actor in ue.actor_sub.get_all_level_actors():
        parent = actor.get_attach_parent_actor()
        if parent is not None and parent.get_actor_label() == "GrudgeLapWorld":
            yield actor


def clear(*kinds):
    """Removes the export's actors of some prop kinds, by their places: only the first of equal labels kept its name in the export."""
    places = [(at[0], at[1]) for _, _, at, _ in world_props(*kinds)]
    count = 0
    for actor in list(export_actors()):
        if actor.get_actor_label().startswith(tuple(k + "-" for k in kinds) + ("_Node3D_",)):
            at = actor.get_actor_location()
            if any(abs(at.x - x) < 30.0 and abs(at.y - y) < 30.0 for x, y in places):
                scene.destroy_with_children(actor)
                count += 1
    if count not in (0, len(places)):   # 0: the level was dressed before
        log(f"{'/'.join(kinds)}: {count} of the export's {len(places)} removed")
    return count


def tagged(tag):
    return next((a for a in ue.actor_sub.get_all_level_actors() if a.actor_has_tag(tag)), None)


def piece(package, file, preserve=None, fallback=0.05, nanite=True, trim=None):
    """One file's mesh and its materials."""
    path = os.path.join(SOURCES, package, file)
    return next(iter(ue.meshes(package, path, nanite=nanite, preserve=preserve, fallback=fallback, trim=trim).values())), path


def spread(files, placed):
    """Which rows of a placement table go to which of a kind's variants."""
    groups = {f: [] for f in files}
    for row in placed:
        groups[files[min(int(row[8] * len(files)), len(files) - 1)]].append(row)
    return groups


def place(label, package, files, table, plant=None, folder="World/Built", preserve=None, tag=None, **how):
    """A placement table spread over a kind's variants, one instanced component each (how: ue.instances). tag: what the game finds them by, to break them; a variant that is broken
    already has none."""
    files = [f for f in files if os.path.exists(os.path.join(SOURCES, package, f))]
    placed = rows(table)
    if not files or not placed:
        log(f"{label}: nothing ({len(files)} file(s), {len(placed)} place(s))")
        return 0
    for file, group in spread(files, placed).items():
        if group:
            mesh, path = piece(package, file, preserve)
            ue.instances(f"{label}-{os.path.splitext(os.path.basename(file))[0]}", mesh, ue.transforms(group), materials=looks(package, path, plant), folder=folder, tag=None if "broken" in file else tag, **how)
    log(f"{label}: {len(placed)} on {len(files)} mesh(es)")
    return len(placed)


# ---- the ranch country: fences, poles, posts, the branch line and its train, hay -------------------------

TRAIN = ("locomotive", "boxcar_1", "hopper", "tankcar", "flatcar", "boxcar_2")   # GLP.Train0 (the locomotive) to GLP.Train5
ROADSIDE = {"gate": "GLP.Roadside.Gate", "mailbox": "GLP.Roadside.Mailbox", "way": "GLP.Roadside.Marker"}      # which of the small things (place.py) give way to a car


def parts(plant):
    """What the roadside breaks into (rural_parts.py): one actor a piece, hidden and far below the ground, where the game finds its mesh and its materials by the tag GLP.Part.<name>.
    GLP.PartStood: where the piece stood, an FTransform in the whole mesh's own space (x, y, z, and the quaternion's x, y, z, w); not for what lies where the blow lays it. GLP.PartMass: kg."""
    folder = os.path.join(SOURCES, "Rural", "parts")
    with open(os.path.join(SOURCES, "Rural", "manifest.json"), encoding="utf-8") as f:
        book = json.load(f)
    files = sorted(f for f in os.listdir(folder) if f.endswith(".glb")) if os.path.isdir(folder) else []
    for file in files:
        name, entry = file[:-4], book[f"parts/{file}"]
        mesh, path = piece("Rural", f"parts/{file}", trim=0.5)
        # The steel things' pieces wear the steel package's materials.
        package = "Steel" if any(slot.startswith("W_Steel_") for slot in entry["materials"]) else "Rural"
        actor = ue.spawn(f"Rural-Part-{name}", mesh, (0.0, 0.0, -5000.0), folder="World/Built/Parts", materials=looks(package, path, plant))
        tags = [f"GLP.Part.{name}", f"GLP.PartMass={entry['kg']:g}"] + (["GLP.PartStood=" + ",".join(f"{v:g}" for v in entry["stood"])] if "stood" in entry else [])
        actor.set_editor_property("tags", [unreal.Name(t) for t in tags])
        actor.set_actor_hidden_in_game(True)
        component = actor.static_mesh_component
        component.set_mobility(unreal.ComponentMobility.MOVABLE)
        component.set_collision_profile_name("NoCollision")                       # ue.spawn's setting alone is lost on loading: a static mesh actor takes its mesh's profile again
        component.set_editor_property("visible_in_ray_tracing", False)
        component.set_editor_property("affect_distance_field_lighting", False)
    log(f"Rural-Part: {len(files)} pieces")


def fence_lines(label, files, table):
    """The wires of a fence as lines of the power line's kind. A strand is a quarter of a rendered pixel at twenty metres: in motion the fence had no wires, only dashes that jumped (0.98). The modelled
    strands end where they get that thin (W_Rural_Barb) and these go on. One component a variant, as many pieces for every bay, in the bays' own order: when a car takes a bay away, the game finds its
    lines by the tag and by their numbers (GlpRoadside.cpp, Show)."""
    with open(os.path.join(SOURCES, "Rural", "fences", "strands.json")) as f:
        strands = json.load(f)
    mesh, path = piece("Rural", "poles/wire_1m.glb", nanite=False)
    radius = 0.30                                                                                   # cm: the two twisted wires as wide as they are on the average, and something for the barbs
    surface = ue.instance(BUILT, "MI_FenceLine", line(), scalars={"Radius": radius}, vectors={"Tint": (0.055, 0.045, 0.038, 1.0)})
    count = 0
    for file, group in spread([f for f in files if os.path.exists(os.path.join(SOURCES, "Rural", f))], rows(table)).items():
        name = os.path.splitext(os.path.basename(file))[0]
        if not group or name not in strands:
            continue
        pieces = []
        for bay in ue.transforms(group):
            for strand in strands[name]:
                points = [unreal.MathLibrary.transform_location(bay, unreal.Vector(x * 100.0, z * 100.0, y * 100.0)) for x, y, z in strand]
                pieces += [unreal.Transform((a + b) * 0.5, unreal.MathLibrary.make_rot_from_z(b - a), unreal.Vector(radius / 0.75, radius / 0.75, (b - a).length() / 100.0)) for a, b in zip(points, points[1:])]
        ue.instances(f"{label}-{name}", mesh, pieces, materials={slot: surface for slot in looks("Rural", path)}, shadows=False, folder="World/Built", hierarchical=False, cull=150.0, wind=150.0,
                     tag=f"GLP.FenceLines.{piece('Rural', file)[0].get_name()}")
        count += len(pieces)
    log(f"{label}: {count} pieces")


def rural(plant):
    def variants(stem, count, *more):
        return [f"{stem}_{i + 1}.glb" for i in range(count)] + [f"{stem}_{m}.glb" for m in more]
    ue.remove(["Fences*", "PowerLines*", "PowerLineWires", "MarkerPosts*", "Railway", "Field-*", "Rural-*", "Rocks-*", "Train"])
    # The fields' copies lost their names in the export: they stand at the world's origin.
    for actor in list(export_actors()):
        if actor.get_actor_label().startswith("_Node3D_") and actor.get_actor_location().length() < 1.0 and actor.get_attached_actors():
            scene.destroy_with_children(actor)
    place("Rural-FenceBuck", "Rural", rural_bays.files("fence_buck"), "fence_buck", cull=900, tag="GLP.Roadside.RailFence")
    place("Rural-FenceWire", "Rural", rural_bays.files("fence_wire"), "fence_wire", plant=plant, cull=500, tag="GLP.Roadside.WireFence")   # keeping its area blew the wire up into brown shards
    fence_lines("Rural-FenceBuckLines", rural_bays.files("fence_buck"), "fence_buck")
    fence_lines("Rural-FenceWireLines", rural_bays.files("fence_wire"), "fence_wire")
    place("Rural-FenceBuckEnd", "Rural", ["fences/fence_buck_end.glb"], "fence_buck_end", cull=900, tag="GLP.Roadside.RailFenceEnd")
    place("Rural-FenceWireEnd", "Rural", ["fences/fence_wire_end.glb"], "fence_wire_end", plant=plant, cull=500, tag="GLP.Roadside.WireFenceEnd")
    for name, table, stem, count in (("Pole", "poles", "pole", 6), ("LinePole", "line_poles", "pole", 6), ("YardPole", "yard_poles", "yard_pole", 2)):
        place(f"Rural-{name}", "Rural", variants(f"poles/{stem}", count), table, ray_traced=True, tag="GLP.Roadside.Pole")
    place("Rural-GuyAnchor", "Rural", ["poles/guy_anchor.glb"], "guy_anchor", cull=500, tag="GLP.Roadside.Pole")
    place("Rural-ServiceMast", "Rural", variants("poles/service_mast", 2), "service_mast", cull=500)
    place("Rural-RanchBoard", "Rural", variants("small/ranch_board", 2), "ranch_board", cull=900)
    place("Rural-RanchPost", "Rural", ["small/ranch_post.glb"], "ranch_post", cull=900, tag="GLP.Roadside.Pole")
    place("Rural-Track", "Rural", variants("railway/track", 4), "railway", plant=plant, cull=900)
    place("Rural-Crossing", "Rural", variants("railway/crossing", 2), "crossing")
    place("Rural-Bale", "Rural", variants("hay/round", 5), "hay_round", plant=plant, preserve="area", ray_traced=True)
    place("Rural-Windrow", "Rural", variants("hay/windrow", 3), "hay_windrow", plant=plant, preserve="area", cull=500)
    place("Rural-Plough", "Rural", variants("fields/plough", 3), "field_plough", plant=plant, preserve="area", cull=330)
    place("Rural-PloughEnd", "Rural", ["fields/plough_end.glb"], "field_plough_end", plant=plant, preserve="area", cull=330)
    place("Rural-Rock", "Rural", variants("rocks/rock", 6), "rock", cull=260)
    cows()
    for table in sorted(f[:-4] for f in os.listdir(os.path.join(SOURCES, "Scatter")) if f.startswith("small_")):
        place(f"Rural-{table}", "Rural", [f"small/{table[6:]}.glb"], table, plant=plant, cull=500, tag=ROADSIDE.get("way" if "_Way_" in table else table[6:].split("_")[0]))
    solid = rows("left_solid")
    ue.remove(["Rural-LeftSolid"])
    if solid:                                                               # what is higher than a bumper stops a car: posts nobody sees (rural_left.py, as for the parked cars)
        mesh, _ = piece("Rural", "poles/wire_1m.glb", nanite=False)
        component = ue.instances("Rural-LeftSolid", mesh, ue.transforms(solid), default=line(), shadows=False, folder="World/Built", hierarchical=False, tag="GLP.Roadside.Pole")
        component.set_visibility(False)
        component.set_hidden_in_game(True)

    # The conductors: one-metre pieces stretched from point to point; the black cables to the farms' walls and the guys likewise, each of its own thickness (rural_lines.py).
    mesh, path = piece("Rural", "poles/wire_1m.glb", nanite=False)
    for label, table, thick, tint in (("Wires", "wires", 1.0, None), ("ServiceCables", "wires_service", 1.45, (0.022, 0.022, 0.024, 1.0)), ("Guys", "wires_guy", 0.65, (0.20, 0.20, 0.195, 1.0))):
        pieces = []
        for x0, y0, z0, x1, y1, z1 in ue.floats(os.path.join(SOURCES, "Scatter", table + ".f32"), 6):
            way = unreal.Vector((x1 - x0) * 100.0, (z1 - z0) * 100.0, (y1 - y0) * 100.0)
            middle = unreal.Vector((x0 + x1) * 50.0, (z0 + z1) * 50.0, (y0 + y1) * 50.0)
            pieces.append(unreal.Transform(middle, unreal.MathLibrary.make_rot_from_z(way), unreal.Vector(thick, thick, way.length() / 100.0)))
        if pieces:
            surface = line() if tint is None else ue.instance(BUILT, f"MI_{label}", line(), scalars={"Radius": 0.75 * thick}, vectors={"Tint": tint})
            # Its material moves its vertices as far as it is drawn (ue.instances, wind).
            ue.instances(f"Rural-{label}", mesh, pieces, materials={slot: surface for slot in looks("Rural", path)}, shadows=False, folder="World/Built", cull=700.0, wind=700.0)
    # The farms' lights hang on what stands there: poles and barn walls. The export's seven stood alike on posts of their own in the grass. The game lights whatever has the tag.
    for actor in list(ue.actor_sub.get_all_level_actors()):
        if actor.actor_has_tag("GLP.YardLamp"):
            scene.destroy_with_children(actor)
    mesh, path = piece("Rural", "poles/yard_lamp.glb")
    for i, (x, y, z, yaw, *_) in enumerate(ue.floats(os.path.join(SOURCES, "Scatter", "yard_lamp.f32"), 9)):
        ue.spawn(f"Rural-YardLamp-{i}", mesh, (x * 100.0, z * 100.0, y * 100.0), yaw, folder="World/Built", materials=looks("Rural", path), tag="GLP.YardLamp")

    # The game moves the train's vehicles by their tags, hangs the headlamp on the first and shows them only while the train runs: any place will do.
    for i, name in enumerate(TRAIN):
        mesh, path = piece("Rural", f"train/{name}.glb")
        actor = ue.spawn(f"Rural-Train{i}", mesh, (-34450.0 - 1550.0 * i, 17400.0, 0.0), folder="World/Built/Train", materials=looks("Rural", path), tag=f"GLP.Train{i}")
        actor.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
        if i == 0:
            scene.tag(actor, "GLP.Diesel")                                     # the game leaves the steam engine's sound out
    signs("Crossbuck", lambda label: "railway/crossbuck.glb", "Rural")
    parts(plant)


def cow_material():
    """The cows' own surface: the two poses of rural_cow.py blended by the primitive's data (0 Lift, 1 Stride, 2 Gait, 3 Phase; the game sets them, GlpGame.cpp
    SyncCows)."""
    node = scene.node
    m = ue.new_material(BUILT, "M_Cow", shading_model=unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    white, masks, flat = plain("plain_white", "opaque"), plain("plain_masks", "mask"), plain("plain_normal", "normal")
    reads = {}
    for i, (name, kind, default) in enumerate((("Base", "opaque", white), ("Orm", "mask", masks), ("Normal", "normal", flat))):
        reads[name] = node(m, unreal.MaterialExpressionTextureSampleParameter2D, -1100, 230 * i - 300, parameter_name=name, texture=default, sampler_type=ue.KIND[kind][2])
    data = {}
    for i, (name, default) in enumerate((("Lift", 0.0), ("Stride", 0.0), ("Gait", 0.0), ("Phase", 0.0))):
        data[name] = node(m, unreal.MaterialExpressionScalarParameter, -1500, 100 * i, parameter_name=name, default_value=default, use_custom_primitive_data=True, primitive_data_index=i, group="Cow")
    pose = {k: node(m, unreal.MaterialExpressionTextureCoordinate, -1500, 500 + 100 * i, coordinate_index=i + 1) for i, k in enumerate("ABC")}
    local = node(m, unreal.MaterialExpressionLocalPosition, -1500, 900)
    offset = ue.custom(m, ue.shader("cow.hlsl"), {"A": pose["A"], "B": pose["B"], "Local": local, "Seconds": node(m, unreal.MaterialExpressionTime, -1500, 1000), **data}, {}, x=-900, y=700, description="Cow")
    world = node(m, unreal.MaterialExpressionTransform, -500, 700, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL, transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    mel.connect_material_expressions(offset, "", world, "")
    normal = ue.custom(m, ue.shader("cow_normal.hlsl"), {"Bump": (reads["Normal"], "RGB"), "B": pose["B"], "C": pose["C"], "Lift": data["Lift"]}, {}, x=-700, y=300, description="Cow normal")
    base = node(m, unreal.MaterialExpressionMultiply, -500, -300)
    mel.connect_material_expressions(reads["Base"], "RGB", base, "A")
    mel.connect_material_expressions(node(m, unreal.MaterialExpressionVertexColor, -900, -500), "", base, "B")
    return ue.finish(m, base=base, roughness=(reads["Orm"], "G"), specular=0.35, normal=normal, offset=world)


# The herd's coats (rural_cow.py, rural_coats.py): Herefords, Angus and their crosses, one in seven the belted red one of the model. DEAL has a letter for each cow of world.json, in its
# order, dealt over their places so that no two alike stand within thirty metres of each other.
COATS = {"r": "red", "h": "hereford", "c": "cherry", "u": "auburn", "a": "angus", "b": "baldy", "k": "brockle", "f": "buff"}
DEAL = "kruubruhafbcahcfbahrbkahrcfhhkabchrab"
# Where each stands at rest, degrees: the simulation's own headings showed a driver on the road every second one broadside, a row of cut-outs (0.96). These turn them in and away, half and quarter round; those
# nearer to the road than 25 m keep theirs, for they are the ones it may set moving, and then the game gives them the simulation's heading.
RESTING = (-120, 146, -74, 159, -46, 1, -131, -165, -15, 131, -145, 24, 60, -115, 81, 137, -106, 79, -74, 59, -164, 121, -19, 144, -56, 80, 168, -124, 120, 90, -75, 154, -83, 102, -54, 49, -150)


def cows():
    """One actor a cow of the simulation's herd (tag GLP.Cow): the game sets each where the herd has her."""
    clear("Cow")
    ue.remove(["Cow-*"])
    parent = cow_material()
    looks_of, meshes_of = {}, {}
    for pose in ("red", "dark", "fawn"):                                 # the meshes are named after the coats they were made with; any coat fits any of them
        meshes_of[pose], path = piece("Rural", f"cow/cow_{pose}.glb", fallback=0.15)
    for coat in COATS.values():
        maps = {p: ue.texture("Rural", f"T_{f}", os.path.join(SOURCES, "Rural", "textures", f"{f}.jpg"), k, flip_green=k == "normal")
                for p, f, k in (("Base", f"cow_{coat}_BC", "opaque"), ("Orm", "cow_ORM", "mask"), ("Normal", "cow_N", "normal"))}
        looks_of[coat] = ue.instance("Rural", f"MI_Rural_Cow{coat.capitalize()}", parent, textures=maps)
    for i, (_, _, (x, y, z), yaw) in enumerate(world_props("Cow")):
        pose = ("red", "dark", "red", "fawn", "red", "red", "dark")[i * 5 % 7]
        actor = ue.spawn(f"Cow-{i}", meshes_of[pose], (x, y, z - 2.0), RESTING[i] if i < len(RESTING) else yaw, folder="World/Built/Cows", default=looks_of[COATS[DEAL[i % len(DEAL)]]], tag="GLP.Cow")
        component = actor.static_mesh_component
        component.set_mobility(unreal.ComponentMobility.MOVABLE)
        size = 0.94 + 0.10 * (i * 0.618 % 1.0)
        actor.set_actor_scale3d(unreal.Vector(size, size, size))
        for slot, value in enumerate((1.0 if i % 4 == 1 else 0.0, 0.0, 0.0, i * 0.618 % 1.0)):
            component.set_default_custom_primitive_data_float(slot, value)
    log(f"cows: {i + 1}")


def signs(kind, choose, package):
    """The props a car can knock over, one actor each with the tag the game finds them by (AGlpGame::MapProps)."""
    clear(kind)
    ue.remove([f"{kind}-*"])                                             # an earlier run's: those are not the export's
    count = 0
    aside = steel_barricades.stand(SOURCES)[1] if kind == "Sign" else {}
    for i, (_, label, at, yaw) in enumerate(world_props(kind)):
        file = choose(label)
        if file is None:
            continue
        at = tuple(100.0 * v for v in aside[i]) if i in aside else at       # the game knows its picture within 2.5 m of the prop (MapProps)
        mesh, path = piece(package, file)
        actor = ue.spawn(f"{kind}-{count}", mesh, at, yaw, folder="World/Built/Signs", materials=looks(package, path), tag="GLP.Prop")
        actor.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
        count += 1
    log(f"{kind}: {count}")


# ---- the stunt road's steel and the road signs -----------------------------------------------------------

SIGNS = {"90>": "SM_Sign_Curve90R", "90<": "SM_Sign_Curve90L", "DIP": "SM_Sign_Dip", "60": "SM_Sign_Limit60", "->": "SM_Sign_Chevron"}
GANTRIES = {"START": "SM_Gantry_Start", "SPEED/STUNT": "SM_Gantry_SpeedStunt", "CHECKPOINT": "SM_Gantry_Checkpoint"}
# The structures' parts lie about one origin on the ground, their axes the world's (steel_loop.py, steel_bridge.py: metres, x east, z south).
STRUCTURES = {"SM_Loop_": (35.73, 442.87), "SM_Drawbridge_": (238.56, 337.47), "SM_Overpass_Final_": (-39.26, -0.30), "SM_Overpass_Stunt_": (-296.43, 397.06)}


def grating():
    """The loop's floor, twice in the same place: the export's own mesh in the masked material and a plain copy of it (Nanite draws nothing translucent) in the veil (build_scene.py, GRATING_HLSL)."""
    ue.remove(["Steel-Grating*"])
    decks = [a for a in export_actors() if a.get_actor_label().startswith("LoopDeck-")]
    if not decks:
        log("grating: the level has no LoopDeck")
        return
    whole, veil = scene.grating_material(), scene.grating_veil()
    for deck in decks:
        for component in scene.mesh_components(deck):
            for slot in range(component.get_num_materials()):
                component.set_material(slot, whole)
            mesh = component.get_editor_property("static_mesh")
            # The copy is named after the deck's shape: another export's deck gets a copy of its own, for an asset cannot be made again under the name of one deleted in the same session.
            box = mesh.get_bounding_box()
            shape = [round(v, 1) for corner in (box.min, box.max) for v in (corner.x, corner.y, corner.z)]
            path = f"{ue.GAME}/Steel/Veil/SM_LoopVeil_{zlib.crc32(json.dumps(shape).encode()):08x}"
            copy = eal.load_asset(path) if eal.does_asset_exist(path) else eal.duplicate_asset(mesh.get_path_name().split(".")[0], path)
            if copy.get_editor_property("nanite_settings").enabled:
                ue.nanite_settings(copy, False, None, None, True)
            made = ue.spawn(f"Steel-Grating-{deck.get_actor_label()}", copy, folder="World/Built/Steel", default=veil)
            made.set_actor_transform(component.get_world_transform(), False, False)
            # Shadows, traced light and reflections have the whole deck in the other mesh.
            for name in ("cast_shadow", "visible_in_ray_tracing", "affect_distance_field_lighting", "affect_dynamic_indirect_lighting"):
                made.static_mesh_component.set_editor_property(name, False)
            log(f"grating: {deck.get_actor_label()} and its veil {path}")


def ropes():
    """The loop's guys and braces and the bridge's ropes as lines of the power line's kind, inside the modelled ones, which are thinner than a pixel from fifteen metres on and break into dashes: the
    lines come out where that happens. One component a line: translucent things are drawn in the order of their middles, and a guy may stand before the loop's veil or behind it. A brace lies too
    close to the veil for that order: it is always drawn after it and dims itself where it is seen through the grating (line, Outward)."""
    ue.remove(["Steel-Ropes*"])
    for name, tint in (("loop", (0.34, 0.33, 0.31, 1.0)), ("loop_rods", (0.50, 0.49, 0.46, 1.0)), ("bridge", (0.26, 0.24, 0.21, 1.0))):
        table = os.path.join(SOURCES, "Steel", f"ropes_{name}.json")
        if not os.path.exists(table):
            log(f"no {table}: python steel_{name.split('_')[0]}.py ropes")
            continue
        mesh, path = piece("Rural", "poles/wire_1m.glb", nanite=False)
        lines = json.load(open(table))
        thick = 0.92 * lines[0][7]
        material = ue.instance(BUILT, f"MI_Rope_{name}", line(), scalars={"Radius": 100.0 * thick}, vectors={"Tint": tint})
        for i, (x0, y0, z0, x1, y1, z1, sag, _, *outward) in enumerate(lines):
            count = max(2, round(math.dist((x0, y0, z0), (x1, y1, z1)) / 2.0))
            points = [unreal.Vector((x0 + (x1 - x0) * k) * 100.0, (z0 + (z1 - z0) * k) * 100.0, (y0 + (y1 - y0) * k - 4.0 * sag * k * (1.0 - k)) * 100.0) for k in (i / count for i in range(count + 1))]
            pieces = [unreal.Transform((a + b) * 0.5, unreal.MathLibrary.make_rot_from_z(b - a), unreal.Vector(thick / 0.0075, thick / 0.0075, (b - a).length() / 100.0)) for a, b in zip(points, points[1:])]
            component = ue.instances(f"Steel-Ropes-{name}-{i}", mesh, pieces, default=material, shadows=False, folder="World/Built/Steel", cull=1200.0, wind=1200.0)
            if outward:
                component.set_default_custom_primitive_data_vector4(0, unreal.Vector4(outward[0], outward[2], outward[1], 0.0))
                component.set_editor_property("translucency_sort_priority", 1)


def steel():
    folder = os.path.join(SOURCES, "Steel")
    files = sorted(f for f in os.listdir(folder) if f.endswith(".glb"))
    turn = {}

    def next_of(stem):
        """The kind's variants in turn, so that no two alike stand next to each other."""
        own = [f for f in files if f == stem + ".glb" or (f.startswith(stem + "_") and len(f) == len(stem) + 6)]
        if not own:
            return None
        turn[stem] = turn.get(stem, -1) + 1
        return own[turn[stem] % len(own)]
    signs("Sign", lambda label: next_of(SIGNS[label]), "Steel")
    horses = steel_barricades.stand(SOURCES)[0]
    for kind, choose in (("Gate", lambda label: next_of(GANTRIES[label])), ("Signpost", lambda label: next_of(GANTRIES[label])), ("Barrier", lambda label: next_of("SM_Barricade"))):
        clear(kind)
        ue.remove([f"Steel-{kind}*"])
        for i, (_, label, at, yaw) in enumerate(world_props(kind)):
            horse = horses[i] if kind == "Barrier" and i < len(horses) else None
            mesh, path = piece("Steel", horse["mesh"] + ".glb" if horse else choose(label))
            if horse:
                at, yaw = (horse["x"] * 100.0, horse["z"] * 100.0, horse["height"] * 100.0), horse["yaw"]
            actor = ue.spawn(f"Steel-{kind}-{i}", mesh, at, yaw, folder="World/Built/Steel", materials=looks("Steel", path), tag="GLP.Roadside.Sawhorse" if kind == "Barrier" else None)
            if horse:                                                                     # it lies on the slope it stands on: the pitch lifts its x, the roll lowers its y
                actor.set_actor_rotation(unreal.Rotator(-math.degrees(math.atan(horse["across"])), math.degrees(math.atan(horse["along"])), yaw), False)
            if kind == "Barrier":
                actor.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)   # the game takes it away when a car has gone through it
    # The bridges, the overpasses and the loop's frame: all of the export's decks, rails and pillars; the loop's grating stays.
    clear("Pier")
    ue.remove(["LoopFrame-Stunt", "Towers", "Slab-*", "Railings-*", "Pillars-*"])
    for stem, (x, z) in STRUCTURES.items():
        parts = [f for f in files if f.startswith(stem)]
        ue.remove([stem + "*"])
        for file in parts:
            mesh, path = piece("Steel", file, fallback=0.03)
            ue.spawn(os.path.splitext(file)[0], mesh, (x * 100.0, z * 100.0, 0.0), folder="World/Built/Steel", materials=looks("Steel", path))
        log(f"{stem}*: {len(parts)} parts")
    grating()
    ropes()
    # The column on the skid pad is a town's water tower. It stood on the bare asphalt as if set down (0.98): now in a ring of kerbs filled with earth (rural_left.py, tower_earth), and those who circle it have
    # hit the bollards round it. The pad's asphalt lies six centimetres over the ground, and the leg's base ring over that.
    clear("Tower")
    ue.remove(["Steel-WaterTower*", "Steel-Bollard-*"])
    for _, _, (x, y, z), _ in world_props("Tower"):
        for name, lift in (("SM_WaterTower", 8.0), ("SM_WaterTowerFoot", 6.0)):
            mesh, path = piece("Steel", name + ".glb")
            ue.spawn(name.replace("SM_", "Steel-"), mesh, (x, y, z + lift), 40.0, folder="World/Built/Steel", materials=looks("Steel", path))
        for i, (way, far, kind) in enumerate(((8.0, 322.0, "B"), (51.0, 338.0, "A"), (97.0, 312.0, "C"), (141.0, 334.0, "A"), (172.0, 318.0, "D"), (217.0, 330.0, "B"), (259.0, 341.0, "C"), (311.0, 316.0, "A"))):
            mesh, path = piece("Steel", f"SM_Bollard_{kind}.glb")
            a = math.radians(way)
            ue.spawn(f"Steel-Bollard-{i}", mesh, (x + math.cos(a) * far, y + math.sin(a) * far, z + 6.0), way - 90.0, folder="World/Built/Steel", materials=looks("Steel", path), tag="GLP.Roadside.Pole")
    # A few more signs, with the second half of the lap (rural_wayside.py). They give way as the marker posts do.
    ue.remove(["Steel-Way*", "Steel-Marker*"])
    for sign, file in (("mile", "Mile"), ("cattle_a", "Cattle_A"), ("cattle_b", "Cattle_B"), ("limit65", "Limit65"), ("winding", "Winding")):
        place(f"Steel-Way-{file}", "Steel", [f"SM_Way_{file}.glb"], f"way_{sign}", folder="World/Built/Steel", cull=700, tag="GLP.Roadside.Marker")
    for colour in ("Amber", "White"):
        place(f"Steel-Marker{colour}", "Steel", [f"SM_Delineator_{colour}_{v}.glb" for v in "ABCDABCDABEFGH"], f"markers_{colour.lower()}", folder="World/Built/Steel", cull=700, tag="GLP.Roadside.Marker")


# ---- the farms, the gas station and the hut --------------------------------------------------------------

# The meshes that take the props' places, in the order of world.json; a house by its colour.
BUILDINGS = {"Barn": ["barn_a", "barn_b", "barn_c"], "House": {"white": ["house_white_a", "house_white_b"], "orange": ["house_orange_a", "house_orange_b"]},
             "Shop": ["station"], "Pump": ["pump_a", "pump_b"], "Hut": ["hut"]}


def building(label, name, at, yaw, tag=None):
    """One building with the glass of its windows, which is a mesh of its own (Nanite draws no translucent surface)."""
    path = os.path.join(SOURCES, "Buildings", f"{name}.glb")
    mesh, path = piece("Buildings", f"{name}.glb", fallback=0.10)
    made = ue.spawn(label, mesh, at, yaw, folder="World/Built/Buildings", materials=looks("Buildings", path), tag=tag)
    glass = os.path.join(SOURCES, "Buildings", f"{name}_glass.glb")
    if os.path.exists(glass):
        for mesh in ue.meshes("Buildings", glass, nanite=False).values():
            window = ue.spawn(f"{label}-Glass", mesh, at, yaw, folder="World/Built/Buildings", default=pane())
            window.static_mesh_component.set_editor_property("cast_shadow", False)
            window.attach_to_actor(made, "", unreal.AttachmentRule.KEEP_WORLD, unreal.AttachmentRule.KEEP_WORLD, unreal.AttachmentRule.KEEP_WORLD)
    if lamps := buildings_lamps.tags(name):
        made.set_editor_property("tags", list(made.get_editor_property("tags")) + [unreal.Name(lamp) for lamp in lamps])
    return made


def buildings():
    ue.remove(["Building-*"])
    # The export's farm lamps hang from the old buildings; rural() has put its own in their place by now. Where that step has not run they are let go here, or they would vanish with the buildings.
    for actor in ue.actor_sub.get_all_level_actors():
        if actor.actor_has_tag("GLP.YardLamp"):
            actor.detach_from_actor(unreal.DetachmentRule.KEEP_WORLD, unreal.DetachmentRule.KEEP_WORLD, unreal.DetachmentRule.KEEP_WORLD)
    folder = os.path.join(SOURCES, "Buildings")
    for kind, names in BUILDINGS.items():
        turn = {}
        clear(kind)
        for i, (_, label, at, yaw) in enumerate(world_props(kind)):
            own = names[label] if isinstance(names, dict) else names
            name = own[turn.get(label, 0) % len(own)]
            turn[label] = turn.get(label, 0) + 1
            building(f"Building-{kind}-{i}", name, at, yaw)
        log(f"{kind}: {sum(turn.values())}")
    # What stands about the farms: the maker's own table (buildings_places.json: file, x, z_south, yaw_degrees), on the drawn ground.
    table = os.path.join(folder, "buildings_places.json")
    replaced = {n for names in BUILDINGS.values() for own in (names.values() if isinstance(names, dict) else [names]) for n in own}
    count = 0
    if os.path.exists(table):
        places = json.load(open(table))
        for entry in places.get("places", places) if isinstance(places, dict) else places:
            name = os.path.splitext(os.path.basename(entry["file"]))[0]
            if name in replaced or name.endswith("_glass"):
                continue
            building(f"Building-Yard-{count}", name, (entry["x"] * 100.0, entry["z_south"] * 100.0, entry.get("height", 0.0) * 100.0), entry["yaw_degrees"])
            count += 1
    log(f"yard pieces: {count}")
