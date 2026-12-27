"""The Teton range as photographs show it from the valley: free photographs laid on the land, freed of their air and light and joined to one picture; and June's snow, learnt from them.

Usage: python range_photo.py fetch [photo ...]    _src/photos/<photo>.jpg: ten photographs from Wikimedia Commons, 96 MB (python -I for this one)
       python range_photo.py pose photo ...       prints the photographs' cameras, found again from the numbers in PHOTOS (they are the result of this)
       python range_photo.py lay [photo ...]      work/photos/<photo>.npz: what each shows of the land the circuit's middle sees, two minutes a photograph
       python range_photo.py join                 Import/World/Range/range_valley.png (8192 x 1024) and work/june.npz, a quarter of an hour
Order: after range_mesh.py canopy (drawn4.npy) and range_colour.py near far; before range_mesh.py mesh, which takes the snow from june.npz and reckons where the picture holds.

Why it is done so. The aerial pictures (range_colour.py) look down: a wall of a thousand metres is a few texels wide in them, and what they hold lay on the walls as smears. Photographs taken from
Mormon Row, where the circuit lies, have every crack, ledge, couloir and single tree at the size the driver sees it. Their cameras are known to a pixel: the peaks gave a first pose, and hundreds of
blocks of the picture, found again in a drawing of the land with the photograph's own sun, the rest and the lens's bend. What a pose leaves over (0.4 to 1 pixel) goes into a smooth field of shifts.
So every texel of a picture laid out by azimuth and by rise over run, as the circuit's middle sees it (range_lib.VALLEY), reads its colour from the photographs that see that place.
A photograph's colour is not the land's. Out go: the air's own light (it grows with the distance and is measured on the darkest woods), the camera's white (the bare rock above the woods has the
aerial picture's colour on the whole) and the light in broad (means over 50 metres and more are the aerial picture's under M_Range's numbers, for the game draws its own sun). What stays is
theirs: the detail, the hues and the snow, white and hard-edged as it is told from the rock by its brightness among what lies as far off.
June's snow belongs to the whole range, not only to the places a photograph sees. A rule learnt from half a million of its texels (height, steepness, hollows, bearing, sky, wood) says where it lies
elsewhere; on strips of the range left out of the learning it ranks 88 of 100 pairs of a white and a bare place rightly.
"""
import hashlib
import math
import os
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from range_lib import *
from range_land import N, SIDE, STEP
from plan import noise
import numba as nb
from PIL import Image
from scipy import ndimage

Image.MAX_IMAGE_PIXELS = None
LIGHT = np.array([0.2126, 0.7152, 0.0722], np.float32)
TABLE = to_linear(np.arange(256) / 255.0).astype(np.float32)
SIZE = (8192, 1024)
(A0, A1), (R0, R1), EYE = VALLEY["azimuth"], VALLEY["rise"], VALLEY["eye"]
MRAD = (math.radians(A1 - A0) * 1000.0 / SIZE[0], (R1 - R0) * 1000.0 / SIZE[1])      # a texel's width and height, thousandths of a radian
DOWNLOADS, LAID = os.path.join(SRC, "photos"), os.path.join(WORK, "photos")
COMMONS = "https://upload.wikimedia.org/wikipedia/commons/"
NPS, PAVEL = "GrandTetonNPS, public domain", "Pavel Spindler, CC BY 3.0"

