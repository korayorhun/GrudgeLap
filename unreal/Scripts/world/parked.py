"""Cars that stand somewhere (dress.py's step parked, after cars): copies of the level's own, outside, wheels and seats, in a paint of their own and with the dust they have gathered. Places: rural_parked.py."""
import json
import math
import os

import unreal

import built
import cars
import heavy
import shade
import ue
from ue import SOURCES, log, mel, scene

PARKED = "Parked"
maths = unreal.MathLibrary


def worn(material, key, number, entry):
    """The material a parked car wears: its own instance of the level's, where that has a paint or takes dust."""
    if material is None:
        return None
    scalars, vectors = {str(n) for n in mel.get_scalar_parameter_names(material)}, {str(n) for n in mel.get_vector_parameter_names(material)}
    values, colours = {}, {}
    if "Paint" in vectors and entry["paint"]:
        # A paint in a texture keeps its factor and is told the colour through its mask (GlpCarView.cpp, WearColour).
        if "Repainted" in scalars:
            values["Repainted"], colours["Chosen"] = 1.0, (*entry["paint"], 1.0)
        else:
            colours["Paint"] = (*entry["paint"], 1.0)
    if "Dust" in scalars:
        values["Dust"] = entry["dust"] * (entry.get("coat", 1.0) if "Paint" in vectors or "Runs" in scalars else 1.0)
    for name in ("Worn", "Runs"):                                                          # the heavy ones' own (heavy.py): scratches and rust, dirt that ran down the walls
        if name in scalars and name.lower() in entry:
            values[name] = entry[name.lower()]
    if not values and not colours:
        return material
    return ue.instance(PARKED, f"MI_{number}_{material.get_name().removeprefix('MI_')}", material, scalars=values, vectors=colours)


def kept(actor, car):
    """What is seen of a car from outside: its body, its wheels, its seats; nobody sits in it."""
    names = []
    while actor is not None and actor != car:
        names.append(actor.get_actor_label())
        actor = actor.get_attach_parent_actor()
    path = "/".join(reversed(names))
    if "Mdl_Driver" in path or "Socket" in path:
        return False
    return path.startswith(("ModelBody", "Wheel0", "Wheel1", "Wheel2", "Wheel3", "Outside")) or "Mdl_Cabin_Seats" in path


