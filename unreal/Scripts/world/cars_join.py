"""Import/Cars/<key>.glb: the game's own model of a car (game/assets/models/<key>.glb) with its cabin taken out and the one made for 0.90 put in. The exterior is not
touched: it never goes through Blender.

Usage: python cars_join.py <key...>   (without keys: every cabin in Import/Cars/parts)
       python cars_join.py --list <key>   the old model's parts near the driver: node, material, triangles, box (to write the "drop" rules by)

Import/Cars/parts/<key>.glb   the new cabin in the car's frame: metres, x right, y up from the centre of gravity, z back (the exporter's y-up form of Blender's
                              x right, y forward, z up). Its top nodes, whatever hangs under them:
  Cabin_<Part>      a part that stays a mesh of its own (Cabin_Dash, Cabin_Console, Cabin_Door_L, Cabin_Door_R, Cabin_Seats, Cabin_Roof, Cabin_Mirror ...)
  Steering          the steering wheel: its origin the hub, its local y (Blender: z) the column's axis out of the wheel's face towards the driver, x to the right
  Needle_<gauge>    a needle: its origin the spindle, its local z (Blender: -y) out of the face towards the driver, y up the face; modelled at the first mark of its scale
  Live_<name>       a quad whose picture the game draws, texture coordinates 0 to 1, its local z towards the driver
  Wiper_<side>      a wiper of the windscreen (Wiper_L, Wiper_R): its origin the spindle, its local z (Blender: -y) the axis it turns about, out of the glass, y up the glass; parked
                    (the flat12's; the other cars' come out of Import/Cars/wipers, car_wipers.py)
  Mirror            the rear-view mirror's glass: its origin the glass's middle, its local z towards the driver; one mesh of the material GLP_MirrorGlass in the glass's own
                    outline, texture coordinates 0 to 1 across its box (u to the driver's right, v down)
  Eye               optional: the driver's eyes, when they must stand elsewhere than in the old model
  Body_<what>       optional: more of the car's body (a trim seen from outside too); joins the body's mesh (number plates and the like: Import/Cars/outside, see outside())
Import/Cars/parts/<key>.json  "drop": rules for what leaves the old model, each {"node": regex, "material": regex, "box": [[x0, y0, z0], [x1, y1, z1]], "keep_box": [...]}: a
                              triangle goes when its node's or an ancestor's name and its material match (a missing entry matches all) and its middle lies in the box and in no
                              keep_box; with "whole" (a box too) only pieces of a mesh leave that hang together and lie in it altogether; with "cut": true the triangles are divided along the box's
                              faces first, for a clean edge where the rest stays in sight; plus "needles", "live" and "seat"
                              (cars_prepare.py)."""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from prepare_car_model import load, merge, save, subtree, world_matrices  # noqa: E402  (puts numpy on the path)
from prepare_model_car import Builder, compact, orthonormal, prune, read_accessor  # noqa: E402
import numpy as np  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
MODELS = os.path.join(ROOT, "game", "assets", "models")
CARS = os.path.join(ROOT, "unreal", "Import", "Cars")
TOPS = ("Cabin_", "Needle_", "Live_", "Wiper_", "Body_")


