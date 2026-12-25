"""The scans the cabins' tiles are made from (cabin_tiles.py), into Import/Cabin/Source: Poly Haven (CC0) and ambientCG (CC0), 2K JPEG.
Usage: python -I cabin_fetch.py"""
import concurrent.futures as cf
import io
import json
import os
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "Import", "Cabin", "Source")
UA = {"User-Agent": "Mozilla/5.0 (asset fetch)"}
POLYHAVEN = ("brown_leather", "leather_white", "leather_red_03", "leather_red_02", "scuba_suede", "velour_velvet", "terlenka", "poly_wool_herringbone", "cotton_jersey", "bi_stretch", "dirty_carpet",
             "walnut_veneer_02", "rosewood_veneer1", "smoked_walnut_veneer", "polar_fleece")
AMBIENTCG = ("Leather037", "Leather030", "Leather026", "Leather036D", "Leather035D", "Leather031", "Plastic012A", "Plastic018A", "Plastic004", "Rubber004", "Carpet012", "Fabric061", "Fabric083", "Fabric065", "Fabric030", "Fabric028")


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180).read()


def polyhaven(name):
    folder = os.path.join(OUT, name)
    os.makedirs(folder, exist_ok=True)
    files = json.loads(get(f"https://api.polyhaven.com/files/{name}"))
    for key, short in (("Diffuse", "diff"), ("nor_gl", "nor"), ("Rough", "rough"), ("AO", "ao"), ("Displacement", "disp")):
        path = os.path.join(folder, f"{short}.jpg")
        if key in files and not os.path.exists(path):
            res = "2k" if "2k" in files[key] else sorted(files[key])[0]
            open(path, "wb").write(get(files[key][res]["jpg"]["url"]))
    return name, sorted(os.listdir(folder))


def ambientcg(name):
    folder = os.path.join(OUT, name)
    os.makedirs(folder, exist_ok=True)
    if not os.path.exists(os.path.join(folder, "diff.jpg")):
        z = zipfile.ZipFile(io.BytesIO(get(f"https://ambientcg.com/get?file={name}_2K-JPG.zip")))
        for member in z.namelist():
            for end, short in (("_Color.jpg", "diff"), ("_NormalGL.jpg", "nor"), ("_Roughness.jpg", "rough"), ("_AmbientOcclusion.jpg", "ao"), ("_Displacement.jpg", "disp")):
                if member.endswith(end):
                    open(os.path.join(folder, f"{short}.jpg"), "wb").write(z.read(member))
    return name, sorted(os.listdir(folder))


if __name__ == "__main__":
    with cf.ThreadPoolExecutor(6) as pool:
        for job in [pool.submit(polyhaven, n) for n in POLYHAVEN] + [pool.submit(ambientcg, n) for n in AMBIENTCG]:
            try:
                print(*job.result())
            except Exception as error:   # one missing scan does not stop the others
                print("failed:", error)
