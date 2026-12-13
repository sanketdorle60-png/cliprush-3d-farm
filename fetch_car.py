import os, random
q = os.environ.get("CAR_QUERY", "").strip()
if not q or q == "AUTO":
    cars = [l.strip() for l in open("cars.txt") if l.strip()]
    os.environ["CAR_QUERY"] = random.choice(cars)

import json, os, sys, urllib.parse, urllib.request, zipfile

TOKEN = os.environ.get("SKETCHFAB_API_TOKEN", "").strip()
QUERY = os.environ.get("CAR_QUERY", "BMW M5 F90").strip()
if not TOKEN:
    raise SystemExit("❌ Missing SKETCHFAB_API_TOKEN secret.")

AUTH_HEADERS = {"Authorization": f"Token {TOKEN}", "User-Agent": "cliprush-3d-farm/1.0"}

def api_get(url):
    req = urllib.request.Request(url, headers=AUTH_HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())

def download_file(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": "cliprush-3d-farm/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        while chunk := r.read(1024 * 256):
            f.write(chunk)

params = urllib.parse.urlencode({"type": "models", "q": QUERY, "downloadable": "true", "sort_by": "-likeCount"})
print(f"🔍 Searching Sketchfab for: {QUERY}")
results = api_get(f"https://api.sketchfab.com/v3/search?{params}").get("results", [])

for model in results[:10]:
    if model.get("price") is not None or not model.get("isDownloadable"):
        continue
    uid, name = model["uid"], model.get("name", model["uid"])
    creator = model.get("user", {}).get("username", "unknown")
    try:
        dl = api_get(f"https://api.sketchfab.com/v3/models/{uid}/download")
    except Exception:
        continue
    fmt = "glb" if "glb" in dl else ("gltf" if "gltf" in dl else None)
    if not fmt:
        continue
    size_mb = dl[fmt].get("size", 0) / (1024 * 1024)
    if size_mb > 75:
        continue
    print(f"⬇️ Downloading '{name}' by @{creator} ({fmt.upper()}, {size_mb:.1f} MB)...")
    if fmt == "glb":
        download_file(dl["glb"]["url"], "car.glb")
    else:
        download_file(dl["gltf"]["url"], "car.zip")
        os.makedirs("car_model", exist_ok=True)
        with zipfile.ZipFile("car.zip") as z:
            z.extractall("car_model")
        os.remove("car.zip")
    with open("credit.txt", "w") as f:
        f.write(f"Model: {name}\nCreator: @{creator}\nURL: https://sketchfab.com/3d-models/{uid}\n")
    print(f"✅ Ready! Credit saved for @{creator}")
    sys.exit(0)

raise SystemExit(f"❌ No free downloadable GLB/glTF model under 75 MB found for '{QUERY}'.")
