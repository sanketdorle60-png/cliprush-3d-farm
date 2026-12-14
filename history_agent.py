import os, json, re, glob, time, base64, hashlib, asyncio, subprocess, urllib.request, urllib.parse, urllib.error, edge_tts

K = os.environ.get("NVIDIA_API_KEY", "").strip()
T = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
C = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TOPIC = os.environ.get("TOPIC", "Chhatrapati Shivaji Maharaj at the Battle of Pratapgad in 1659").strip()
VOICE = "en-US-ChristopherNeural"

def tg(msg):
    if T and C:
        try:
            r = urllib.request.Request(f"https://api.telegram.org/bot{T}/sendMessage", data=json.dumps({"chat_id": C, "text": msg[:3900]}).encode(), headers={"Content-Type": "application/json"})
            urllib.request.urlopen(r, timeout=20)
        except: pass

def parse_json(raw):
    if not raw: raise ValueError("Empty LLM response")
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.S).strip()
    m = re.search(r"\{.*\}", cleaned, re.S)
    if not m: raise ValueError(f"No JSON found in: {cleaned[:160]}")
    return json.loads(m.group(0))

def chat_json(msgs, temp=0.45, max_tok=1800):
    models = ("meta/llama-3.3-70b-instruct", "qwen/qwen2.5-72b-instruct", "nvidia/nemotron-3-ultra-550b-a55b")
    for m in models:
        for use_rf in (True, False):
            try:
                body = {"model": m, "messages": msgs, "temperature": temp, "max_tokens": max_tok}
                if use_rf and "nemotron" not in m:
                    body["response_format"] = {"type": "json_object"}
                r = urllib.request.Request("https://integrate.api.nvidia.com/v1/chat/completions", data=json.dumps(body).encode(), headers={"Authorization": f"Bearer {K}", "Content-Type": "application/json"})
                raw = json.loads(urllib.request.urlopen(r, timeout=90).read())["choices"][0]["message"].get("content", "")
                return parse_json(raw)
            except Exception as e:
                print(f"Chat {m} (rf={use_rf}): {e}")
    raise RuntimeError("All chat models failed to return valid JSON")

def wiki_lookup(queries):
    snippets = []
    hdr = {"User-Agent": "ClipRushHistoryStudio/1.0 (automated historical research)"}
    for q in queries[:4]:
        try:
            url = (
                "https://en.wikipedia.org/w/api.php?action=query&generator=search"
                f"&gsrsearch={urllib.parse.quote(q)}&gsrlimit=1&prop=extracts"
                "&exchars=2400&explaintext=1&format=json"
            )
            data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=20).read())
            pages = data.get("query", {}).get("pages", {})
            for p in pages.values():
                title = p.get("title", q)
                ext = p.get("extract", "").strip()
                if ext:
                    snippets.append(f"=== SOURCE: {title} ===\n{ext}")
        except Exception as e:
            print(f"Wiki lookup skip ({q}): {e}")
    return "\n\n".join(snippets)

def research_plot(topic):
    q_sys = 'Extract 3 concise English Wikipedia search queries for this historical event. Return ONLY JSON: {"queries": ["q1", "q2", "q3"]}'
    q_plan = chat_json([{"role": "system", "content": q_sys}, {"role": "user", "content": topic}], temp=0.1, max_tok=250)
    archive = wiki_lookup(q_plan.get("queries", [topic]))
    sys_r = (
        "You are a strict military historian. Extract the exact true sequence of events from the archive records. "
        'Return ONLY JSON: {"year":"YEAR","place":"PLACE","key_facts":["fact 1","fact 2","fact 3","fact 4","fact 5","fact 6"]}'
    )
    return chat_json([{"role": "system", "content": sys_r}, {"role": "user", "content": f"TOPIC: {topic}\n\nRECORDS:\n{archive[:8000]}"}], temp=0.15, max_tok=900)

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

def gen_img(visual_scene, out):
    style = (
        ", high-contrast ink and saffron-gold graphic novel illustration, dramatic backlit silhouettes, "
        "deep obsidian shadows, warm antique parchment sky, blazing amber rim lighting, woodcut engraving texture, "
        "clean artwork with zero text or letters, vertical 9:16"
    )
    safe = (
        "high-contrast ink and saffron-gold graphic novel illustration of a towering ancient stone mountain fortress "
        "on misty cliffs with fluttering saffron banners at golden sunrise, dramatic silhouettes, no text, vertical 9:16"
    )
    prompt = visual_scene[:280].strip() + style
    attempts = [
        ("https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux-3-image-klein", {"prompt": prompt, "width": 768, "height": 1280, "steps": 24}),
        ("https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.2-klein-4b", {"prompt": prompt, "width": 768, "height": 1280, "steps": 4}),
        ("https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux-3-image-klein", {"prompt": safe, "width": 768, "height": 1280, "steps": 20}),
    ]
    last_err = "unknown"
    for idx, (url, payload) in enumerate(attempts):
        try:
            r = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Authorization": f"Bearer {K}", "Accept": "application/json", "Content-Type": "application/json"})
            b = extract_bytes(json.loads(urllib.request.urlopen(r, timeout=150).read()))
            if len(b) > 10000:
                open(out, "wb").write(b)
                time.sleep(1.5)
                return
        except urllib.error.HTTPError as e:
            last_err = f"HTTP {e.code}: {e.read().decode(errors='ignore')[:180]}"
            time.sleep(4 * (idx + 1))
        except Exception as e:
            last_err = str(e)
            time.sleep(3)
    raise RuntimeError(f"NIM image failed ({last_err})")

