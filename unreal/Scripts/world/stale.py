"""Clears imported meshes whose source has changed, before the editor starts: deleting assets inside the editor force-loads and rebuilds what still
refers to them (minutes), and an asset cannot be deleted and made again at the same path in one session.

Usage: python stale.py [steps, comma-separated] [--fresh]  (dress.py's steps: only the packages these steps import again are cleared; all of them without steps.
world/ue.py keeps the record: Content folder -> the source it came from. The cars are left alone: every import of one
has a folder of its own (cars.py), which another level may be using. --fresh: the level is a new one from build_scene.py, and all of them go)
"""
import json
import os
import shutil
import sys

UNREAL = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RECORD = os.path.join(UNREAL, "Import", "World", "imported.json")
CONTENT = os.path.join(UNREAL, "Content", "World")

PACKAGES = {"ground": ["Ground"], "plants": ["Cover", "Woody", "Conifer"], "rural": ["Rural"], "steel": ["Steel"], "road": ["Road"], "buildings": ["Buildings"], "range": ["Range"], "look": [], "sky": ["Sky"], "cars": ["Cars"], "heavy": [], "paint": [], "parked": [], "crash": ["Crash"], "birds": ["Birds"], "animals": ["Animals"]}
LATER = {}     # as dress.py's: only when asked for by name


def stamp(path):
    s = os.stat(path)
    return f"{s.st_size}-{int(s.st_mtime)}"


def load():
    return json.load(open(RECORD)) if os.path.exists(RECORD) else {}


def save(record):
    with open(RECORD, "w") as f:
        json.dump(record, f, indent=1, sort_keys=True)


def main():
    steps = [a for a in sys.argv[1:] if not a.startswith("--")]
    steps = [s for s in steps[0].split(",") if s] if steps and steps[0] != "all" else list(PACKAGES)
    fresh = "--fresh" in sys.argv
    packages = [p for step in steps for p in {**PACKAGES, **LATER}[step]]
    record = load()
    for folder, entry in list(record.items()):
        path = os.path.join(CONTENT, folder)
        # A package no step imports again would leave the level without its meshes.
        if folder.split("/")[0] not in packages:
            continue
        car = folder.split("/")[0] == "Cars"
        if car and not fresh:
            continue
        if not car and os.path.exists(entry["source"]) and stamp(entry["source"]) == entry["stamp"] and os.path.isdir(path):
            continue
        # Only folders this record names, all of them under Content/World, are ever removed.
        if os.path.isdir(path) and os.path.commonpath([os.path.abspath(path), CONTENT]) == CONTENT:
            shutil.rmtree(path)
        del record[folder]
        print("stale:", folder)
    save(record)
    # A folder without a record is an import that was cut short.
    for package in packages:
        meshes = os.path.join(CONTENT, package, "Meshes")
        for stem in os.listdir(meshes) if os.path.isdir(meshes) else []:
            if f"{package}/Meshes/{stem}" not in record:
                shutil.rmtree(os.path.join(meshes, stem))
                print("cut short:", package, stem)


if __name__ == "__main__":
    main()
