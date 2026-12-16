import os, json, re, math, wave, struct, glob, time, base64, asyncio, subprocess
import urllib.request, urllib.parse, urllib.error, edge_tts
from playwright.sync_api import sync_playwright

K = os.environ.get("NVIDIA_API_KEY", "").strip()
T = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
C = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TOPIC = os.environ.get("TOPIC", "Chhatrapati Shivaji Maharaj at the Battle of Pratapgad in 1659").strip()
THEME = os.environ.get("THEME", "history").strip().lower()
VOICES = ("en-US-BrianMultilingualNeural", "en-US-AndrewMultilingualNeural", "en-US-ChristopherNeural")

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

def chat_json(msgs, temp=0.4, max_tok=4096):
    models = (
        "nvidia/nemotron-3-ultra-550b-a55b",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        "nvidia/nemotron-3.5-lightning-30b-a3b",
    )
    last_err = "unknown"
    for m in models:
        for extra in ({"chat_template_kwargs": {"enable_thinking": False}}, {}):
            try:
                body = {"model": m, "messages": msgs, "temperature": temp, "max_tokens": max_tok}
                body.update(extra)
                req = urllib.request.Request(
                    "https://integrate.api.nvidia.com/v1/chat/completions",
                    data=json.dumps(body).encode(),
                    headers={"Authorization": f"Bearer {K}", "Content-Type": "application/json"},
                )
                raw = json.loads(urllib.request.urlopen(req, timeout=110).read())["choices"][0]["message"].get("content", "")
                return parse_json(raw)
            except Exception as e:
                last_err = f"{m}: {e}"
                time.sleep(2)
    raise RuntimeError(f"All chat models failed ({last_err})")

def wiki_lookup(queries):
    snippets = []
    hdr = {"User-Agent": "ClipRushMotionStudio/2.0"}
    for q in queries[:3]:
        try:
            url = (
                "https://en.wikipedia.org/w/api.php?action=query&generator=search"
                f"&gsrsearch={urllib.parse.quote(q)}&gsrlimit=1&prop=extracts"
                "&exchars=2200&explaintext=1&format=json"
            )
            data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=20).read())
            for p in data.get("query", {}).get("pages", {}).values():
                ext = p.get("extract", "").strip()
                if ext:
                    snippets.append(f"=== {p.get('title', q)} ===\n{ext}")
        except Exception:
            pass
    return "\n\n".join(snippets)

def research_topic(topic):
    q_sys = 'Extract 3 concise English Wikipedia search queries for this topic. Return ONLY JSON: {"queries": ["q1", "q2", "q3"]}'
    q_plan = chat_json([{"role": "system", "content": q_sys}, {"role": "user", "content": topic}], temp=0.1, max_tok=1024)
    archive = wiki_lookup(q_plan.get("queries", [topic]))
    if not archive:
        return {"topic": topic, "facts": []}
    sys_r = 'Extract the 6 sharpest verified facts, numbers, and strategic turning points in chronological order. Return ONLY JSON: {"stamp":"SHORT LOCATION · YEAR","facts":["f1","f2","f3","f4","f5","f6"]}'
    return chat_json([{"role": "system", "content": sys_r}, {"role": "user", "content": f"TOPIC: {topic}\nRECORDS:\n{archive[:7500]}"}], temp=0.15, max_tok=2048)

async def synth_line(text, out_mp3, rate, pitch):
    last_err = None
    for v in VOICES:
        try:
            try:
                comm = edge_tts.Communicate(text, v, rate=rate, pitch=pitch, volume="+6%", boundary="WordBoundary")
            except TypeError:
                comm = edge_tts.Communicate(text, v, rate=rate, pitch=pitch, volume="+6%")
            words = []
            with open(out_mp3, "wb") as f:
                async for ch in comm.stream():
                    if ch["type"] == "audio":
                        f.write(ch["data"])
                    elif ch["type"] == "WordBoundary":
                        words.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
            if os.path.getsize(out_mp3) > 1000:
                return words
        except Exception as e:
            last_err = e
    raise RuntimeError(f"TTS failed: {last_err}")

