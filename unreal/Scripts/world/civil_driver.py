"""The people at the wheel of the traffic: Import/Cars/driver/civil_<key>.glb, one mesh, DriverCivil, in the frame of the car's own file. cars_prepare.py hangs it beside the racing driver
(driver.py) under the car's node Outside; the player's car keeps it hidden, the traffic's copies show it in the racing driver's place (GlpCarView.cpp, Clone). Until 0.98 every car on the road was driven
by a man in overall and helmet, the family saloon too.

Usage: python civil_driver.py <key...>   (without keys: all of them; starts Blender, whose path stands in GLP_BLENDER)
GLP_DRIVER_OUT=<folder>: the finished files go there, for a trial.

The body, its pose in the car's seat and the cloth, simulated while he sits down, are driver.py's; shirt, jeans, face, hair, cap and glasses are heavy_driver.py's (wear), as on the truck's driver. One sees
them through glass from five metres and more, a head ten to thirty pixels high: what counts is a face of skin, hair or a cap, and a shirt of its own colour. PEOPLE says who drives what."""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if __name__ == "__main__" and "bpy" not in sys.modules:
    keys = sys.argv[1:] or ["flat12", "v8", "hothatch", "five", "turbohatch", "saloon", "estate", "fleet", "458", "brz", "clio"]
    blender = os.environ.get("GLP_BLENDER") or sys.exit("GLP_BLENDER: Blender's path is not set")
    for key in keys:
        subprocess.run([blender, "--background", "--factory-startup", "--python", os.path.abspath(__file__), "--", key], check=True)
    sys.exit(0)

sys.path.insert(0, HERE)
import heavy_driver as heavy  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
import driver as man  # noqa: E402

# Colours, linear. skin and hair; cap: its colour and its front's, None: bareheaded; shades: sunglasses.
FAIR, TANNED, BROWN = (0.480, 0.290, 0.205), (0.425, 0.245, 0.165), (0.205, 0.108, 0.066)
PEOPLE = {
    "flat12": dict(skin=TANNED, hair=(0.260, 0.250, 0.235), shirt=(0.560, 0.540, 0.490), shades=True),
    "458": dict(skin=TANNED, hair=(0.034, 0.022, 0.015), shirt=(0.190, 0.290, 0.440), shades=True),
    "v8": dict(skin=BROWN, hair=(0.010, 0.009, 0.008), shirt=(0.052, 0.054, 0.060), shades=True),
    "brz": dict(skin=FAIR, hair=(0.016, 0.012, 0.010), shirt=(0.330, 0.050, 0.036), shades=False),
    "five": dict(skin=TANNED, hair=(0.022, 0.015, 0.011), shirt=(0.045, 0.062, 0.120), shades=False),
    "hothatch": dict(skin=FAIR, hair=(0.090, 0.046, 0.022), shirt=(0.420, 0.390, 0.330), shades=True),
    "turbohatch": dict(skin=TANNED, hair=(0.030, 0.020, 0.014), shirt=(0.180, 0.185, 0.190), cap=((0.050, 0.070, 0.105), (0.050, 0.070, 0.105)), shades=False),
    "clio": dict(skin=FAIR, hair=(0.210, 0.125, 0.052), shirt=(0.085, 0.170, 0.110), shades=False),
    "estate": dict(skin=FAIR, hair=(0.400, 0.390, 0.370), shirt=(0.215, 0.120, 0.072), cap=((0.250, 0.205, 0.140), (0.250, 0.205, 0.140)), shades=False),
    "fleet": dict(skin=TANNED, hair=(0.150, 0.145, 0.140), shirt=(0.620, 0.620, 0.610), shades=False),
    "saloon": dict(skin=TANNED, hair=(0.060, 0.038, 0.022), shirt=(0.160, 0.215, 0.310), cap=((0.060, 0.095, 0.062), (0.340, 0.320, 0.270)), shades=False),
}
NAMES = {"shirt": "C_CivilShirt", "jeans": "C_CivilJeans", "skin": "C_CivilSkin", "hair": "C_CivilHair", "cap": "C_CivilCap", "shades": "C_CivilShades", "chrome": "C_CivilFrame", "eyes": "C_CivilEyes", "C_DriverBelt": "C_CivilBelt", "C_DriverTrim": "C_CivilBelt"}


def make(key):
    began, who = time.time(), PEOPLE[key]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    car = man.Car(key)
    want = {**man.USUAL, **man.CARS[key], "look": (2.0, 1.0)}
    figure = man.Figure(want.get("tall", man.TALL))
    how = man.posture(figure, car, want)
    R, full, at, hips, notes = man.seated(figure, car, how)
    done = man.Finish(car)
    done.key = f"civil_{key}"
    done.material("C_CivilShirt", "lining_cloth", who["shirt"], fuzz=0.2)
    done.material("C_CivilJeans", "lining_cloth", (0.040, 0.060, 0.105), fuzz=0.2)
    done.material("C_CivilSkin", "leather_fine", who["skin"], rough=0.95, specular=0.35)
    done.material("C_CivilHair", "leather_fine", who["hair"], rough=1.0, specular=0.35)
    done.material("C_CivilCap", "lining_cloth", 1.0, fuzz=0.1)
    done.material("C_CivilShades", "gloss_black", 0.012, rough=0.5)
    done.material("C_CivilFrame", "metal_satin", 0.45, metal=1.0)
    done.material("C_CivilEyes", "plain", 1.0, rough=0.25)
    done.material("C_CivilBelt", "lining_cloth", 0.030, fuzz=0.2)

    def add(geo, **_):
        done.add("DriverCivil", geo.like(names=[NAMES.get(n, n) for n in geo.names]), size=0.12, angle=65.0)

    belts = []
    for line, hold, normal, first, last in man.straps(figure, car, figure.skin(full, at), at, hips, how):
        strap, n, side = man.belt(line, hold, normal, first, last)
        add(strap)
        belts.append((line, n, side, hold))

    def press(cloth):
        for line, n, side, hold in belts:
            cloth = man.pressed(cloth, line, n, side, hold)
        return cloth

    heavy.wear(add, figure, car, how, (R, full, at, hips), "shirt", "cap", who.get("cap"), np.array(who["hair"]) / np.array(who["skin"]), fine=1, shades=who["shades"], press=press)
    made = done.finish(occlusion=True, windows=1.0, floor=0.12, samples=4, check=False, to=man.OUT)
    beside = os.path.join(man.OUT, f"civil_{key}.json")
    if os.path.exists(beside):
        os.remove(beside)
    man.log(key, f"in his own clothes: {sum(len(m['T']) for m in made.values())} triangles, {os.path.getsize(os.path.join(man.OUT, f'civil_{key}.glb')) / 1e6:.1f} MB, {time.time() - began:.0f} s")


if __name__ == "__main__":
    for name in sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []:
        make(name)
