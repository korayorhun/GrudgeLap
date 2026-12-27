"""Import/World/Cars/car_<key>.glb, the level's file of a car, from its model in Import/Cars (prepare_model_car.py does the work).

Usage: python cars_prepare.py <key...>  (without keys: every model in Import/Cars that is newer than its level file, or whose level file is older than the scripts)

Beside the model stands <key>.json, what the game must know of its cabin; it travels in the level file (asset.extras.glp) and becomes tags (world/cars.py):
  "needles": {"speed_kmh": [[0, 0], [320, 268]], ...}   value and degrees clockwise from where the needle was modelled, for each node Needle_<gauge>
  "live": {"odo": "", "gear": "amber"}                  the colour of each live picture, node Live_<name> (GlpInstruments.h, FGlpGauges::Live)
  "seat": "fov=50;drop=1.1"                             optional: the seat camera's field of view and how far under the eyes it aims 14 m ahead"""
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from prepare_car_model import find_node, load, merge, save
IMPORT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "Import")
DRIVER = os.path.join(IMPORT, "Cars", "driver", "driver_{}.glb")
CIVIL = os.path.join(IMPORT, "Cars", "driver", "civil_{}.glb")


def seat_driver(path, *figures):
    """The figures at the wheel (driver.py's racing driver, civil_driver.py's man in everyday clothes for the traffic) in a node of their own beside the body: Outside, the level's name for what only shows
    from outside the car. build_scene.rig_car tags it GLP.Exterior (the traffic's copies keep it) and GLP.OutsideOnly (from the driver's seat only its shadow is drawn). They come in after
    prepare_model_car.py, whose searches for the mirrors' glass and the holes in the floor would take them for a part of the car."""
    doc, blob = load(path)
    first = len(doc["nodes"])
    for figure in figures:
        made, data = load(figure)
        meshes = merge(doc, blob, made, data)["meshes"]
        doc["nodes"] += [{"name": f"Mdl_{n['name']}", "mesh": meshes + n["mesh"]} for n in made["nodes"]]
    doc["nodes"].append({"name": "Outside", "children": list(range(first, len(doc["nodes"])))})
    doc["nodes"][find_node(doc, "PlayerCar")]["children"].append(len(doc["nodes"]) - 1)
    save(path, doc, blob)


def main():
    models = {os.path.splitext(os.path.basename(p))[0]: p for p in glob.glob(os.path.join(IMPORT, "Cars", "*.glb"))}
    out = os.path.join(IMPORT, "World", "Cars")
    os.makedirs(out, exist_ok=True)
    target = lambda key: os.path.join(out, f"car_{key}.glb")
    beside = lambda path: os.path.splitext(path)[0] + ".json"
    makers = [os.path.join(os.path.dirname(HERE), f"{name}.py") for name in ("prepare_model_car", "prepare_car_model", "car_mirrors", "car_blockers", "car_panes", "car_bands")]
    figure = lambda path: DRIVER.format(os.path.splitext(os.path.basename(path))[0])
    civil = lambda path: CIVIL.format(os.path.splitext(os.path.basename(path))[0])
    changed = lambda path: max(os.path.getmtime(p) for p in (path, beside(path), figure(path), civil(path), *makers) if os.path.exists(p))
    keys = sys.argv[1:] or [k for k, p in models.items() if not os.path.exists(target(k)) or os.path.getmtime(target(k)) < changed(p)]
    for key in keys:
        if key not in models:
            sys.exit(f"no {key}.glb in Import/Cars")
        # Any car's export gives the root and its place at the start; everything under it is replaced.
        base = os.path.join(IMPORT, f"car_{key}.glb")
        base = base if os.path.exists(base) else os.path.join(IMPORT, "car_v8.glb")
        subprocess.run([sys.executable, os.path.join(os.path.dirname(HERE), "prepare_model_car.py"), base, target(key), key, os.path.join(IMPORT, "Cars")], check=True)
        if os.path.exists(beside(models[key])):
            doc, blob = load(target(key))
            doc["asset"].setdefault("extras", {})["glp"] = json.load(open(beside(models[key]), encoding="utf-8"))
            save(target(key), doc, blob)
        if os.path.exists(DRIVER.format(key)) and not os.environ.get("GLP_NO_DRIVER"):
            seat_driver(target(key), *(p for p in (DRIVER.format(key), CIVIL.format(key)) if os.path.exists(p)))


if __name__ == "__main__":
    main()
