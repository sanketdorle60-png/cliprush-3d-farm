import os, json, re, glob, time, base64, asyncio, subprocess, urllib.request, urllib.error, edge_tts

K = os.environ.get("NVIDIA_API_KEY", "").strip()
AGNES_K = os.environ.get("AGNES_API_KEY", "").strip()
T = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
C = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TOPIC = os.environ.get("TOPIC", "Chhatrapati Shivaji Maharaj at Pratapgad 1659").strip()
VOICE = "en-US-ChristopherNeural"

def tg(msg):
    if T and C:
        try:
            r = urllib.request.Request(f"https://api.telegram.org/bot{T}/sendMessage", data=json.dumps({"chat_id": C, "text": msg[:3900]}).encode(), headers={"Content-Type": "application/json"})
            urllib.request.urlopen(r, timeout=20)
        except: pass

def chat(msgs):
    for m in ("nvidia/nemotron-3-ultra-550b-a55b", "meta/llama-3.3-70b-instruct"):
        try:
            r = urllib.request.Request("https://integrate.api.nvidia.com/v1/chat/completions", data=json.dumps({"model": m, "messages": msgs, "temperature": 0.65, "max_tokens": 1600}).encode(), headers={"Authorization": f"Bearer {K}", "Content-Type": "application/json"})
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
    style = ", 2D flat vector cartoon illustration, bold black ink outlines, dramatic cinematic lighting, Maratha historical art style, vertical 9:16"
    safe = "2D flat vector cartoon illustration of an ancient stone mountain fortress in India at sunrise with dramatic clouds, bold black ink outlines, vertical 9:16"
    for prompt in (p[:1200] + style, safe):
        try:
            r = urllib.request.Request(url, data=json.dumps({"prompt": prompt, "width": 768, "height": 1280, "steps": 20}).encode(), headers={"Authorization": f"Bearer {K}", "Accept": "application/json", "Content-Type": "application/json"})
            b = extract_bytes(json.loads(urllib.request.urlopen(r, timeout=150).read()))
            if len(b) > 10000: open(out, "wb").write(b); return
        except Exception as e: print("NIM retry:", e)
    raise RuntimeError("NIM image failed")

async def synth_beat(text, out_mp3, rate, pitch):
    try:
        comm = edge_tts.Communicate(text, VOICE, rate=rate, pitch=pitch, boundary="WordBoundary")
    except TypeError:
        comm = edge_tts.Communicate(text, VOICE, rate=rate, pitch=pitch)
    words = []
    with open(out_mp3, "wb") as f:
        async for ch in comm.stream():
            if ch["type"] == "audio": f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
    return words

def probe_dur(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path]).decode().strip())

def build_dynamic_vo(scenes):
    beats = [
        ("+8%", "-3Hz"),  # Scene 0: fast scroll-stopping hook
        ("+3%", "-5Hz"),  # Scene 1: setup
        ("+3%", "-5Hz"),  # Scene 2: escalation
        ("+4%", "-5Hz"),  # Scene 3: tension
        ("+5%", "-4Hz"),  # Scene 4: climax
        ("-4%", "-8Hz"),  # Scene 5: deep mic-drop twist ending
    ]
    all_words, durs, cursor = [], [], 0.0
    inputs, fparts = [], []
    for i, sc in enumerate(scenes):
        txt = sc["narration"].strip()
        mp3 = f"work/vo_{i}.mp3"
        rate, pitch = beats[min(i, len(beats) - 1)]
        w = asyncio.run(synth_beat(txt, mp3, rate, pitch))
        d = probe_dur(mp3)
        if not w:
            toks = txt.split()
            st = d / max(1, len(toks))
            w = [(j * st, (j + 1) * st, tk) for j, tk in enumerate(toks)]
        for ws, we, wt in w:
            all_words.append((cursor + ws, cursor + we, wt))
        pad = 0.15 if i < len(scenes) - 1 else 0.0
        durs.append(d + pad)
        cursor += d + pad
        inputs += ["-i", mp3]
        fparts.append(f"[{i}:a]apad=pad_dur={pad}[a{i}]" if pad > 0 else f"[{i}:a]anull[a{i}]")
    fparts.append("".join(f"[a{i}]" for i in range(len(scenes))) + f"concat=n={len(scenes)}:v=0:a=1[out]")
    subprocess.run(["ffmpeg", "-y"] + inputs + ["-filter_complex", ";".join(fparts), "-map", "[out]", "-c:a", "libmp3lame", "-q:a", "2", "work/vo.mp3"], check=True)
    return all_words, durs

