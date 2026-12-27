"""The asphalt and the lines painted on it: Import/World/Road/asphalt.glb, a node Road-<path>, Lines-<path> and EdgeLines-<path> each, in the track's axes.

Usage: python road_asphalt.py <Import/track.glb> <Import/World/Terrain/heights.npz> <Import/World/Road/asphalt.glb>

Two things are not as the export has them. Where two paths share the ground (the fork, the merge, every joint) they make one surface: road_fork.py. And the normals are calmer.

The simulation gives the road a wave a few millimetres high for the suspension to work on, with a level spot every twelve metres. Nobody sees that on a dry road; in the
rain, near the horizon, the asphalt is a mirror, and there a twentieth of a degree decides between sky and hillside: the level spots lay across the road like the rungs of a
ladder. The points stay the export's, for the wheels stand on them; only the normals follow the road's own course, smoothed along it, wherever the two are within a fraction of
a degree of each other (a crest, a ramp's lip and the loop keep theirs).

The asphalt's points say in their colours how much of the shoulder's cinder wheels drag onto it: red at the right edge, green at the left, the same all across; an edge line's blue is its own
side's (dragged(); road_shaders.py Dusted), its red the shade, its green the same on the right of the road and 0 on its left. The outer cells of the asphalt are a part of their own (rimmed()). For the farms' drives it reads World/Plan/drives.json beside the folder it writes into; without that file only the bends count.
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb import Writer
from road_fork import LIFT, LINE, Track, even, grid, smooth, tangents, unit

ALONG = 14.0                      # metres, the smoothing's standard deviation: a wave of 24 m is gone, one of 100 m stays
CLOSE, FAR = 0.25, 0.7            # degrees between the two courses: up to the first the smoothed one counts, from the second on the export's
ENDS = 20.0                       # metres to a strip's end, where the next one begins with the export's normals
RIM_FROM = 4.93                   # metres from the road's middle: the asphalt is broken off nowhere further in (road_maps.py)
CORNER, ROUND = 2.0, 2.5          # degrees from one row to the next that no bend has (the loop's two feet stand ten askew); metres over which a line is rounded there


def course(points, at):
    """The strip's direction at every row (its middle column), and the same smoothed along the road: at each row the value of the parabola that fits the rows about it
    best. (Their mean cut a fifth of a degree off every hill.)"""
    ahead = np.empty_like(points)
    ahead[1:-1], ahead[0], ahead[-1] = points[2:] - points[:-2], points[1] - points[0], points[-1] - points[-2]
    ahead = unit(ahead)
    step = float(np.median(np.diff(at)))
    reach = int(np.ceil(3.0 * ALONG / step))
    x = np.arange(-reach, reach + 1) * step / ALONG
    weight = np.exp(-0.5 * x * x) * (3.0 - x * x)
    padded = np.concatenate([np.repeat(ahead[:1], reach, 0), ahead, np.repeat(ahead[-1:], reach, 0)])
    return ahead, unit(np.stack([np.convolve(padded[:, k], weight / weight.sum(), "valid") for k in range(3)], 1))


def dragged(s, drives):
    """The colours of a path's rows, red and green 0 to 1: the cinder that comes onto the asphalt at the inside of a bend, where cars cut the corner (all of it from a radius of 90 m down, nothing
    from 400 m up), and where a farm's drive comes out, there farther the way the traffic takes it."""
    reach = lambda metres: metres / s.step
    turn = np.gradient(np.unwrap(np.arctan2(s.ahead[:, 1], s.ahead[:, 0])), s.along)                    # to the right positive: x runs east, z south
    turn[s.normal[:, s.columns // 2, 1] < 0.93] = 0.0                                                     # in the loop the plan runs back over itself
    turn = even(np.clip(turn, -0.05, 0.05), reach(6.0))
    out = [np.clip((way - 1 / 400) / (1 / 90 - 1 / 400), 0.0, 1.0) for way in (turn, -turn)]
    for drive in drives:
        q = np.array(drive["road"][:2])
        away = np.hypot(*(s.middle - q).T)
        row = int(np.argmin(away))
        if away[row] > 3.0:
            continue
        right = float((np.array(drive["path"][0]) - q) @ s.side[row]) > 0.0
        on = (s.along - s.along[row]) * (1.0 if right else -1.0)
        side = 0 if right else 1
        out[side] = np.maximum(out[side], np.exp(-(on / np.where(on > 0.0, 10.0, 4.0)) ** 2))
    return np.stack([even(out[0], reach(2.0)).clip(0.0, 1.0), even(out[1], reach(2.0)).clip(0.0, 1.0), np.zeros(s.count), np.ones(s.count)], 1)


def strip(track, name, made, told):
    """One path's asphalt: the export's rows with the calmer normals, and near a junction the rows of road_fork.py instead. told: dragged()'s colours."""
    s, side = track.strips[name], track.side(name)
    plain = np.ones(s.count, bool)
    parts = []
    if side is not None:
        for j in track.junctions:
            near = j.rows[side]
            plain[near[:-1] if j.at_start else near[1:]] = False                    # the last of them is the first of the export's again
            p = j.pavement(side, made)
            columns = p["points"].shape[0] // len(near)
            p["points"][:, 1] += track.step(name, p["points"][:, [0, 2]], s.along[p["row"]])
            ahead = np.stack([s.ahead[p["row"], 0], np.zeros(len(p["row"])), s.ahead[p["row"], 1]], 1)
            parts.append(dict(position=p["points"], normal=p["normal"], tangent=tangents(p["normal"], ahead), colour=told[p["row"]],
                              uv0=np.stack([p["u"], s.along[p["row"]]], 1), index=grid(len(near), columns, p["points"])))
    # The rest as the export has it, its triangles too: they leave out the drawbridge's gap and turn over in the loop.
    points, normal, had = s.points.copy(), made.reshape(-1, 3), s.export
    # The loop's feet lean, and the gravel strip beside them does not: it lay up to 22 mm over the road's low rim, an orange wedge between the asphalt and the kerb. No wheel comes so close to it.
    turn = np.degrees(np.abs(np.diff(np.unwrap(np.arctan2(s.side[:, 1], s.side[:, 0])))))
    corners = np.nonzero((turn > CORNER) & (np.diff(s.along) < 1.5 * s.step))[0]
    if len(corners):
        away = np.abs(np.arange(s.count)[:, None] - (corners + 0.5)[None]).min(1) * s.step
        points[:, [0, -1], 1] += 0.030 * smooth(2.6 - away / 0.6)[:, None]
    points = points.reshape(-1, 3)
    points[:, 1] += track.step(name, points[:, [0, 2]], had["uv0"][:, 1])
    t = had["tangent"][:, :3]
    tangent = np.concatenate([unit(t - normal * (t * normal).sum(1, keepdims=True)), had["tangent"][:, 3:]], 1)
    kept = np.repeat(plain, s.columns)
    number = np.cumsum(kept) - 1
    index = number[had["index"][kept[had["index"]].all(1)]]
    parts.append(dict(position=points[kept], normal=normal[kept], tangent=tangent[kept], colour=np.repeat(told, s.columns, 0)[kept], uv0=had["uv0"][kept], index=index))
    return parts


def rimmed(parts):
    """Each part of the asphalt in two: the lanes, and the cells that reach out past RIM_FROM, which have a material slot of their own. There the engine sinks the surface where the old asphalt has
    broken off, and the gravel strip that runs on beneath it comes to light (road_shaders.py RIM_HLSL); inside of RIM_FROM the surface does not move, so the two parts meet."""
    for p in parts:
        outer = (np.abs(p["uv0"][:, 0] - 0.5) * 11.0 > RIM_FROM)[p["index"]].any(1)
        for material, mine in (("W_Road_Asphalt", ~outer), ("W_Road_Rim", outer)):
            if mine.any():
                used, index = np.unique(p["index"][mine], return_inverse=True)
                yield dict({k: v[used] for k, v in p.items() if k != "index"}, index=index.reshape(-1, 3), material=material)


def rounded(s, run, x):
    """How far a line at x of the given rows moves aside and ahead so that it takes a corner of the road in a curve: two arrays, 0 away from corners."""
    aside, onwards = np.zeros(len(run)), np.zeros(len(run))
    turn = np.degrees(np.abs(np.diff(np.unwrap(np.arctan2(s.side[run, 1], s.side[run, 0])))))
    corners = np.nonzero(turn > CORNER)[0]
    if len(corners) and len(run) > 6.0 * ROUND / s.step + 2:
        plan = s.middle[run] + s.side[run] * x
        shift = np.stack([even(plan[:, k], ROUND / s.step) for k in (0, 1)], 1) - plan
        away = np.abs(np.arange(len(run))[:, None] - (corners + 0.5)[None]).min(1) * s.step
        shift *= smooth(2.0 - away / 4.0)[:, None]
        aside, onwards = (shift * s.side[run]).sum(1), (shift * s.ahead[run]).sum(1)
    return aside, onwards


def edge_lines(track, name, read, told, calm):
    """The white lines of one path. The export paints them on the asphalt's very rim, and with lanes of more than five metres a car was small on a runway; the simulation's road stays as wide as it
    is, only the paint lies where a real road has it, with a paved shoulder outside. They are laid on the asphalt's own rows, wherever the export has a line (not in the loop, not over the
    drawbridge's gap), but for the inner lines at the fork and the merge, which junction.line() draws."""
    s, side = track.strips[name], track.side(name)
    along, middle = read["uv0"][:, :, 1], read["position"].mean(1)[:, [0, 2]]
    row = np.clip(np.rint(np.interp(along.mean(1), s.along, np.arange(s.count))).astype(int), 0, s.count - 1)
    right = ((middle - s.middle[row]) * s.side[row]).sum(1) > 0.0
    parts = []
    for way in (-1, 1):
        pieces = np.nonzero(right == (way > 0))[0]
        low, high = along[pieces].min(1), along[pieces].max(1)
        order = np.argsort(low)
        pieces, low, high = pieces[order], low[order], high[order]
        at = np.clip(np.searchsorted(low, s.along + 1e-3) - 1, 0, len(low) - 1)                      # the export's piece at each row, for its shade
        has = (s.along >= low[at] - 1e-3) & (s.along <= high[at] + 1e-3)
        for j in track.junctions if side == -way else ():
            rows = j.rows[side]
            has[rows[:-1] if j.at_start else rows[1:]] = False
        shade = read["colour"][pieces].mean(1)[at]
        shade[:, 1] = shade[:, 0] * (way > 0)
        shade[:, 2] = told[:, 0 if way > 0 else 1]
        for run in np.split(np.arange(s.count), np.nonzero((np.diff(has.astype(int)) != 0) | (np.diff(s.along) > 1.5 * s.step))[0] + 1):
            if not has[run[0]] or len(run) < 2:
                continue
            aside, onwards = (np.repeat(v, 2) for v in rounded(s, run, way * float(np.mean(LINE))))
            x, rows = np.tile(way * np.array(LINE), len(run)) + aside, np.repeat(run, 2)
            normal = unit(s.across(calm, x, rows))
            ahead = np.stack([s.ahead[rows, 0], np.zeros(len(rows)), s.ahead[rows, 1]], 1)
            points = s.across(s.points, x, rows) + LIFT * normal + ahead * onwards[:, None]
            moved = np.abs(aside) + np.abs(onwards) > 1e-6
            if moved.any():
                points[moved, 1] = s.worn(*s.place(points[moved][:, [0, 2]], run)) + LIFT
            points[:, 1] += track.lift(name, points[:, [0, 2]], s.along[rows])
            parts.append(dict(position=points, normal=normal, tangent=tangents(normal, ahead), colour=shade[rows], uv0=np.stack([np.tile([0.0, 1.0], len(run)), s.along[rows]], 1),
                              index=grid(len(run), 2, points)))
    return parts


def lines(track, writer, told, calm):
    """The painted lines on the drawn road: the export's dashes, lifted where the road is, and the white edge lines (edge_lines()), at the junctions from the point where the two branches' meet."""
    for node in track.doc["nodes"]:
        kind, _, name = node.get("name", "").partition("-")
        if kind not in ("Lines", "EdgeLines") or "mesh" not in node:
            continue
        s, side = track.strips[name], track.side(name)
        primitive = track.doc["meshes"][node["mesh"]]["primitives"][0]
        have = primitive["attributes"]
        index = track.accessor(primitive["indices"]).astype(np.int64).reshape(-1)
        read = {key: track.accessor(have[a]).astype(np.float64)[index].reshape(-1, 6, width) for key, a, width in
                (("position", "POSITION", 3), ("normal", "NORMAL", 3), ("tangent", "TANGENT", 4), ("colour", "COLOR_0", 4), ("uv0", "TEXCOORD_0", 2))}
        if kind == "Lines":
            flat = {key: v.reshape(-1, v.shape[-1]) for key, v in read.items()}
            flat["position"][:, 1] += track.lift(name, flat["position"][:, [0, 2]], flat["uv0"][:, 1])
            parts = [dict(flat, index=np.arange(len(flat["position"])).reshape(-1, 3))]
        else:
            parts = edge_lines(track, name, read, told[name], calm[name])
            shade = read["colour"].reshape(-1, 4).mean(0)
            for j in track.junctions if side is not None else ():
                for p, right in ((j.line(side), side < 0), (j.missing_line(side), side > 0)):
                    if p is None:
                        continue
                    row = s.ahead[np.repeat(p["rows"], 2)]
                    ahead = np.stack([row[:, 0], np.zeros(len(row)), row[:, 1]], 1)
                    parts.append(dict(position=p["points"], normal=p["normal"], tangent=tangents(p["normal"], ahead), colour=np.tile(shade[[0, 0, 0, 3]] * (1.0, right, 0.0, 1.0), (len(p["points"]), 1)),
                                      uv0=np.stack([p["u"], p["along"]], 1), index=grid(len(p["rows"]), 2, p["points"])))
        writer.mesh(node["name"], [dict(q, material="W_Road_Paint") for q in parts])
        print(f"{node['name']}: {len(parts)} runs, {sum(len(q['index']) for q in parts)} triangles")


def main():
    source, terrain, out = sys.argv[1:4]
    track = Track(source, terrain)
    writer = Writer()
    plan = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(out))), "Plan", "drives.json")
    drives = json.load(open(plan))["drives"] if os.path.exists(plan) else print(f"no {plan}: the farms' drives bring no cinder onto this road") or []
    told, calmer = {name: dragged(s, drives) for name, s in track.strips.items()}, {}
    for name, s in track.strips.items():
        own, calm = course(s.points[:, s.columns // 2], s.along)
        apart = np.degrees(np.arccos(np.clip((own * calm).sum(1), -1.0, 1.0)))
        share = (1.0 - np.clip((apart - CLOSE) / (FAR - CLOSE), 0.0, 1.0)) * np.clip(np.minimum(s.along - s.along[0], s.along[-1] - s.along) / ENDS, 0.0, 1.0)
        way = unit(own + (calm - own) * share[:, None])
        axis, cosine = np.cross(own, way)[:, None], (own * way).sum(1)[:, None, None]
        first = np.cross(axis, s.normal)
        made = unit(s.normal + first + np.cross(axis, first) / (1.0 + cosine))                         # turned as the course is: the bank and the crown stay
        calmer[name] = made
        turned = np.degrees(np.arccos(np.clip((made * s.normal).sum(-1), -1.0, 1.0)))
        parts = strip(track, name, made, told[name])
        writer.mesh(f"Road-{name}", list(rimmed(parts)))
        print(f"Road-{name}: {s.count} rows of {s.columns}, {sum(len(p['index']) for p in parts)} triangles; normals turned by {turned.mean():.3f} degrees on average, {turned.max():.2f} at most; "
              f"{100.0 * (share > 0.5).mean():.0f} % of the way on the calm course; cinder dragged onto {100.0 * (told[name][:, 0] > 0.3).mean():.0f} % of its right edge, {100.0 * (told[name][:, 1] > 0.3).mean():.0f} % of its left")
    lines(track, writer, told, calmer)
    writer.save(out)


if __name__ == "__main__":
    main()
