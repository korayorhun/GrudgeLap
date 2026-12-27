"""The sky a car takes from the ground round it (0.98): M_CarShade, the decal every car carries under itself (GlpCarShade). Lumen's rays are too few and its occlusion on the screen reaches too
short to darken the asphalt at a tyre's foot, and on a grey day or with the sun on the horizon a car stood on the road as if it had been pasted there. dress.py's step "look" makes it."""
import unreal
import ue


def make():
    m = ue.new_material("CarShade", "M_CarShade", material_domain=unreal.MaterialDomain.MD_DEFERRED_DECAL, blend_mode=unreal.BlendMode.BLEND_TRANSLUCENT)
    uv = ue.scene.node(m, unreal.MaterialExpressionTextureCoordinate, -900, 0)
    # The defaults are a saloon's; GlpCarShade gives every car its own.
    taken = ue.custom(m, ue.shader("car_shade.hlsl"), {
        "UV": uv, "Box": (ue.vector(m, "Box", (3.6, 2.3, 0.0, 0.0), -900, 200), "RGBA"), "Body": (ue.vector(m, "Body", (0.9, 2.2, 0.17, 0.85), -900, 400), "RGBA"),
        "Axles": (ue.vector(m, "Axles", (0.75, 1.3, -1.3, 0.31), -900, 600), "RGBA"), "Strength": ue.scalar(m, "Strength", 1.0, -900, 800), "Rest": ue.scalar(m, "Rest", 0.7, -900, 900)}, {}, size=1, description="GrudgeLap car shade")
    black = ue.scene.node(m, unreal.MaterialExpressionConstant3Vector, -400, -200, constant=unreal.LinearColor(0.0, 0.0, 0.0, 0.0))
    ue.finish(m, usages=(), base=black, opacity=taken)
    ue.log("shade: M_CarShade made")


def stand(label, folder, group, place, nose, right, half_long, half_wide, track, axles, radius, low, high):
    """The shade under a car that is parked in the level, as GlpCarShade lays it under the driven ones. place: the ground under the middle of its body, cm; nose and right: its axes along the ground;
    the rest in metres: half its length and the width its tyres stand on, half the track, how far before the middle the front and the rear axle are, the tyres' radius, the floor's height and the sides'."""
    material = unreal.load_asset("/Game/World/CarShade/Materials/M_CarShade")
    if material is None:
        ue.log("shade: no M_CarShade yet (step look): the parked cars have none")
        return None
    margin, depth = 1.5, 0.45                                                               # as in GlpCarShade.cpp
    made = ue.actor_sub.spawn_actor_from_class(unreal.DecalActor, unreal.Vector(0.0, 0.0, 0.0), unreal.Rotator(0.0, 0.0, 0.0))
    made.set_actor_label(label)
    made.set_folder_path(folder)
    made.set_editor_property("tags", [unreal.Name("GLP.CarShade")])
    decal = made.decal
    decal.set_decal_material(ue.instance(group, "MI_" + label.replace("-", "_"), material, vectors={
        "Box": (half_long + margin, half_wide + margin, 0.0, 0.0), "Body": (half_wide, half_long, low, high), "Axles": (track, axles[0], axles[1], radius)}))
    decal.set_editor_property("decal_size", unreal.Vector(depth * 100.0, (half_wide + margin) * 100.0, (half_long + margin) * 100.0))
    decal.set_editor_property("fade_screen_size", 0.004)
    decal.set_editor_property("sort_order", -10)
    up = unreal.MathLibrary.cross_vector_vector(nose, right)
    made.set_actor_transform(unreal.Transform(place, unreal.MathLibrary.make_rot_from_xz(unreal.Vector(-up.x, -up.y, -up.z), nose), unreal.Vector(1.0, 1.0, 1.0)), False, False)
    return made
