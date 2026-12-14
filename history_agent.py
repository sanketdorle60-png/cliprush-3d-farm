import os, json, re, glob, time, base64, asyncio, subprocess
import urllib.request, urllib.parse, urllib.error, edge_tts

K = os.environ.get("NVIDIA_API_KEY", "").strip()
T = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
C = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TOPIC = os.environ.get("TOPIC", "Chhatrapati Shivaji Maharaj at the Battle of Pratapgad in 1659").strip()
VOICE = "en-US-ChristopherNeural"

def tg(msg):
    if T and C:
        try:
            u = f"https://api.telegram.org/bot{T}/sendMessage"
            d = json.dumps({"chat_id": C, "text": msg[:3900]}).encode()
            urllib.request.urlopen(urllib.request.Request(u, data=d, headers={"Content-Type": "application/json"}), timeout=20)
        except Exception:
            pass

def parse_json(raw):
    if not raw:
        raise ValueError("Empty LLM response")
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.S).strip()
    m = re.search(r"\{.*\}", cleaned, re.S)
    if not m:
        raise ValueError(f"No JSON found in: {cleaned[:160]}")
    return json.loads(m.group(0))

def discover_nim_models():
    try:
        req = urllib.request.Request(
            "https://integrate.api.nvidia.com/v1/models",
            headers={"Authorization": f"Bearer {K}"},
        )
        data = json.loads(urllib.request.urlopen(req, timeout=20).read()).get("data", [])
        skip = ("embed", "rerank", "guard", "flux", "sdxl", "whisper", "parakeet", "clip", "ocr", "cosmos", "vila")
        found = []
        for item in data:
            mid = item.get("id", "")
            low = mid.lower()
            if mid and not any(s in low for s in skip) and any(k in low for k in ("nemotron", "qwen", "llama", "mistral", "deepseek", "gemma", "kimi")):
                found.append(mid)
        return found[:6]
    except Exception:
        return []

def chat_json(msgs, temp=0.45, max_tok=4096):
    pinned = [
        "nvidia/nemotron-3-ultra-550b-a55b",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        "nvidia/nemotron-3.5-lightning-30b-a3b",
    ]
    models = list(dict.fromkeys(pinned + discover_nim_models()))
    last_err = "unknown"
    for m in models:
        variants = [
            {"model": m, "messages": msgs, "temperature": temp, "max_tokens": max(max_tok, 4096), "chat_template_kwargs": {"enable_thinking": False}},
            {"model": m, "messages": msgs, "temperature": temp, "max_tokens": max(max_tok, 4096)},
        ]
        for body in variants:
            try:
                req = urllib.request.Request(
                    "https://integrate.api.nvidia.com/v1/chat/completions",
                    data=json.dumps(body).encode(),
                    headers={"Authorization": f"Bearer {K}", "Content-Type": "application/json"},
                )
                resp = json.loads(urllib.request.urlopen(req, timeout=110).read())
                raw = resp["choices"][0]["message"].get("content", "")
                return parse_json(raw)
            except urllib.error.HTTPError as e:
                last_err = f"HTTP {e.code} on {m}: {e.read().decode(errors='ignore')[:180]}"
                print("Chat retry:", last_err)
                if e.code in (429, 502, 503, 504):
                    time.sleep(4)
                elif e.code in (400, 404, 422):
                    continue
            except Exception as e:
                last_err = f"{type(e).__name__} on {m}: {e}"
                print("Chat retry:", last_err)
    raise RuntimeError(f"All chat models failed ({last_err})")

def wiki_lookup(queries):
    snippets = []
    hdr = {"User-Agent": "ClipRushHistoryStudio/1.0"}
    for q in queries[:4]:
        try:
            url = (
                "https://en.wikipedia.org/w/api.php?action=query&generator=search"
                f"&gsrsearch={urllib.parse.quote(q)}&gsrlimit=1&prop=extracts"
                "&exchars=2400&explaintext=1&format=json"
            )
            data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=20).read())
            for p in data.get("query", {}).get("pages", {}).values():
                ext = p.get("extract", "").strip()
                if ext:
                    snippets.append(f"=== SOURCE: {p.get('title', q)} ===\n{ext}")
        except Exception as e:
            print(f"Wiki skip ({q}): {e}")
    return "\n\n".join(snippets)