async def synth_beat(text, out_mp3, rate, pitch):
    try:
        comm = edge_tts.Communicate(text, VOICE, rate=rate, pitch=pitch, volume="+10%", boundary="WordBoundary")
    except TypeError:
        comm = edge_tts.Communicate(text, VOICE, rate=rate, pitch=pitch, volume="+10%")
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
        ("+10%", "-3Hz"),
        ("+6%", "-4Hz"),
        ("+7%", "-4Hz"),
        ("+9%", "-3Hz"),
        ("+10%", "-3Hz"),
        ("+1%", "-7Hz"),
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
        pad = 0.16 if i < len(scenes) - 1 else 0.0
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
        "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Volatile%20Reaction.mp3",
        "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Dark%20Times.mp3",
    ):
        try:
            b = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
            if len(b) > 50000: open(out_mp3, "wb").write(b); return out_mp3
        except Exception as e: print("BGM skip:", e)
    return None

def main():
    os.makedirs("work", exist_ok=True)
    tg(f"⚔️ Forging Ink & Gold Chronicle Short:\n{TOPIC}")
    facts = research_plot(TOPIC)

    sys_p = (
        'Return ONLY valid JSON: {"title":"5-word fierce viral US YouTube Shorts title","stamp":"PLACE, YEAR_","scenes":[{"narration":"10-14 word intense, prideful American storytelling line","visual":"short concrete silhouette/wide-shot scene description under 35 words"}]}. '
        'Write 6 connected scenes that tell the REAL concrete historical events from KEY FACTS in order. '
        'NARRATION RULES: Sound fierce, intense, and deeply prideful—like a gripping war storyteller. Every single line MUST advance concrete plot events (numbers, traps, weapons, strategy, outcome). STRICTLY FORBID empty poetic filler like "twin suns", "royal tej", "glorious destiny", or "legend immortal". '
        'VISUAL RULES: Describe bold graphic silhouettes, mountain fortresses, fluttering saffron banners, cavalry charges on ridges, or dramatic weapons in shadow and gold light. NEVER ask for close-up faces, crowns, armor details, or text.'
    )
    plan = chat_json([{"role": "system", "content": sys_p}, {"role": "user", "content": f"TOPIC: {TOPIC}\nKEY FACTS: {json.dumps(facts)}"}], temp=0.45)
    scenes = plan["scenes"][:6]
    stamp = re.sub(r"[^A-Za-z0-9, _-]", "", plan.get("stamp", "PRATAPGAD, 1659_"))
    words, durs = build_dynamic_vo(scenes)
    total_dur = sum(durs)
    write_ass(words, "work/caps.ass")

    mots = [
        "zoompan=z='min(zoom+0.0032,1.26)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30",
        "zoompan=z='max(1.26-0.0032*on,1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30",
        "zoompan=z='1.22':x='min(on*2.2,iw-iw/zoom)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30",
        "zoompan=z='1.22':x='max(iw-iw/zoom-on*2.2,0)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30",
    ]
    clips = []
    for i, (sc, dur) in enumerate(zip(scenes, durs)):
        img, mp4 = f"work/s{i}.jpg", f"work/c{i}.mp4"
        gen_img(sc.get("visual", sc.get("action", "")), img)
        fr = max(30, int(dur * 30))
        vf = f"scale=1440:2560:force_original_aspect_ratio=increase,crop=1440:2560,{mots[i%4].format(fr=fr)},eq=contrast=1.12:saturation=1.15,vignette=PI/4.5"
        subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", img, "-vf", vf, "-t", f"{dur:.2f}", "-c:v", "libx264", "-pix_fmt", "yuv420p", mp4], check=True)
        clips.append(mp4)
    open("work/cat.txt", "w").writelines(f"file '{os.path.abspath(c)}'\n" for c in clips)
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "work/cat.txt", "-c", "copy", "work/raw.mp4"], check=True)
    bgm = get_bgm("work/bgm.mp3")
    vf_final = f"drawtext=text='{stamp}':fontcolor=#F5DEB3:fontsize=42:x=52:y=95:box=1:boxcolor=black@0.72:boxborderw=14,ass=work/caps.ass"
    vo_chain = "[1:a]equalizer=f=120:t=q:w=1.2:g=4,equalizer=f=2600:t=q:w=1.5:g=3,acompressor=threshold=-16dB:ratio=3.5:attack=5:release=60:makeup=3,loudnorm=I=-13:TP=-1.0:LRA=8[vo]"
    if bgm:
        af = f"{vo_chain};[2:a]volume=0.15,afade=t=in:st=0:d=1.0,afade=t=out:st={max(0,total_dur-1.5):.2f}:d=1.5[bg];[vo][bg]amix=inputs=2:duration=first:dropout_transition=2[a]"
        subprocess.run(["ffmpeg", "-y", "-i", "work/raw.mp4", "-i", "work/vo.mp3", "-stream_loop", "-1", "-i", bgm, "-vf", vf_final, "-filter_complex", af, "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "history_final.mp4"], check=True)
    else:
        subprocess.run(["ffmpeg", "-y", "-i", "work/raw.mp4", "-i", "work/vo.mp3", "-vf", vf_final, "-filter_complex", f"{vo_chain}", "-map", "0:v", "-map", "[vo]", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "history_final.mp4"], check=True)
    subprocess.run(["curl", "-sS", "-X", "POST", f"https://api.telegram.org/bot{T}/sendVideo", "-F", f"chat_id={C}", "-F", "video=@history_final.mp4", "-F", f"caption=⚔️ {plan.get('title', TOPIC)} #history #shorts #maratha"], check=False)

if __name__ == "__main__":
    try: main()
    except Exception as e: tg(f"❌ History Studio failed:\n{e}"); raise
