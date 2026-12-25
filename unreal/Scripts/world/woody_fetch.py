"""Downloads what the woody plants' bark is made of into Import/World/Woody/_src: CC0 scans (ambientCG, Poly Haven) and four
photographs of aspen trunks (iNaturalist open data; one CC0, three CC BY 4.0: named in the package's credits file).
Usage: python -I woody_fetch.py [out folder]"""
import io, json, os, sys, time, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World", "Woody", "_src"))
HEADERS = {"User-Agent": "Mozilla/5.0 (asset fetch)"}
AMBIENT = ("Bark001", "Bark005", "Bark007", "Bark015", "Bark010")
PHOTOS = {"224425964": "Whitney Brook Matson, CC BY 4.0", "214736902": "Richard Littauer, CC BY 4.0", "290103721": "Alexander Wentworth, CC BY 4.0", "18810795": "no rights reserved, CC0"}
POLY = ("metasequoia_bark", "chinese_cedar_bark", "rough_wood", "bark_willow_02")


def get(url, tries=5):
    for a in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=300) as r: return r.read()
        except OSError:
            if a == tries - 1: raise
            time.sleep(3 * (a + 1))


def main():
    for name in AMBIENT:
        d = os.path.join(OUT, name); done = os.path.join(d, "done")
        if os.path.exists(done): continue
        os.makedirs(d, exist_ok=True); z = zipfile.ZipFile(io.BytesIO(get(f"https://ambientcg.com/get?file={name}_2K-JPG.zip")))
        for n in z.namelist():
            b = os.path.basename(n)
            if b.lower().endswith((".jpg", ".png")): open(os.path.join(d, b), "wb").write(z.read(n))
        open(done, "w").close(); print(name, sorted(os.listdir(d)))
    for name in POLY:
        d = os.path.join(OUT, name); done = os.path.join(d, "done")
        if os.path.exists(done): continue
        os.makedirs(d, exist_ok=True); files = json.loads(get(f"https://api.polyhaven.com/files/{name}"))
        for kind in ("Diffuse", "nor_gl", "Rough", "AO", "Displacement"):
            if kind not in files: print("  no", kind, "for", name); continue
            f = files[kind]["2k"]; f = f.get("jpg") or f.get("png"); open(os.path.join(d, os.path.basename(f["url"])), "wb").write(get(f["url"]))
        open(done, "w").close(); print(name, sorted(os.listdir(d)))
    d = os.path.join(OUT, "aspen_photos"); os.makedirs(d, exist_ok=True)
    for number, who in PHOTOS.items():
        path = os.path.join(d, number + ".jpg")
        if os.path.exists(path): continue
        try: data = get(f"https://inaturalist-open-data.s3.amazonaws.com/photos/{number}/original.jpg", 1)
        except OSError: data = get(f"https://inaturalist-open-data.s3.amazonaws.com/photos/{number}/original.jpeg")
        open(path, "wb").write(data); print("photo", number, who, "https://www.inaturalist.org/photos/" + number)


if __name__ == "__main__": main()
