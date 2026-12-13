import os, sys, json, time, base64, random, glob, subprocess, urllib.request, urllib.error

NVIDIA_KEY = os.environ.get("NVIDIA_API_KEY", "").strip()
TG_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TG_CHAT = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
CAR_QUERY = os.environ.get("CAR_QUERY", "AUTO").strip()

CHAT_URL = "https://integrate.api.nvidia.com/v1/chat/completions"

def tg_msg(text):
    if not TG_TOKEN or not TG_CHAT:
        return
    try:
        data = json.dumps({"chat_id": TG_CHAT, "text": text}).encode()
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
            data=data, headers={"Content-Type": "application/json"}
        )
        urllib.request.urlopen(req, timeout=20)
    except Exception as e:
        print(f"Telegram notify skipped: {e}")

def tg_video(path, caption):
    if not TG_TOKEN or not TG_CHAT:
        print("No Telegram credentials; skipping push.")
        return
    cmd = [
        "curl", "-sS", "-X", "POST",
        f"https://api.telegram.org/bot{TG_TOKEN}/sendVideo",
        "-F", f"chat_id={TG_CHAT}",
        "-F", f"video=@{path}",
        "-F", f"caption={caption}"
    ]
    subprocess.run(cmd, check=False)

def nim_chat(messages, models=None, max_tokens=2048):
    models = models or [
        "nvidia/nemotron-3-ultra-550b-a55b",
        "nvidia/nemotron-3.5-lightning-30b-a3b",
        "meta/llama-3.3-70b-instruct"
    ]
    for m in models:
        try:
            payload = json.dumps({
                "model": m,
                "messages": messages,
                "temperature": 0.6,
                "max_tokens": max_tokens
            }).encode()
            req = urllib.request.Request(
                CHAT_URL, data=payload,
                headers={"Authorization": f"Bearer {NVIDIA_KEY}", "Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=90) as r:
                out = json.loads(r.read().decode())
                print(f"🧠 Brain responded via {m}")
                return out["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"⚠️ {m} failed ({e}), trying next...")
    raise RuntimeError("All NVIDIA NIM chat models failed.")

def pick_car():
    if CAR_QUERY and CAR_QUERY.upper() != "AUTO":
        return CAR_QUERY
    if os.path.exists("cars.txt"):
        cars = [l.strip() for l in open("cars.txt") if l.strip()]
        if cars:
            return random.choice(cars)
    return "BMW M5 F90 Competition"

def plan_storyboard(car):
    sys_p = (
        "You are a Forza Horizon / automotive cinematography director for vertical 9:16 YouTube Shorts. "
        "Return ONLY valid JSON (no markdown fences) with keys: "
        "'title' (punchy 4-6 word hook), 'setting' (e.g. rainy midnight Tokyo expressway or golden hour Alpine pass), "
        "and 'shots' (array of exactly 3 detailed photorealistic image prompts: "
        "1=low rear-3/4 rolling chase shot, 2=aggressive front-quarter wheel & wet asphalt reflection close-up, "
        "3=high-speed tunnel or mountain flyby with glowing taillights and motion blur)."
    )
    raw = nim_chat([
        {"role": "system", "content": sys_p},
        {"role": "user", "content": f"Create a 3-shot photorealistic Forza-grade vertical storyboard for: {car}"}
    ])
    raw = raw.strip()
    if "```" in raw:
        raw = raw.split("```")[1].replace("json", "", 1).strip()
    return json.loads(raw)

def generate_image(prompt, out_path):
    endpoints = [
        ("https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-dev",
         {"prompt": prompt, "mode": "base", "cfg_scale": 3.5, "width": 768, "height": 1344, "steps": 28, "seed": random.randint(1, 999999)}),
        ("https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-schnell",
         {"prompt": prompt, "width": 768, "height": 1344, "steps": 4, "seed": random.randint(1, 999999)}),
        ("https://ai.api.nvidia.com/v1/genai/stabilityai/stable-diffusion-3-medium",
         {"prompt": prompt, "cfg_scale": 5, "aspect_ratio": "9:16", "steps": 30, "seed": random.randint(1, 999999)})
    ]
    for url, body in endpoints:
        try:
            req = urllib.request.Request(
                url, data=json.dumps(body).encode(),
                headers={"Authorization": f"Bearer {NVIDIA_KEY}", "Accept": "application/json", "Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=120) as r:
                res = json.loads(r.read().decode())
                b64 = res.get("image") or (res.get("artifacts", [{}])[0].get("base64"))
                if b64:
                    with open(out_path, "wb") as f:
                        f.write(base64.b64decode(b64))
                    print(f"🎨 Keyframe saved via {url.split('/')[-1]} -> {out_path}")
                    return True
        except Exception as e:
            print(f"⚠️ Image endpoint {url.split('/')[-1]} failed: {e}")
    raise RuntimeError(f"Could not generate image for {out_path}")

def inspect_frame(img_path, car):
    try:
        b64 = base64.b64encode(open(img_path, "rb").read()).decode()
        reply = nim_chat(
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": f"Rate this {car} automotive shot 1-10 for photorealism, lighting, and framing. Reply ONLY JSON: {{\"score\": 8, \"fix\": \"\"}}"},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}
                ]
            }],
            models=["nvidia/nemotron-3.5-super-vl-120b-a12b", "nvidia/cosmos3-nano-reasoner", "meta/llama-3.2-11b-vision-instruct"],
            max_tokens=200
        )
        reply = reply.strip().strip("`").replace("json", "", 1).strip()
        data = json.loads(reply)
        print(f"👀 Eyes QA [{img_path}]: score={data.get('score')}/10")
        return int(data.get("score", 8)), data.get("fix", "")
    except Exception as e:
        print(f"👀 Eyes QA skipped ({e}), proceeding.")
        return 8, ""

def animate_shot(img_path, prompt, out_mp4, idx):
    # Try NVIDIA NIM Video (Wan 2.2 / SVD) first, fallback to cinematic FFmpeg motion
    b64 = base64.b64encode(open(img_path, "rb").read()).decode()
    try:
        req = urllib.request.Request(
            "https://ai.api.nvidia.com/v1/genai/stabilityai/stable-video-diffusion",
            data=json.dumps({"image": f"data:image/jpeg;base64,{b64}", "cfg_scale": 1.8, "seed": random.randint(1, 99999)}).encode(),
            headers={"Authorization": f"Bearer {NVIDIA_KEY}", "Accept": "application/json", "Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=180) as r:
            res = json.loads(r.read().decode())
            vid_b64 = res.get("video")
            if vid_b64:
                raw_mp4 = out_mp4.replace(".mp4", "_raw.mp4")
                open(raw_mp4, "wb").write(base64.b64decode(vid_b64))
                subprocess.run([
                    "ffmpeg", "-y", "-i", raw_mp4,
                    "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
                    "-t", "2.6", "-c:v", "libx264", "-pix_fmt", "yuv420p", out_mp4
                ], check=True)
                print(f"🎬 Video animated via NVIDIA NIM -> {out_mp4}")
                return
    except Exception as e:
        print(f"⚠️ NIM Video endpoint unavailable ({e}) — using cinematic FFmpeg camera rig.")

    # High-energy cinematic zoom/pan + subtle road shake fallback (always 1080x1920 @ 30fps)
    motions = [
        "zoompan=z='min(zoom+0.0022,1.22)':x='iw/2-(iw/zoom/2)+sin(on/5)*6':y='ih/2-(ih/zoom/2)':d=78:s=1080x1920:fps=30",
        "zoompan=z='1.18-0.002*on':x='iw/2-(iw/zoom/2)-on*1.2':y='ih/2-(ih/zoom/2)+cos(on/4)*5':d=78:s=1080x1920:fps=30",
        "zoompan=z='min(zoom+0.0028,1.26)':x='iw/2-(iw/zoom/2)+on*1.1':y='ih/2-(ih/zoom/2)+sin(on/3)*7':d=78:s=1080x1920:fps=30"
    ]
    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", img_path,
        "-vf", f"scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,{motions[idx % 3]},eq=contrast=1.08:saturation=1.12",
        "-t", "2.6", "-c:v", "libx264", "-pix_fmt", "yuv420p", out_mp4
    ], check=True)
    print(f"🎬 Cinematic motion clip built -> {out_mp4}")

def build_audio(out_wav):
    real_clips = glob.glob("audio/*.wav") + glob.glob("audio/*.mp3")
    if real_clips:
        pick = random.choice(real_clips)
        print(f"🔊 Using real exhaust audio: {pick}")
        subprocess.run(["ffmpeg", "-y", "-i", pick, "-t", "7.8", "-af", "afade=t=in:st=0:d=0.15,afade=t=out:st=7.4:d=0.4", out_wav], check=True)
        return
    print("🔊 No audio/*.wav found yet — generating aggressive twin-turbo V8 downshift track.")
    expr = (
        "0.52*(2*frac((46+44*mod(t,2.6))*t)-1)"
        "+0.38*(2*frac((92+88*mod(t,2.6))*t)-1)"
        "+0.28*sin(2*PI*(31+29*mod(t,2.6))*t)"
        "+0.85*(between(t,2.50,2.65)+between(t,5.10,5.25))*sin(2*PI*62*t)*exp(-18*mod(t,0.13))*(random(0)-0.5)"
    )
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", f"aevalsrc='{expr}':d=7.8:s=48000",
        "-af", "lowpass=f=480,highpass=f=32,acompressor=threshold=-14dB:ratio=6,aecho=0.6:0.4:45:0.25,afade=t=in:st=0:d=0.15,afade=t=out:st=7.4:d=0.4",
        out_wav
    ], check=True)

