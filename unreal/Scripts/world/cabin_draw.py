"""Draws what cabin_lib.Picture asks for (a dial's face, a display, legends) and its slices, with Pillow outside Blender: python cabin_draw.py <job.json>.
A job's measures are millimetres from the picture's middle, x right, y up; colours "#rrggbb" as the eye sees them. ICONS is read by cabin_lib too (print as geometry)."""
import json
import math
import sys

_D = [(-0.25, 0.62), (-0.25, -0.62), (-0.55, -0.55), (-0.85, -0.25), (-0.92, 0.0), (-0.85, 0.25), (-0.55, 0.55)]


def _arc(x, y, r, a0, a1, n=14):
    return [(x + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), y + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def _wave(x0, x1, y, h, turns=1.5, n=16):
    return [(x0 + (x1 - x0) * i / n, y + h * math.sin(2 * math.pi * turns * i / n)) for i in range(n + 1)]


def _turned(p, a):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return [(c * x - s * y, s * x + c * y) for x, y in p]


# name -> [(fill | ring | line, points in a box from -1 to 1)]
ICONS = {
    "fuel": [("ring", [(-0.7, -0.9), (0.2, -0.9), (0.2, 0.9), (-0.7, 0.9)]), ("fill", [(-0.52, 0.2), (0.02, 0.2), (0.02, 0.68), (-0.52, 0.68)]), ("line", [(0.2, 0.05), (0.42, 0.05), (0.46, -0.55), (0.62, -0.7), (0.76, -0.55), (0.76, 0.35), (0.45, 0.72)])],
    "oil": [("ring", [(-0.55, -0.45), (0.3, -0.45), (0.45, 0.1), (-0.55, 0.1)]), ("line", [(0.42, -0.05), (0.95, 0.42)]), ("line", [(-0.55, -0.05), (-0.85, 0.05), (-0.95, 0.35), (-0.6, 0.3)]), ("line", [(-0.05, 0.1), (-0.05, 0.36)]), ("line", [(-0.3, 0.36), (0.2, 0.36)]), ("fill", [(0.95, -0.05), (0.86, -0.28), (0.95, -0.38), (1.04, -0.28)])],
    "temp": [("fill", _arc(0, -0.42, 0.26, 0, 360)[:-1]), ("line", [(0, -0.4), (0, 0.92)]), ("line", [(0, 0.82), (0.32, 0.82)]), ("line", [(0, 0.5), (0.32, 0.5)]), ("line", [(0, 0.18), (0.32, 0.18)]), ("line", _wave(-0.95, -0.32, -0.42, 0.08, 1)), ("line", _wave(0.32, 0.95, -0.42, 0.08, 1)), ("line", _wave(-0.95, 0.95, -0.86, 0.08, 3, 36))],
    "battery": [("ring", [(-0.9, -0.55), (0.9, -0.55), (0.9, 0.45), (-0.9, 0.45)]), ("fill", [(-0.68, 0.45), (-0.3, 0.45), (-0.3, 0.68), (-0.68, 0.68)]), ("fill", [(0.3, 0.45), (0.68, 0.45), (0.68, 0.68), (0.3, 0.68)]), ("line", [(-0.68, -0.05), (-0.28, -0.05)]), ("line", [(0.28, -0.05), (0.68, -0.05)]), ("line", [(0.48, -0.25), (0.48, 0.15)])],
    "beam": [("ring", [(-x, y) for x, y in _D][::-1])] + [("line", [(0.1 - 0.15, y), (-0.95, y)]) for y in (0.5, 0.17, -0.17, -0.5)],
    "dip": [("ring", [(-x, y) for x, y in _D][::-1])] + [("line", [(0.1 - 0.15, y), (-0.95, y - 0.28)]) for y in (0.55, 0.22, -0.11, -0.44)],
    "fog": [("ring", _D)] + [("line", [(-0.05, y), (0.95, y - 0.15)]) for y in (0.5, 0.12, -0.26)] + [("line", [(0.45, 0.72), (0.38, 0.35), (0.52, 0.02), (0.38, -0.3), (0.48, -0.68)])],
    "left": [("fill", [(-0.95, 0), (-0.05, 0.75), (-0.05, 0.32), (0.9, 0.32), (0.9, -0.32), (-0.05, -0.32), (-0.05, -0.75)])],
    "right": [("fill", [(0.95, 0), (0.05, -0.75), (0.05, -0.32), (-0.9, -0.32), (-0.9, 0.32), (0.05, 0.32), (0.05, 0.75)])],
    "up": [("fill", [(-0.8, -0.6), (0.8, -0.6), (0, 0.75)])], "down": [("fill", [(-0.8, 0.6), (0, -0.75), (0.8, 0.6)])],
    "hazard": [("ring", [(-0.95, -0.75), (0.95, -0.75), (0, 0.9)]), ("ring", [(-0.5, -0.48), (0.5, -0.48), (0, 0.4)])],
    "brake": [("ring", _arc(0, 0, 0.58, 0, 360, 32)[:-1]), ("line", _arc(0, 0, 0.92, 140, 220)), ("line", _arc(0, 0, 0.92, -40, 40)), ("line", [(0, 0.36), (0, -0.08)]), ("line", [(0, -0.26), (0, -0.36)])],
    "park": [("ring", _arc(0, 0, 0.62, 0, 360, 32)[:-1]), ("line", _arc(0, 0, 0.94, 140, 220)), ("line", _arc(0, 0, 0.94, -40, 40)), ("line", [(-0.16, -0.36), (-0.16, 0.36), (0.1, 0.36), (0.24, 0.24), (0.24, 0.08), (0.1, -0.04), (-0.16, -0.04)])],
    "fan": [("fill", _turned([(0.05, 0.1), (0.42, 0.38), (0.36, 0.86), (0.0, 0.95), (-0.18, 0.6)], a)) for a in (0, 90, 180, 270)] + [("fill", _arc(0, 0, 0.14, 0, 360)[:-1])],
    "screen": [("ring", [(-0.7, -0.6), (0.7, -0.6), (0.95, 0.55), (0.5, 0.72), (0, 0.78), (-0.5, 0.72), (-0.95, 0.55)])] + [("line", [(x, -0.9), (x + 0.07, -0.5), (x - 0.07, -0.1), (x, 0.35)]) for x in (-0.38, 0.0, 0.38)],
    "rear": [("ring", [(-0.9, -0.6), (0.9, -0.6), (0.9, 0.7), (-0.9, 0.7)])] + [("line", [(x, -0.9), (x + 0.07, -0.5), (x - 0.07, -0.1), (x, 0.4)]) for x in (-0.45, 0.0, 0.45)],
    "wiper": [("ring", [(-0.7, -0.55), (0.7, -0.55), (0.95, 0.55), (0.5, 0.72), (0, 0.78), (-0.5, 0.72), (-0.95, 0.55)]), ("line", [(0.1, -0.85), (-0.42, 0.4)])],
    "washer": [("ring", [(-0.7, -0.8), (0.7, -0.8), (0.95, 0.1), (0.5, 0.26), (0, 0.3), (-0.5, 0.26), (-0.95, 0.1)]), ("line", [(0, -0.4), (0, 0.75)]), ("line", _arc(-0.32, 0.6, 0.32, 0, 150)), ("line", _arc(0.32, 0.6, 0.32, 180, 30))],
    "horn": [("fill", [(-0.9, 0.14), (-0.1, 0.2), (0.62, 0.62), (0.75, 0.62), (0.75, -0.62), (0.62, -0.62), (-0.1, -0.2), (-0.9, -0.14)]), ("line", _arc(-0.35, -0.2, 0.28, 180, 360))],
    "lamp": [("ring", _arc(0, 0, 0.42, 0, 360, 24)[:-1])] + [("line", _turned([(0.6, 0), (0.95, 0)], a)) for a in range(0, 360, 45)],
    "belt": [("fill", _arc(0, 0.62, 0.26, 0, 360)[:-1]), ("line", [(-0.5, -0.8), (-0.42, 0.05), (-0.2, 0.22), (0.2, 0.22), (0.42, 0.05), (0.5, -0.8)]), ("line", [(-0.45, 0.3), (0.45, -0.7)])],
    "power": [("line", _arc(0, -0.05, 0.72, 120, 420, 30)), ("line", [(0, 0.1), (0, 0.9)])],
    "recirc": [("line", _arc(0, 0, 0.62, 60, 350, 26)), ("fill", [(0.92, 0.08), (0.36, 0.08), (0.64, -0.36)])],
    "snow": [("line", _turned([(-0.9, 0), (0.9, 0)], a)) for a in (90, 30, 150)] + [("line", _turned([(0.78, 0.2), (0.55, 0), (0.78, -0.2)], a)) for a in range(30, 390, 60)],
    "seat": [("line", [(-0.45, 0.9), (-0.55, 0.3), (-0.3, -0.35), (0.6, -0.35), (0.65, -0.6), (-0.4, -0.65)])],
    "lock": [("fill", [(-0.6, -0.8), (0.6, -0.8), (0.6, 0.1), (-0.6, 0.1)]), ("line", [(-0.36, 0.1), (-0.36, 0.45)] + _arc(0, 0.45, 0.36, 180, 0) + [(0.36, 0.1)])],
}

# The square figures of the 1980s' lit dials: strokes in a box 0.62 wide and 1 high.
DIGITAL = {
    "0": [[(0.10, 0), (0.52, 0), (0.62, 0.10), (0.62, 0.90), (0.52, 1), (0.10, 1), (0, 0.90), (0, 0.10), (0.10, 0)]], "1": [[(0.36, 0), (0.36, 1), (0.20, 0.86)]],
    "2": [[(0, 0.88), (0.10, 1), (0.52, 1), (0.62, 0.90), (0.62, 0.60), (0.52, 0.51), (0.10, 0.49), (0, 0.40), (0, 0), (0.62, 0)]],
    "3": [[(0, 0.90), (0.10, 1), (0.52, 1), (0.62, 0.90), (0.62, 0.60), (0.53, 0.52), (0.18, 0.52)], [(0.53, 0.52), (0.62, 0.42), (0.62, 0.10), (0.52, 0), (0.10, 0), (0, 0.10)]],
    "4": [[(0.05, 1), (0, 0.34), (0.62, 0.34)], [(0.46, 0.68), (0.46, 0)]], "5": [[(0.60, 1), (0.04, 1), (0.0, 0.54), (0.52, 0.54), (0.62, 0.44), (0.62, 0.10), (0.52, 0), (0.10, 0), (0, 0.10)]],
    "6": [[(0.58, 0.92), (0.50, 1), (0.10, 1), (0, 0.90), (0, 0.10), (0.10, 0), (0.52, 0), (0.62, 0.10), (0.62, 0.44), (0.52, 0.54), (0, 0.54)]], "7": [[(0, 1), (0.62, 1), (0.62, 0.88), (0.26, 0)]],
    "8": [[(0.10, 0), (0.52, 0), (0.62, 0.10), (0.62, 0.43), (0.53, 0.52), (0.62, 0.61), (0.62, 0.90), (0.52, 1), (0.10, 1), (0, 0.90), (0, 0.61), (0.09, 0.52), (0, 0.43), (0, 0.10), (0.10, 0)], [(0.09, 0.52), (0.53, 0.52)]],
    "9": [[(0.04, 0.08), (0.12, 0), (0.52, 0), (0.62, 0.10), (0.62, 0.90), (0.52, 1), (0.10, 1), (0, 0.90), (0, 0.56), (0.10, 0.46), (0.62, 0.46)]], "-": [[(0.08, 0.5), (0.54, 0.5)]], ".": [[(0.28, 0), (0.34, 0)]], " ": [], "/": [[(0.05, 0), (0.55, 1)]],
}


def draw(job):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    W, H = job["px"]
    S = 3 if W <= 2048 else 2
    k = W * S / job["mm"][0]
    ky = H * S / job["mm"][1]
    X, Y = lambda x: W * S / 2 + x * k, lambda y: H * S / 2 - y * ky
    im = Image.new("RGB", (W * S, H * S), job["back"])
    ro = Image.new("L", (W * S, H * S), round(job["rough"] * 255))
    d, dr = ImageDraw.Draw(im), ImageDraw.Draw(ro)
    fonts = {}

    def font(name, size):
        if name not in fonts:
            f = ImageFont.truetype(f"C:/Windows/Fonts/{name}.ttf", 1000)
            b = f.getbbox("H")
            fonts[name] = (b[3] - b[1]) / 1000
        return ImageFont.truetype(f"C:/Windows/Fonts/{name}.ttf", max(4, round(size * k / fonts[name])))

    def fill(points, item, soft=0.0):
        p = [(X(x), Y(y)) for x, y in points]
        if soft > 0:
            m = Image.new("L", im.size, 0)
            ImageDraw.Draw(m).polygon(p, fill=255)
            m = m.filter(ImageFilter.GaussianBlur(soft * k / 2))
            im.paste(Image.new("RGB", im.size, item["colour"]), (0, 0), m)
        else:
            d.polygon(p, fill=item["colour"])
        if item.get("rough") is not None:
            dr.polygon(p, fill=round(item["rough"] * 255))

    def stroke(points, width, colour, closed=False, round_=True):
        p = [(X(x), Y(y)) for x, y in points]
        p = p + p[:2] if closed else p
        w = max(1, round(width * k))
        d.line(p, fill=colour, width=w, joint="curve")
        if round_ and w > 3:
            for q in (p[0], p[-1]):
                d.ellipse([q[0] - w / 2, q[1] - w / 2, q[0] + w / 2, q[1] + w / 2], fill=colour)

    for i in job["items"]:
        kind = i["kind"]
        x, y = i.get("at", (0, 0))
        if kind == "disc":
            ring = [(x + i["r"] * math.cos(a * math.pi / 180), y + i["r"] * math.sin(a * math.pi / 180)) for a in range(0, 360, 2)]
            fill(ring, i)
            if i.get("rim"):
                stroke(ring, i["rim_w"], i["rim"], True)
        elif kind == "shape":
            fill(i["points"], i, i.get("soft", 0))
        elif kind == "line":
            stroke(i["points"], i["width"], i["colour"], i.get("closed"))
        elif kind == "arc":
            n = max(8, int(abs(i["a1"] - i["a0"]) / 1.0))
            a = [math.radians(i["a0"] + (i["a1"] - i["a0"]) * j / n) for j in range(n + 1)]
            out, inn = i["r"] + i["width"] / 2, i["r"] - i["width"] / 2
            fill([(x + out * math.sin(t), y + out * math.cos(t)) for t in a] + [(x + inn * math.sin(t), y + inn * math.cos(t)) for t in a[::-1]], i)
        elif kind == "ticks":
            for t in i["angles"]:
                c, s = math.cos(math.radians(t)), math.sin(math.radians(t))
                w1, w0 = i["width"] / 2, i["width"] / 2 * i.get("taper", 1.0)
                fill([(x + r * s + w * c, y + r * c - w * s) for r, w in ((i["r0"], w0), (i["r1"], w1), (i["r1"], -w1), (i["r0"], -w0))], i)
        elif kind == "words":
            size, squeeze, turn = i["size"], i.get("squeeze", 1.0), i.get("turn", 0.0)
            if i["font"] == "digital" and all(ch in DIGITAL for ch in i["text"]):
                step = size * (0.62 + 0.26) * squeeze + i.get("spacing", 0.0)
                x0 = -(len(i["text"]) * step - size * 0.26 * squeeze) / 2
                for n, ch in enumerate(i["text"]):
                    for line in DIGITAL[ch]:
                        p = [(x0 + n * step + a * size * squeeze, (b - 0.5) * size) for a, b in line]
                        p = _turned(p, -turn)
                        stroke([(x + a, y + b) for a, b in p], size * 0.125, i["colour"])
                continue
            f = font("bahnschrift" if i["font"] in ("digital", "stroke") else i["font"], size)
            gap = i.get("spacing", 0.0) * k
            wide = [f.getlength(ch) for ch in i["text"]] if gap else [f.getlength(i["text"])]
            w = math.ceil(sum(wide) + gap * (len(wide) - 1)) + 8
            h = f.getbbox("H")
            top, cap = h[1], h[3] - h[1]
            m = Image.new("L", (w, round(cap * 2.4)), 0)
            md, at = ImageDraw.Draw(m), 4.0
            for ch, wi in zip(i["text"] if gap else [i["text"]], wide):
                md.text((at, cap * 0.7 - top), ch, fill=255, font=f)
                at += wi + gap
            if squeeze != 1.0:
                m = m.resize((max(1, round(w * squeeze)), m.height), Image.LANCZOS)
            if turn:
                m = m.rotate(-turn, Image.BICUBIC, expand=True)
            else:
                pass
            im.paste(Image.new("RGB", m.size, i["colour"]), (round(X(x) - m.width / 2), round(Y(y) - m.height / 2)), m)
        elif kind == "icon":
            s = i["size"] / 2
            for how, pts in ICONS[i["name"]]:
                p = [(x + a * s, y + b * s) for a, b in _turned(pts, -i.get("turn", 0.0))]
                if how == "fill":
                    fill(p, i)
                else:
                    stroke(p, i["width"], i["colour"], how == "ring")
    im, ro = im.resize((W, H), Image.LANCZOS), ro.resize((W, H), Image.LANCZOS)
    rng = np.random.default_rng(4)
    a = np.asarray(im, np.float32)
    if job.get("grain"):
        g = np.asarray(Image.fromarray((rng.normal(0, 1, (H, W)) * 40 + 128).clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.1)), np.float32) - 128
        a = a * (1 + g[..., None] / 40 * job["grain"])
    Image.fromarray(a.clip(0, 255).astype(np.uint8)).save(job["out"] + "_BC.jpg", quality=95, subsampling=0)
    r = np.asarray(ro, np.float32) + rng.normal(0, 1.5, (H, W))
    Image.fromarray(np.stack([np.full((H, W), 255.0), r, np.zeros((H, W))], -1).clip(0, 255).astype(np.uint8)).save(job["out"] + "_ORM.jpg", quality=94, subsampling=0)
    print("drawn", job["out"], W, H)