def probe_dur(path):
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path]
    return float(subprocess.check_output(cmd).decode().strip())

def make_sub_hit(path):
    sr, dur = 44100, 0.55
    n = int(sr * dur)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            t = i / sr
            freq = 115.0 * math.exp(-t * 5.2) + 36.0
            env = math.exp(-t * 6.5) * min(1.0, t / 0.008)
            val = math.sin(2 * math.pi * freq * t) * env * 0.72
            frames += struct.pack("<h", int(max(-1.0, min(1.0, val)) * 32767))
        wf.writeframes(frames)

def build_audio_and_timings(scenes):
    beats = [("+5%", "-1Hz"), ("+3%", "-2Hz"), ("+4%", "-1Hz"), ("+6%", "-1Hz"), ("+5%", "-2Hz"), ("-1%", "-3Hz")]
    all_words, inputs, fparts = [], [], []
    cursor = 0.0
    for i, sc in enumerate(scenes):
        txt = sc["narration"].strip()
        mp3 = f"work/vo_{i}.mp3"
        rate, pitch = beats[min(i, len(beats) - 1)]
        w = asyncio.run(synth_line(txt, mp3, rate, pitch))
        d = probe_dur(mp3)
        if not w:
            toks = txt.split()
            st = d / max(1, len(toks))
            w = [(j * st, (j + 1) * st, tk) for j, tk in enumerate(toks)]
        for ws, we, wt in w:
            all_words.append({"s": round(cursor + ws, 3), "e": round(cursor + we, 3), "w": wt})
        pad = 0.22 if i < len(scenes) - 1 else 0.45
        sc["start"] = round(cursor, 3)
        sc["end"] = round(cursor + d + pad, 3)
        cursor += d + pad
        inputs += ["-i", mp3]
        fparts.append(f"[{i}:a]apad=pad_dur={pad}[a{i}]")
    fparts.append("".join(f"[a{i}]" for i in range(len(scenes))) + f"concat=n={len(scenes)}:v=0:a=1[out]")
    subprocess.run(["ffmpeg", "-y"] + inputs + ["-filter_complex", ";".join(fparts), "-map", "[out]", "-c:a", "libmp3lame", "-q:a", "2", "work/vo.mp3"], check=True)
    return all_words, cursor

def render_motion_video(story_data, total_dur, out_mp4):
    fps = 30
    total_frames = int(math.ceil(total_dur * fps))
    ff = subprocess.Popen(
        [
            "ffmpeg", "-y", "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(fps), "-i", "pipe:0",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", out_mp4,
        ],
        stdin=subprocess.PIPE,
    )
    html_url = "file://" + os.path.abspath("renderer.html")
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-gpu-sandbox"])
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        page.goto(html_url, wait_until="load")
        page.evaluate("() => Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 3000))])")
        page.evaluate("data => window.initStory(data)", story_data)
        for f in range(total_frames):
            t = f / fps
            data_url = page.evaluate("t => window.renderFrame(t)", t)
            ff.stdin.write(base64.b64decode(data_url.split(",", 1)[1]))
        browser.close()
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError("FFmpeg frame pipe failed")

def get_bgm(out_mp3):
    local = glob.glob("audio/*.mp3")
    if local:
        return local[0]
    for u in (
        "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Darkest%20Child.mp3",
        "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Volatile%20Reaction.mp3",
    ):
        try:
            b = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=25).read()
            if len(b) > 40000:
                open(out_mp3, "wb").write(b)
                return out_mp3
        except Exception:
            pass
    return None