def main():
    os.makedirs("work", exist_ok=True)
    car = pick_car()
    tg_msg(f"🚀 ClipRush AI Studio started for: {car}")
    plan = plan_storyboard(car)
    print("📋 Storyboard:", json.dumps(plan, indent=2))

    clips = []
    for i, shot_prompt in enumerate(plan["shots"][:3]):
        img = f"work/shot_{i+1}.jpg"
        full_prompt = f"{shot_prompt}, photorealistic 8k automotive photography, Forza Horizon 5 ultra graphics, shot on Sony A7R IV, 35mm lens, dramatic lighting, vertical 9:16"
        generate_image(full_prompt, img)
        score, fix = inspect_frame(img, car)
        if score < 7 and fix:
            print(f"🔄 Regenerating shot {i+1} with Eyes fix: {fix}")
            generate_image(f"{full_prompt}, {fix}", img)
        mp4 = f"work/clip_{i+1}.mp4"
        animate_shot(img, shot_prompt, mp4, i)
        clips.append(mp4)

    with open("work/concat.txt", "w") as f:
        for c in clips:
            f.write(f"file '{os.path.abspath(c)}'\n")

    build_audio("work/exhaust.wav")
    final_mp4 = "cliprush_studio_final.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "work/concat.txt",
        "-i", "work/exhaust.wav",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", final_mp4
    ], check=True)

    caption = f"🔥 {plan.get('title', car)}\n🚗 {car}\n📍 {plan.get('setting', '')}\n#cars #forza #cliprush #shorts"
    tg_video(final_mp4, caption)
    print("✅ Done! Video delivered to Telegram.")

if __name__ == "__main__":
    main()
