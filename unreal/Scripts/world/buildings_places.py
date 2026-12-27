"""Where the buildings stand: writes Import/World/Buildings/buildings_places.json.
Usage: python buildings_places.py [--map out.png]      (numpy, Pillow)

The replacements take the original nodes' positions and yaws (World/Data/world.json). The outbuildings are looked for near the farms: on open, level ground 40 to 120 m from the nearest road, clear of every
road, farm track, field, creek, tree, fence, power pole, rail, prop and of everything scatter.py has laid out; they stand square to their farm's main building, as farmyards are built, on the side that shows the front to the road.
Heights are read from the ground as drawn (terrain.py's heights.npz), whose hummocks reach 0.2 m away from the roads: run this again after terrain.py.
yaw_degrees has the sense of world.json (and of Unreal: clockwise seen from above); a glTF viewer needs its negative."""
import json, math, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from buildings_lib import drawn_ground

HERE = os.path.dirname(os.path.abspath(__file__)); WORLD = os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World")); OUT = os.path.join(WORLD, "Buildings")
FOOT = {   # half sizes of what must stay clear (x, z), with the trodden ground about it
    "log_cabin": (4.0, 3.6), "machine_shed": (6.3, 4.4), "grain_bin": (4.0, 4.0), "windmill": (3.6, 2.6), "propane_tank": (2.0, 1.1), "woodpile": (2.4, 0.9)}
CLEAR = {   # the same for the replacements, as rectangles x0, z0, x1, z1 of the piece's own axes
    "barn_a": [(-8.5, -6.0, 8.5, 6.0)], "barn_b": [(-8.5, -6.0, 8.5, 6.0)], "barn_c": [(-9.5, -6.5, 9.5, 6.5)], "house_white_a": [(-6.0, -5.0, 6.0, 5.0)], "house_white_b": [(-6.0, -5.0, 6.0, 5.0)], "house_orange_a": [(-5.5, -5.0, 5.5, 5.0)],
    "house_orange_b": [(-5.5, -5.0, 5.5, 5.0)], "station": [(-7.5, -5.5, 7.5, 5.5), (-10.4, -15.6, 9.6, -5.0)], "pump_a": [(-0.8, -1.1, 0.8, 1.1)], "pump_b": [(-0.8, -1.1, 0.8, 1.1)], "hut": [(-2.9, -2.5, 2.9, 2.5)]}
FARMS = {  # farm: (middle x, z south; what it gets: (piece, how far from the middle at least and at most))
    "barn 33 by the start": ((313.0, 74.3), [("machine_shed", 26, 95), ("windmill", 24, 110)]),
    "the orange house and its barn": ((530.0, -2.0), [("grain_bin", 24, 90), ("machine_shed", 28, 110)]),
    "the orange house": ((501.9, -19.5), [("propane_tank", 9, 45)]),
    "the big barn in the north": ((-277.4, -377.7), [("log_cabin", 28, 100), ("grain_bin", 20, 70), ("windmill", 30, 120)]),
    "the white house by the lake": ((-330.4, 304.8), [("log_cabin", 24, 95), ("woodpile", 14, 50)]),
    "the white house in the west": ((-671.6, -63.3), [("windmill", 24, 110), ("machine_shed", 26, 110)]),
    "the gas station": ((126.4, 454.3), [("propane_tank", 9, 40)]),
    "the orange house in the west": ((-658.5, -190.1), [("log_cabin", 26, 110), ("grain_bin", 26, 110), ("woodpile", 14, 50)]),
}


