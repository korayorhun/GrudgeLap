"""The sign-writing on the truck and the bus as a sheet of pictures: python heavy_letters.py <signs_<key>.json>. heavy_lib.Vehicle.finish writes that file and calls this (it needs Pillow, which
Blender's Python has not); heavy.py's paint draws the lines on the vehicle.

Every line stands in the file with its words, the height of its capitals (m), how much wider than drawn it is (stretch) and its place on the vehicle. Added here: the sheet's name (with a mark of
what is on it, so that a changed one is imported anew), and for every line its cell in the sheet and half its size (cm). The picture says how much of a texel the stroke covers.

Overpass (SIL Open Font License, Import/World/Steel/_src/font) at a sign's weight."""
import glob
import hashlib
import json
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

FONT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "Import", "World", "Steel", "_src", "font", "Overpass[wght].ttf")
WEIGHT, WIDE = 780, 2048
DENSITY = 640.0            # texels a metre: a picture 1080 high has 390 of them from three metres; a line too long for the sheet gets fewer
FINE = 4                   # drawn so many times finer
EDGE, GAP = 8, 24          # texels round a line inside its cell, and between the cells: the smaller pictures of the sheet must not mix them


def font_of(em):
    font = ImageFont.truetype(FONT, em)
    font.set_variation_by_axes([WEIGHT])
    _, top, _, foot = font.getbbox("H", anchor="ls")
    return font, foot - top


def drawn(words, size, stretch):
    """(picture, texels a metre)"""
    capital = font_of(1000)[1] / 1000.0
    density = DENSITY
    while True:
        font, high = font_of(round(size * density * FINE / capital))
        density = high / (size * FINE)                                          # the font comes in whole sizes
        left, _, right, _ = font.getbbox(words, anchor="ls")
        wide = (right - left) * stretch / FINE + 2 * EDGE
        if wide <= WIDE - 2 * GAP:
            break
        density *= 0.995 * (WIDE - 2 * GAP - 2 * EDGE) / (wide - 2 * EDGE)
    w, h = math.ceil(wide), math.ceil(high / FINE) + 2 * EDGE
    fine = Image.new("L", (round(w * FINE / stretch), h * FINE), 0)
    ImageDraw.Draw(fine).text((fine.width / 2 - (left + right) / 2, (fine.height + high) / 2), words, font=font, fill=255, anchor="ls")
    return fine.resize((w, h), Image.BOX), density


def sheet(path):
    with open(path, encoding="utf-8") as f:
        made = json.load(f)
    pictures = [drawn(s["words"], s["size"], s["stretch"]) for s in made["signs"]]
    x, y, row, places = GAP, GAP, 0, {}
    for i in sorted(range(len(pictures)), key=lambda i: (-pictures[i][0].height, -pictures[i][0].width)):
        w, h = pictures[i][0].size
        if x + w + GAP > WIDE:
            x, y, row = GAP, y + row + GAP, 0
        places[i], x, row = (x, y), x + w + GAP, max(row, h)
    high = 2 ** math.ceil(math.log2(y + row + GAP))
    whole = Image.new("L", (WIDE, high), 0)
    for i, (picture, density) in enumerate(pictures):
        whole.paste(picture, places[i])
        made["signs"][i]["cell"] = [places[i][0] / WIDE, places[i][1] / high, picture.width / WIDE, picture.height / high]
        made["signs"][i]["half"] = [50.0 * picture.width / density, 50.0 * picture.height / density]
    stem = os.path.splitext(path)[0]
    for old in glob.glob(glob.escape(stem) + "_*.png"):
        os.remove(old)
    made["sheet"] = f"{os.path.basename(stem)}_{hashlib.sha1(whole.tobytes()).hexdigest()[:8]}"
    whole.convert("RGB").save(os.path.join(os.path.dirname(path), made["sheet"] + ".png"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(made, f, indent=1)
    print(f"{made['sheet']}.png {WIDE} x {high}: {len(pictures)} line(s), {min(d for _, d in pictures):.0f} to {max(d for _, d in pictures):.0f} texels a metre")


if __name__ == "__main__":
    sheet(sys.argv[1])
