"""The far land in the level (dress.py's step range): the Teton range and the valley beyond the circuit's own ground, from range_mesh.py's tiles."""
import json
import os

import unreal

import ue
from ue import SOURCES, log, mel, scene

RANGE_HLSL = """// The land from three to sixty kilometres off: its colours as range_colour.py freed them from the light of the day they were photographed in.
// Vertex: R how much of the sky the place sees, G how much of it is wood, B snow.
float wood = Vertex.g;
float snow = Vertex.b;
float wet = Wetness * (1.0 - snow);
Occlusion = Vertex.r;
Roughness = lerp(lerp(0.92, 0.62, snow), 0.55, wet * 0.6);
// A wood keeps light between its trees; its crowns have no sheen.
Specular = lerp(0.30, 0.12, wood);
// The satellite looks down on lit crowns and into sunlit brush. From the valley the slopes' plants stand one behind the other and show their shade: in photographs the
// flanks under the rock are dark (0.20 of white with the air before them, the rock 0.47), here they came out at 0.30 to 0.42. The flats below keep their colour.
float plants = saturate((Colour.g - 0.5 * (Colour.r + Colour.b)) / max(Colour.g, 0.001) * 4.0);
float shade = max(plants, wood) * smoothstep(30.0, 140.0, Position.z * 0.01) * (1.0 - snow);
return Colour * lerp(1.0, 0.50, shade) * lerp(1.0, 0.66, wet);"""


def range_material():
    m = ue.new_material("Range", "M_Range")
    node = scene.node
    white = ue.texture("Built", "T_plain_white", os.path.join(SOURCES, "Built", "plain_white.png"), "opaque")
    picture = node(m, unreal.MaterialExpressionTextureSampleParameter2D, -900, 0, parameter_name="Picture", texture=white, sampler_type=ue.KIND["opaque"][2])
    vertex = scene.linear_vertex_colour(m, -900, 300)
    made = ue.custom(m, RANGE_HLSL, {"Colour": (picture, "RGB"), "Vertex": vertex, "Wetness": ue.weather(m, "Wetness", -900, 600),
                                     "Position": node(m, unreal.MaterialExpressionWorldPosition, -900, 750)}, {"Occlusion": 1, "Roughness": 1, "Specular": 1}, description="Range")
    return ue.finish(m, usages=("nanite",), base=(made, "return"), occlusion=(made, "Occlusion"), roughness=(made, "Roughness"), specular=(made, "Specular"))


def far_land():
    folder = os.path.join(SOURCES, "Range")
    about = json.load(open(os.path.join(folder, "range.json")))
    master, looks = range_material(), {}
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