def main():
    os.makedirs("work", exist_ok=True)
    tg(f"⚡ Rendering Coded Motion Graphics Short ({THEME}):\n{TOPIC}")
    facts = research_topic(TOPIC)
    sys_p = (
        'Return ONLY valid JSON: {"title":"5-word viral YouTube Shorts title","stamp":"SHORT CONTEXT · YEAR","scenes":['
        '{"narration":"10-14 word punchy, real-feeling spoken narration sentence","primitive":"crowd_split|spotlight_lone|venn_stack|tactical_funnel|tension_clash|ascend_beam",'
        '"pill":"2-3 word top badge","headline":"2-4 word bold headline","metric":"short stat or 2-word punch","labels":["WORD1","WORD2","WORD3"],"footer":"SHORT SOURCE · CONTEXT"}]}. '
        'Write 6 sharp, connected scenes in strict chronological order using the verified FACTS. '
        'STYLE: Write like a calm, sharp, commanding modern strategist/storyteller (short contrast sentences, real tension, zero corny filler). '
        'Use all 6 distinct primitives ONCE each in this exact dramatic flow: crowd_split -> spotlight_lone -> venn_stack -> tactical_funnel -> tension_clash -> ascend_beam. '
        'Keep pill <= 16 chars, headline <= 22 chars, metric <= 16 chars, each label <= 12 chars.'
    )
    plan = chat_json([{"role": "system", "content": sys_p}, {"role": "user", "content": f"TOPIC: {TOPIC}\nFACTS: {json.dumps(facts)}"}], temp=0.4)
    scenes = plan["scenes"][:6]
    words, total_dur = build_audio_and_timings(scenes)
    story_data = {"theme": THEME, "stamp": plan.get("stamp", "HISTORICAL STRATEGY"), "scenes": scenes, "words": words}

    render_motion_video(story_data, total_dur, "work/raw.mp4")

    make_sub_hit("work/hit.wav")
    bgm = get_bgm("work/bgm.mp3")
    cmd = ["ffmpeg", "-y", "-i", "work/raw.mp4", "-i", "work/vo.mp3", "-i", "work/hit.wav"]
    vo_f = "[1:a]highpass=f=65,equalizer=f=135:t=q:w=1.2:g=3.5,equalizer=f=2800:t=q:w=1.4:g=2,acompressor=threshold=-17dB:ratio=3:attack=6:release=70:makeup=2.5,loudnorm=I=-14:TP=-1.0:LRA=7[vo]"
    hit_filters, hit_tags = [], []
    for i, sc in enumerate(scenes):
        ms = int(sc["start"] * 1000)
        hit_filters.append(f"[2:a]volume=0.45,adelay={ms}|{ms}[h{i}]")
        hit_tags.append(f"[h{i}]")
    if bgm:
        cmd += ["-stream_loop", "-1", "-i", bgm]
        bg_f = f"[3:a]volume=0.14,lowpass=f=3200,afade=t=in:st=0:d=1.0,afade=t=out:st={max(0, total_dur - 1.5):.2f}:d=1.5[bg]"
        n_in = len(hit_tags) + 2
        af = ";".join([vo_f, bg_f] + hit_filters) + f";[vo][bg]{''.join(hit_tags)}amix=inputs={n_in}:duration=first:normalize=0[a]"
    else:
        bg_f = f"aevalsrc=0.04*sin(2*PI*55*t)+0.02*sin(2*PI*110*t):d={total_dur:.2f}:s=44100[bg]"
        n_in = len(hit_tags) + 2
        af = ";".join([vo_f, bg_f] + hit_filters) + f";[vo][bg]{''.join(hit_tags)}amix=inputs={n_in}:duration=first:normalize=0[a]"
    cmd += ["-filter_complex", af, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "history_final.mp4"]
    subprocess.run(cmd, check=True)
    subprocess.run(["curl", "-sS", "-X", "POST", f"https://api.telegram.org/bot{T}/sendVideo", "-F", f"chat_id={C}", "-F", "video=@history_final.mp4", "-F", f"caption=⚡ {plan.get('title', TOPIC)} #history #strategy #shorts"], check=False)

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        tg(f"❌ Motion Studio failed:\n{e}")
        raise