def main():
    P = np.load(os.path.join(WORLD, "Plan", "plan.npz")); L = {k: P[k] for k in ("road", "yard", "track", "plough", "crop", "hay", "creek", "height", "slope", "grove", "willow", "wet") if k in P.files}; world = json.load(open(os.path.join(WORLD, "Data", "world.json"))); at = lambda k, x, z: L[k][np.clip(np.rint(np.asarray(z) + 1100).astype(int), 0, 2200), np.clip(np.rint(np.asarray(x) + 1100).astype(int), 0, 2200)]
    print({k: (round(float(v.min()), 2), round(float(np.median(v)), 2), round(float(v.max()), 2)) for k, v in L.items()})
    trees = np.array([(t["x"], -t["z"]) for t in json.load(open(os.path.join(WORLD, "Plan", "trees.json")))["trees"]]); things = [(p["position"][0], -p["position"][2], 0.5 * math.hypot(p["size"][0], p["size"][2]) if p["kind"] != "Field" else 0.0) for p in world["props"] if p["kind"] not in ("Field",)]; rows = []
    scattered = os.path.join(WORLD, "Scatter"); poles = np.zeros((0, 2))      # rows: x, height, z south, yaw, scale, ...
    for name in sorted(os.listdir(scattered)):
        # Not what was laid for these very buildings (0.98): the earth at their walls and what lies about them. As obstacles they drove eleven of the sixteen outbuildings to other places.
        if name.startswith(("small_ground", "small_left")) or not name.endswith(".f32") or not name.startswith(("fence", "poles", "railway", "crossing", "hay", "field", "small", "cow", "willow", "tree", "wood", "rock")): continue
        a = np.fromfile(os.path.join(scattered, name), np.float32)
        if a.size % 9: print("other rows than nine numbers, left out:", name); continue
        a = a.reshape(-1, 9); rows.append(a[:, [0, 2]]); poles = a[:, [0, 2]] if name == "poles.f32" else poles
    fence = np.concatenate(rows) if rows else np.zeros((0, 2)); places = []; order = {}
    for p in world["props"]: order.setdefault(p["kind"], []).append(p)
    def rep(file, p, note): x, y, z = p["position"]; places.append(dict(file=file, x=round(x, 3), z_south=round(-z, 3), yaw_degrees=round((p["yaw"] + 180) % 360 - 180, 3), height=round(y, 3), glass=os.path.exists(os.path.join(OUT, file.replace(".glb", "_glass.glb"))), clear=CLEAR[file[:-4]], replaces=f"{p['kind']}-{p['label']}", note=note))
    barns, houses, pumps = order["Barn"], order["House"], order["Pump"]; near = lambda ps, x, z: min(ps, key=lambda p: math.hypot(p["position"][0] - x, -p["position"][2] - z))
    rep("barn_a.glb", near(barns, 313.0, 74.3), "the 33 looks to the road (-z), the big doors away from it"); rep("barn_b.glb", near(barns, 561.5, 10.7), "the barn with the lean-to on either side, iron roof"); rep("barn_c.glb", near(barns, -277.4, -377.7), "18 x 12 m, hay hood")
    rep("house_white_a.glb", near(houses, -330.4, 304.8), "porch and door at +z"); rep("house_white_b.glb", near(houses, -671.6, -63.3), "more worn, asphalt roof"); rep("house_orange_a.glb", near(houses, 501.9, -19.5), "with the dormer"); rep("house_orange_b.glb", near(houses, -658.5, -190.1), "with the little roof over the door")
    rep("station.glb", order["Shop"][0], "built with its front to -z: with the original yaw it faces its pumps and the road (today's model has its canopy on the far side); the second clear rectangle is its concrete apron"); rep("pump_a.glb", near(pumps, 130.88, 465.2), "stands on its own island, origin on the ground"); rep("pump_b.glb", near(pumps, 121.9, 465.2), "stands on its own island, origin on the ground"); rep("hut.glb", order["Hut"][0], "the name reads at -z as in the original; door and bench at -x, towards the road")
    taken = [(p["x"], p["z_south"], 14.0) for p in places if "barn" in p["file"]] + [(p["x"], p["z_south"], 8.0) for p in places if "barn" not in p["file"]]; rng = np.random.default_rng(7); drawn = drawn_ground()

    def free(x, z, yaw, hx, hz, margin, tall=False, close=False):
        """Is the turned rectangle hx, hz with its margin clear? Returns a cost, or None."""
        a = math.radians(yaw); c, s = math.cos(a), math.sin(a); u, v = np.meshgrid(np.linspace(-hx - margin, hx + margin, 9), np.linspace(-hz - margin, hz + margin, 9)); X, Z = x + u * c - v * s, z + u * s + v * c; r = at("road", X, Z)      # yaw clockwise seen from above, z south
        if r.min() < 40 or r.max() > 120: return None
        if at("track", X, Z).max() > 0.12 or max(at(k, X, Z).max() for k in ("plough", "crop", "hay")) > 0.02 or at("creek", X, Z).min() < 9 or at("wet", X, Z).max() > 0.66 or at("willow", X, Z).max() > 0.4 or at("grove", X, Z).max() > 0.35: return None
        h = drawn(X, Z); drop = float(h.max() - h.min())
        if drop > 0.34: return None
        if tall and len(poles) and np.hypot(*(poles - (x, z)).T).min() < 45: return None      # nothing tall under the wires
        rad = math.hypot(hx, hz)
        for Q, extra in ((trees, 4.5), (fence, 2.2)):
            d = Q - (x, z); d = d[np.abs(d).max(1) < rad + 12]
            if len(d): lx, lz = d[:, 0] * c + d[:, 1] * s, -d[:, 0] * s + d[:, 1] * c; dist = np.hypot(np.maximum(np.abs(lx) - hx, 0), np.maximum(np.abs(lz) - hz, 0)); 
            if len(d) and dist.min() < extra: return None
        for tx, tz, tr in things + taken:
            if math.hypot(tx - x, tz - z) < rad + tr + (0.3 if close else 3.0): return None      # a tank or a woodpile stands close to its house
        return drop
    for farm, ((fx, fz), wants) in FARMS.items():
        square = min((p for p in places if "replaces" in p), key=lambda p: math.hypot(p["x"] - fx, p["z_south"] - fz))["yaw_degrees"]
        for piece, dmin, dmax in wants:
            hx, hz = FOOT[piece]; best = None
            for _ in range(14000):
                a, d = rng.random() * 2 * math.pi, rng.uniform(dmin, dmax); x, z = fx + d * math.cos(a), fz + d * math.sin(a)
                if abs(x) > 1060 or abs(z) > 1060 or not 40 < float(at("road", x, z)) < 120: continue
                e = 6.0; gx, gz = float(at("road", x + e, z) - at("road", x - e, z)), float(at("road", x, z + e) - at("road", x, z - e)); face = math.degrees(math.atan2(gx, -gz)); yaw = square + 90 * round((face - square) / 90) + rng.normal(0, 2.5)      # the front (+z, south when not turned) looks down the distance to the road
                cost = free(x, z, yaw, hx, hz, 0.5 if hx < 3 else 1.2, piece == "windmill", hx < 3)
                if cost is None: continue
                score = d / dmax + 0.6 * abs(float(at("road", x, z)) - 58) / 60 + 9.0 * max(0.0, cost - 0.08) + 0.2 * rng.random()
                if best is None or score < best[0]: best = (score, x, z, yaw, cost)
            if best is None: print("no room:", farm, piece); continue
            _, x, z, yaw, drop = best; a = math.radians(yaw); u, v = np.meshgrid(np.linspace(-hx, hx, 17), np.linspace(-hz, hz, 17)); under = drawn(x + u * math.cos(a) - v * math.sin(a), z + u * math.sin(a) + v * math.cos(a)); y = 0.5 * float(under.min() + under.max()); taken.append((x, z, math.hypot(hx, hz))); places.append(dict(file=piece + ".glb", x=round(x, 2), z_south=round(z, 2), yaw_degrees=round((yaw + 180) % 360 - 180, 1), height=round(y, 3), glass=os.path.exists(os.path.join(OUT, piece + "_glass.glb")), clear=[[-hx, -hz, hx, hz]], road_m=round(float(at("road", x, z)), 1), ground_drop_m=round(float(under.max() - under.min()), 2), note="new, by " + farm)); print(f"{piece:14s} {farm:34s} x {x:8.1f} z_south {z:8.1f} yaw {yaw:6.1f} drop {under.max() - under.min():4.2f} road {float(at('road', x, z)):5.1f} m, from the farm {math.hypot(x - fx, z - fz):5.1f} m")
    doc = dict(axes="metres; x east, z_south south, height (y up): the node's own height, or the middle of the drawn ground's highest and lowest point under a new piece; yaw_degrees as in World/Data/world.json and in Unreal, clockwise seen from above (the negative of a glTF rotation about +y)", glass="true: <name>_glass.glb goes to the same place", clear="rectangles [x0, z0, x1, z1] in metres along the piece's own axes, turned with it, that grass, shrubs and rocks must leave free", places=places); json.dump(doc, open(os.path.join(OUT, "buildings_places.json"), "w"), indent=1); print(len(places), "places")
    if "--map" in sys.argv:
        from PIL import Image, ImageDraw
        r = L["road"]; g = np.stack([np.where(r < 0, 60, 200), np.where(r < 0, 60, 205), np.where(r < 0, 60, 180)], -1).astype(np.uint8); g[L["crop"] > 0.1] = (225, 200, 90); g[L["plough"] > 0.1] = (150, 110, 80); g[L["hay"] > 0.1] = (190, 190, 90); g[L["creek"] < 3] = (90, 130, 200); g[L["track"] > 0.3] = (170, 140, 110); im = Image.fromarray(g); d = ImageDraw.Draw(im)
        for q in fence[::3]: d.point((q[0] + 1100, q[1] + 1100), fill=(120, 60, 30))
        for q in trees: d.ellipse((q[0] + 1098, q[1] + 1098, q[0] + 1102, q[1] + 1102), fill=(40, 110, 50))
        for p in places: x, z = p["x"] + 1100, p["z_south"] + 1100; new = "new" in p["note"]; d.ellipse((x - 5, z - 5, x + 5, z + 5), outline=(230, 20, 20) if new else (20, 20, 230), width=2); a = math.radians(p["yaw_degrees"]); d.line((x, z, x - 14 * math.sin(a), z + 14 * math.cos(a)), fill=(230, 20, 20) if new else (20, 20, 230)); d.text((x + 7, z - 5), p["file"][:-4], fill=(0, 0, 0))
        im.save(sys.argv[sys.argv.index("--map") + 1])


main()
