"""The asphalt and the lines painted on it: Import/World/Road/asphalt.glb, a node Road-<path>, Lines-<path> and EdgeLines-<path> each, in the track's axes.

Usage: python road_asphalt.py <Import/track.glb> <Import/World/Terrain/heights.npz> <Import/World/Road/asphalt.glb>

Two things are not as the export has them. Where two paths share the ground (the fork, the merge, every joint) they make one surface: road_fork.py. And the normals are calmer.

The simulation gives the road a wave a few millimetres high for the suspension to work on, with a level spot every twelve metres. Nobody sees that on a dry road; in the
rain, near the horizon, the asphalt is a mirror, and there a twentieth of a degree decides between sky and hillside: the level spots lay across the road like the rungs of a
ladder. The points stay the export's, for the wheels stand on them; only the normals follow the road's own course, smoothed along it, wherever the two are within a fraction of
a degree of each other (a crest, a ramp's lip and the loop keep theirs).
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb import Writer
from road_fork import Track, grid, tangents, unit

ALONG = 14.0                      # metres, the smoothing's standard deviation: a wave of 24 m is gone, one of 100 m stays
CLOSE, FAR = 0.25, 0.7            # degrees between the two courses: up to the first the smoothed one counts, from the second on the export's
ENDS = 20.0                       # metres to a strip's end, where the next one begins with the export's normals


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


def strip(track, name, made):
    """One path's asphalt: the export's rows with the calmer normals, and near a junction the rows of road_fork.py instead."""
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
            parts.append(dict(position=p["points"], normal=p["normal"], tangent=tangents(p["normal"], ahead), colour=np.ones((len(p["row"]), 4)),
                              uv0=np.stack([p["u"], s.along[p["row"]]], 1), index=grid(len(near), columns, p["points"])))
    # The rest as the export has it, its triangles too: they leave out the drawbridge's gap and turn over in the loop.
    points, normal, had = s.points.reshape(-1, 3).copy(), made.reshape(-1, 3), s.export
    points[:, 1] += track.step(name, points[:, [0, 2]], had["uv0"][:, 1])
    t = had["tangent"][:, :3]
    tangent = np.concatenate([unit(t - normal * (t * normal).sum(1, keepdims=True)), had["tangent"][:, 3:]], 1)
    kept = np.repeat(plain, s.columns)
    number = np.cumsum(kept) - 1
    index = number[had["index"][kept[had["index"]].all(1)]]
    parts.append(dict(position=points[kept], normal=normal[kept], tangent=tangent[kept], colour=had["colour"][kept], uv0=had["uv0"][kept], index=index))
    return parts


def lines(track, writer):
    """The painted lines on the drawn road: the export's, lifted where the road is, and the inner edge lines from the point where the two branches' meet."""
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
        along, middle = read["uv0"][:, :, 1], read["position"].mean(1)[:, [0, 2]]
        keep, more = np.ones(len(along), bool), []
        if side is not None:
            for j in track.junctions:
                here = np.nonzero(j.within(side, along.mean(1)))[0]
                if not len(here):
                    continue
                if kind == "EdgeLines":
                    x, _ = s.place(middle[here], j.search(side))
                    inner = here[x * -side > 0.0]
                    keep[inner] = False
                    shade = read["colour"].reshape(-1, 4).mean(0)
                    for p in filter(None, (j.line(side), j.missing_line(side))):
                        row = s.ahead[np.repeat(p["rows"], 2)]
                        ahead = np.stack([row[:, 0], np.zeros(len(row)), row[:, 1]], 1)
                        more.append(dict(position=p["points"], normal=p["normal"], tangent=tangents(p["normal"], ahead), colour=np.tile(shade, (len(p["points"]), 1)),
                                         uv0=np.stack([p["u"], p["along"]], 1), index=grid(len(p["rows"]), 2, p["points"])))
        flat = {key: v[keep].reshape(-1, v.shape[-1]) for key, v in read.items()}
        flat["position"][:, 1] += track.lift(name, flat["position"][:, [0, 2]], flat["uv0"][:, 1])
        writer.mesh(node["name"], [dict(q, material="W_Road_Paint") for q in [dict(flat, index=np.arange(len(flat["position"])).reshape(-1, 3))] + more])
        print(f"{node['name']}: {int(keep.sum())} pieces" + (f", {sum(len(q['index']) // 2 for q in more)} new ones beside the seam" if more else ""))


def main():
    source, terrain, out = sys.argv[1:4]
    track = Track(source, terrain)
    writer = Writer()
    for name, s in track.strips.items():
        own, calm = course(s.points[:, s.columns // 2], s.along)
        apart = np.degrees(np.arccos(np.clip((own * calm).sum(1), -1.0, 1.0)))
        share = (1.0 - np.clip((apart - CLOSE) / (FAR - CLOSE), 0.0, 1.0)) * np.clip(np.minimum(s.along - s.along[0], s.along[-1] - s.along) / ENDS, 0.0, 1.0)
        way = unit(own + (calm - own) * share[:, None])
        axis, cosine = np.cross(own, way)[:, None], (own * way).sum(1)[:, None, None]
        first = np.cross(axis, s.normal)
        made = unit(s.normal + first + np.cross(axis, first) / (1.0 + cosine))                         # turned as the course is: the bank and the crown stay
        turned = np.degrees(np.arccos(np.clip((made * s.normal).sum(-1), -1.0, 1.0)))
        parts = strip(track, name, made)
        writer.mesh(f"Road-{name}", [dict(p, material="W_Road_Asphalt") for p in parts])
        print(f"Road-{name}: {s.count} rows of {s.columns}, {sum(len(p['index']) for p in parts)} triangles; normals turned by {turned.mean():.3f} degrees on average, {turned.max():.2f} at most; "
              f"{100.0 * (share > 0.5).mean():.0f} % of the way on the calm course")
    lines(track, writer)
    writer.save(out)


if __name__ == "__main__":
    main()