def research_story(topic):
    q_sys = 'Extract 3 concise English Wikipedia search queries for this historical event. Return ONLY JSON: {"queries": ["q1", "q2", "q3"]}'
    q_plan = chat_json([{"role": "system", "content": q_sys}, {"role": "user", "content": topic}], temp=0.1, max_tok=250)
    archive = wiki_lookup(q_plan.get("queries", [topic]))
    sys_r = (
        "You are a Maratha historian and 2D Indian historical animation character designer. "
        "Extract the exact true sequence of events from the archive records and define a clean, heroic 2D cel-shaded character look. "
        'Return ONLY JSON: {"year":"YEAR","place":"PLACE","key_facts":["fact 1","fact 2","fact 3","fact 4","fact 5","fact 6"],'
        '"character_design":"30-word clean 2D animated character look for the hero at this exact age (e.g. proud Indian warrior-king with sharp determined eyes, red crescent tilak, saffron Maratha pagadi turban, clean cream-and-gold angarkha tunic, pearl necklace, trimmed beard and upturned mustache)"}'
    )
    return chat_json([{"role": "system", "content": sys_r}, {"role": "user", "content": f"TOPIC: {topic}\n\nRECORDS:\n{archive[:8000]}"}], temp=0.15, max_tok=1000)

def extract_bytes(obj):
    if isinstance(obj, str):
        if obj.startswith("http"):
            return urllib.request.urlopen(obj, timeout=60).read()
        if len(obj) > 2000:
            return base64.b64decode(obj.split(",", 1)[1] if "," in obj else obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            b = extract_bytes(v)
            if b:
                return b
    elif isinstance(obj, list):
        for v in obj:
            b = extract_bytes(v)
            if b:
                return b
    return b""

def clean_visual_prompt(text):
    banned = (
        r"\b(kill|killed|killing|slay|slain|murder|blood|bloody|stab|stabbed|corpse|"
        r"dead|death|gore|rip|ripped|claws|assassinate|assassination|battle|ambush|"
        r"attack|attacking|strike|striking|sword|swords|talwar|dagger|weapon|weapons|"
        r"war|army|armies|clash|fight|fighting|enemy|enemies|slaughter|trap|furious|"
        r"fierce|wrath|revenge|destroying|destroy|invasion|invader|conquer|soldier|soldiers)\b"
    )
    cleaned = re.sub(banned, "royal gathering", text, flags=re.I)
    return re.sub(r"\s+", " ", cleaned).strip()

def curl_json(url, payload=None, headers=None, timeout=45):
    cmd = ["curl", "-sS", "-L", "--max-time", str(timeout)]
    for k, v in (headers or {}).items():
        cmd += ["-H", f"{k}: {v}"]
    if payload is not None:
        cmd += ["-X", "POST", "--data-raw", json.dumps(payload)]
    cmd.append(url)
    out = subprocess.check_output(cmd, stderr=subprocess.STDOUT).decode("utf-8", errors="ignore")
    try:
        return json.loads(out)
    except Exception:
        raise RuntimeError(f"Non-JSON response: {out[:180]}")

def gen_img_horde(prompt, out):
    horde_key = os.environ.get("AI_HORDE_API_KEY", "").strip() or "0000000000"
    hdr = {
        "apikey": horde_key,
        "Client-Agent": "ClipRushHistoryStudio:1.0:sanket",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    full_p = f"{prompt} ### blurry, distorted, dark horror, text, letters, watermark, samurai"
    payload = {
        "prompt": full_p[:850],
        "params": {
            "width": 384,
            "height": 576,
            "steps": 16,
            "cfg_scale": 7.0,
            "sampler_name": "k_euler",
            "karras": False,
            "hires_fix": False,
            "n": 1,
        },
        "nsfw": False,
        "censor_nsfw": True,
        "trusted_workers": False,
        "slow_workers": True,
        "r2": True,
    }
    res = curl_json("https://aihorde.net/api/v2/generate/async", payload=payload, headers=hdr, timeout=30)
    job_id = res.get("id")
    if not job_id:
        raise RuntimeError(f"Horde submit: {res}")

    for _ in range(45):
        time.sleep(4)
        chk = curl_json(f"https://aihorde.net/api/v2/generate/check/{job_id}", headers=hdr, timeout=20)
        if chk.get("faulted") or chk.get("is_possible") is False:
            raise RuntimeError(f"Horde faulted: {chk}")
        if chk.get("done"):
            st = curl_json(f"https://aihorde.net/api/v2/generate/status/{job_id}", headers=hdr, timeout=25)
            gens = st.get("generations") or []
            img_ref = gens[0].get("img", "") if gens else ""
            if img_ref.startswith("http"):
                subprocess.run(["curl", "-sS", "-L", "--max-time", "60", "-o", out, img_ref], check=True)
                if os.path.exists(out) and os.path.getsize(out) > 4000:
                    return
            elif img_ref:
                b = extract_bytes(img_ref)
                if len(b) > 4000:
                    open(out, "wb").write(b)
                    return
            raise RuntimeError(f"Horde empty output: {st}")
    raise RuntimeError("Horde timed out after 180s")

def gen_img(visual_scene, out):
    style = (
        ", vibrant South Asian 2D storybook animation style, crisp hand-drawn cel shading, "
        "bright golden morning sunlight, warm royal colors, lush green hills, painterly background, clean borderless art"
    )
    tier1 = clean_visual_prompt(visual_scene)[:320] + style
    tier2 = (
        "2D storybook animation scene of a noble historical prince in traditional orange turban and gold brocade tunic "
        "standing proudly inside a grand sunlit stone palace courtyard overlooking green mountains, crisp cel shading, warm golden daylight"
    )
    tier3 = (
        "2D animated storybook landscape of an ancient stone hilltop castle overlooking lush emerald green mountains "
        "under a bright golden sunrise sky with fluttering orange silk flags, crisp cel shading, warm painterly art"
    )

    nim_k2 = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.2-klein-4b"
    nim_k3 = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux-3-image-klein"
    base_seed = int(time.time() * 1000) % 900000000

    nim_attempts = [
        (nim_k2, {"prompt": tier1, "width": 768, "height": 1280, "steps": 4, "seed": base_seed + 11}),
        (nim_k3, {"prompt": tier1, "width": 768, "height": 1280, "steps": 24, "seed": base_seed + 29}),
        (nim_k2, {"prompt": tier2, "width": 768, "height": 1280, "steps": 4, "seed": base_seed + 47}),
        (nim_k3, {"prompt": tier3, "width": 768, "height": 1280, "steps": 20, "seed": base_seed + 71}),
        (nim_k2, {"prompt": tier3, "width": 768, "height": 1280, "steps": 4, "seed": base_seed + 97}),
    ]
    errors = []
    for idx, (url, payload) in enumerate(nim_attempts):
        tag = url.split("/")[-1]
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode(),
                headers={"Authorization": f"Bearer {K}", "Accept": "application/json", "Content-Type": "application/json"},
            )
            data = json.loads(urllib.request.urlopen(req, timeout=120).read())
            b = extract_bytes(data)
            if len(b) > 10000:
                open(out, "wb").write(b)
                time.sleep(1.5)
                return
            errors.append(f"{tag}: {json.dumps(data)[:110]}")
            print("NIM filtered/empty:", errors[-1])
        except urllib.error.HTTPError as e:
            errors.append(f"{tag} HTTP {e.code}: {e.read().decode(errors='ignore')[:110]}")
            print("NIM error:", errors[-1])
            if e.code in (429, 502, 503, 504):
                time.sleep(3 * (idx + 1))
        except Exception as e:
            errors.append(f"{tag} {type(e).__name__}: {e}")
            print("NIM error:", errors[-1])
            time.sleep(2)

    for p_try in (tier1, tier3):
        try:
            gen_img_horde(p_try, out)
            return
        except Exception as e:
            errors.append(f"Horde: {e}")
            time.sleep(3)

    raise RuntimeError(" | ".join(errors[-4:]))

async def synth_beat(text, out_mp3, rate, pitch):
    try:
        comm = edge_tts.Communicate(text, VOICE, rate=rate, pitch=pitch, volume="+12%", boundary="WordBoundary")
    except TypeError:
        comm = edge_tts.Communicate(text, VOICE, rate=rate, pitch=pitch, volume="+12%")
    words = []
    with open(out_mp3, "wb") as f:
        async for ch in comm.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
    return words

def probe_dur(path):
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path]
    return float(subprocess.check_output(cmd).decode().strip())

