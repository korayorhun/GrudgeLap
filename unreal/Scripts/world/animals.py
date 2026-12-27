"""The step animals: elk, pronghorn and bison in the meadows round the circuit (animals_make.py makes the meshes and the tables of where each stands). One instanced mesh an attitude (tag GLP.Animal.<name>),
one material for all of them; no skeleton and no actor that ticks: shaders/animal.hlsl lifts their heads now and then."""
import os

import unreal

import built
import ue
from ue import SOURCES, log, mel, scene

node = scene.node
# Metres beyond which none is drawn: where a beast is less than two pixels high. Nanite draws what is left of it in between.
CULL = {"elk": 700.0, "prong": 450.0, "bison": 900.0}


def coat():
    """The one material: the coat's colour from the vertices, hair that hardly shines (more of it looks like plastic), the shader that moves the head and turns the light with it. Light and Grey are for trials."""
    m = ue.new_material("Animals", "M_Animal", tangent_space_normal=False, shading_model=unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    # The longest way a point is moved, a grazing elk's muzzle to where she looks from (cm): Nanite draws parts whose resting place is out of sight or behind a rise only if it knows.
    m.set_editor_property("max_world_position_offset_displacement", 220.0)
    colour = node(m, unreal.MaterialExpressionVertexColor, -1300, -300)
    own = node(m, unreal.MaterialExpressionPerInstanceRandom, -1300, 100)
    time = node(m, unreal.MaterialExpressionTime, -1300, 200)
    uv = {f"U{i}": node(m, unreal.MaterialExpressionTextureCoordinate, -1300, 300 + 100 * i, coordinate_index=i) for i in range(4)}
    code = ue.shader("animal.hlsl")

    def beast(use, inputs, y, x=-700):
        return ue.custom(m, f"#define GLP_BEAST {use}\n{code}\n#undef GLP_BEAST\n", inputs, {}, x=x, y=y, description=("Beast", "BeastNormal", "BeastOther")[use])

    move = beast(0, {"U0": uv["U0"], "U1": uv["U1"], "U2": uv["U2"], "Flick": (colour, "A"), "Own": own, "Seconds": time}, 500)
    # The other attitude's direction goes from the beast's own frame to the world's through this node: a pixel knows its single instance's frame only where a node of the engine asks for it. Without it the
    # flanks of whoever lifted its head and did not look east were lit from the wrong side, and it turned black.
    other = node(m, unreal.MaterialExpressionTransform, -900, 300, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_INSTANCE, transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    if not mel.connect_material_expressions(beast(2, {"U3": uv["U3"]}, 300, -1100), "", other, ""):
        raise RuntimeError("the other attitude's normal was not connected")
    normal = beast(1, {"Second": other, "Own": own, "Seconds": time}, 250)
    # The file holds the root of the linear colour, for eight bits are too few for a bison's dark brown, and the shader gets those very numbers: neither the import nor the engine encodes them as sRGB.
    light, grey = ue.scalar(m, "Light", 1.0, -1300, -100), ue.scalar(m, "Grey", 0.0, -1300, -50)
    look = ue.custom(m, """float3 coat = Colour * Colour;
// No two of a herd are alike: lighter and darker ones, some warmer. Rain darkens the hair and lays it flat.
coat *= lerp(0.82, 1.14, Own) * lerp(float3(0.98, 1.0, 1.04), float3(1.03, 1.0, 0.93), frac(Own * 7.0));
coat = Light * lerp(coat, dot(coat, float3(0.30, 0.59, 0.11)).xxx, Grey);
Roughness = lerp(0.94, 0.62, Wetness);
return coat * lerp(1.0, 0.68, Wetness);""", {"Colour": (colour, ""), "Own": own, "Light": light, "Grey": grey, "Wetness": ue.weather(m, "Wetness", -1300, 0)}, {"Roughness": 1}, x=-700, y=-200, description="Coat")
    return ue.finish(m, base=(look, "return"), roughness=(look, "Roughness"), specular=0.13, normal=normal, offset=move)


def animals():
    ue.remove(["Animal-*"])
    tables = os.path.join(SOURCES, "Scatter")
    m = coat()
    total = 0
    for name, mesh in sorted(ue.meshes("Animals", os.path.join(SOURCES, "Animals", "animals.glb")).items()):
        table = os.path.join(tables, f"animal_{name}.f32")
        rows = ue.floats(table, 9) if os.path.exists(table) else []
        if not rows:
            continue
        cull = CULL[name.split("_")[0]]
        ue.instances(f"Animal-{name}", mesh, ue.transforms(rows), default=m, cull=cull, wind=cull, folder="World/Animals", hierarchical=False, tag=f"GLP.Animal.{name}")
        total += len(rows)
    # What looks solid is solid: whoever leaves the road and comes as far as a herd runs into posts that never give way (GlpRoadside.cpp, Pole), as with the parked cars. Nobody sees them.
    posts = ue.floats(os.path.join(tables, "animal_posts.f32"), 9)
    if posts:
        mesh, _ = built.piece("Rural", "poles/wire_1m.glb", nanite=False)
        component = ue.instances("Animal-Posts", mesh, ue.transforms(posts), default=built.line(), shadows=False, folder="World/Animals", hierarchical=False, tag="GLP.Roadside.Pole")
        component.set_visibility(False)
        component.set_hidden_in_game(True)
    log(f"animals: {total}, {len(posts)} posts")
