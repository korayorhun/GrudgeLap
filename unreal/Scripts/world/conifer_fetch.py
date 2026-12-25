"""Downloads the CC0 scans the conifers' bark is made of (ambientCG, Poly Haven) into Import/World/Conifer/_src.
Usage: python -I conifer_fetch.py [out folder]"""
import io
import json
import os
import sys
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World", "Conifer", "_src"))
HEADERS = {"User-Agent": "Mozilla/5.0 (asset fetch)"}      # a plain client name: nothing about the project goes out
AMBIENT = ("Bark004", "Bark014")
POLY = ("rough_wood",)
KINDS = ("Diffuse", "nor_gl", "Rough", "AO", "Displacement")


def get(url, tries=5):
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=300) as r:
                return r.read()
        except OSError:
            if attempt == tries - 1:
                raise
            time.sleep(3 * (attempt + 1))


def main():
    for name in AMBIENT:
        folder = os.path.join(OUT, name)
        done = os.path.join(folder, "done")
        if os.path.exists(done):
            continue
        os.makedirs(folder, exist_ok=True)
        archive = zipfile.ZipFile(io.BytesIO(get(f"https://ambientcg.com/get?file={name}_2K-JPG.zip")))
        for entry in archive.namelist():
            base = os.path.basename(entry)      # flat names only: nothing in an archive may choose its own folder
            if base.lower().endswith((".jpg", ".png")):
                with open(os.path.join(folder, base), "wb") as f:
                    f.write(archive.read(entry))
        open(done, "w").close()
        print(name, sorted(os.listdir(folder)), flush=True)
    for name in POLY:
        folder = os.path.join(OUT, name)
        done = os.path.join(folder, "done")
        if os.path.exists(done):
            continue
        os.makedirs(folder, exist_ok=True)
        files = json.loads(get(f"https://api.polyhaven.com/files/{name}"))
        for kind in KINDS:
            if kind not in files:
                print("  no", kind, "for", name)
                continue
            f = files[kind]["2k"]
            f = f.get("jpg") or f.get("png")
            with open(os.path.join(folder, os.path.basename(f["url"])), "wb") as out:
                out.write(get(f["url"]))
        open(done, "w").close()
        print(name, sorted(os.listdir(folder)), flush=True)


if __name__ == "__main__":
    main()