def plot(job):
    from PIL import Image, ImageDraw, ImageFont
    (x0, y0), (x1, y1) = job["low"], job["high"]
    k = min(1700 / (x1 - x0), 1100 / (y1 - y0))
    W, H = round((x1 - x0) * k), round((y1 - y0) * k)
    im = Image.new("RGB", (W, H), "#ffffff")
    d, f = ImageDraw.Draw(im), ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 15)
    X, Y = lambda x: (x - x0) * k, lambda y: H - (y - y0) * k
    for axis, lo, hi in ((0, x0, x1), (1, y0, y1)):
        for i in range(math.ceil(lo / 0.05), math.floor(hi / 0.05) + 1):
            v, colour = i * 0.05, "#c8c8c8" if i % 2 == 0 else "#ececec"
            d.line([(X(v), 0), (X(v), H)] if axis == 0 else [(0, Y(v)), (W, Y(v))], fill=colour)
            if i % 2 == 0:
                d.text((X(v) + 2, H - 18) if axis == 0 else (2, Y(v) - 17), f"{v:.1f}", fill="#606060", font=f)
    for colour, lines in job["layers"]:
        for (ax, ay), (bx, by) in lines:
            d.line([(X(ax), Y(ay)), (X(bx), Y(by))], fill=colour, width=2 if colour != "#000000" else 3)
    for x, y, words in job["marks"]:
        d.ellipse([X(x) - 5, Y(y) - 5, X(x) + 5, Y(y) + 5], fill="#009000")
        d.text((X(x) + 7, Y(y) - 8), words, fill="#006000", font=f)
    d.text((60, 4), job["title"], fill="#000000", font=f)
    im.save(job["out"])
    print("slice:", job["out"])


if __name__ == "__main__":
    said = json.load(open(sys.argv[1], encoding="utf-8"))
    plot(said) if said.get("plot") else draw(said)
