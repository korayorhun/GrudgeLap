"""The camera's lens as a setting (0.98, LENS: DASHCAM): M_DashLens, a pass over the finished picture (shaders/dash_lens.hlsl) that the game hangs on the player's camera while the setting is on
(AGlpGame::SyncLens). Found by its path, not through the level: Config/DefaultGame.ini has its folder cooked. dress.py's step "look" makes it."""
import unreal
import ue

# Lens: the barrel (what the middle of the picture is larger than the rim by; AGlpGame::LensOpened opens the game's camera by it), the fringe between red and blue at the corners, how soft the
# corners are, how dark they are.
LENS = (0.13, 0.0011, 0.62, 0.40)
# Sensor: its exposure over the eye's picture, how faint a texture its noise reduction still eats, its sharpening, how much of an S its tone curve is.
SENSOR = (1.0, 0.012, 0.36, 0.16)
# Colour: how much of it is left, how much where it is bright, how much of a bright blue sky's.
COLOUR = (0.97, 0.62, 0.80, 0.0)
# Light: how far the sensor opens up for the dark, its noise there in levels of 255, the veil over black, how much of the noise has a colour. GlpLook::DashLight has the hours; this is noon.
LIGHT = (0.45, 1.3, 0.005, 0.0)


def make():
    m = ue.new_material("Lens", "M_DashLens", material_domain=unreal.MaterialDomain.MD_POST_PROCESS, blendable_location=unreal.BlendableLocation.BL_SCENE_COLOR_AFTER_TONEMAPPING)
    picture = ue.scene.node(m, unreal.MaterialExpressionSceneTexture, -900, 0, scene_texture_id=unreal.SceneTextureId.PPI_POST_PROCESS_INPUT0)
    values = {name: (ue.vector(m, name, value, -900, 200 + 200 * i), "RGBA") for i, (name, value) in enumerate((("Lens", LENS), ("Sensor", SENSOR), ("Colour", COLOUR), ("Light", LIGHT)))}
    made = ue.custom(m, ue.shader("dash_lens.hlsl"), {
        "Scene": (picture, "Color"), **values, "Seed": ue.scalar(m, "Seed", 0.0, -900, 1000), "Amount": ue.scalar(m, "Amount", 1.0, -900, 1100)}, {}, description="GrudgeLap dash camera")
    ue.finish(m, usages=(), emissive=made)
    ue.log("lens: M_DashLens made")
