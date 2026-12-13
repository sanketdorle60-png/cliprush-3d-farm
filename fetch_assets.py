import os, urllib.request, json

os.makedirs("assets/asphalt", exist_ok=True)
os.makedirs("assets/rock", exist_ok=True)
os.makedirs("assets/shrub", exist_ok=True)

HEADERS = {"User-Agent": "ClipRush3DFarm/1.0"}

def fetch_json(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())

def download(url, dest):
    if os.path.exists(dest):
        return
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        f.write(r.read())
    print("Downloaded:", dest)

# Fetch 2K PBR Asphalt Texture Maps (Diffuse, Roughness, Normal)
asphalt_data = fetch_json("https://api.polyhaven.com/files/asphalt_02")
for map_key, fname in [("Diffuse", "diff.jpg"), ("Rough", "rough.jpg"), ("nor_gl", "norm.jpg")]:
    try:
        url = asphalt_data[map_key]["2k"]["jpg"]["url"]
        download(url, f"assets/asphalt/{fname}")
    except Exception as e:
        print(f"Skipping asphalt {map_key}: {e}")

# Fetch CC0 3D Boulder GLTF + external buffers/textures
def fetch_gltf_bundle(asset_id, out_dir):
    data = fetch_json(f"https://api.polyhaven.com/files/{asset_id}")
    gltf_info = data["gltf"]["1k"]["gltf"]
    download(gltf_info["url"], f"{out_dir}/model.gltf")
    for rel_path, meta in gltf_info.get("include", {}).items():
        full_path = os.path.join(out_dir, rel_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        download(meta["url"], full_path)

fetch_gltf_bundle("namaqualand_boulder_02", "assets/rock")
try:
    fetch_gltf_bundle("fern_02", "assets/shrub")
except Exception as e:
    print("Optional shrub skipped:", e)

print("✅ Poly Haven CC0 textures & 3D models ready")
