import os, json, time, base64, random, subprocess, urllib.request, urllib.parse

K = os.environ.get("NVIDIA_API_KEY", "").strip()
T = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
C = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
CAR = os.environ.get("CAR_QUERY", "BMW M5 F90 Competition").strip()

def tg(msg):
    if T and C:
        try:
            r = urllib.request.Request(f"https://api.telegram.org/bot{T}/sendMessage", data=json.dumps({"chat_id": C, "text": msg[:3900]}).encode(), headers={"Content-Type": "application/json"})
            urllib.request.urlopen(r, timeout=20)
        except: pass

def chat(msgs):
    for m in ("nvidia/nemotron-3-ultra-550b-a55b", "meta/llama-3.3-70b-instruct"):
        try:
            r = urllib.request.Request("https://integrate.api.nvidia.com/v1/chat/completions", data=json.dumps({"model": m, "messages": msgs, "temperature": 0.6, "max_tokens": 1500}).encode(), headers={"Authorization": f"Bearer {K}", "Content-Type": "application/json"})
            return json.loads(urllib.request.urlopen(r, timeout=90).read())["choices"][0]["message"]["content"]
        except Exception as e: print(f"Chat {m}: {e}")
    raise RuntimeError("All chat models failed")

def valid(b): return len(b) > 10000 and (b[:2] == b"\xff\xd8" or b[:4] in (b"\x89PNG", b"RIFF"))

def horde(p, out):
    h = {"apikey": "0000000000", "Content-Type": "application/json", "Client-Agent": "cliprush:1.0", "User-Agent": "Mozilla/5.0"}
    jid = json.loads(urllib.request.urlopen(urllib.request.Request("https://aihorde.net/api/v2/generate/async", data=json.dumps({"prompt": p[:500], "params": {"width": 576, "height": 1024, "steps": 20, "n": 1}, "nsfw": False, "r2": True}).encode(), headers=h), timeout=30).read())["id"]
    for _ in range(36):
        time.sleep(5)
        st = json.loads(urllib.request.urlopen(urllib.request.Request(f"https://aihorde.net/api/v2/generate/status/{jid}", headers=h), timeout=30).read())
        if st.get("done") and st.get("generations"):
            b = urllib.request.urlopen(urllib.request.Request(st["generations"][0]["img"], headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
            if valid(b): open(out, "wb").write(b); return True
    return False

def gen_img(p, out):
    errs = []
    for _ in range(2):
        try:
            r = urllib.request.Request("https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.2-klein-4b", data=json.dumps({"prompt": p, "width": 768, "height": 1344, "steps": 4, "seed": random.randint(1, 999999)}).encode(), headers={"Authorization": f"Bearer {K}", "Accept": "application/json", "Content-Type": "application/json"})
            res = json.loads(urllib.request.urlopen(r, timeout=90).read())
            b = base64.b64decode(res.get("image") or res["artifacts"][0]["base64"])
            if valid(b): open(out, "wb").write(b); return
        except Exception as e: errs.append(f"NIM:{e}"); time.sleep(3)
    q = urllib.parse.quote(p[:400])
    for m in ("flux", "turbo"):
        for _ in range(2):
            try:
                b = urllib.request.urlopen(urllib.request.Request(f"https://image.pollinations.ai/prompt/{q}?width=768&height=1344&model={m}&nologo=true&seed={random.randint(1,999999)}", headers={"User-Agent": "Mozilla/5.0"}), timeout=90).read()
                if valid(b): open(out, "wb").write(b); return
            except Exception as e: errs.append(f"Poll-{m}:{e}"); time.sleep(4)
    try:
        if horde(p, out): return
    except Exception as e: errs.append(f"Horde:{e}")
    raise RuntimeError("All 4 image tiers failed: " + " | ".join(errs[-3:]))

def main():
    os.makedirs("work", exist_ok=True)
    tg(f"🚀 ClipRush AI Studio started for: {CAR}")
    raw = chat([{"role": "system", "content": "Return ONLY valid JSON (no fences): {'title':'4-6 word hook','setting':'scene','shots':['shot1','shot2','shot3']} for 9:16 Forza car short."}, {"role": "user", "content": CAR}]).strip()
    if "```" in raw: raw = raw.split("```")[1].replace("json", "", 1).strip()
    plan = json.loads(raw)
    mots = ["zoompan=z='min(zoom+0.0022,1.22)':x='iw/2-(iw/zoom/2)+sin(on/5)*6':y='ih/2-(ih/zoom/2)':d=78:s=1080x1920:fps=30", "zoompan=z='1.18-0.002*on':x='iw/2-(iw/zoom/2)-on*1.2':y='ih/2-(ih/zoom/2)+cos(on/4)*5':d=78:s=1080x1920:fps=30", "zoompan=z='min(zoom+0.0028,1.26)':x='iw/2-(iw/zoom/2)+on*1.1':y='ih/2-(ih/zoom/2)+sin(on/3)*7':d=78:s=1080x1920:fps=30"]
    clips = []
    for i, sp in enumerate(plan["shots"][:3]):
        img, mp4 = f"work/s{i}.jpg", f"work/c{i}.mp4"
        gen_img(f"{sp}, photorealistic 8k Forza Horizon 5 automotive photography, Sony A7R IV, 9:16", img)
        subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", img, "-vf", f"scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,{mots[i%3]},eq=contrast=1.08:saturation=1.12", "-t", "2.6", "-c:v", "libx264", "-pix_fmt", "yuv420p", mp4], check=True)
        clips.append(mp4)
    open("work/cat.txt", "w").writelines(f"file '{os.path.abspath(c)}'\n" for c in clips)
    expr = "0.52*(2*frac((46+44*mod(t,2.6))*t)-1)+0.38*(2*frac((92+88*mod(t,2.6))*t)-1)+0.28*sin(2*PI*(31+29*mod(t,2.6))*t)"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"aevalsrc='{expr}':d=7.8:s=48000", "-af", "lowpass=f=480,highpass=f=32,aecho=0.6:0.4:45:0.25", "work/a.wav"], check=True)
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "work/cat.txt", "-i", "work/a.wav", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "cliprush_studio_final.mp4"], check=True)
    subprocess.run(["curl", "-sS", "-X", "POST", f"https://api.telegram.org/bot{T}/sendVideo", "-F", f"chat_id={C}", "-F", "video=@cliprush_studio_final.mp4", "-F", f"caption=🔥 {plan.get('title', CAR)} #forza #cliprush"], check=False)

if __name__ == "__main__":
    try: main()
    except Exception as e: tg(f"❌ ClipRush Studio failed:\n{e}"); raise