def build_dynamic_vo(scenes):
    beats = [("+11%", "-3Hz"), ("+7%", "-4Hz"), ("+8%", "-4Hz"), ("+10%", "-3Hz"), ("+11%", "-3Hz"), ("+2%", "-6Hz")]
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
    hdr = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n"
        "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,"
        "Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
        "Style: Cap,DejaVu Sans,70,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,2,0,1,6,3,2,60,60,260,1\n\n"
        "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
    )
    lines = [hdr]
    for i in range(0, len(words), 3):
        grp = words[i:i+3]
        s, e = grp[0][0], grp[-1][1] + 0.06
        parts = [w[2].upper() for w in grp]
        if len(parts) > 1:
            parts[-1] = "{\\c&H0000D7FF&}" + parts[-1] + "{\\c&H00FFFFFF&}"
        lines.append(f"Dialogue: 0,{ts(s)},{ts(e)},Cap,,0,0,0,,{' '.join(parts)}\n")
    open(path, "w").writelines(lines)

def get_bgm(out_mp3):
    local = glob.glob("audio/*.mp3")
    if local:
        return local[0]
    for u in (
        "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Clash%20Defiant.mp3",
        "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Crusade.mp3",
    ):
        try:
            b = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
            if len(b) > 50000:
                open(out_mp3, "wb").write(b)
                return out_mp3
        except Exception as e:
            print("BGM skip:", e)
    return None

