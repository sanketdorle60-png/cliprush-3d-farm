import os, json, re, base64, subprocess, urllib.request

K = os.environ.get("NVIDIA_API_KEY", "").strip()
T = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
C = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TOPIC = os.environ.get("TOPIC", "Napoleon at the Battle of Eylau 1807").strip()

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

def extract_bytes(obj):
    if isinstance(obj, str):
        if obj.startswith("http"): return urllib.request.urlopen(obj, timeout=60).read()
        if len(obj) > 2000: return base64.b64decode(obj.split(",", 1)[1] if "," in obj else obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            b = extract_bytes(v)
            if b: return b
    elif isinstance(obj, list):
        for v in obj:
            b = extract_bytes(v)
            if b: return b
    return b""

def gen_img(p, out):
    url = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux-3-image-klein"
    style = ", 2D flat vector cartoon illustration, bold black ink outlines, warm parchment and muted historical palette, clean editorial animation style, vertical 9:16"
    safe = "2D flat vector cartoon illustration of an antique historical parchment map with compass and mountain terrain, bold black ink outlines, warm cinematic lighting, vertical 9:16"
    for prompt in (p[:1200] + style, safe):
        try:
            r = urllib.request.Request(url, data=json.dumps({"prompt": prompt, "width": 768, "height": 1280, "steps": 20}).encode(), headers={"Authorization": f"Bearer {K}", "Accept": "application/json", "Content-Type": "application/json"})
            b = extract_bytes(json.loads(urllib.request.urlopen(r, timeout=150).read()))
            if len(b) > 10000: open(out, "wb").write(b); return
        except Exception as e: print("NIM retry:", e)
    raise RuntimeError("NIM image failed")

def main():
    os.makedirs("work", exist_ok=True)
    tg(f"📜 History Shorts Studio started: {TOPIC}")
    sys_p = 'Return ONLY valid JSON (no markdown): {"title":"5 word hook","stamp":"PLACE, YEAR_","scenes":[{"narration":"punchy 8-12 word sentence","prompt":"safe family-friendly 2D cartoon historical scene description"}]}. Make 5 scenes. Avoid graphic violence words.'
    raw = chat([{"role": "system", "content": sys_p}, {"role": "user", "content": TOPIC}]).strip()
    if "```" in raw: raw = raw.split("```")[1].replace("json", "", 1).strip()
    plan = json.loads(raw)
    stamp = re.sub(r"[^A-Za-z0-9, _-]", "", plan.get("stamp", "HISTORY_"))
    clips = []
    for i, sc in enumerate(plan["scenes"][:5]):
        img, mp3, srt, mp4 = f"work/s{i}.jpg", f"work/s{i}.mp3", f"work/s{i}.srt", f"work/c{i}.mp4"
        gen_img(sc["prompt"], img)
        subprocess.run(["edge-tts", "--voice", "en-GB-RyanNeural", "--rate=+5%", "--text", sc["narration"], "--write-media", mp3, "--write-subtitles", srt], check=True)
        dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", mp3]).decode().strip())
        fr = max(30, int(dur * 30))
        vf = f"scale=1280:2276:force_original_aspect_ratio=increase,crop=1280:2276,zoompan=z='min(zoom+0.0012,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30,drawtext=text='{stamp}':fontcolor=white:fontsize=40:x=50:y=90:box=1:boxcolor=black@0.6:boxborderw=12,subtitles={srt}:force_style='FontName=DejaVu Sans,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=3,Bold=1,Alignment=2,MarginV=110'"
        subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", img, "-i", mp3, "-vf", vf, "-t", str(dur), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", mp4], check=True)
        clips.append(mp4)
    open("work/cat.txt", "w").writelines(f"file '{os.path.abspath(c)}'\n" for c in clips)
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "work/cat.txt", "-c", "copy", "history_final.mp4"], check=True)
    subprocess.run(["curl", "-sS", "-X", "POST", f"https://api.telegram.org/bot{T}/sendVideo", "-F", f"chat_id={C}", "-F", "video=@history_final.mp4", "-F", f"caption=📜 {plan.get('title', TOPIC)} #history #shorts"], check=False)

if __name__ == "__main__":
    try: main()
    except Exception as e: tg(f"❌ History Studio failed:\n{e}"); raise