def middles(doc, blob, primitive, world):
    at = read_accessor(doc, blob, primitive["attributes"]["POSITION"]) @ world[:3, :3].T + world[:3, 3]
    index = read_accessor(doc, blob, primitive["indices"]).astype(np.int64).ravel() if "indices" in primitive else np.arange(len(at))
    index = index[: len(index) // 3 * 3].reshape(-1, 3)
    return at, index, at[index].mean(axis=1)


def pieces(corners):
    """A number for each triangle (corners: n x 3 x 3, metres); triangles that hang together by corners at the same place, to a tenth of a millimetre, have the same."""
    point = np.unique(np.round(corners.reshape(-1, 3) / 1e-4).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1, 3)
    label = np.arange(point.max() + 1)
    while True:
        lower = label.copy()
        np.minimum.at(lower, point, label[point].min(axis=1)[:, None])
        lower = lower[lower]
        if (lower == label).all():
            return label[point[:, 0]]
        label = lower


def lie_in(corners, low, high):
    """Which triangles belong to pieces that lie in the box altogether."""
    piece = pieces(corners)
    return ~np.isin(piece, piece[((corners < np.asarray(low)) | (corners > np.asarray(high))).any(axis=(1, 2))])


def names_up(doc, parents, node):
    out = []
    while node is not None:
        out.append(doc["nodes"][node].get("name", ""))
        node = parents.get(node)
    return out


def divided(doc, b, primitive, world, box):
    """The primitive with its triangles divided along the box's faces ("cut"): then a triangle's middle says of all of it on which side it lies. New corners take what lies between the old ones'."""
    have = {name: read_accessor(doc, b.blob, i).astype(np.float64) for name, i in primitive["attributes"].items()}
    index = read_accessor(doc, b.blob, primitive["indices"]).astype(np.int64).reshape(-1, 3)
    low, high = np.array(box, float)
    for axis, level in [(axis, side[axis]) for side in (low, high) for axis in range(3)]:
        place = have["POSITION"] @ world[:3, :3].T + world[:3, 3]
        off = place[:, axis] - level
        off[np.abs(off) < 1e-6] = 0.0
        corners, away = place[index], off[index]
        near = ((corners.max(axis=1) >= low) & (corners.min(axis=1) <= high)).all(axis=1)
        crossing = near & (away.min(axis=1) < 0) & (away.max(axis=1) > 0)
        if not crossing.any():
            continue
        out, new, count = [index[~crossing]], [], len(off)
        def between(p, q):
            new.append((p, q, off[p] / (off[p] - off[q])))
            return count + len(new) - 1
        for triangle in index[crossing]:
            side = np.sign(off[triangle])
            # First the corner that is alone on its side, or the one that lies in the face itself; the other two follow in their order, so the triangle keeps its front.
            first = int(np.flatnonzero(side == 0)[0]) if (side == 0).any() else int(np.flatnonzero(side == -np.sign(side.sum()))[0])
            p, q, r = np.roll(triangle, -first)
            if off[p] == 0:
                m = between(q, r)
                out.append([(p, q, m), (p, m, r)])
            else:
                m, n = between(p, q), between(p, r)
                out.append([(p, m, n), (m, q, r), (m, r, n)])
        index = np.concatenate([np.asarray(part, np.int64).reshape(-1, 3) for part in out])
        a, c, t = np.array([n[0] for n in new]), np.array([n[1] for n in new]), np.array([n[2] for n in new])[:, None]
        for name, values in have.items():
            more = values[a] * (1 - t) + values[c] * t
            if name in ("NORMAL", "TANGENT"):
                more[:, :3] /= np.maximum(np.linalg.norm(more[:, :3], axis=1, keepdims=True), 1e-9)
                more[:, 3:] = values[a][:, 3:]
            have[name] = np.concatenate([values, more])
    kinds = {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4"}
    return dict(primitive, attributes={name: b.accessor(v.astype(np.float32), kinds[v.shape[1]], 5126, 34962, name == "POSITION") for name, v in have.items()},
                indices=b.accessor(index.astype(np.uint32).reshape(-1, 1), "SCALAR", 5125, 34963))


def drop(doc, blob, rules):
    """Takes the rules' triangles out of the model; returns how many went by rule."""
    worlds, parents = world_matrices(doc)
    b, gone = Builder(doc, blob), [0] * len(rules)
    model = next(i for i, n in enumerate(doc["nodes"]) if n.get("name") == "CarModel")
    for i in subtree(doc, model):
        node = doc["nodes"][i]
        if "mesh" not in node:
            continue
        up = names_up(doc, parents, i)
        turning = any(re.fullmatch(r"Wheel\d", n) for n in up)
        kept, touched = [], False
        for primitive in doc["meshes"][node["mesh"]]["primitives"]:
            material = doc["materials"][primitive["material"]].get("name", "") if "material" in primitive else ""
            for rule in rules:
                if rule.get("cut") and any(re.search(rule["node"], n) for n in up):
                    primitive = divided(doc, b, primitive, worlds[i], rule["box"])
            places, index, middle = middles(doc, blob, primitive, worlds[i])
            leaves = np.zeros(len(index), bool)
            for r, rule in enumerate(rules):
                if "node" in rule and not any(re.search(rule["node"], n) for n in up) or "material" in rule and not re.search(rule["material"], material):
                    continue
                if turning != rule.get("wheels", False) or rule.get("triangles", len(index)) != len(index):
                    continue
                hit = np.ones(len(index), bool)
                if "box" in rule:
                    low, high = np.array(rule["box"], float)
                    hit &= ((middle >= low) & (middle <= high)).all(axis=1)
                if "whole" in rule:
                    hit &= lie_in(places[index], *rule["whole"])
                if "beyond" in rule:
                    axle = worlds[next(k for k in worlds if doc["nodes"][k].get("name") == next(n for n in up if re.fullmatch(r"Wheel\d", n)))][:3, 3]
                    hit &= np.hypot(middle[:, 1] - axle[1], middle[:, 2] - axle[2]) > rule["beyond"]
                if "keep_box" in rule:
                    low, high = np.array(rule["keep_box"], float)
                    hit &= ~((middle >= low) & (middle <= high)).all(axis=1)
                gone[r] += int((hit & ~leaves).sum())
                leaves |= hit
            if leaves.any():
                touched = True
                if leaves.all():
                    continue
                primitive = dict(primitive, indices=b.accessor(index[~leaves].astype(np.uint32).reshape(-1, 1), "SCALAR", 5125, 34963))
            kept.append(primitive)
        if touched:
            if kept:
                doc["meshes"].append({"name": doc["meshes"][node["mesh"]].get("name", ""), "primitives": kept})
                node["mesh"] = len(doc["meshes"]) - 1
            else:
                del node["mesh"]
    return gone


# Wheels that a model has set wrongly (settle_wheels). inward: metres towards the car's middle, front and rear, for tyres that stood three to five centimetres out of their
# arches (negative: for wheels sunk deep into them); lock: degrees by which the front wheels were modelled turned: straight ahead they pointed to one side, and rolling they
# wobbled; calipers: what hangs on the body beside the two front wheels, left and right, and turns back with them; axle: how far a wheel's middle lies from the axle it was hung
# on (the estate's tyres are cut into several meshes, and the axle was set in the middle of one of them): the axle goes there, the wheel stays.
WHEELS = {
    "v8": dict(inward=(-0.008, -0.008), lock=20.0, calipers=("Object_21", "Object_33")),
    "hothatch": dict(inward=(0.037, 0.044)),
    "turbohatch": dict(inward=(0.056, 0.051)),
    "458": dict(inward=(0.018, 0.024)),
    "estate": dict(axle={1: (0.0, -0.0048, -0.0003), 2: (0.0081, 0.0, 0.0), 3: (-0.0069, 0.0, 0.0)}),
}


def settle_wheels(key, doc):
    said = WHEELS.get(key)
    if not said:
        return
    worlds, parents = world_matrices(doc)
    names = [n.get("name", "") for n in doc["nodes"]]
    find = lambda name: next(i for i in worlds if names[i] == name)
    moves = {}
    for n in range(4):
        hub = find(f"Wheel{n}")
        at, turn = worlds[hub][:3, 3], np.eye(4)
        if n < 2 and "lock" in said:
            c, s = np.cos(np.radians(said["lock"])), np.sin(np.radians(said["lock"]))
            turn[:3, :3] = [[c, 0, s], [0, 1, 0], [-s, 0, c]]
            turn[:3, 3] = at - turn[:3, :3] @ at
        slide = np.eye(4)
        slide[0, 3] = -np.sign(at[0]) * said.get("inward", (0.0, 0.0))[n // 2]
        axle = np.eye(4)
        axle[:3, 3] = said.get("axle", {}).get(n, (0.0, 0.0, 0.0))
        moves[hub] = slide @ axle
        for i in doc["nodes"][hub].get("children", []):
            moves[i] = slide @ turn
        if n < 2 and "calipers" in said:
            moves[find(said["calipers"][n])] = slide @ turn
    new = {i: move @ worlds[i] for i, move in moves.items()}
    for i, world in new.items():
        parent = parents.get(i)
        above = np.eye(4) if parent is None else new.get(parent, worlds[parent])
        for k in ("translation", "rotation", "scale", "matrix"):
            doc["nodes"][i].pop(k, None)
        doc["nodes"][i]["matrix"] = (np.linalg.inv(above) @ world).T.ravel().tolist()
    print(f"{key}: wheels set {said}")


# Outer mirrors that stand too far out on their necks (nearer_mirrors), by the name of their nodes in the old model. step: how far each comes towards the car and, positive, back (metres); from, to: between
# these distances from the car's middle line lies the neck, which gives the length for it: what is farther out moves whole, what is nearer in stays; neck: whose paint nearer in than this (as the old model
# has it) turns into the foot's black plastic.
NEARER = {
    # The Golf's: from the seat there was a glossy blue neck and no glass at all; in a photograph (cabin/turbohatch/ref/lhd) the glass stands right beside the window's black triangle, on a black foot.
    "turbohatch": dict(node="WingMirror", step=(0.047, -0.030), start=0.742, end=0.800, neck=0.806, paint="GLP_Paint", black="PlasticBlack"),
}


def nearer_mirrors(key, doc, blob):
    said = NEARER.get(key)
    if not said:
        return
    worlds, parents = world_matrices(doc)
    b = Builder(doc, blob)
    black = next(i for i, m in enumerate(doc["materials"]) if m.get("name") == said["black"])
    moved = 0
    for i in worlds:
        node = doc["nodes"][i]
        if "mesh" not in node or not any(said["node"] in n for n in names_up(doc, parents, i)):
            continue
        made = []
        for primitive in doc["meshes"][node["mesh"]]["primitives"]:
            at, index, middle = middles(doc, blob, primitive, worlds[i])
            share = np.clip((np.abs(at[:, 0]) - said["start"]) / (said["end"] - said["start"]), 0, 1)
            place = at + np.stack([-np.sign(at[:, 0]) * said["step"][0], np.zeros(len(at)), np.full(len(at), said["step"][1])], 1) * share[:, None]
            local = (place - worlds[i][:3, 3]) @ np.linalg.inv(worlds[i][:3, :3]).T
            primitive = dict(primitive, attributes=dict(primitive["attributes"], POSITION=b.accessor(local.astype(np.float32), "VEC3", 5126, 34962, True)))
            moved += int((share > 0).sum())
            material = doc["materials"][primitive["material"]].get("name", "")
            inner = (np.abs(middle[:, 0]) < said["neck"]) & material.startswith(said["paint"])
            for mine, dress in ((~inner, primitive["material"]), (inner, black)):
                if mine.any():
                    made.append(dict(primitive, material=dress, indices=b.accessor(index[mine].astype(np.uint32).reshape(-1, 1), "SCALAR", 5125, 34963)))
        doc["meshes"].append({"name": doc["meshes"][node["mesh"]].get("name", ""), "primitives": made})
        node["mesh"] = len(doc["meshes"]) - 1
    print(f"{key}: outer mirrors {1000 * said['step'][0]:.0f} mm nearer, {moved} points moved")


def outside(key, doc, blob, folder="outside"):
    """Import/Cars/outside/<key>.glb and .json (car_outside.py: number plates, exhausts, tyres), Import/Cars/wipers (car_wipers.py): their rules drop the old parts ("wheels": true: on the wheels alone,
    "triangles": a part of exactly so many, "beyond": farther than so many metres from the axle); a top node Wheel<n>_<what> hangs on that wheel, any other on the body. With "painted": true in it the old
    parts go and no new ones come: a car whose own wipers are not good enough (the game then paints a pair that sweeps the same: GlpWindscreen::Blades)."""
    path = os.path.join(CARS, folder, key)
    if not os.path.exists(path + ".glb"):
        return
    told = json.load(open(path + ".json", encoding="utf-8"))
    gone = drop(doc, blob, told["drop"])
    if told.get("painted"):
        print(f"{key}: nothing out of {folder}, by its \"painted\"; dropped by rule {gone}")
        return
    new, new_blob = load(path + ".glb")
    worlds, _ = world_matrices(doc)
    new_worlds, _ = world_matrices(new)
    offsets, base = merge(doc, blob, new, new_blob), len(doc["nodes"])
    for i, node in enumerate(new["nodes"]):
        wheel = re.match(r"(Wheel\d)_", node["name"])
        home = next(k for k, n in enumerate(doc["nodes"][:base]) if k in worlds and n.get("name") == (wheel.group(1) if wheel else "CarModel"))
        doc["nodes"].append({"name": node["name"], "mesh": node["mesh"] + offsets["meshes"], "matrix": (np.linalg.inv(worlds[home]) @ new_worlds[i]).T.ravel().tolist()})
        doc["nodes"][home].setdefault("children", []).append(base + i)
    print(f"{key}: {len(new['nodes'])} new parts out of {folder}; dropped by rule {gone}")


def join(key):
    doc, blob = load(os.path.join(MODELS, f"{key}.glb"))
    if not os.path.exists(os.path.join(CARS, "parts", f"{key}.glb")):
        # A car that only drives in the traffic (the saloon) keeps its model's own cabin: it gets the outside's parts alone, and its driver from cars_prepare.py.
        outside(key, doc, blob)
        outside(key, doc, blob, "wipers")
        settle_wheels(key, doc)
        prune(doc)
        os.makedirs(CARS, exist_ok=True)
        save(os.path.join(CARS, f"{key}.glb"), doc, compact(doc, blob))
        json.dump({}, open(os.path.join(CARS, f"{key}.json"), "w", encoding="utf-8"), indent=1)
        print(f"{key}: no cabin of its own in parts; the model's stays")
        return
    said = json.load(open(os.path.join(CARS, "parts", f"{key}.json"), encoding="utf-8"))
    new, new_blob = load(os.path.join(CARS, "parts", f"{key}.glb"))
    tops = [i for scene in new["scenes"] for i in scene["nodes"]]
    names = {i: new["nodes"][i].get("name", "") for i in range(len(new["nodes"]))}
    strange = [names[i] for i in tops if not names[i].startswith(TOPS) and names[i] not in ("Steering", "Mirror", "Eye")]
    if strange:
        sys.exit(f"{key}: top nodes with names the game does not know: {strange}")
    gone = drop(doc, blob, said.get("drop", []))
    nearer_mirrors(key, doc, blob)
    outside(key, doc, blob)
    outside(key, doc, blob, "wipers")
    settle_wheels(key, doc)
    model = next(i for i, n in enumerate(doc["nodes"]) if n.get("name") == "CarModel")
    replaced = {names[i] for i in tops}
    out = {n for n in ("Steering", "Eye") if n in replaced} | ({"Mirror", "MirrorHung"} if "Mirror" in replaced else set()) | ({"Dials"} if said.get("needles") else set())
    kids = doc["nodes"][model]["children"]
    doc["nodes"][model]["children"] = [c for c in kids if doc["nodes"][c].get("name") not in out]
    worlds, _ = world_matrices(doc)
    home = np.linalg.inv(worlds[model])
    offsets = merge(doc, blob, new, new_blob)
    base = len(doc["nodes"])
    new_worlds, _ = world_matrices(new)
    for i, node in enumerate(new["nodes"]):
        node = {k: v for k, v in node.items() if k in ("name", "mesh", "children", "matrix", "translation", "rotation", "scale")}
        if "mesh" in node:
            node["mesh"] += offsets["meshes"]
        if "children" in node:
            node["children"] = [c + base for c in node["children"]]
        doc["nodes"].append(node)
    b = Builder(doc, blob)
    for i in tops:
        node = doc["nodes"][base + i]
        for k in ("translation", "rotation", "scale", "matrix"):
            node.pop(k, None)
        world = new_worlds[i]
        if names[i] in ("Steering", "Mirror"):
            # The game turns Steering's child Spin about its own y; both frames without scale, what is left goes to the mesh.
            frame = orthonormal(world)
            node["name"] = names[i] + "_part"
            node["matrix"] = (np.linalg.inv(frame) @ world).T.ravel().tolist()
            inner = [base + i] if names[i] == "Mirror" else [b.node("Spin", None, None, [base + i])]
            top = b.node(names[i], home @ frame, None, inner)
        else:
            node["matrix"] = (home @ world).T.ravel().tolist()
            top = base + i
        doc["nodes"][model]["children"].append(top)
    prune(doc)
    os.makedirs(CARS, exist_ok=True)
    target = os.path.join(CARS, f"{key}.glb")
    save(target, doc, compact(doc, blob))
    json.dump({k: v for k, v in said.items() if k in ("needles", "live", "seat")}, open(os.path.join(CARS, f"{key}.json"), "w", encoding="utf-8"), indent=1)
    triangles = sum(new["accessors"][p["indices"]]["count"] // 3 for n in new["nodes"] if "mesh" in n for p in new["meshes"][n["mesh"]]["primitives"] if "indices" in p)
    print(f"{key}: {len(tops)} new top nodes, {triangles} triangles; dropped by rule {gone}; {os.path.getsize(target) / 1e6:.0f} MB -> {target}")
    for r, count in enumerate(gone):
        if not count:
            print(f"  rule {r} dropped nothing: {said['drop'][r]}")


def listing(key):
    doc, blob = load(os.path.join(MODELS, f"{key}.glb"))
    worlds, parents = world_matrices(doc)
    names = [n.get("name", "") for n in doc["nodes"]]
    eye = worlds[names.index("Eye")][:3, 3]
    print(f"{key}: eye {eye.round(3).tolist()}")
    for name in ("Steering", "Dials", "Mirror", "MirrorHung"):
        if name in names:
            m = worlds[names.index(name)]
            print(f"  {name}: at {m[:3, 3].round(3).tolist()}, axes x {m[:3, 0].round(3).tolist()} y {m[:3, 1].round(3).tolist()} z {m[:3, 2].round(3).tolist()}")
    rows = []
    for i in subtree(doc, names.index("CarModel")):
        if "mesh" not in doc["nodes"][i]:
            continue
        up = names_up(doc, parents, i)
        if any(re.fullmatch(r"Wheel\d", n) for n in up):
            continue
        for primitive in doc["meshes"][doc["nodes"][i]["mesh"]]["primitives"]:
            at, index, middle = middles(doc, blob, primitive, worlds[i])
            near = (np.abs(middle[:, 0]) < 0.85) & (np.abs(middle[:, 1] - eye[1] + 0.2) < 0.75) & (middle[:, 2] > eye[2] - 1.1) & (middle[:, 2] < eye[2] + 1.6)
            if near.any():
                p = middle[near]
                rows.append((int(near.sum()), len(index), names[i], doc["materials"][primitive["material"]].get("name", "") if "material" in primitive else "-", p.min(0).round(2).tolist(), p.max(0).round(2).tolist()))
    for near, whole, node, material, low, high in sorted(rows, reverse=True):
        print(f"  {near:7} of {whole:7} triangles  node {node[:48]:48} material {material[:36]:36} {low} .. {high}")


def main():
    args = sys.argv[1:]
    if args[:1] == ["--list"]:
        listing(args[1])
        return
    for key in args or [os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(CARS, "parts", "*.glb"))]:
        join(key)


if __name__ == "__main__":
    main()