def main():
    os.makedirs("work", exist_ok=True)
    tg(f"🚩 Forging Heroic 2D Historical Short:\n{TOPIC}")
    dossier = research_story(TOPIC)
    char_look = dossier.get("character_design", "").strip()
    sys_p = (
        'Return ONLY valid JSON: {"title":"5-word fierce viral US YouTube Shorts title","stamp":"PLACE, YEAR_","scenes":[{"narration":"10-14 word fierce, prideful American storytelling line","has_hero":true,"shot":"Wide sunlit fortress establishing shot / Sunlit royal darbar council shot / Chest-up hero close-up","visual":"concrete 25-word bright heroic 2D historical scene description"}]}. '
        'Write 6 connected scenes telling the REAL historical plot from KEY FACTS in order. '
        'NARRATION: Furious, intense, prideful war-storyteller tone advancing concrete events, numbers, and strategy—zero empty poetic filler. '
        'VISUAL SETTING: Bright sunlit daylight, golden morning skies, grand royal darbar halls, lush green Sahyadri mountain forts, and fluttering saffron banners—NEVER dark horror-story nights unless the historical raid specifically happened at midnight. '
        'SHOT PACING: Scene 1 wide sunlit fortress/valley establishing shot (has_hero=false); Scene 2 sunlit royal council shot (has_hero=true); Scene 3 tight chest-up close-up of hero commanding fiercely (has_hero=true); Scene 4 rival army/battlefield wide shot (has_hero=false); Scene 5 dramatic confrontation medium shot (has_hero=true); Scene 6 triumphant chest-up hero close-up on fort rampart with saffron banner in golden sun (has_hero=true).'
    )
    plan = chat_json([{"role": "system", "content": sys_p}, {"role": "user", "content": f"TOPIC: {TOPIC}\nKEY FACTS: {json.dumps(dossier.get('key_facts'))}"}], temp=0.45)
    scenes = plan["scenes"][:6]
    stamp = re.sub(r"[^A-Za-z0-9, _-]", "", plan.get("stamp", "PRATAPGAD, 1659_"))
    words, durs = build_dynamic_vo(scenes)
    total_dur = sum(durs)
    write_ass(words, "work/caps.ass")
    mots = [
        "zoompan=z='1.18':x='min(on*2.0,iw-iw/zoom)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30",
        "zoompan=z='min(zoom+0.0022,1.18)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30",
        "zoompan=z='min(zoom+0.0025,1.20)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30",
        "zoompan=z='1.18':x='max(iw-iw/zoom-on*2.0,0)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30",
        "zoompan=z='min(zoom+0.0025,1.20)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30",
        "zoompan=z='max(1.20-0.0022*on,1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1920:fps=30",
    ]
    clips = []
    for i, (sc, dur) in enumerate(zip(scenes, durs)):
        img, mp4 = f"work/s{i}.jpg", f"work/c{i}.mp4"
        hero_tag = f"Hero character ({char_look}): " if sc.get("has_hero", True) else ""
        gen_img(f"{sc.get('shot', '')}. {hero_tag}{sc.get('visual', '')}", img)
        fr = max(30, int(dur * 30))
        vf = f"scale=1440:2560:force_original_aspect_ratio=increase,crop=1440:2560,{mots[i%6].format(fr=fr)},eq=contrast=1.06:saturation=1.18:brightness=0.02"
        subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", img, "-vf", vf, "-t", f"{dur:.2f}", "-c:v", "libx264", "-pix_fmt", "yuv420p", mp4], check=True)
        clips.append(mp4)
    open("work/cat.txt", "w").writelines(f"file '{os.path.abspath(c)}'\n" for c in clips)
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "work/cat.txt", "-c", "copy", "work/raw.mp4"], check=True)
    bgm = get_bgm("work/bgm.mp3")
    vf_final = f"drawtext=text='{stamp}':fontcolor=#FFF8DC:fontsize=42:x=52:y=95:box=1:boxcolor=black@0.65:boxborderw=14,ass=work/caps.ass"
    vo_chain = "[1:a]equalizer=f=120:t=q:w=1.2:g=4,equalizer=f=2600:t=q:w=1.5:g=3,acompressor=threshold=-16dB:ratio=3.5:attack=5:release=60:makeup=3,loudnorm=I=-13:TP=-1.0:LRA=8[vo]"
    if bgm:
        af = f"{vo_chain};[2:a]volume=0.15,afade=t=in:st=0:d=1.0,afade=t=out:st={max(0,total_dur-1.5):.2f}:d=1.5[bg];[vo][bg]amix=inputs=2:duration=first:dropout_transition=2[a]"
        subprocess.run(["ffmpeg", "-y", "-i", "work/raw.mp4", "-i", "work/vo.mp3", "-stream_loop", "-1", "-i", bgm, "-vf", vf_final, "-filter_complex", af, "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "history_final.mp4"], check=True)
    else:
        subprocess.run(["ffmpeg", "-y", "-i", "work/raw.mp4", "-i", "work/vo.mp3", "-vf", vf_final, "-filter_complex", vo_chain, "-map", "0:v", "-map", "[vo]", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "history_final.mp4"], check=True)
    subprocess.run(["curl", "-sS", "-X", "POST", f"https://api.telegram.org/bot{T}/sendVideo", "-F", f"chat_id={C}", "-F", "video=@history_final.mp4", "-F", f"caption=🚩 {plan.get('title', TOPIC)} #history #shorts #maratha"], check=False)

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        tg(f"❌ History Studio failed:\n{e}")
        raise