# The photographs. file, size, sha: on Wikimedia Commons, bytes, the first figures of its SHA-256. sun: azimuth and height, degrees, by the clock in the file. eye (metres of the game), turn (yaw from
# the game's +x to +z, pitch, roll; radians), focal (pixels), bend (the lens's first coefficient), pixels: the camera. fringe: how much farther from the middle red and blue lie than green, at the
# middle and what comes to it with the square of the distance. rows: where the range lies, in a picture 1920 wide; front: polygons of what stands before it, in the same. trust: how much it counts;
# snow: its share of the brightness round it from which on a texel is snow; pale: how blue low snow is at least against that of the summits, for pale scree is yellower; own: how much of its hues'
# detail and of its broad hues it keeps; hue: over how many thousandths of a radian its hues are taken (a small file keeps them coarse); contrast: what its detail is multiplied by to be as strong
# as the best photograph's of the same land; away: more that stands before the range, by azimuth (degrees) and rise (at most).
PHOTOS = {
    # 22 June 2009, 11:32 and 11:40, from Mormon Row itself, no cloud: the best there is of the middle.
    "barn2009": dict(file="0/00/Grand_Teton_-_stodola_-_panoramio.jpg", size=7185291, sha="b2514ffb4de304b1", credit=PAVEL, sun=(122.0, 59.5), rows=(250, 1000), trust=1.0,
        eye=(-91.4, 2.1, -156.4), turn=(0.578659, 0.072305, 0.013916), focal=9363.6, bend=0.16073, pixels=(3786, 2549), fringe=((0.155, 0.076), (-0.063, -0.150)),
        front=[[(-5, 1290), (-5, 975), (55, 970), (200, 925), (210, 900), (260, 900), (290, 905), (450, 885), (520, 735), (608, 632), (1085, 597), (1130, 640), (1215, 730), (1275, 900),
                (1615, 1000), (1615, 1290)],
               [(1760, 1290), (1770, 935), (1810, 928), (1815, 960), (1885, 960), (1890, 930), (1925, 930), (1925, 1290)], [(580, 625), (600, 625), (600, 640), (580, 640)]]),
    "ranch2009": dict(file="0/00/Grand_Teton_-_Moulton_Ranch_-_panoramio.jpg", size=7066605, sha="819b07f349396ee2", credit=PAVEL, sun=(120.0, 58.0), rows=(280, 1000), trust=0.8,
        eye=(-4.4, -0.9, -737.8), turn=(0.501013, 0.070762, 0.038457), focal=9320.5, bend=0.21634, pixels=(3872, 2592), fringe=((0.123, 0.127), (-0.101, 0.010)),
        front=[[(-5, 1290), (-5, 965), (20, 958), (310, 900), (330, 860), (410, 850), (440, 830), (640, 655), (1065, 585), (1090, 680), (1245, 865), (1620, 1015), (1620, 1290)],
               [(1235, 880), (1250, 840), (1330, 842), (1360, 885), (1415, 890), (1420, 930), (1240, 930)], [(1805, 1290), (1805, 925), (1880, 850), (1925, 845), (1925, 1290)]],
        away=[(16.2, 18.2, 0.0245)]),
    # 14 June 2016: Mount Moran through a long lens.
    "moran2016": dict(file="3/3d/Mormon_Row_and_Moran_%2829756240316%29.jpg", size=8443390, sha="0f84eecf2ba9b522", credit=NPS, sun=(254.0, 49.0), rows=(100, 700), trust=0.9,
        eye=(-8.4, -0.1, -177.4), turn=(1.131190, 0.016232, 0.010654), focal=19773.2, bend=-0.00674, pixels=(5184, 3456), fringe=((-0.307, 0.432), (0.215, -0.329)),
        front=[[(-5, 1280), (-5, -5), (52, -5), (50, 110), (125, 120), (140, 240), (120, 300), (150, 400), (230, 470), (240, 320), (320, 320), (330, 560), (520, 552), (580, 630),
                (590, 720), (700, 780), (700, 1280)],
               [(1250, 1280), (1240, 690), (1340, 690), (1330, 1280)], [(1460, 1280), (1440, 560), (1500, 350), (1540, 260), (1640, 205), (1740, 250), (1790, 215), (1925, 360), (1925, 1280)],
               [(1084, 340), (1124, 339), (1158, 349), (1178, 359), (1213, 373), (1252, 391), (1260, 403), (1228, 413), (1188, 423), (1149, 420), (1099, 423), (1087, 388)],
               [(1284, 317), (1272, 331), (1294, 368), (1331, 398), (1334, 413), (1312, 423), (1346, 433), (1376, 429), (1395, 417), (1411, 410),
                (1441, 412), (1465, 424), (1480, 433), (1520, 300), (1312, 300)], [(610, 285), (760, 285), (760, 305), (610, 305)]], away=[(56, 72, 0.0112)]),
    # 26 August 2026 in the morning (its camera's clock ran twelve hours wrong): 11,346 pixels, no snow, a low sun behind it. For the woods alone, tree by tree, where barns hide them in the others.
    "august2026": dict(file="e/e0/John_%26_Bartha_Moulton_Barn_%2855548521529%29.jpg", size=57170402, sha="2365bd5a0667cbca", credit=NPS, sun=(86.7, 11.5), rows=(270, 650), trust=0.7, start=400.0,
        eye=(29.2, -7.2, -29.3), turn=(0.637113, 0.010025, -0.010781), focal=14421.9, bend=-0.16297, pixels=(11346, 7564), fringe=((0.026, -0.049), (-0.184, 0.225)),
        low=True, snow=(9.0, 10.0), own=(0.3, 0.0), contrast=1.7, away=[(14, 17.7, 0.027), (46.5, 59, 0.0225), (54.3, 72, 0.17)],
        front=[[(-5, 1000), (-5, 630), (105, 630), (122, 670), (180, 660), (180, 590), (205, 572), (265, 572), (270, 622), (435, 598), (440, 588), (478, 498), (520, 452), (530, 446),
                (812, 406), (905, 488), (937, 594), (1142, 650), (1142, 1000)],
               [(1160, 1000), (1160, 688), (1190, 688), (1222, 668), (1248, 608), (1270, 610), (1275, 628), (1306, 638), (1306, 613), (1348, 610), (1355, 603), (1420, 603), (1425, 596),
                (1520, 598), (1530, 648), (1558, 648),
                (1560, 622), (1592, 622), (1662, 628), (1664, 606), (1745, 603), (1746, 650), (1778, 640), (1778, 558), (1872, 556), (1925, 648), (1925, 1000)]]),
    # 7 July 2019, from Blacktail Butte, three kilometres aside: what the barns of 2009 hide.
    "butte2019a": dict(file="d/df/Teton_Range_from_Blacktail_Butte_%2848876975761%29.jpg", size=4557833, sha="f1c0be03211b34c1", credit=NPS, sun=(111.8, 51.9), rows=(95, 640), trust=0.55,
        eye=(2084.3, 186.3, -2222.4), turn=(0.806515, 0.006341, -0.001308), focal=14241.9, bend=-0.08894, pixels=(7073, 4718), fringe=((-0.015, -0.007), (0.002, -0.010)),
        front=[[(0, 640), (0, 590), (30, 520), (60, 640)], [(235, 640), (240, 570), (300, 440), (360, 560), (370, 640)],
               [(1070, 640), (1090, 600), (1170, 540), (1220, 560), (1290, 480), (1400, 470), (1470, 410), (1520, 440), (1600, 460), (1660, 350), (1720, 380), (1810, 220), (1880, 300),
                (1920, 330), (1920, 640)]]),
    "butte2019b": dict(file="5/55/Teton_Range_from_Blacktail_Butte_%2848876439248%29.jpg", size=4144647, sha="f323ac1d044245e2", credit=NPS, sun=(111.5, 51.5), rows=(540, 1600), trust=0.5,
        eye=(2051.4, 187.4, -2245.6), turn=(0.833084, -0.023359, -0.028130), focal=13434.9, bend=-0.02549, pixels=(5111, 7662), fringe=((-0.004, -0.045), (0.013, -0.051)),
        front=[[(-5, 1081), (30, 1146), (45, 1206), (90, 1286), (60, 1356), (130, 1301), (200, 1376), (240, 1476), (290, 1578), (290, 1726), (-5, 1726)],
               [(690, 1726), (690, 1578), (750, 1526), (790, 1516), (850, 1291), (900, 1316), (935, 1366), (935, 1291), (980, 1201), (1040, 1221), (1100, 1136), (1140, 1176), (1230, 1111),
                (1310, 1041), (1370, 1106),
                (1395, 1031), (1455, 1021), (1480, 956), (1530, 1036), (1570, 996), (1640, 1066), (1690, 961), (1740, 871), (1805, 956), (1865, 811), (1920, 706), (1925, 1726)]]),
    # 29 May 2020, 11:41 to 11:48, from Mormon Row with wide lenses, sun and shade of clouds: the range's southern half and what lies north of the Teewinot.
    "may2020c": dict(file="5/5f/Mormon_Row_%2849992750691%29.jpg", size=2262451, sha="79c15938b2e47316", credit=NPS, sun=(129.3, 60.0), rows=(505, 806), trust=0.6, hue=0.9, pale=(0.58, 0.72),
        eye=(-10.9, 2.8, -106.1), turn=(0.813077, 0.090939, -0.005591), focal=5187.4, bend=-0.04237, pixels=(5472, 3648), fringe=((-0.060, 0.605), (0.195, -0.408)),
        front=[[(-5, 1000), (-5, 773), (58, 772), (66, 738), (140, 738), (215, 772), (232, 776), (272, 776), (272, 1000)], [(700, 1000), (700, 788), (902, 733), (932, 625), (934, 592),
                (1362, 550), (1414, 628), (1436, 728), (1550, 792), (1550, 1000)],
               [(1430, 1000), (1430, 724), (1925, 745), (1925, 1000)]]),
    "may2020d": dict(file="1/18/Mormon_Row_%2849992227958%29.jpg", size=1652247, sha="c4e8c36b7f4fb00e", credit=NPS, sun=(129.7, 60.3), rows=(690, 900), trust=0.42,
        start=400.0, own=(0.8, 0.2), hue=1.2, pale=(0.58, 0.72), away=[(44.5, 62, 0.0235)],
        eye=(-63.4, -2.3, -125.0), turn=(0.547882, 0.176042, -0.007350), focal=4587.1, bend=-0.02359, pixels=(5472, 3648), fringe=((-0.054, 0.498), (0.373, -0.488)),
        front=[[(-5, 1000), (-5, 900), (296, 895), (330, 884), (379, 876), (405, 860), (410, 826), (495, 826), (530, 775), (578, 736), (590, 733), (700, 710), (792, 683), (858, 738),
                (882, 753), (918, 860), (1060, 900), (1060, 1000)],
               [(1215, 1000), (1222, 885), (1240, 880), (1250, 895), (1310, 895), (1320, 882), (1380, 882), (1400, 875), (1430, 862), (1465, 864), (1470, 1000)], [(1502, 1000),
                (1502, 888), (1600, 888), (1605, 870), (1690, 870), (1692, 1000)],
               [(1722, 1000), (1724, 820), (1815, 820), (1838, 836), (1870, 838), (1885, 900), (1885, 1000)]]),
    "may2020b": dict(file="c/c8/Mormon_Row_%2849992229093%29.jpg", size=1450762, sha="a3b5d38b3ec8b454", credit=NPS, sun=(131.0, 62.4), rows=(745, 935), trust=0.38,
        own=(0.8, 0.2), hue=1.2, pale=(0.50, 0.64), away=[(3.3, 5.6, 0.0135), (10.4, 12.1, 0.027)],
        eye=(-140.0, -2.2, -170.1), turn=(0.605092, 0.251511, -0.012087), focal=2925.4, bend=0.04275, pixels=(4732, 3155), fringe=((0.034, 0.801), (0.331, -0.420)),
        front=[[(340, 1000), (340, 925), (430, 925), (590, 882), (598, 862), (620, 862), (625, 875), (662, 808), (832, 776), (890, 828), (915, 898), (1052, 932), (1052, 1000)],
               [(1095, 1000), (1112, 905), (1180, 900), (1270, 892), (1300, 905), (1370, 902), (1430, 900), (1440, 868), (1535, 868), (1565, 940), (1565, 1000)], [(1608, 1000),
                (1608, 700), (1925, 700), (1925, 1000)]]),
    "may2020a": dict(file="d/d8/Mormon_Row_%2849992997552%29.jpg", size=2039845, sha="d08a300d65002886", credit=NPS, sun=(133.5, 63.0), rows=(685, 832), trust=0.32,
        own=(0.8, 0.2), hue=1.2, pale=(0.50, 0.64), contrast=1.3, away=[(44.5, 61, 0.027), (57, 59.8, 0.036), (3.3, 5.6, 0.0135), (64, 72, 0.17)],
        eye=(4.8, -2.8, -80.3), turn=(0.673568, 0.214490, -0.002101), focal=2497.2, bend=0.02960, pixels=(5472, 3648), fringe=((0.452, 0.595), (0.058, -0.191)),
        front=[[(395, 1000), (395, 812), (440, 812), (588, 778), (602, 756), (618, 756), (622, 770), (640, 705), (832, 665), (884, 718), (908, 788), (1028, 822), (1028, 1000)],
               [(1078, 1000), (1082, 800), (1160, 792), (1215, 790), (1222, 820), (1310, 820), (1312, 794), (1380, 790), (1386, 764), (1432, 764), (1480, 850), (1480, 1000)],
               [(1478, 1000), (1478, 740), (1484, 600), (1700, 500), (1925, 600), (1925, 1000)]]),
}


# ---- the photographs -----------------------------------------------------------------------------------------------------

def path_of(name):
    return os.path.join(DOWNLOADS, name + ".jpg")


def fetch(names):
    os.makedirs(DOWNLOADS, exist_ok=True)
    for name in names or PHOTOS:
        p, path = PHOTOS[name], path_of(name)
        if os.path.exists(path) and os.path.getsize(path) == p["size"]:
            continue
        data = b""
        for _ in range(10):
            try:
                with urllib.request.urlopen(urllib.request.Request(COMMONS + p["file"], headers=AGENT), timeout=120) as r:
                    data = r.read()
                break
            except urllib.error.HTTPError as error:
                # The server lets a client have a few originals and then asks it to wait, up to ten minutes.
                time.sleep(float(error.headers.get("retry-after") or 30) + 2.0)
        assert len(data) == p["size"] and hashlib.sha256(data).hexdigest().startswith(p["sha"]), f"{name} is not the file it was"
        with open(path, "wb") as f:
            f.write(data)
        print(name, len(data), p["credit"], flush=True)


def camera(name):
    p = PHOTOS[name]
    yaw, pitch, roll = p["turn"]
    return {"eye": np.array(p["eye"], float), "yaw": yaw, "pitch": pitch, "roll": roll, "f": p["focal"], "k": p["bend"], "W": p["pixels"][0], "H": p["pixels"][1]}


def smaller(c, k, size=None):
    w, h = size or (c["W"] * k, c["H"] * k)
    return {**c, "W": w, "H": h, "f": c["f"] * k}


