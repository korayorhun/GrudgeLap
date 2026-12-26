"""The fork behind the start and the merge before the finish as one paved surface, and the joints between one path and the next without a step.

    from road_fork import Track
    track = Track(<Import/track.glb>, <Import/World/Terrain/heights.npz>)

The simulation has a path for each branch, and the car follows one of them. Over the first forty metres the two lie on the same ground, but not at the same height: they go
down the hill at different rates, and where their edges part one is half a metre over the other. Drawn as they are, one strip's edge stood across the other like a kerb, its
crumbled, gravelled rim in the middle of the road. Here the branches share one height, H = t h(Speed) + (1 - t) h(Stunt), where t goes from 1 to 0 across the line that is
equally far inside both (the seam): each lane keeps the simulation's height, for the wheels stand on it, and the difference is taken up along the seam. Each branch is cut off
at the seam; where the edges have parted, the pavement goes on to the seam until the gap is a stride wide and ends in a nose, and the gravel fills the rest.

Speed lies left of Stunt at both places. x: metres right of a branch's own middle; s: metres along it; e: metres from the end the branches share; gap: from edge to edge.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from road_edge import COLUMNS, STRIP, UNDER, reader

HALF = 5.5                        # metres, half the asphalt's width
BLEND = 6.0                       # the seam's reach: H is a branch's own where the point lies this much deeper in it than in the other (metres, both edges' distances apart)
NOSE = (1.2, 2.6)                 # gap, metres: the pavement is whole up to the first and back at its own edge from the second on
PLAIN = 3.0                       # gap from which the edge crumbles into gravel again
APART = (3.0, 5.0, 9.0)           # gap: up to the first the gravel meets the other branch's at the seam, from the second on its outer edge lies on the ground, at the last it is the export's again
RIM = 4.42                        # the maps show the lanes' mat up to here, outside it the old shoulder and its broken rim; beside the seam they are mirrored here instead
CELLS = 32                        # across a branch near the junction: two to one of the export's, so that the last row meets its neighbour's
REACH = 75.0                      # metres from the shared end that are looked at
JOINT = 2.0                       # metres over which a joint's step is taken up on either side
DROP = 0.07                       # the gravel's outer edge under the road
CLEAR = 0.03                      # metres the pavement keeps over the ground
LINE, LIFT = (4.10, 4.25), 0.012  # the white line's place and its height over the asphalt (road_shaders.py PAINT_HLSL, road_maps.py LINE)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def even(values, sigma):
    """Smoothed along the rows; at the ends the values go on in a straight line."""
    reach = int(np.ceil(3.0 * sigma))
    k = np.arange(reach, 0, -1)
    first = values[0] - k * (values[reach] - values[0]) / reach
    last = values[-1] + k[::-1] * (values[-1] - values[-1 - reach]) / reach
    weight = np.exp(-0.5 * (np.arange(-reach, reach + 1) / sigma) ** 2)
    return np.convolve(np.concatenate([first, values, last]), weight / weight.sum(), "valid")


class Strip:
    """A path's asphalt as the export has it: rows across the road, half a metre apart, of seventeen points."""

    def __init__(self, name, points, along, normal):
        self.name, self.points, self.along, self.normal = name, points, along, normal
        self.count, self.columns = points.shape[:2]
        plan = points[:, :, [0, 2]]
        self.middle = plan[:, self.columns // 2]
        self.side = unit(plan[:, -1] - plan[:, 0])
        self.ahead = unit(np.gradient(self.middle, axis=0))
        self.step = float(np.median(np.diff(along)))
        self.level = even(points[:, :, 1].mean(1), 3.0 / self.step)                         # without the wear's dents
        self.tilt = even((points[:, -1, 1] - points[:, 0, 1]) / (2.0 * HALF), 3.0 / self.step)

    def place(self, q, rows):
        """x and the (fractional) row of points in plan, looked for among the given run of rows."""
        near = rows[np.argmin(((q[:, None] - self.middle[rows][None]) ** 2).sum(-1), 1)]
        row = np.clip(near + ((q - self.middle[near]) * self.ahead[near]).sum(1) / self.step, rows[0], rows[-1])
        return ((q - self.at(self.middle, row)) * unit(self.at(self.side, row))).sum(1), row

    def at(self, values, row):
        low = np.clip(np.floor(row).astype(int), 0, self.count - 2)
        f = (row - low).reshape(-1, *[1] * (values.ndim - 1))
        return values[low] * (1.0 - f) + values[low + 1] * f

    def plane(self, x, row):
        return self.at(self.level, row) + self.at(self.tilt, row) * x

    def across(self, values, x, row):
        """Values of the grid's points at x of whole rows; beyond the edges the last cell's are held."""
        c = np.clip((x / (2.0 * HALF) + 0.5) * (self.columns - 1), 0.0, self.columns - 1.0)
        low = np.minimum(c.astype(int), self.columns - 2)
        f = (c - low).reshape(-1, *[1] * (values.ndim - 2))
        return values[row, low] * (1.0 - f) + values[row, low + 1] * f

    def worn(self, x, row):
        """The height the wheels stand on, dents and all; beyond the edge the road's plane goes on."""
        low = np.clip(np.floor(row).astype(int), 0, self.count - 2)
        f = row - low
        y = self.points[:, :, 1]
        own = self.across(y, x, low) * (1.0 - f) + self.across(y, x, low + 1) * f
        return own + self.at(self.tilt, row) * (x - np.clip(x, -HALF, HALF))


class Junction:
    """The branches' shared end: at the paths' start (the fork) or at their end (the merge)."""

    def __init__(self, left, right, at_start, ground):
        self.strips, self.at_start, self.ground = {-1: left, 1: right}, at_start, ground
        self.rows = {}
        for side, s in self.strips.items():
            e = self.away(side, np.arange(s.count))
            self.rows[side] = np.nonzero(e < REACH)[0]
        self.gap, self.verge = {}, {}
        for side, s in self.strips.items():
            order = self.rows[side] if at_start else self.rows[side][::-1]
            gap = -side * self.depth(self.plan(side, np.full(len(order), -side * HALF), order))         # at its own inner edge a branch is 0 deep, the other minus the gap
            assert gap.max() > APART[2], "the branches do not part within REACH"
            # An odd number of rows, half a metre apart: the export's gravel and lines go in steps of a metre, and the first of theirs begins where the last of these ends.
            self.rows[side] = np.sort(order[:(int(np.argmax(gap > BLEND)) + 1) // 2 * 2 + 1])
            self.verge[side] = np.sort(order[:(int(np.argmax(gap > APART[2])) + 1) // 2 * 2 + 1])
        self.gap = {side: self.gaps(side, rows) for side, rows in self.rows.items()}

    def gaps(self, side, rows):
        """From a branch's inner edge to the other's, metres; negative while the two overlap."""
        return -side * self.depth(self.plan(side, np.full(len(rows), -side * HALF), rows))

    def away(self, side, rows):
        s = self.strips[side]
        return s.along[rows] - s.along[0] if self.at_start else s.along[-1] - s.along[rows]

    def plan(self, side, x, rows):
        """Points in plan at x of whole rows: on the export's own points as far as they go."""
        s = self.strips[side]
        return s.across(s.points[:, :, [0, 2]], x, rows) + s.side[rows] * (x - np.clip(x, -HALF, HALF))[:, None]

    def depth(self, q):
        """How much deeper in the left branch than in the right one: -(x left + x right). 0 is the seam."""
        return -sum(self.strips[side].place(q, self.search(side))[0] for side in (-1, 1))

    def search(self, side):
        s = self.strips[side]
        count = int(REACH / s.step) + 40
        return np.arange(min(count, s.count)) if self.at_start else np.arange(max(s.count - count, 0), s.count)

    def lift(self, side, q, x=None, row=None, height="worn"):
        """What the drawn road has over the simulation's own branch at points in plan (metres)."""
        own, other = self.strips[side], self.strips[-side]
        if x is None:
            x, row = own.place(q, self.search(side))
        there = other.place(q, self.search(-side))
        share = smooth(0.5 + side * (x + there[0]) / (2.0 * BLEND))                         # 1 deep in this branch, a half on the seam
        mine = getattr(own, height)(x, row)
        made = mine + (1.0 - share) * (getattr(other, height)(*there) - mine)
        if height == "worn" and self.ground is not None:
            made = made + np.maximum(self.ground(q) + CLEAR - made, 0.0) * smooth(4.0 * (1.0 - share))
        return made - mine

    def normal(self, side, q, own):
        """The branch's own normals, leaning as the lift does."""
        d = 0.4
        slope = [(self.lift(side, q + np.eye(2)[k] * d, height="plane") - self.lift(side, q - np.eye(2)[k] * d, height="plane")) / (2.0 * d) for k in (0, 1)]
        return unit(own / np.maximum(own[:, 1:2], 1e-6) - np.stack([slope[0], np.zeros(len(q)), slope[1]], 1))

    def seam(self, side, rows):
        """How far from the branch's middle the seam lies in the given rows, found by halving."""
        low, high = np.full(len(rows), -1.0), np.full(len(rows), 12.0)                      # metres towards the other branch
        for _ in range(26):
            x = 0.5 * (low + high)
            inside = -side * self.depth(self.plan(side, -side * x, rows)) > 0.0
            low, high = np.where(inside, x, low), np.where(inside, high, x)
        return 0.5 * (low + high)

    def pavement(self, side, normal):
        """The branch's asphalt near the junction: rows, x, points, normals and the maps' coordinate across, on a grid of CELLS + 1 columns from the outer edge inwards."""
        s, rows, gap = self.strips[side], self.rows[side], self.gap[side]
        seam = self.seam(side, rows)
        back = smooth((gap - NOSE[0]) / (NOSE[1] - NOSE[0]))
        end = np.where(gap < NOSE[1], seam + (HALF - seam) * back, HALF)
        cut = back <= 0.0
        reach = end + 0.03 * cut                                                            # a finger past the seam, and lower there: no crack of light between the two
        t = np.arange(CELLS + 1) / CELLS
        inwards = -HALF + (reach[:, None] + HALF) * t                                       # metres towards the other branch
        x = (-side * inwards).reshape(-1)
        row = np.repeat(rows, CELLS + 1)
        q = self.plan(side, x, row)
        y = s.worn(x, row.astype(float)) + self.lift(side, q, x, row.astype(float))
        y -= 0.004 * (np.repeat(cut, CELLS + 1) & np.tile(t == 1.0, len(rows)))
        plain = np.repeat(smooth((gap - NOSE[0]) / (PLAIN - NOSE[0])), CELLS + 1)
        deep = inwards.reshape(-1)
        shown = np.where(deep > RIM, (RIM - (deep - RIM)) * (1.0 - plain) + deep * plain, deep)
        own = s.across(normal, x, row)
        return dict(rows=rows, x=x, row=row, points=np.stack([q[:, 0], y, q[:, 1]], 1), normal=self.normal(side, q, own), u=-side * shown / (2.0 * HALF) + 0.5, end=end)

    def gravel(self, side):
        """The strip between the branches: from the asphalt's edge to the seam at most, and where they are further apart down to the ground. A grid of rows by COLUMNS."""
        s, rows = self.strips[side], self.verge[side]
        gap = self.gaps(side, rows)
        rows, gap = rows[gap > NOSE[0] - 0.5], gap[gap > NOSE[0] - 0.5]
        n = len(COLUMNS)
        width = np.clip(self.seam(side, rows) - HALF, 0.05, STRIP)
        paved = np.where(gap < NOSE[1], width * (1.0 - smooth((gap - NOSE[0]) / (NOSE[1] - NOSE[0]))), 0.0)
        out = np.where(COLUMNS > 0.0, COLUMNS * (width / STRIP)[:, None], COLUMNS[None])
        x, row, d = (-side * (HALF + out)).reshape(-1), np.repeat(rows, n), out.reshape(-1)
        q = self.plan(side, x, row)
        plain = (s.worn(x, row.astype(float)) - DROP * np.maximum(d, 0.0) / STRIP).reshape(-1, n)
        y = plain + self.lift(side, q, x, row.astype(float)).reshape(-1, n)
        if self.ground is not None:
            ground = self.ground(q).reshape(-1, n)
            down = y[:, 1:2] + (ground[:, -1:] + 0.01 - y[:, 1:2]) * np.clip(out / width[:, None], 0.0, 1.0)
            y = y + (down - y) * smooth((gap - APART[0]) / (APART[1] - APART[0]))[:, None]
            y = np.maximum(y, ground + 0.5 * CLEAR * (out < width[:, None]))
        # The next strip begins at the export's heights: whatever the last rows still differ from them stands open as a slit one looks through.
        y = plain + (y - plain) * smooth((APART[2] - 0.5 - gap) / 2.0)[:, None]
        y = y.reshape(-1) - UNDER * ((d < 0.0) | (d < np.repeat(paved, n) + 0.12 * np.repeat(paved > 0.0, n)))
        points = np.stack([q[:, 0], y, q[:, 1]], 1)
        # What is no longer a plane has its own normals; the last rows lean over to the export's.
        g = points.reshape(-1, n, 3)
        face = unit(np.cross(np.gradient(g, axis=0), np.gradient(g, axis=1)))
        face = np.where(face[..., 1:2] < 0.0, -face, face)
        own = s.across(s.normal, x, row).reshape(-1, n, 3)
        away = smooth((APART[2] - gap) / 2.0)[:, None, None]
        return dict(rows=rows, points=points, normal=unit(own + (face - own) * away).reshape(-1, 3), u=d / STRIP, along=s.along[row], out=out, paved=paved)

    def seat(self, q):
        """The height of the gravel between the branches at points in plan; nan where there is none, and minus infinity on the nose of the pavement."""
        found = np.full(len(q), np.nan)
        for side, s in self.strips.items():
            g = self.gravel(side)
            y = g["points"][:, 1].reshape(-1, len(COLUMNS))
            x, row = s.place(q, self.search(side))
            d = -side * x - HALF
            for k in np.nonzero((row >= g["rows"][0]) & (row < g["rows"][-1]) & (d > -0.1) & (d < STRIP))[0]:
                i = int(row[k] - g["rows"][0])
                f = row[k] - g["rows"][0] - i
                if d[k] < g["out"][i, -1]:
                    found[k] = -np.inf if d[k] < g["paved"][i] + 0.05 else np.interp(d[k], g["out"][i], y[i]) * (1.0 - f) + np.interp(d[k], g["out"][i + 1], y[i + 1]) * f
        return found

    def line(self, side):
        """The white line along the inner edge, from the point where it meets the other branch's."""
        s, rows = self.strips[side], self.rows[side]
        seam = self.seam(side, rows)
        keep = seam > LINE[0] + 0.01
        rows, seam = rows[keep], seam[keep]
        far = np.minimum(LINE[1], seam)
        x, row = (-side * np.stack([np.full(len(rows), LINE[0]), far], 1)).reshape(-1), np.repeat(rows, 2)
        q = self.plan(side, x, row)
        y = s.worn(x, row.astype(float)) + self.lift(side, q, x, row.astype(float)) + LIFT
        u = np.stack([np.zeros(len(rows)), (far - LINE[0]) / (LINE[1] - LINE[0])], 1).reshape(-1)
        return dict(rows=rows, points=np.stack([q[:, 0], y, q[:, 1]], 1), normal=self.normal(side, q, s.across(s.normal, x, row)), u=u, along=s.along[row])

    def missing(self, side):
        """The first metre of the right branch's outer gravel, which the export leaves out at the fork (it takes the branches' common first frame for a shared stretch), or None."""
        if not (self.at_start and side == 1):
            return None
        s, rows, n = self.strips[side], np.arange(3), len(COLUMNS)
        x, row, d = np.tile(HALF + COLUMNS, 3), np.repeat(rows, n), np.tile(COLUMNS, 3)
        q = self.plan(side, x, row)
        y = s.worn(x, row.astype(float)) - DROP * np.maximum(d, 0.0) / STRIP - UNDER * (d < 0.0)
        return dict(rows=rows, points=np.stack([q[:, 0], y, q[:, 1]], 1), normal=s.across(s.normal, x, row), u=d / STRIP, along=s.along[row])

    def missing_line(self, side):
        """The white line on it."""
        if not (self.at_start and side == 1):
            return None
        s, rows = self.strips[side], np.arange(3)
        x, row = np.tile(np.array(LINE), 3), np.repeat(rows, 2)
        q = self.plan(side, x, row)
        return dict(rows=rows, points=np.stack([q[:, 0], s.worn(x, row.astype(float)) + LIFT, q[:, 1]], 1), normal=s.across(s.normal, x, row), u=np.tile([0.0, 1.0], 3), along=s.along[row])

    def within(self, side, along, rows=None):
        """Which distances along the branch lie in the rows made again (the pavement's, or the given ones)."""
        s, rows = self.strips[side], self.rows[side] if rows is None else rows
        return (along >= s.along[rows[0]] - 1e-3) & (along <= s.along[rows[-1]] + 1e-3)


class Track:
    """The export's asphalt strips, the two junctions, and the steps at the paths' joints."""

    def __init__(self, source, terrain=None):
        self.doc, self.accessor = reader(source)
        self.strips = {}
        for node in self.doc["nodes"]:
            if node.get("name", "").startswith("Road-") and "mesh" in node:
                have = self.doc["meshes"][node["mesh"]]["primitives"][0]["attributes"]
                p, n, uv = (self.accessor(have[k]).astype(np.float64) for k in ("POSITION", "NORMAL", "TEXCOORD_0"))
                columns = int(np.argmax(np.diff(uv[:, 0]) < 0.0)) + 1
                name = node["name"][5:]
                self.strips[name] = Strip(name, p.reshape(-1, columns, 3), uv[:, 1].reshape(-1, columns)[:, 0], unit(n).reshape(-1, columns, 3))
                primitive = self.doc["meshes"][node["mesh"]]["primitives"][0]
                self.strips[name].export = dict(tangent=self.accessor(have["TANGENT"]).astype(np.float64), uv0=uv, colour=self.accessor(have["COLOR_0"]).astype(np.float64),
                                                index=self.accessor(primitive["indices"]).astype(np.int64).reshape(-1, 3))
        ground = None
        if terrain and os.path.exists(terrain):
            from scipy import ndimage as ndi
            drawn = np.load(terrain)["drawn"]
            half = (drawn.shape[0] - 1) // 2

            def ground(q):
                return ndi.map_coordinates(drawn, [q[:, 1] + half, q[:, 0] + half], order=1, mode="nearest")
        speed, stunt = self.strips["Speed"], self.strips["Stunt"]
        self.junctions = [Junction(speed, stunt, True, ground), Junction(speed, stunt, False, ground)]
        self.steps = self.joints()

    def side(self, name):
        return {"Speed": -1, "Stunt": 1}.get(name)

    def lift(self, name, q, along):
        """What the drawn road has over the simulation's at points in plan of a path (metres): the junctions' and the joints' share."""
        s, side = self.strips[name], self.side(name)
        total = np.zeros(len(q))
        if side is not None:
            for j in self.junctions:
                here = j.within(side, along)
                if here.any():
                    total[here] += j.lift(side, q[here])
        return total + self.step(name, q, along)

    def step(self, name, q, along):
        """The joints' share: half of the step to the neighbouring path, taken up within JOINT metres."""
        s = self.strips[name]
        total = np.zeros(len(q))
        for at_start, row, columns, step in self.steps[name]:
            e = along - s.along[0] if at_start else s.along[-1] - along
            here = e < JOINT
            if here.any():
                x = ((q[here] - s.middle[row]) * s.side[row]).sum(1)
                total[here] += np.interp(x, columns, step) * smooth(1.0 - e[here] / JOINT)
        return total

    def joints(self):
        """For every path's end: the half step to what the next path draws there, by x."""
        x = np.linspace(-HALF, HALF, 45)
        ends = {}
        for name, s in self.strips.items():
            for at_start in (True, False):
                row = 0 if at_start else s.count - 1
                q = s.middle[row] + s.side[row] * x[:, None]
                y = s.worn(x, np.full(len(x), float(row)))
                side = self.side(name)
                if side is not None:
                    y = y + self.junctions[0 if at_start else 1].lift(side, q)
                ends[name, at_start] = row, y
        left = x < 0.0
        fork = np.where(left, ends["Speed", True][1], ends["Stunt", True][1])
        merge = np.where(left, ends["Speed", False][1], ends["Stunt", False][1])
        meet = {("Common", False): fork, ("Speed", True): ends["Common", False][1], ("Stunt", True): ends["Common", False][1], ("Speed", False): ends["Final", True][1],
                ("Stunt", False): ends["Final", True][1], ("Final", True): merge, ("Final", False): ends["Common", True][1], ("Common", True): ends["Final", False][1]}
        steps = {name: [] for name in self.strips}
        for (name, at_start), other in meet.items():
            row, y = ends[name, at_start]
            steps[name].append((at_start, row, x, 0.5 * (other - y)))
        return steps


def grid(rows, columns, up):
    """Triangles of a grid of rows by columns, wound so that they face up. up: the grid's points."""
    a = (np.arange(rows - 1)[:, None] * columns + np.arange(columns - 1)[None]).reshape(-1)
    faces = np.concatenate([np.stack([a, a + columns, a + columns + 1], 1), np.stack([a, a + columns + 1, a + 1], 1)])
    turn = np.cross(up[faces[:, 1]] - up[faces[:, 0]], up[faces[:, 2]] - up[faces[:, 0]])
    faces = faces[np.linalg.norm(turn, axis=1) > 1e-9]
    turn = turn[np.linalg.norm(turn, axis=1) > 1e-9]
    return np.where((turn[:, 1] < 0.0)[:, None], faces[:, ::-1], faces)


def tangents(normal, ahead):
    """glTF tangents along the road's direction."""
    t = unit(ahead - normal * (ahead * normal).sum(1, keepdims=True))
    return np.concatenate([t, np.ones((len(t), 1))], 1)


if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "Import")
    track = Track(os.path.join(here, "track.glb"), os.path.join(here, "World", "Terrain", "heights.npz"))
    for j, where in zip(track.junctions, ("fork", "merge")):
        for side, name in ((-1, "Speed"), (1, "Stunt")):
            rows = j.rows[side]
            seam = j.seam(side, rows)
            print(f"{where}, {name}: {len(rows)} rows made again, the gap from {j.gap[side].min():.1f} to {j.gap[side].max():.1f} m, the seam at {seam.min():.2f} to {seam.max():.2f} m from the middle")
            for x in (-4.0, -2.75, -1.0, 0.0, 1.0, 2.75, 4.0, HALF):
                lift = j.lift(side, j.plan(side, np.full(len(rows), x), rows), np.full(len(rows), x), rows.astype(float))
                on = -side * x < seam
                if on.any():
                    print(f"   at x {x:+.2f}: the drawn road {1000 * lift[on].min():+.0f} to {1000 * lift[on].max():+.0f} mm over the simulation's")
    for name, steps in track.steps.items():
        for at_start, row, x, step in steps:
            print(f"joint at {name}'s {'start' if at_start else 'end'}: {1000 * np.abs(step).max():.0f} mm at most taken up on this side")