def ts(sec):
    h, m = int(sec // 3600), int((sec % 3600) // 60)
    return f"{h}:{m:02d}:{sec % 60:05.2f}"

def write_ass(words, path):
    hdr = "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\nStyle: Cap,DejaVu Sans,70,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,2,0,1,6,3,2,60,60,260,1\n\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
    lines = [hdr]
    for i in range(0, len(words), 3):
        grp = words[i:i+3]
        s, e = grp[0][0], grp[-1][1] + 0.06
        parts = [w[2].upper() for w in grp]
        if len(parts) > 1: parts[-1] = "{\\c&H0000D7FF&}" + parts[-1] + "{\\c&H00FFFFFF&}"
        lines.append(f"Dialogue: 0,{ts(s)},{ts(e)},Cap,,0,0,0,,{' '.join(parts)}\n")
    open(path, "w").writelines(lines)

def get_bgm(out_mp3):
    local = glob.glob("audio/*.mp3")
    if local: return local[0]
    for u in (
        "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Dark%20Times.mp3",
        "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Volatile%20Reaction.mp3",
    ):
        try:
            b = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
            if len(b) > 50000: open(out_mp3, "wb").write(b); return out_mp3
        except Exception as e: print("BGM skip:", e)
    return None

def try_agnes_clip(prompt, out_mp4):
    if not AGNES_K: return False
    hdr = {"Authorization": f"Bearer {AGNES_K}", "Content-Type": "application/json"}
    payload = {"model": "agnes-video-2.5-flash", "mode": "text", "prompt": prompt[:500] + ", 2D ink cartoon animation, 9:16", "seconds": "4", "size": "720P", "aspect_ratio": "9:16", "n": 1}
    res = None
    for _ in range(2):
        try:
            req = urllib.request.Request("https://apihub.agnes-ai.com/v1/videos", data=json.dumps(payload).encode(), headers=hdr)
            res = json.loads(urllib.request.urlopen(req, timeout=30).read())
            break
        except Exception:
            time.sleep(8)
    if not res: return False
    vid = res.get("video_id") or res.get("id")
    if not vid: return False
    poll_url = f"https://apihub.agnes-ai.com/agnesapi?video_id={vid}&model_name=agnes-video-2.5-flash"
    for _ in range(24):
        time.sleep(5)
        try:
            st = json.loads(urllib.request.urlopen(urllib.request.Request(poll_url, headers={"Authorization": f"Bearer {AGNES_K}"}), timeout=20).read())
            if st.get("status") == "completed":
                mp4_url = st.get("url") or st.get("video_url")
                if mp4_url:
                    open(out_mp4, "wb").write(urllib.request.urlopen(mp4_url, timeout=90).read())
                    return True
            elif st.get("status") == "failed":
                return False
        except Exception:
            pass
    return False

def main():
    os.makedirs("work", exist_ok=True)
    tg(f"⚔️ Shivaji Maharaj Short started:\n{TOPIC}")
    sys_p = (
        'Return ONLY valid JSON (no markdown): {"title":"5-word viral US YouTube Shorts title","stamp":"INDIA, YEAR_","scenes":[{"narration":"10-14 word punchy American English storytelling line","prompt":"safe family-friendly 2D cartoon scene description"}]}. '
        'Write 6 connected scenes for a mainstream US audience. Scene 1 MUST start with an immediate 3-second shock hook with a number or bold claim. '
        'Translate any Indian terms into clear visual context so a casual American viewer understands instantly. End Scene 6 with an unforgettable mic-drop twist. Avoid graphic violence words.'
    )
    raw = chat([{"role": "system", "content": sys_p}, {"role": "user", "content": TOPIC}]).strip()
    if "```" in raw: raw = raw.split("```")[1].replace("json", "", 1).strip()
    plan = json.loads(raw)
    scenes = plan["scenes"][:6]
    stamp = re.sub(r"[^A-Za-z0-9, _-]", "", plan.get("stamp", "INDIA, 1659_"))
    words, durs = build_dynamic_vo(scenes)
    total_dur = sum(durs)
    write_ass(words, "work/caps.ass")
    mots = [
        "zoompan=z='min(zoom+0.0028,1.24)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30",
        "zoompan=z='max(1.24-0.0028*on,1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30",
        "zoompan=z='1.20':x='min(on*2.0,iw-iw/zoom)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30",
        "zoompan=z='1.20':x='max(iw-iw/zoom-on*2.0,0)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30",
    ]
    clips = []
    for i, (sc, dur) in enumerate(zip(scenes, durs)):
        img, mp4, raw_ag = f"work/s{i}.jpg", f"work/c{i}.mp4", f"work/ag{i}.mp4"
        if try_agnes_clip(sc["prompt"], raw_ag):
            subprocess.run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", raw_ag, "-t", f"{dur:.2f}", "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,eq=contrast=1.08:saturation=1.12,vignette=PI/5", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", mp4], check=True)
        else:
            gen_img(sc["prompt"], img)
            fr = max(30, int(dur * 30))
            vf = f"scale=1440:2560:force_original_aspect_ratio=increase,crop=1440:2560,{mots[i%4].format(fr=fr)},eq=contrast=1.08:saturation=1.12,vignette=PI/5"
            subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", img, "-vf", vf, "-t", f"{dur:.2f}", "-c:v", "libx264", "-pix_fmt", "yuv420p", mp4], check=True)
        clips.append(mp4)
    open("work/cat.txt", "w").writelines(f"file '{os.path.abspath(c)}'\n" for c in clips)
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "work/cat.txt", "-c", "copy", "work/raw.mp4"], check=True)
    bgm = get_bgm("work/bgm.mp3")
    vf_final = f"drawtext=text='{stamp}':fontcolor=white:fontsize=42:x=52:y=95:box=1:boxcolor=black@0.65:boxborderw=14,ass=work/caps.ass"
    if bgm:
        af = f"[1:a]loudnorm=I=-14:TP=-1.5:LRA=11[vo];[2:a]volume=0.14,afade=t=in:st=0:d=1.2,afade=t=out:st={max(0,total_dur-1.5):.2f}:d=1.5[bg];[vo][bg]amix=inputs=2:duration=first:dropout_transition=2[a]"
        subprocess.run(["ffmpeg", "-y", "-i", "work/raw.mp4", "-i", "work/vo.mp3", "-stream_loop", "-1", "-i", bgm, "-vf", vf_final, "-filter_complex", af, "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "history_final.mp4"], check=True)
    else:
        subprocess.run(["ffmpeg", "-y", "-i", "work/raw.mp4", "-i", "work/vo.mp3", "-vf", vf_final, "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "history_final.mp4"], check=True)
    subprocess.run(["curl", "-sS", "-X", "POST", f"https://api.telegram.org/bot{T}/sendVideo", "-F", f"chat_id={C}", "-F", "video=@history_final.mp4", "-F", f"caption=⚔️ {plan.get('title', TOPIC)} #history #shorts #shivajimaharaj"], check=False)

if __name__ == "__main__":
    try: main()
    except Exception as e: tg(f"❌ History Studio failed:\n{e}"); raise