def axes(c):
    """Ahead, right and up of a camera."""
    yaw, pitch, roll = c["yaw"], c["pitch"], c["roll"]
    ahead = np.array([math.cos(pitch) * math.cos(yaw), math.sin(pitch), math.cos(pitch) * math.sin(yaw)])
    right = np.cross(ahead, [0.0, 1.0, 0.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, ahead)
    return ahead, right * math.cos(roll) + up * math.sin(roll), up * math.cos(roll) - right * math.sin(roll)


def rays(c, x, y):
    """Unit vectors through places of the picture (pixels, centres at one half)."""
    ahead, right, up = axes(c)
    u, v = (np.asarray(x, float) - c["W"] / 2) / c["f"], (np.asarray(y, float) - c["H"] / 2) / c["f"]
    bent = 1.0 + c["k"] * (u * u + v * v)
    d = ahead + (u * bent)[..., None] * right - (v * bent)[..., None] * up
    return d / np.linalg.norm(d, axis=-1, keepdims=True)


def project(c, points):
    """Places in the picture of points of the land, and how far ahead they lie."""
    ahead, right, up = axes(c)
    v = np.asarray(points, float) - c["eye"]
    far = v @ ahead
    x, y = (v @ right) / far, -(v @ up) / far
    a, b = x, y
    for _ in range(4):
        bent = 1.0 + c["k"] * (a * a + b * b)
        a, b = x / bent, y / bent
    # Far outside the picture the bend would fold back into it.
    wild = x * x + y * y > (c["W"] ** 2 + c["H"] ** 2) / 2.0 / c["f"] ** 2
    return c["W"] / 2 + c["f"] * np.where(wild, 1e3, a), c["H"] / 2 + c["f"] * np.where(wild, 1e3, b), far


def clear_of_fronts(name, box, k):
    """1 where the photograph shows the range and not what stands before it. box: left, top, right, bottom of the wanted part; k: its scale against the original."""
    from PIL import ImageDraw
    mask = Image.new("L", (box[2] - box[0], box[3] - box[1]), 255)
    draw, s = ImageDraw.Draw(mask), k * PHOTOS[name]["pixels"][0] / 1920.0
    for polygon in PHOTOS[name]["front"]:
        draw.polygon([(x * s - box[0], y * s - box[1]) for x, y in polygon], fill=0)
    return (np.asarray(mask) > 0).astype(np.float32)


# ---- the land they stand before --------------------------------------------------------------------------------------------

@nb.njit(parallel=True, fastmath=True)
def march(h, high, step, side, ex, ey, ez, d, start, reach, top, out):
    """The distance to the land along every ray, infinite for the sky. high: the greatest height within 32 nodes, to stride over."""
    n = h.shape[0]
    for i in nb.prange(d.shape[0]):
        for j in range(d.shape[1]):
            dx, dy, dz = d[i, j, 0], d[i, j, 1], d[i, j, 2]
            t, before, out[i, j] = start, start, np.inf
            while t < reach:
                y = ey + dy * t
                if y > top and dy > 0:
                    break
                r, c = (ez + dz * t + side) / step, (ex + dx * t + side) / step
                p, q = int(r), int(c)
                if r < 0 or c < 0 or p >= n - 1 or q >= n - 1:
                    break
                if min(y, y + dy * 32 * step) > high[p >> 5, q >> 5]:
                    before = t
                    t += 32 * step
                    continue
                fr, fc = r - p, c - q
                g = (h[p, q] * (1 - fc) + h[p, q + 1] * fc) * (1 - fr) + (h[p + 1, q] * (1 - fc) + h[p + 1, q + 1] * fc) * fr
                if y < g:
                    a, b = before, t
                    for _ in range(12):
                        m = 0.5 * (a + b)
                        r, c = (ez + dz * m + side) / step, (ex + dx * m + side) / step
                        p, q = int(r), int(c)
                        fr, fc = r - p, c - q
                        g = (h[p, q] * (1 - fc) + h[p, q + 1] * fc) * (1 - fr) + (h[p + 1, q] * (1 - fc) + h[p + 1, q + 1] * fc) * fr
                        if ey + dy * m < g:
                            b = m
                        else:
                            a = m
                    out[i, j] = 0.5 * (a + b)
                    break
                before = t
                t += min(max((y - g) * 0.40, 1.2 + 0.00015 * t), 400.0)
    return out


@nb.njit(parallel=True, fastmath=True)
def scan(h, step, side, ex, ey, ez, azimuth, rise, start, reach, stride, out):
    """The distance (level) of the land by azimuth and rise over run: each column walks outward once and fills its rows, highest last, as the land climbs over what lies before it."""
    n = h.shape[0]
    for j in nb.prange(len(azimuth)):
        ux, uz = math.cos(azimuth[j]), math.sin(azimuth[j])
        row, t, last, g0 = len(rise) - 1, start, start, -1e9
        for i in range(len(rise)):
            out[i, j] = np.inf
        while t < reach and row >= 0:
            r, c = (ez + uz * t + side) / step, (ex + ux * t + side) / step
            p, q = int(r), int(c)
            if r < 0 or c < 0 or p >= n - 1 or q >= n - 1:
                break
            fr, fc = r - p, c - q
            g = ((h[p, q] * (1 - fc) + h[p, q + 1] * fc) * (1 - fr) + (h[p + 1, q] * (1 - fc) + h[p + 1, q + 1] * fc) * fr - ey) / t
            while row >= 0 and rise[row] <= g:
                f = (rise[row] - g0) / (g - g0) if g > g0 and g0 > -1e8 else 1.0
                out[row, j] = last + (t - last) * min(max(f, 0.0), 1.0)
                row -= 1
            last, g0 = t, g
            t += stride
    return out


@nb.njit(parallel=True, fastmath=True)
def sunlit(h, step, side, points, sx, sy, sz, out):
    """How much of the sun reaches points over the land, soft over a few metres."""
    n = h.shape[0]
    flat = math.sqrt(sx * sx + sz * sz)
    ux, uz, rise = sx / flat, sz / flat, sy / flat
    for k in nb.prange(points.shape[0]):
        t, least = 8.0, 1e9
        while t < 16000.0:
            r, c = (points[k, 2] + uz * t + side) / step, (points[k, 0] + ux * t + side) / step
            i, j = int(r), int(c)
            if i < 0 or j < 0 or i >= n - 1 or j >= n - 1:
                break
            fr, fc = r - i, c - j
            g = (h[i, j] * (1 - fc) + h[i, j + 1] * fc) * (1 - fr) + (h[i + 1, j] * (1 - fc) + h[i + 1, j + 1] * fc) * fr
            y = points[k, 1] + rise * t
            if y > 2400.0:
                break
            least = min(least, (y - g) / (2.0 + 0.0046 * t))
            if least < -1.0:
                break
            t += step * 0.75 + 0.008 * t
        out[k] = min(max(0.5 + 0.5 * least, 0.0), 1.0)
    return out


class Land:
    """The drawn land and its aerial pictures. The game's own ground in the middle is left out: what stands near a camera is masked by hand."""

    def __init__(self):
        self.h = np.array(np.load(os.path.join(WORK, "drawn4.npy"), mmap_mode="r"))
        middle = np.abs(np.arange(N) * float(STEP) - SIDE) < 2900.0
        self.h[np.ix_(middle, middle)] = -80.0
        k, m = (N + 31) // 32, (N // 32) * 32
        high = np.full((k, k), 1e9, np.float32)
        high[:N // 32, :N // 32] = self.h[:m, :m].reshape(N // 32, 32, N // 32, 32).max((1, 3))
        self.high, self.top = ndimage.maximum_filter(high, 3), float(self.h.max()) + 5.0
        self.near, self.far = (np.asarray(Image.open(os.path.join(OUT, f"range_{k}.png")).convert("RGB")) for k in ("near", "far"))
        self.sky, self.kind = np.load(os.path.join(WORK, "prep_sky.npy"), mmap_mode="r"), np.load(os.path.join(WORK, "class.npy"), mmap_mode="r")

    def shoot(self, eye, d, start):
        out = np.empty(d.shape[:2], np.float64)
        return march(self.h, self.high, float(STEP), float(SIDE), *[float(v) for v in eye], d.astype(np.float64), float(start), 34700.0, self.top, out)

    def at(self, x, z):
        return ndimage.map_coordinates(self.h, [(np.asarray(z) + SIDE) / STEP, (np.asarray(x) + SIDE) / STEP], order=1, mode="nearest")

    def cells(self, a, x, z):
        return np.asarray(a[np.clip(((z + SIDE) / 8).astype(int), 0, a.shape[0] - 1), np.clip(((x + SIDE) / 8).astype(int), 0, a.shape[1] - 1)])

    def colour(self, x, z):
        """The aerial pictures, linear."""
        out = np.empty((len(x), 3), np.float32)
        inside = (x > NEAR[0]) & (x < NEAR[1]) & (z > NEAR[2]) & (z < NEAR[3])
        for a, m, x0, z0, texel in ((self.far, ~inside, -SQUARE, -SQUARE, 6.0), (self.near, inside, NEAR[0], NEAR[2], 3.0)):
            r, c = (np.clip((v[m] - v0) / texel - 0.5, 0, n - 1.001) for v, v0, n in ((z, z0, a.shape[0]), (x, x0, a.shape[1])))
            i, j = r.astype(int), c.astype(int)
            f, g = (r - i)[:, None].astype(np.float32), (c - j)[:, None].astype(np.float32)
            out[m] = (TABLE[a[i, j]] * (1 - g) + TABLE[a[i, j + 1]] * g) * (1 - f) + (TABLE[a[i + 1, j]] * (1 - g) + TABLE[a[i + 1, j + 1]] * g) * f
        return out


def drawing(land, c, box, sun, start):
    """The land as the camera sees it under a sun: linear light, sky where nothing is hit; and what was hit: mask, distances."""
    x, y = np.meshgrid(np.arange(box[0], box[2]) + 0.5, np.arange(box[1], box[3]) + 0.5)
    d = rays(c, x, y)
    t = land.shoot(c["eye"], d, start)
    hit = np.isfinite(t)
    points = c["eye"] + d[hit] * t[hit][:, None]
    px, pz, wide = points[:, 0], points[:, 2], np.clip(t[hit] / c["f"], 4.0, 60.0)
    gx = (land.at(px + wide, pz) - land.at(px - wide, pz)) / (2 * wide)
    gz = (land.at(px, pz + wide) - land.at(px, pz - wide)) / (2 * wide)
    n = np.stack([-gx, np.ones_like(gx), -gz], 1)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    a, h = math.radians(sun[0]), math.radians(sun[1])
    # A sun's true azimuth (from north by east) in the game's axes: +x is true west, +z true north.
    towards = np.array([-math.cos(h) * math.sin(a), math.sin(h), math.cos(h) * math.cos(a)])
    direct = np.clip(n @ towards, 0, 1) * sunlit(land.h, float(STEP), float(SIDE), points + n * 4.0, *[float(v) for v in towards], np.empty(len(points), np.float32))
    warm = (np.array([2.6, 2.3, 1.9]), np.array([0.28, 0.40, 0.64])) if sun[1] > 30 else (np.array([2.6, 2.1, 1.5]), np.array([0.315, 0.45, 0.72]))
    light = land.colour(px, pz) * (direct[:, None] * warm[0] + land.cells(land.sky, px, pz)[:, None] * warm[1])
    air = np.exp(-t[hit][:, None] * np.array([1.1e-5, 2.0e-5, 4.2e-5]))
    out = np.empty(hit.shape + (3,), np.float32)
    out[...] = np.array([0.45, 0.62, 0.95])
    out[hit] = light * air + np.array([0.22, 0.36, 0.62]) * (1 - air)
    return out, hit, t


# ---- laying them over each other -------------------------------------------------------------------------------------------

@nb.njit(parallel=True, fastmath=True)
def find(a, b, wa, wb, cy, cx, dy0, dx0, half, reach, window, out):
    """For blocks of a (centres cy, cx): the shift, near dy0, dx0, at which b looks most like it. out: down, right, the likeness (correlation), how sharp its peak is."""
    n, m = a.shape
    wide = 2 * reach + 1
    for k in nb.prange(len(cy)):
        score = np.full((wide, wide), -2.0)
        best, by, bx = -2.0, 0, 0
        for sy in range(-reach, reach + 1):
            for sx in range(-reach, reach + 1):
                s = sa = sb = saa = sbb = sab = whole = 0.0
                for i in range(-half, half + 1):
                    y = cy[k] + i
                    yb = y + dy0[k] + sy
                    for j in range(-half, half + 1):
                        g = window[i + half, j + half]
                        whole += g
                        if y < 0 or yb < 0 or y >= n or yb >= n:
                            continue
                        x = cx[k] + j
                        xb = x + dx0[k] + sx
                        if x < 0 or xb < 0 or x >= m or xb >= m:
                            continue
                        w = g * wa[y, x] * wb[yb, xb]
                        p, q = a[y, x], b[yb, xb]
                        s += w
                        sa += w * p
                        sb += w * q
                        saa += w * p * p
                        sbb += w * q * q
                        sab += w * p * q
                if s < 0.45 * whole:
                    continue
                va, vb = saa / s - (sa / s) ** 2, sbb / s - (sb / s) ** 2
                if va < 1e-6 or vb < 1e-6:
                    continue
                c = (sab / s - sa * sb / (s * s)) / math.sqrt(va * vb)
                score[sy + reach, sx + reach] = c
                if c > best:
                    best, by, bx = c, sy, sx
        fy = fx = curve = 0.0
        inside = abs(by) < reach and abs(bx) < reach
        if best > -1 and inside:
            c0 = score[by + reach, bx + reach]
            u, d, l, r = score[by + reach - 1, bx + reach], score[by + reach + 1, bx + reach], score[by + reach, bx + reach - 1], score[by + reach, bx + reach + 1]
            if min(u, d, l, r) > -1:
                qy, qx = u + d - 2 * c0, l + r - 2 * c0
                if qy < 0:
                    fy = 0.5 * (u - d) / qy
                if qx < 0:
                    fx = 0.5 * (l - r) / qx
                curve = min(-qy, -qx)
        out[k, 0], out[k, 1] = dy0[k] + by + min(max(fy, -0.5), 0.5), dx0[k] + bx + min(max(fx, -0.5), 0.5)
        out[k, 2], out[k, 3] = best if inside else -1.0, curve


def grain(light, mask, sigma):
    """Log brightness less that of its surroundings, over the masked part: what a drawing and a photograph have in common."""
    l = np.log(np.maximum(light @ np.array([0.35, 0.45, 0.20], np.float32), 0.01)).astype(np.float32)
    return (l - ndimage.gaussian_filter(l * mask, sigma) / (ndimage.gaussian_filter(mask, sigma) + 1e-3)).astype(np.float32)


def blocks(drawn, hit, shown, mask, every, half, soft, reach, field=None):
    """Blocks of the drawing found in the photograph: centres, shifts, likeness, sharpness."""
    h, w = drawn.shape
    cy, cx = (q.ravel() for q in np.meshgrid(np.arange(12, h - 10, every), np.arange(12, w - 10, every), indexing="ij"))
    ok = ndimage.binary_dilation(hit, iterations=3)[cy, cx] & (mask[cy, cx] > 0) & hit[np.minimum(cy + 6, h - 1), cx]
    cy, cx = cy[ok].astype(np.int64), cx[ok].astype(np.int64)
    first = np.zeros((len(cy), 2), np.int64) if field is None else np.round(read(field, cy, cx)).astype(np.int64)
    g = np.arange(-half, half + 1)
    window = np.exp(-(g[:, None] ** 2 + g[None] ** 2) / (2.0 * soft * soft)).astype(np.float64)
    out = np.zeros((len(cy), 4))
    find(drawn, shown, np.ones_like(drawn), mask, cy, cx, first[:, 0], first[:, 1], half, reach, window, out)
    good = np.isfinite(out).all(1) & (out[:, 2] > 0.45) & (out[:, 3] > 0.004)
    return cy[good], cx[good], out[good, :2], out[good, 2], out[good, 3]


def read(field, y, x):
    """A field of shifts, kept on every eighth pixel, at places."""
    return np.stack([ndimage.map_coordinates(field[..., k], [np.asarray(y) / 8.0, np.asarray(x) / 8.0], order=1, mode="nearest") for k in (0, 1)], -1)


def field_of(shape, cy, cx, shift, weight, sigmas):
    """Weighted means of scattered shifts, first broad, then finer where enough is known."""
    size = (shape[0] // 8 + 1, shape[1] // 8 + 1)
    i, j = np.clip(cy // 8, 0, size[0] - 1), np.clip(cx // 8, 0, size[1] - 1)
    out, left = np.zeros(size + (2,)), shift.copy()
    for sigma in sigmas:
        total, sure = np.zeros(size + (2,)), np.zeros(size)
        np.add.at(sure, (i, j), weight)
        np.add.at(total, (i, j), left * weight[:, None])
        g = ndimage.gaussian_filter(sure, sigma / 8)
        v = np.stack([ndimage.gaussian_filter(total[..., k], sigma / 8) for k in (0, 1)], -1)
        many = g * 2 * math.pi * (sigma / 8) ** 2
        out += v / np.maximum(g, 1e-9)[..., None] * np.clip(many / (many + 1.5), 0, 1)[..., None]
        left = shift - read(out, cy, cx)
    return out


def working(name, wide):
    """A photograph's rows of the range at a working width: its light, its mask, its camera there, the box."""
    p, c = PHOTOS[name], camera(name)
    image = Image.open(path_of(name)).convert("RGB")
    wide = min(wide, image.width)
    k = wide / image.width
    size = (wide, round(image.height * k))
    small = TABLE[np.asarray(image.resize(size, Image.LANCZOS) if k < 1 else image)]
    top, bottom = (int(v * wide / 1920) for v in p["rows"])
    box = (0, top, wide, bottom)
    return small[top:bottom], clear_of_fronts(name, box, k), smaller(c, k, size), box, k, image


def pose(land, names):
    """Turns and moves a camera until hundreds of blocks of its photograph lie where the land has them."""
    from scipy.optimize import least_squares
    steps = {"yaw": 1e-3, "pitch": 1e-3, "roll": 1e-3, "f": 1.0, "x": 10.0, "y": 1.0, "z": 10.0, "k": 1e-3}
    for name in names:
        p = PHOTOS[name]
        for wide in (1920, 3200):
            shown, mask, c, box, k, _ = working(name, wide)
            sigma = 24.0 * max(wide / 1920.0, 1.0)
            for _ in range(2):
                drawn, hit, t = drawing(land, c, box, p["sun"], p.get("start", 20.0))
                cy, cx, shift, like, sharp = blocks(grain(drawn, np.ones(hit.shape, np.float32), sigma), hit, grain(shown, mask, sigma), mask, 16, 18, 10.0, 9)
                ok = hit[cy, cx] & (t[cy, cx] > 4500.0)
                cy, cx, shift, weight = cy[ok], cx[ok], shift[ok], np.clip(like[ok] - 0.3, 0, 1) * np.clip(sharp[ok] * 20, 0.2, 1)
                points = c["eye"] + rays(c, cx + 0.5, cy + box[1] + 0.5) * t[cy, cx][:, None]
                want = np.stack([cx + 0.5 + shift[:, 1], cy + box[1] + 0.5 + shift[:, 0]], 1)

                def moved(v):
                    q = {**c, "eye": c["eye"] + np.array([v[4] * steps["x"], v[5] * steps["y"], v[6] * steps["z"]]), "f": c["f"] + v[3] * steps["f"], "k": c["k"] + v[7] * steps["k"]}
                    q["yaw"], q["pitch"], q["roll"] = (c[key] + v[i] * steps[key] for i, key in enumerate(("yaw", "pitch", "roll")))
                    return q

                def off(v, keep=slice(None)):
                    x, y, _ = project(moved(v), points[keep])
                    return np.concatenate([(x - want[keep][:, 0]) * weight[keep], (y - want[keep][:, 1]) * weight[keep], 0.02 * np.asarray(v)])
                v, keep = np.zeros(8), np.arange(len(points))
                for _ in range(4):                       # blocks found in a wrong place are left out and it is solved again
                    v = least_squares(off, v, loss="soft_l1", kwargs={"keep": keep}).x
                    x, y, _ = project(moved(v), points)
                    e = np.hypot(x - want[:, 0], y - want[:, 1])
                    keep = np.flatnonzero(e < max(3.0 * np.median(e), 1.0))
                c = moved(v)
            print(f"{name}, {wide} wide: {len(keep)} blocks of {len(points)}, {np.median(e[keep]):.2f} px left; eye {np.round(c['eye'], 1)}, turn ({c['yaw']:.6f}, {c['pitch']:.6f}, {c['roll']:.6f}), "
                  f"focal {c['f'] / k:.1f}, bend {c['k']:.5f}", flush=True)


def warp(land, name):
    """What the pose leaves over: the smooth field of shifts at 3200 pixels across, and that width's scale and rows."""
    shown, mask, c, box, k, _ = working(name, 3200)
    drawn, hit, _ = drawing(land, c, box, PHOTOS[name]["sun"], PHOTOS[name].get("start", 20.0))
    sigma = 24.0 * max(shown.shape[1] / 1920.0, 1.0)
    a, b, field = grain(drawn, np.ones(hit.shape, np.float32), sigma), grain(shown, mask, sigma), None
    from scipy.spatial import cKDTree
    for every, half, soft, reach, sigmas in ((24, 18, 10.0, 14, (260, 120)), (16, 14, 7.5, 6, (260, 120, 60)), (12, 12, 6.0, 4, (260, 120, 60, 32))):
        cy, cx, shift, like, sharp = blocks(a, hit, b, mask, every, half, soft, reach, field)
        # A block that goes another way than its neighbours was found in a wrong place.
        places = np.stack([cy, cx], 1)
        _, beside = cKDTree(places).query(places, k=min(13, len(places)))
        keep = np.hypot(*(shift - np.median(shift[beside], 1)).T) < (3.5 if field is None else 2.5)
        cy, cx, shift = cy[keep], cx[keep], shift[keep]
        field = field_of(shown.shape[:2], cy, cx, shift, np.clip(like[keep] - 0.35, 0.02, 1) * np.clip(sharp[keep] * 15, 0.1, 1), sigmas)
    left = np.hypot(*(shift - read(field, cy, cx)).T)
    print(f"  {len(cy)} blocks moved by {np.median(np.hypot(*shift.T)):.2f} px, {np.median(left):.2f} left over", flush=True)
    return field, k, box


# ---- the valley's view -----------------------------------------------------------------------------------------------------

def view(land):
    """The places the circuit's middle sees, by azimuth and rise: where there is land, the points (float32)."""
    path = os.path.join(LAID, "view.npz")
    if os.path.exists(path) and os.path.getmtime(path) > os.path.getmtime(os.path.join(WORK, "drawn4.npy")):
        with np.load(path) as f:
            return f["hit"], f["points"]
    azimuth, rise = np.radians(A0 + (np.arange(SIZE[0]) + 0.5) / SIZE[0] * (A1 - A0)), R1 - (np.arange(SIZE[1]) + 0.5) / SIZE[1] * (R1 - R0)
    run = scan(land.h, float(STEP), float(SIDE), *[float(v) for v in EYE], azimuth, rise, 3100.0, 34700.0, 1.5, np.empty((SIZE[1], SIZE[0]), np.float32))
    hit = np.isfinite(run)
    run = np.where(hit, run, 0.0)
    points = np.stack([EYE[0] + np.cos(azimuth)[None] * run, EYE[1] + rise[:, None] * run, EYE[2] + np.sin(azimuth)[None] * run], -1).astype(np.float32)
    np.savez(path, hit=hit, points=points)
    return hit, points


@nb.njit(parallel=True, fastmath=True)
def cubic(a, r, c, out):
    """Catmull-Rom of one plane at scattered places."""
    n, m = a.shape
    for i in nb.prange(len(r)):
        y, x = min(max(r[i], 0.0), n - 1.001), min(max(c[i], 0.0), m - 1.001)
        p, q = int(y), int(x)
        fy, fx, total = y - p, x - q, 0.0
        for k in range(-1, 3):
            d = abs(k - fy)
            wy = (1.5 * d - 2.5) * d * d + 1.0 if d < 1.0 else ((-0.5 * d + 2.5) * d - 4.0) * d + 2.0
            for l in range(-1, 3):
                e = abs(l - fx)
                wx = (1.5 * e - 2.5) * e * e + 1.0 if e < 1.0 else ((-0.5 * e + 2.5) * e - 4.0) * e + 2.0
                total += wy * wx * a[min(max(p + k, 0), n - 1), min(max(q + l, 0), m - 1)]
        out[i] = max(total, 0.0)
    return out


def halves(a):
    out = [a]
    while min(out[-1].shape[:2]) > 64:
        b = out[-1][:out[-1].shape[0] // 2 * 2, :out[-1].shape[1] // 2 * 2]
        out.append((b[0::2, 0::2] + b[1::2, 0::2] + b[0::2, 1::2] + b[1::2, 1::2]) / 4)
    return out


def sample(levels, plane, x, y, size):
    """One colour of a picture at places (pixels of the original), each over `size` pixels."""
    lod = np.clip(np.log2(np.maximum(size, 1e-3)), 0, len(levels) - 1.001)
    k = lod.astype(int)
    f, out = (lod - k).astype(np.float32), np.zeros(len(x), np.float32)
    for q in range(len(levels)):
        for m, w in ((k == q, 1 - f), (k + 1 == q, f)):
            m = m & (w > 0)
            if m.any():
                out[m] += w[m] * cubic(levels[q][..., plane], y[m] / 2.0 ** q - 0.5, x[m] / 2.0 ** q - 0.5, np.empty(int(m.sum()), np.float32))
    return out


def sky_over(light, land_there, fronts):
    """The photograph's sky just over the drawn crest, which is never quite the true one: what looks like the sky a little higher up."""
    h, w = land_there.shape
    top, some = np.argmax(land_there, 0), land_there.any(0)
    l = np.log(np.maximum(light, 0.004))
    above = np.full((w, 3), np.nan)
    for x in range(w):
        if some[x] and top[x] > 14:
            above[x] = np.median(l[max(top[x] - 34, 0):top[x] - 8, x], 0)
    known, columns = np.isfinite(above[:, 0]), np.arange(w)
    if known.sum() < 10:
        return np.zeros((h, w), bool)
    for k in range(3):
        above[:, k] = ndimage.median_filter(np.interp(columns, columns[known], above[known, k]), 31)
    rows = np.arange(h)[:, None]
    d = np.abs(l - above[None])
    like = (d.max(-1) < 0.30) & (np.abs(d - d.mean(-1, keepdims=True)).max(-1) < 0.16) & (rows > top[None] - 60) & (rows < top[None] + 14) & some[None]
    labels, _ = ndimage.label(like)
    joined = np.unique(labels[np.clip(top - 12, 0, h - 1), columns])
    return ndimage.binary_dilation(np.isin(labels, joined[joined > 0]) | (rows < top[None] - 14), iterations=2)


def lay(names):
    """What each photograph shows of the valley's view: its light, where, how finely (its pixels a texel), how squarely, from how far."""
    os.makedirs(LAID, exist_ok=True)
    land = Land()
    hit, points = view(land)
    q = points[hit].astype(np.float64)
    slope = [land.at(q[:, 0] + a, q[:, 2] + b) for a, b in ((24, 0), (-24, 0), (0, 24), (0, -24))]
    normal = np.stack([-(slope[0] - slope[1]) / 48, np.ones(len(q)), -(slope[2] - slope[3]) / 48], 1)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    for name in names or PHOTOS:
        t0, p, c = time.time(), PHOTOS[name], camera(name)
        start = p.get("start", 20.0)
        field, k, box = warp(land, name)
        shown, mask, small, _, _, image = working(name, 3200)
        x, y = np.meshgrid(np.arange(0, shown.shape[1], 2) + 1.0, np.arange(box[1], box[3], 2) + 1.0)
        there = np.isfinite(land.shoot(small["eye"], rays(small, x, y), start)).repeat(2, 0).repeat(2, 1)[:shown.shape[0], :shown.shape[1]]
        there = np.pad(there, ((0, shown.shape[0] - there.shape[0]), (0, shown.shape[1] - there.shape[1])), mode="edge")
        bad = ndimage.binary_dilation(mask < 0.5, iterations=3) | sky_over(shown, there, mask)
        # Which of the places it sees: a ray to each ends there.
        x, y, ahead = project(c, q)
        far = np.linalg.norm(q - c["eye"], axis=1)
        seen = np.flatnonzero((ahead > 100) & (x > 1) & (y > 1) & (x < c["W"] - 1) & (y < c["H"] - 1))
        t = land.shoot(c["eye"], ((q[seen] - c["eye"]) / far[seen, None])[None], start)[0]
        seen = seen[t > far[seen] * 0.988 - 25.0]
        moved = read(field, y[seen] * k - box[1], x[seen] * k)
        x, y = x[seen] + moved[:, 1] / k, y[seen] + moved[:, 0] / k
        i, j = (y * k - box[1]).astype(int), (x * k).astype(int)
        good = (i >= 2) & (j >= 2) & (i < bad.shape[0] - 2) & (j < bad.shape[1] - 2)
        good[good] &= ~bad[i[good], j[good]]
        seen, x, y = seen[good], x[good], y[good]
        run, pixel = np.hypot(q[seen, 0] - EYE[0], q[seen, 2] - EYE[2]), c["f"] / far[seen]
        across, down = MRAD[0] * 1e-3 * run * pixel, MRAD[1] * 1e-3 * run * pixel      # a texel's size in the photograph's pixels
        # Only the rows of the range are read, for the largest photograph has 86 million pixels. Red and blue lie a little farther from the picture's middle than green: each is read at its own place.
        top, bottom = max(int(y.min()) - 40, 0), min(int(y.max()) + 40, c["H"])
        levels, light = halves(TABLE[np.asarray(image.crop((0, top, c["W"], bottom)))]), np.zeros((len(seen), 3), np.float32)
        out2 = ((x - c["W"] / 2) ** 2 + (y - c["H"] / 2) ** 2) / ((c["W"] ** 2 + c["H"] ** 2) / 4)
        for plane, (k0, k1) in enumerate((p["fringe"][0], (0.0, 0.0), p["fringe"][1])):
            g = (k0 + k1 * out2) * 1e-3
            for side in (-0.25, 0.25):
                light[:, plane] += 0.5 * sample(levels, plane, x + (x - c["W"] / 2) * g + side * across, y + (y - c["H"] / 2) * g - top, np.maximum(down, 0.5 * across))
        towards = (c["eye"] - q[seen]) / far[seen, None]
        at = np.flatnonzero(hit.ravel())[seen]
        flat = {"light": np.zeros((hit.size, 3), np.float16), "fine": np.zeros(hit.size, np.float16), "face": np.zeros(hit.size, np.float16), "far": np.zeros(hit.size, np.float32)}
        flat["light"][at], flat["fine"][at], flat["face"][at], flat["far"][at] = light, np.clip(down, 0, 4), np.clip((normal[seen] * towards).sum(1), 0, 1), far[seen]
        np.savez(os.path.join(LAID, name + ".npz"), **{key: v.reshape(hit.shape + v.shape[1:]) for key, v in flat.items()})
        print(f"{name}: {100 * len(seen) / len(q):.0f} % of the view, {time.time() - t0:.0f} s", flush=True)


# ---- their light into colours ----------------------------------------------------------------------------------------------

def blur(a, sigma):
    """Means over sigma thousandths of a radian to each side. Broad ones are taken on a coarser copy."""
    k, rest = (sigma / MRAD[1], sigma / MRAD[0]), a.shape[2:]
    f = min(int(min(k) / 3), 16)
    if f < 2:
        return ndimage.gaussian_filter(a, k + (0,) * len(rest), truncate=3.0, mode="nearest")
    h, w = a.shape[:2]
    p = np.pad(a, ((0, -h % f), (0, -w % f)) + ((0, 0),) * len(rest), mode="edge").astype(np.float32)
    p = p.reshape((p.shape[0] // f, f, p.shape[1] // f, f) + rest).mean((1, 3))
    p = ndimage.gaussian_filter(p, (k[0] / f, k[1] / f) + (0,) * len(rest), truncate=3.0, mode="nearest")
    for axis, n in ((0, h), (1, w)):
        c = np.clip((np.arange(n) + 0.5) / f - 0.5, 0, p.shape[axis] - 1)
        i = np.minimum(c.astype(int), p.shape[axis] - 2)
        t = (c - i).astype(np.float32).reshape((-1, 1) + (1,) * len(rest) if axis == 0 else (1, -1) + (1,) * len(rest))
        p = np.take(p, i, axis) * (1 - t) + np.take(p, i + 1, axis) * t
    return p


def level(a, weight, near, far):
    """Weighted means over `near`, and over `far` where too little is known nearer by."""
    def means(sigma):
        g = blur(weight, sigma)
        return blur(a * (weight[..., None] if a.ndim == 3 else weight), sigma) / np.maximum(g, 1e-4)[(...,) + (None,) * (a.ndim - 2)], g
    m, known = means(near)
    t = np.clip(known / 0.12, 0, 1)[(...,) + (None,) * (a.ndim - 2)]
    return m * t + means(far)[0] * (1 - t)


def reference(land, hit, points):
    """The aerial picture there as M_Range shows it on the clear day (far.py RANGE_DETAIL: rock, trees and meadows by their numbers), how much is wood and how much snow."""
    q = points[hit].astype(np.float64)
    colour, kind = np.zeros(points.shape, np.float32), np.zeros(points.shape[:2] + (4,), np.float32)
    colour[hit], kind[hit] = land.colour(q[:, 0], q[:, 2]), land.cells(land.kind, q[:, 0], q[:, 2]) / 255.0
    whole, snow = hit.astype(np.float32), kind[..., 0]
    near, wide = (blur(colour, s) / np.maximum(blur(whole, s), 1e-4)[..., None] for s in (1.2, 6.0))
    green = [np.maximum(a[..., 1] - 0.5 * (a[..., 0] + a[..., 2]), 0) / np.maximum(a[..., 1], 1e-3) for a in (near, wide)]
    wood = np.clip(np.maximum(kind[..., 2], 5.0 * np.maximum(*green)), 0, 1)
    tree = (1 - smooth(0.040, 0.085, near @ LIGHT))[..., None]
    # Against their own snow the photographs' rock is redder than the aerial picture's and their woods are less green.
    plants = np.array([1.00, 1, 1.04]) * 0.36 * (1 - tree) + np.array([0.84, 1, 1.04]) * 0.27 * tree
    seen = np.array([0.66, 0.63, 0.61]) * (1 - wood[..., None]) + plants * wood[..., None]
    return (colour * (1 + (seen - 1) * (smooth(30, 140, points[..., 1]) * (1 - snow))[..., None])).astype(np.float32), wood, snow


def veil(light, ok, far):
    """The air's own light over ten kilometres: what the darkest woods show, by their distance."""
    found = []
    for a in range(7000, 22000, 500):
        m = ok & (far >= a) & (far < a + 500)
        if m.sum() > 6000:
            found.append(np.percentile(light[m], 0.7, axis=0) / ((a + 250) / 1e4))
    found = np.sort(np.array(found), 0)
    return found[:max(len(found) // 2, 1)].mean(0) * 0.92


def white_round(brightness, ok, far):
    """The brightest there is round every place, among what lies about as far off: mountains one behind the other lie in the shade of other clouds."""
    q = 4
    small, distance, there = brightness[::q, ::q], far[::q, ::q], ok[::q, ::q]
    size, sigma = [max(int(16.0 / v / q), 1) // 2 * 2 + 1 for v in MRAD[::-1]], [8.0 / v / q for v in MRAD[::-1]]
    out, sure = np.zeros_like(brightness), np.zeros_like(brightness)
    for near, end in ((0, 9.5e3), (8.5e3, 11.5e3), (10.5e3, 13.8e3), (12.8e3, 16.5e3), (15.5e3, 4e4)):
        m = there & (distance >= near) & (distance < end)
        if m.sum() < 200:
            continue
        g = ndimage.maximum_filter(np.where(m, small, 0), size)
        g = ndimage.gaussian_filter(g, sigma) / np.maximum(ndimage.gaussian_filter((g > 0).astype(np.float32), sigma), 1e-3)
        w = np.where(ok, smooth(near, near + 1000.0, far) * smooth(end, end - 1000.0, far) + 1e-3, 0)
        out += g.repeat(q, 0).repeat(q, 1)[:out.shape[0], :out.shape[1]] * w
        sure += w
    return out / np.maximum(sure, 1e-6)


def colours(name, hit, height, base, wood, old_snow):
    """One photograph as colours of the land: the colours, where it sees, how much is snow."""
    p = PHOTOS[name]
    with np.load(os.path.join(LAID, name + ".npz")) as f:
        light, fine, face, far = f["light"].astype(np.float32), f["fine"].astype(np.float32), f["face"].astype(np.float32), f["far"]
    ok = ndimage.binary_erosion((fine > 0) & hit)
    a = np.maximum(light - (veil(light, ok, far) * far[..., None] / 1e4), 0.0015).astype(np.float32)
    grey, w = np.maximum(a @ LIGHT, 0.002), ok.astype(np.float32)
    # The camera's white: bare rock and scree above the woods have on the whole the aerial picture's colour.
    rock = ok & (wood < 0.25) & (old_snow < 0.1) & (height > 350) & (grey > np.percentile(grey[ok], 35))
    if rock.sum() > 12000:
        raw, aim = (np.median(np.log(np.maximum(v[rock], floor)) - np.log(np.maximum(v[rock] @ LIGHT, floor))[:, None], 0) for v, floor in ((a, 0.0015), (base, 0.004)))
        a = a * np.exp(np.clip(aim - raw, -0.35, 0.35)).astype(np.float32)
        grey = np.maximum(a @ LIGHT, 0.002)
    # Snow stands near the brightest there is round it, if that is bright at all, and is no yellower than the snow of the summits. Low on the flanks, where little of it lies and pale scree may be the
    # brightest, the white of the heights above is the measure.
    top = white_round(blur(grey * w, 0.35) / np.maximum(blur(w, 0.35), 1e-3) * ok, ok, far)
    soft = blur(a * w[..., None], 0.45)
    blue = soft[..., 2] / np.maximum(soft[..., 0], 1e-4)
    summits = ok & (height > 1150) & (grey > 0.7 * top) & (top > 0.3)
    blue /= np.median(blue[summits]) if summits.sum() > 2000 else 1.0
    white = np.where(ok & (height > 1050), top, 0).max(0)
    if (white > 0).any():
        x = np.arange(len(white))
        white = ndimage.gaussian_filter1d(np.interp(x, x[white > 0], white[white > 0]), 80.0)
        top = np.maximum(top, 0.85 * white[None] * smooth(1150, 850, height))
    low, high = p.get("snow", (0.36, 0.60))
    snow = smooth(low, high, grey / np.maximum(top, 1e-3)) * smooth(0.13, 0.24, top) * smooth(2.2, 1.7, blue) * smooth(20, 55, height)
    snow *= np.maximum(smooth(800, 1050, height), smooth(*p.get("pale", (0.70, 0.86)), blue))
    # What is not snow: its brightness in broad gives way to the aerial picture's, its hues stay its own but for most of their change over a mountain's width, which is the air and the blue of the shade.
    bare = w * (1 - snow) ** 3
    l, cold, some = np.log(grey), np.log(np.maximum(soft, 0.0015)), bare + 1e-3 * w
    cold -= np.log(np.maximum(soft @ LIGHT, 0.002))[..., None]
    # The hue beside snow is that of the rock there: the photographs' own is a mixture, and in the smaller files a yellow or green rim.
    hue = blur(a * some[..., None], p.get("hue", 0.35)) / np.maximum(blur(some, p.get("hue", 0.35)), 1e-6)[..., None]
    hue = np.log(np.maximum(hue, 0.0015)) - np.log(np.maximum(hue @ LIGHT, 0.002))[..., None]
    b = np.maximum(base, 0.004)
    bl = np.log(b @ LIGHT)
    aerial = np.clip(bare * (old_snow < 0.3), 1e-3, 1).astype(np.float32)
    sure = smooth(0.004, 0.03, grey)
    broad = level(hue, (aerial * sure + 1e-4).astype(np.float32), 20.0, 40.0)
    detail, wide = p.get("own", (0.85, 0.2))
    out = np.exp((p.get("contrast", 1.0) * (l - level(l, bare, 5.0, 16.0)) + level(bl, bare * (old_snow < 0.3), 5.0, 16.0))[..., None]
                 + detail * sure[..., None] * (hue - broad) + wide * broad + (1 - wide) * level(np.log(b) - bl[..., None], aerial, 20.0, 40.0))
    # No rock, soil or plant in the sun gives back less red than green and blue at once, nor more blue than the rest: what does is left of the veil.
    out[..., 0] = np.maximum(out[..., 0], 0.98 * np.minimum(out[..., 1], out[..., 2]))
    out[..., 2] = np.minimum(out[..., 2], 0.52 * (out[..., 0] + out[..., 1]))
    lies = np.maximum(snow * w, 1e-6).astype(np.float32)
    g = blur(lies, 14.0)
    shade = np.exp(np.clip(l - blur(l * lies, 14.0) / np.maximum(g, 1e-4), -1.7, 0.4) * 1.15)
    tint = np.exp(0.3 * (cold - blur(cold * lies[..., None], 14.0) / np.maximum(g, 1e-4)[..., None]))
    # June's snow is old and gives back half of the light: whiter, it burns out in the game's noon. The shades in it are the photograph's.
    out = out * (1 - snow[..., None]) + np.array([0.50, 0.51, 0.53], np.float32) * np.clip(shade, 0.15, 1.25)[..., None] * tint * snow[..., None]
    # How much it counts, texel by texel: fine and square to it more, its rims little.
    azimuth, rise = (A0 + (np.arange(SIZE[0]) + 0.5) / SIZE[0] * (A1 - A0))[None], (R1 - (np.arange(SIZE[1]) + 0.5) / SIZE[1] * (R1 - R0))[:, None]
    weight = p["trust"] * smooth(0, 14, ndimage.distance_transform_edt(ndimage.binary_closing(ok, iterations=3))) * np.clip(fine / 0.9, 0.15, 1) ** 0.5 * np.clip((face + 0.05) / 0.25, 0.1, 1) * ok
    if p.get("low"):
        weight = weight * smooth(900, 760, height)
    elif name.startswith("may"):                       # their snow still lies between the trees of the flanks, where the others have none
        weight = weight * (1 - 0.4 * smooth(900, 760, height))
    for a0, a1, r1 in p.get("away", ()):
        weight = np.where((azimuth > a0) & (azimuth < a1) & (rise < r1), 0, weight)
    weight[~np.isfinite(out).all(-1)] = 0
    return np.nan_to_num(out).astype(np.float32), weight.astype(np.float32), snow.astype(np.float32)


def level_seams(made, who, hit):
    """What lies on both sides of a seam gets the same mean colour, all that is not snow; the change fades out over some forty thousandths of a radian. Returns each photograph's log gains, an eighth
    of the size."""
    q = 8
    who8, logs, sure = who[::q, ::q], [], []
    for one in made:
        a, w, s = (v.astype(np.float32) for v in one)
        bare = (w > 0) * (1 - np.clip(s, 0, 1)) ** 2 * hit
        g = blur(bare.astype(np.float32), 2.2)
        logs.append((blur(np.log(np.maximum(a, 0.003)) * bare[..., None].astype(np.float32), 2.2) / np.maximum(g, 1e-4)[..., None])[::q, ::q])
        sure.append(g[::q, ::q])
    step, at = [np.zeros(who8.shape + (3,), np.float32) for _ in made], [np.zeros(who8.shape, np.float32) for _ in made]
    for dy, dx in ((0, 1), (1, 0), (0, 2), (2, 0)):
        u, v = who8[:who8.shape[0] - dy, :who8.shape[1] - dx], who8[dy:, dx:]
        y, x = np.nonzero((u != v) & (u >= 0) & (v >= 0))
        for one in range(len(made)):
            for two in range(len(made)):
                m = (u[y, x] == one) & (v[y, x] == two)
                if one == two or not m.any():
                    continue
                a, b = (y[m], x[m]), (y[m] + dy, x[m] + dx)
                both = (sure[one][a] > 0.12) & (sure[two][b] > 0.12)
                a, b = (a[0][both], a[1][both]), (b[0][both], b[1][both])
                e = np.clip(logs[two][b] - logs[one][a], -0.9, 0.9)
                for k, place, sign in ((one, a, 0.5), (two, b, -0.5)):
                    np.add.at(step[k], place, sign * e)
                    np.add.at(at[k], place, 1.0)
    gains = []
    for k in range(len(made)):
        total, many = np.zeros(who8.shape + (3,), np.float32), np.zeros(who8.shape, np.float32)
        for sigma, weight in ((3.0, 1.0), (12.0, 0.05)):
            s = (sigma / MRAD[1] / q, sigma / MRAD[0] / q)
            total += weight * ndimage.gaussian_filter(step[k], s + (0,))
            many += weight * ndimage.gaussian_filter(at[k], s)
        away = ndimage.distance_transform_edt(at[k] == 0) * q * MRAD[1] if at[k].any() else np.full(who8.shape, 1e3)
        gains.append((total / np.maximum(many, 1e-7)[..., None] * (smooth(45, 0, away) * (many > 1e-6))[..., None]).astype(np.float32))
    return gains


def into_the_sky(a, hit):
    """Colours of the land drawn on into the sky, coarser the farther, so that no level of detail mixes sky into a crest."""
    levels = [(a * hit[..., None], hit.astype(np.float32))]
    while min(levels[-1][1].shape) > 2:
        c, w = levels[-1]
        levels.append(tuple(b[0::2, 0::2] + b[1::2, 0::2] + b[0::2, 1::2] + b[1::2, 1::2] for b in (c, w)))
    up = levels[-1][0] / np.maximum(levels[-1][1], 1e-6)[..., None]
    for c, w in reversed(levels[:-1]):
        t = np.minimum(w, 1.0)[..., None]
        up = c / np.maximum(w, 1e-6)[..., None] * t + up.repeat(2, 0).repeat(2, 1)[:c.shape[0], :c.shape[1]] * (1 - t)
    return np.where(hit[..., None], a, up)


def join():
    t0, land = time.time(), Land()
    hit, points = view(land)
    height = points[..., 1]
    base, wood, old_snow = reference(land, hit, points)
    names = [n for n in PHOTOS if os.path.exists(os.path.join(LAID, n + ".npz"))]
    made, best, who = [], np.zeros(hit.shape, np.float32), np.full(hit.shape, -1, np.int8)
    for i, name in enumerate(names):
        a, w, s = colours(name, hit, height, base, wood, old_snow)
        more = w > best
        best[more], who[more] = w[more], i
        made.append((a.astype(np.float16), w.astype(np.float16), s.astype(np.float16)))
        print(f"  {name}, {time.time() - t0:.0f} s", flush=True)
    snowy = np.full(hit.shape, np.nan, np.float32)
    gains, out, total = level_seams(made, who, hit), np.zeros(base.shape, np.float32), np.zeros(hit.shape, np.float32)
    # The best picture has the say; at the seams two of them pass into each other over a few texels.
    for i, (a, w, s) in enumerate(made):
        a, w, s = (v.astype(np.float32) for v in (a, w, s))
        share = ndimage.gaussian_filter((who == i).astype(np.float32), (4.0, 2.5)) * (w > 0) * np.clip(w / (0.05 * PHOTOS[names[i]]["trust"]), 0, 1)
        gain = ndimage.uniform_filter(gains[i].repeat(8, 0).repeat(8, 1), (8, 8, 0))
        out += a * np.exp(gain * (1 - s[..., None])) * share[..., None]
        total += share
        if not PHOTOS[names[i]].get("low"):
            snowy[who == i] = s[who == i]
        print(f"  {names[i]} gives {100 * (who == i).sum() / hit.sum():.1f} % of the view", flush=True)
    total, out = total * hit, out * hit[..., None]
    # Thin gaps between what the photographs show, and the rim under the sky, whose masks are a little wide: the colours beside them are drawn on over them.
    known = np.clip(total / 0.35, 0, 1) * (total > 0.02)
    a = np.where(total[..., None] > 1e-3, out / np.maximum(total, 1e-3)[..., None], 0)
    sure = known > 0.6
    lone, at = ndimage.distance_transform_edt(~sure, return_indices=True)
    thin = ndimage.binary_closing(np.pad(sure, 16), iterations=8)[16:-16, 16:-16] & (lone <= 9)
    fill = (thin | ((ndimage.distance_transform_edt(hit) < 16) & (lone < 18))) & hit
    a = np.where(fill[..., None], a * known[..., None] + a[at[0], at[1]] * (1 - known[..., None]), a)
    # Where they end on an open slope the aerial picture takes over in patches, for a mask's straight edge would be seen from the road.
    ends = ndimage.binary_opening(hit & ~fill & (total <= 0.02), iterations=12)
    rng = np.random.default_rng(9809)
    patch = sum(k * ndimage.gaussian_filter(rng.normal(size=hit.shape), s) * s[0] ** 0.5 * s[1] ** 0.5 for k, s in ((1.0, (4.0, 7.0)), (1.2, (12.0, 22.0)))).astype(np.float32)
    reach = 34.0 + 14.0 * np.clip(patch / patch.std(), -2, 2)
    known = np.maximum(known, fill) * smooth(-5, 5, ndimage.distance_transform_edt(~ends) - reach)
    # The valley's floor and what lies beyond the photographs' ends stay the aerial picture's.
    azimuth = (A0 + (np.arange(SIZE[0]) + 0.5) / SIZE[0] * (A1 - A0))[None]
    known = known * smooth(16, 48, height) * smooth(VALLEY["holds"][0] - 0.1, VALLEY["holds"][0] + 0.5, azimuth) * smooth(VALLEY["holds"][1] + 0.3, VALLEY["holds"][1] - 0.3, azimuth)
    a = a * known[..., None] + base * (1 - known[..., None])
    # A pixel of the game is four of these texels wide and swallows some of the finest detail: that much is raised beforehand. Much more, and the rock looks sharpened by a computer.
    l, whole = np.log(np.maximum(a @ LIGHT, 0.003)), hit.astype(np.float32)
    fine, wide = (ndimage.gaussian_filter(l * whole, s) / np.maximum(ndimage.gaussian_filter(whole, s), 1e-3) for s in (3.1, 6.2))
    a = into_the_sky(np.clip(a * np.exp(np.clip(0.30 * (l - fine) + 0.15 * (fine - wide), -0.7, 0.4))[..., None], 0, 1), hit)
    Image.fromarray((to_srgb(a) * 255 + 0.5).astype(np.uint8)).save(os.path.join(OUT, "range_valley.png"))
    print(f"range_valley.png, {time.time() - t0:.0f} s", flush=True)
    del made, gains, out
    june(points, snowy, hit)


# ---- June's snow -----------------------------------------------------------------------------------------------------------

def shape_of(h, sky, wood, snow):
    """What the rule knows of a place, on 8 m cells: height, steepness, hollows of three sizes, the bearing in broad and in detail, the sky it sees, wood, the snow of late July."""
    fine, wide, broad, vast = (ndimage.gaussian_filter(h, s / 8.0, truncate=3.0) for s in (12.0, 40.0, 100.0, 300.0))
    (gz, gx), (wz, wx) = np.gradient(fine, 8.0), np.gradient(broad, 8.0)
    a, b = 1 / np.sqrt(1 + wx * wx + wz * wz), 1 / np.sqrt(1 + gx * gx + gz * gz)
    return [h, np.hypot(gx, gz), (wide - fine) / 10, (broad - fine) / 25, (vast - wide) / 60, -wx * a, -wz * a, -gx * b, -gz * b, sky, wood, snow]


def squares(z, may):
    """The terms of the rule: every number, their products by twos, and whether the photograph was a May one (more snow, lower down)."""
    n = z.shape[1]
    return np.column_stack([np.ones(len(z), np.float32), z, may] + [z[:, i] * z[:, j] for i in range(n) for j in range(i, n)]).astype(np.float32)


def learn(terms, y, ridge=30.0):
    """Logistic regression by reweighted least squares."""
    w = np.zeros(terms.shape[1])
    for _ in range(8):
        p = 1 / (1 + np.exp(-np.clip(terms @ w, -12, 12)))
        a = ((terms * np.maximum(p * (1 - p), 1e-3).astype(np.float32)[:, None]).T @ terms).astype(np.float64)
        a[np.arange(len(a)), np.arange(len(a))] += ridge
        w += np.linalg.solve(a, (terms.T @ (y - p)).astype(np.float64) - ridge * w)
    return w


def june(points, snowy, hit):
    """work/june.npz: June's snow in 8 m steps, 0 to 255 with its edge at one half: the photographs' own where they look, elsewhere the rule. For the square's range side and its northern end."""
    t0 = time.time()
    x0, z0, columns, rows = 4096, -24576, 2560, 6144
    r0, c0 = int((z0 + SIDE) // 8), int((x0 + SIDE) // 8)
    cut = (slice(r0, r0 + rows), slice(c0, c0 + columns))
    h = np.array(np.load(os.path.join(WORK, "land4.npy"), mmap_mode="r")[::2, ::2][cut]).astype(np.float32)
    kind = np.asarray(np.load(os.path.join(WORK, "class.npy"), mmap_mode="r")[cut]).astype(np.float32) / 255.0
    square = shape_of(h, np.asarray(np.load(os.path.join(WORK, "prep_sky.npy"), mmap_mode="r")[cut]).astype(np.float32), kind[..., 2], kind[..., 0])
    ok = np.isfinite(snowy) & hit & (points[..., 1] > 350)
    ok[::2], ok[:, ::2] = False, False
    q, s = points[ok], snowy[ok]
    azimuth = np.degrees(np.arctan2(q[:, 2] - EYE[2], q[:, 0] - EYE[0]))
    r, c = np.clip(((q[:, 2] - z0) / 8).round().astype(int), 0, rows - 1), np.clip(((q[:, 0] - x0) / 8).round().astype(int), 0, columns - 1)
    known = np.stack([f[r, c] for f in square], 1)
    mean, spread = known.mean(0), known.std(0) + 1e-6
    may = ((azimuth < 13.5) | ((azimuth > 44.4) & (azimuth < 57.5))).astype(np.float32)
    w = learn(squares((known - mean) / spread, may)[::3], (s > 0.5).astype(np.float32)[::3])

    def rule(shape, may):
        out = np.empty(shape[0].shape, np.float32)
        for k in range(0, len(out), 256):
            z = np.stack([f[k:k + 256].reshape(-1) for f in shape], 1)
            out[k:k + 256] = (squares(np.clip((z - mean) / spread, -3.5, 3.5), may[k:k + 256].reshape(-1).astype(np.float32)) @ w).reshape(-1, out.shape[1])
        return np.clip(out, -5, 5)

    def patches(size, seed):
        """Snow lies in patches of 30 to 120 metres, which no shape of the land on this grid tells."""
        rng = np.random.default_rng(seed)
        a, b = noise(size, 4.0, rng, 3), noise(size, 14.0, rng, 2)
        return 0.9 * (a - a.mean()) / a.std() + 0.7 * (b - b.mean()) / b.std()

    def packed(score, shape, near=0.0):
        score = score - smooth(0.45, 0.8, shape[10]) * (1 - near) * 2.5                       # among trees it is hidden
        score = np.where(shape[0] < 420, np.minimum(score, -6 * smooth(420, 330, shape[0])), score)
        return np.clip(np.round((0.5 + score / 8) * 255), 0, 255).astype(np.uint8)
    # The rule for May round the May photographs, for June elsewhere, passing over three degrees.
    a = np.degrees(np.arctan2((np.arange(rows) * 8.0 + z0)[:, None], (np.arange(columns) * 8.0 + x0)[None]))
    score = rule(square, np.clip((14.5 - a) / 3, 0, 1) + np.clip((a - 43) / 3, 0, 1) * np.clip((60 - a) / 3, 0, 1)) + patches((rows, columns), 9807)
    total, many = np.zeros(score.shape, np.float32), np.zeros(score.shape, np.float32)
    np.add.at(total, (r, c), s)
    np.add.at(many, (r, c), 1.0)
    near = np.clip(many, 0, 1)
    score = score * (1 - near) + near * (total / np.maximum(many, 1) - 0.5) * 8
    n = np.load(os.path.join(WORK, "north.npz"))
    i, j = (np.clip(((v - low) / (high - low) * n["snow"].shape[0]).astype(int), 0, n["snow"].shape[0] - 1) for v, low, high in ((n["z"], *NORTH[2:]), (n["x"], *NORTH[:2])))
    size = n["h"].shape
    north = shape_of(n["h"].astype(np.float32), n["sky"].repeat(2, 0).repeat(2, 1)[:size[0], :size[1]], n["wood"][np.ix_(i, j)], n["snow"][np.ix_(i, j)])
    np.savez_compressed(os.path.join(WORK, "june.npz"), square=packed(score, square, near), square_at=np.array([x0, z0]),
                        north=packed(rule(north, np.zeros(size)) + patches(size, 9808), north), north_at=np.array([n["x"][0], n["z"][0]]))
    print(f"june.npz from {len(s)} texels, {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    what, more = sys.argv[1], sys.argv[2:]
    {"fetch": lambda: fetch(more), "pose": lambda: pose(Land(), more), "lay": lambda: lay(more), "join": join}[what]()
