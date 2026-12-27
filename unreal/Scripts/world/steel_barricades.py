"""How the road crew's barricades stand: place.py calls lay() for World/Scatter/barricades.json, built.py sets them by it.

The simulation has sixteen in eight pairs (world.json, kind Barrier: 300 to 332, 642 and 654, 812 to 840 m along the stunt road, 8 to 9 m from its middle, the left ones some metres before or behind the right) and
knocks a car about where they are, so each picture stays within a foot of its place; the game looks for it within 2.5 m (GlpRoadside.cpp). They are of several kinds, askew, shoved aside, two have fallen over, one
has been driven to bits. A blind test knew the game by their mirrored rows (0.98), and by a speed limit that grew out of one: a sign that shares a barricade's place stands behind it."""
import json
import math
import os

# In the order of world.json: the mesh, metres outwards from the road and towards the traffic that comes, degrees turned.
STAND = (("SM_Barricade_B", 0.15, 0.3, 2.0), ("SM_Barricade_Weary_A", -0.10, -0.3, -9.0), ("SM_Barricade_A", 0.35, -0.2, -29.0), ("SM_Barricade_Tipped_C", 0.25, 0.2, 24.0),
         ("SM_Barricade_D", -0.10, 0.3, 1.0), ("SM_Barricade_E", 0.30, -0.3, 6.0),
         ("SM_Barricade_E", 0.15, -0.3, -4.0), ("SM_Barricade_B", -0.05, 0.3, 3.0), ("SM_Barricade_Remains_B", 0.10, 0.1, -32.0), ("SM_Barricade_A", 0.35, -0.1, 41.0),
         ("SM_Barricade_C", 0.10, 0.3, 5.0), ("SM_Barricade_D", 0.05, -0.3, -3.0), ("SM_Barricade_Tipped_A", 0.35, -0.1, -29.0), ("SM_Barricade_A", -0.05, 0.3, 8.0),
         ("SM_Barricade_B", 0.15, -0.3, 58.0), ("SM_Barricade_Weary_E", 0.20, 0.1, -7.0))
BEHIND = 1.5            # metres a sign stands behind the barricade whose place it shares


def lay(source, out, height):
    """height(x east, z south): the ground as it is drawn."""
    props = json.load(open(os.path.join(source, "World", "Data", "world.json")))["props"]
    barriers = [p for p in props if p["kind"] == "Barrier"]
    if len(barriers) != len(STAND):
        raise SystemExit(f"steel_barricades.py knows {len(STAND)} barricades, world.json has {len(barriers)}")
    found = []
    for i, (p, (mesh, outward, ahead, turn)) in enumerate(zip(barriers, STAND)):
        a = math.radians(p["yaw"])
        right, back = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))              # the driver's right, and back to where they come from; x east, y south
        side = 1.0 if i % 2 == 0 else -1.0                                                  # the first of each pair stands to the right
        x, z = p["position"][0] + right[0] * outward * side + back[0] * ahead, -p["position"][2] + right[1] * outward * side + back[1] * ahead
        b = math.radians(p["yaw"] + turn)
        along, across = (math.cos(b), math.sin(b)), (-math.sin(b), math.cos(b))
        ends = [height(x + along[0] * s, z + along[1] * s) for s in (-0.95, 0.95)], [height(x + across[0] * s, z + across[1] * s) for s in (-0.45, 0.45)]
        found.append(dict(mesh=mesh, x=round(x, 3), z=round(z, 3), height=round(0.25 * sum(ends[0] + ends[1]), 3), yaw=round(p["yaw"] + turn, 2),
                          along=round((ends[0][1] - ends[0][0]) / 1.9, 4), across=round((ends[1][1] - ends[1][0]) / 0.9, 4)))
    signs = {}
    for i, p in enumerate(q for q in props if q["kind"] == "Sign"):
        if any(math.hypot(p["position"][0] - b["position"][0], p["position"][2] - b["position"][2]) < 1.5 for b in barriers):
            a = math.radians(p["yaw"])
            x, z = p["position"][0] + math.sin(a) * BEHIND, -p["position"][2] - math.cos(a) * BEHIND
            signs[i] = [round(x, 3), round(z, 3), round(height(x, z), 3)]
    with open(os.path.join(out, "barricades.json"), "w") as f:
        json.dump(dict(barricades=found, signs=signs), f, indent=1)
    return {"barricades": len(found)}


def stand(folder):
    """The table as built.py reads it: ({barricades...}, {number of the sign: place}); empty where place.py has not run."""
    path = os.path.join(folder, "Scatter", "barricades.json")
    if not os.path.exists(path):
        return [], {}
    table = json.load(open(path))
    return table["barricades"], {int(k): v for k, v in table["signs"].items()}