def parked():
    ue.remove(["Parked-*"])
    table = os.path.join(SOURCES, "Scatter", "parked.json")
    if not os.path.exists(table):
        log("parked: no table (place.py)")
        return
    level = [a for a in ue.actor_sub.get_all_level_actors() if a is not None]
    posts = []
    for number, entry in enumerate(json.load(open(table, encoding="utf-8"))):
        index = cars.KEYS.index(entry["car"]) if entry["car"] in cars.KEYS else 0
        tag = heavy.TAGS.get(entry["car"], "GLP.Car" + (str(index) if index else ""))                   # the traffic's truck and bus stand about like the cars
        car = next((a for a in level if a.actor_has_tag(tag)), None)
        if car is None:
            log(f"parked: {entry['car']} is not in the level")
            continue
        rest = car.get_actor_transform()
        parts, wheels = [], {}
        for actor in scene.descendants(car):
            if not kept(actor, car):
                continue
            for component in actor.get_components_by_class(unreal.StaticMeshComponent):
                mesh = component.get_editor_property("static_mesh")
                if mesh is None:
                    continue
                place = maths.make_relative_transform(component.get_world_transform(), rest)
                parts.append((actor.get_actor_label(), component, mesh, place))
                if "Mdl_Wheel" in actor.get_actor_label():
                    box = mesh.get_bounding_box()
                    corners = [maths.transform_location(place, unreal.Vector(x, y, z)) for x in (box.min.x, box.max.x) for y in (box.min.y, box.max.y) for z in (box.min.z, box.max.z)]
                    which = next(int(c) for c in actor.get_actor_label().split("Mdl_Wheel")[1] if c.isdigit())
                    low, high = wheels.get(which, (corners[0], corners[0]))
                    wheels[which] = (unreal.Vector(*(min(getattr(c, k) for c in [low] + corners) for k in "xyz")), unreal.Vector(*(max(getattr(c, k) for c in [high] + corners) for k in "xyz")))
        if len(wheels) < 4:
            log(f"parked: {entry['car']} has {len(wheels)} wheels")
            continue
        middle = {k: (a + b) * 0.5 for k, (a, b) in wheels.items()}
        ahead = (middle[0] + middle[1] - middle[2] - middle[3]) * 0.5                      # wheels 0 and 1 are the front ones (build_scene.rig_car)
        centre = (middle[0] + middle[1] + middle[2] + middle[3]) * 0.25
        sole = min(a.z for a, _ in wheels.values()) + 0.6                                    # a tyre stands a little flat
        turn = entry["nose"] - math.degrees(math.atan2(ahead.y, ahead.x))
        # First the car on its wheels round their middle, then its nose, its tilt and its place.
        onto = unreal.Transform(unreal.Vector(-centre.x, -centre.y, -sole), unreal.Rotator(0.0, 0.0, 0.0), unreal.Vector(1.0, 1.0, 1.0))
        spin = unreal.Transform(unreal.Vector(0.0, 0.0, 0.0), unreal.Rotator(0.0, 0.0, turn), unreal.Vector(1.0, 1.0, 1.0))
        a = math.radians(entry["nose"])
        nose = unreal.Vector(math.cos(a), math.sin(a), entry["pitch"])
        right = unreal.Vector(-math.sin(a), math.cos(a), entry["roll"])
        flat = unreal.Transform(unreal.Vector(0.0, 0.0, 0.0), unreal.Rotator(0.0, 0.0, -entry["nose"]), unreal.Vector(1.0, 1.0, 1.0))
        stands = unreal.Transform(unreal.Vector(entry["x"] * 100.0, entry["z"] * 100.0, entry["height"] * 100.0), maths.make_rot_from_xy(nose, right), unreal.Vector(1.0, 1.0, 1.0))
        chain = maths.compose_transforms(maths.compose_transforms(maths.compose_transforms(onto, spin), flat), stands)
        materials, count = {}, 0
        for label, component, mesh, place in parts:
            made = ue.actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0.0, 0.0, 0.0), unreal.Rotator(0.0, 0.0, 0.0))
            made.set_actor_label(f"Parked-{number}-{label}")
            made.set_folder_path("World/Parked")
            copy = made.static_mesh_component
            copy.set_static_mesh(mesh)
            copy.set_mobility(unreal.ComponentMobility.STATIC)
            copy.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            copy.set_editor_property("receives_decals", "Mdl_Wheel" not in label)                # the shade under the car is the ground's, not its rims' (GlpCarView.cpp, Clone)
            for slot in range(component.get_num_materials()):
                worn_there = component.get_material(slot)
                name = worn_there.get_path_name() if worn_there else ""
                if name not in materials:
                    materials[name] = worn(worn_there, entry["car"], number, entry)
                if materials[name] is not None:
                    copy.set_material(slot, materials[name])
            for name in ("cast_shadow", "visible_in_ray_tracing", "affect_distance_field_lighting", "translucency_sort_priority"):
                copy.set_editor_property(name, component.get_editor_property(name))
            # A car's glass and its seats are nothing from afar.
            copy.set_cull_distance(26000.0 if "Glass" in label or "Cabin" in label else 90000.0)
            made.set_actor_transform(maths.compose_transforms(place, chain), False, False)
            count += 1
        # Solid as a car: posts that never give way round its outline, closer than another car is wide (GlpRoadside.cpp, Pole). Nobody sees them.
        body = next((mesh_place for label, _, mesh, mesh_place in ((l, c, m, (m, p)) for l, c, m, p in parts) if label.startswith("Mdl_Body")), None)
        half_long, half_wide, off, floor, roof = 210.0, 75.0, 0.0, 16.0, 130.0
        if body is not None:
            box = body[0].get_bounding_box()
            corners = [maths.transform_location(maths.compose_transforms(body[1], maths.compose_transforms(onto, spin)), unreal.Vector(x, y, z)) for x in (box.min.x, box.max.x) for y in (box.min.y, box.max.y) for z in (box.min.z, box.max.z)]
            along = [c.x * math.cos(a) + c.y * math.sin(a) for c in corners]
            half_long, off = (max(along) - min(along)) / 2.0 - 15.0, (max(along) + min(along)) / 2.0
            half_wide = 125.0 if entry["car"] in heavy.TAGS else 70.0                       # its box counts the mirrors
            floor, roof = min(c.z for c in corners), max(c.z for c in corners)
        # The sky it takes from the ground (shade.py).
        track = math.hypot(middle[1].x - middle[0].x, middle[1].y - middle[0].y) / 200.0
        base = math.hypot(ahead.x, ahead.y) / 200.0
        shade.stand(f"Parked-{number}-Shade", "World/Parked", PARKED, unreal.Vector(entry["x"] * 100.0 + math.cos(a) * off, entry["z"] * 100.0 + math.sin(a) * off, entry["height"] * 100.0), nose, right,
                    half_long / 100.0 + 0.15, track + 0.14, track, (base - off / 100.0, -base - off / 100.0), (wheels[2][1].z - wheels[2][0].z) / 200.0,
                    min(max(floor / 100.0 + 0.02, 0.10), 0.32), max(roof * 0.0065, 0.5))
        gaps = max(5, math.ceil(half_long / 60.0))
        for along in [half_long * (2.0 * k / gaps - 1.0) for k in range(gaps + 1)]:
            for across in ((-half_wide, half_wide) if abs(along) < half_long - 1.0 else (-half_wide * 0.8, 0.0, half_wide * 0.8)):
                s = along + off
                posts.append(unreal.Transform(unreal.Vector(entry["x"] * 100.0 + math.cos(a) * s - math.sin(a) * across, entry["z"] * 100.0 + math.sin(a) * s + math.cos(a) * across, entry["height"] * 100.0),
                                              unreal.Rotator(0.0, 0.0, 0.0), unreal.Vector(1.0, 1.0, 1.0)))
        log(f"parked: {entry['car']} at {entry['x']:.0f}, {entry['z']:.0f}: {count} meshes, {half_long * 2 / 100 + 0.3:.2f} m long")
    if posts:
        mesh, _ = built.piece("Rural", "poles/wire_1m.glb", nanite=False)
        component = ue.instances("Parked-Posts", mesh, posts, default=built.line(), shadows=False, folder="World/Parked", hierarchical=False, tag="GLP.Roadside.Pole")
        component.set_visibility(False)
        component.set_hidden_in_game(True)
