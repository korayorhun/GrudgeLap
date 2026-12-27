"""The step birds: the sitting birds' places and a handful of flying ones (birds_make.py). What sits is one instanced mesh a kind (tag GLP.Perch.<kind>); what flies are actors of their own
(tag GLP.Bird.<kind>), hidden until the game sends one up (GlpBirds.h)."""
import os

import unreal

import ue
from ue import SOURCES, mel, scene

node = scene.node
# The mesh, its shoulder and wrist (cm, as birds_make.py's KINDS have them), its size, how many can fly at once, and the metres beyond which a sitting one is not drawn.
KINDS = {"swallow": ("swallow", 1.1, 5.0, 1.0, 26, 140.0), "blackbird": ("raven", 4.5, 27.0, 0.38, 22, 190.0), "raven": ("raven", 4.5, 27.0, 1.0, 7, 420.0), "hawk": ("hawk", 5.0, 27.0, 1.0, 2, 0.0)}


def material(name, beats):
    m = ue.new_material("Birds", name, shading_model=unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    colour = node(m, unreal.MaterialExpressionVertexColor, -900, -200)
    outputs = {}
    if beats:
        data = {n: node(m, unreal.MaterialExpressionScalarParameter, -900, 100 * i, parameter_name=n, default_value=0.0, use_custom_primitive_data=True, primitive_data_index=i, group="Beat")
                for i, n in enumerate(("Inner", "Outer", "Fold"))}
        joints = {n: ue.scalar(m, n, d, -900, 300 + 100 * i, "Bird") for i, (n, d) in enumerate((("Root", 4.5), ("Wrist", 27.0)))}
        offset = ue.custom(m, ue.shader("bird.hlsl"), {"Local": node(m, unreal.MaterialExpressionLocalPosition, -900, 600), "Wing": (colour, "A"),
                                                         "Away": node(m, unreal.MaterialExpressionWorldPosition, -900, 700, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE_NO_OFFSETS), **data, **joints}, {}, x=-500, y=300, description="Bird")
        world = node(m, unreal.MaterialExpressionTransform, -200, 300, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL,
                     transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
        mel.connect_material_expressions(offset, "", world, "")
        outputs["offset"] = world
    return ue.finish(m, usages=("instances",), base=(colour, ""), roughness=0.62, specular=0.35, **outputs)


def birds():
    ue.remove(["Bird-*", "Perch-*"])
    sits, flies = material("M_BirdSits", False), material("M_BirdFlies", True)
    folder = os.path.join(SOURCES, "Birds")
    for kind, (model, root, wrist, size, flying, cull) in KINDS.items():
        look = ue.instance("Birds", f"MI_Bird_{model}", flies, scalars={"Root": root, "Wrist": wrist})
        mesh = next(iter(ue.meshes("Birds", os.path.join(folder, f"bird_{model}_fly.glb"), nanite=False).values()))
        for i in range(flying):
            actor = ue.spawn(f"Bird-{kind}{i}", mesh, (0.0, 0.0, -5000.0), folder="World/Birds", default=look, tag=f"GLP.Bird.{kind}")
            actor.set_actor_scale3d(unreal.Vector(size, size, size))
            component = actor.static_mesh_component
            component.set_mobility(unreal.ComponentMobility.MOVABLE)
            component.set_editor_property("cast_shadow", False)
            component.set_editor_property("visible_in_ray_tracing", False)
            actor.set_actor_hidden_in_game(True)
        table = os.path.join(SOURCES, "Scatter", f"perch_{kind}.f32")
        if cull:
            mesh = next(iter(ue.meshes("Birds", os.path.join(folder, f"bird_{model}_sit.glb"), nanite=False).values()))
            ue.instances(f"Perch-{kind}", mesh, ue.transforms(ue.floats(table, 9)), default=sits, shadows=kind == "raven", folder="World/Birds", hierarchical=False, cull=cull, tag=f"GLP.Perch.{kind}")
