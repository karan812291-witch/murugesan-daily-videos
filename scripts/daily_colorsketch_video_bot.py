import os
import re
import json
import base64
import math
import asyncio
import argparse
import textwrap
import subprocess
import requests
import numpy as np
import edge_tts
from pydub import AudioSegment
from pydub.silence import detect_leading_silence
from PIL import Image, ImageDraw, ImageFont

WORKER_URL = os.environ.get("WORKER_BASE_URL", "https://murugesan-razorpay-worker.karan812291.workers.dev").rstrip("/")
GITHUB_REPO = os.environ.get("GITHUB_REPO", "karan812291-witch/murugesan-ai-agents")
MASTER_SECRET = os.environ.get("MASTER_ADMIN_SECRET", "").strip().strip()
UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")
OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "out_daily_videos")
TMP_DIR = os.path.join(os.path.dirname(__file__), "..", "tmp_daily_videos")
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(TMP_DIR, exist_ok=True)

IMG_TEMPLE = os.path.join(ASSETS_DIR, "colorsketch_temple.png")
IMG_ZODIAC = os.path.join(ASSETS_DIR, "colorsketch_zodiac.png")
IMG_OUTRO  = os.path.join(ASSETS_DIR, "colorsketch_outro.png")

FONT_TA_SANS  = "/usr/share/fonts/truetype/noto/NotoSansTamil-Bold.ttf"
FONT_TA_SERIF = "/usr/share/fonts/truetype/noto/NotoSerifTamil-Bold.ttf"
FONT_EN_BOLD  = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

W, H, FPS = 540, 960, 24

def clean_tamil_text(s):
    # Pure Tamil + digits + safe punctuation only (prevents tofu boxes on NotoSansTamil-Bold!)
    s = re.sub(r"[^\u0B80-\u0BFF0-9\s.,!?:;\-()]", " ", str(s or ""))
    return re.sub(r"\s+", " ", s).strip()

def draw_centered_multiline(draw, lines, font, cx, start_y, fill, line_gap=10, shadow=True, lang="ta"):
    y = start_y
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font, language=lang)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = cx - tw / 2
        if shadow:
            draw.text((x + 2, y + 2), line, font=font, fill=(0, 0, 0, 195), language=lang)
        draw.text((x, y), line, font=font, fill=fill, language=lang)
        y += th + line_gap
    return y

def wrap_tamil(text, max_chars=28, max_lines=3):
    words = clean_tamil_text(text).split(" ")
    lines, cur = [], ""
    for w in words:
        if not w:
            continue
        if len(cur) + len(w) + 1 <= max_chars:
            cur = (cur + " " + w).strip()
        else:
            if cur:
                lines.append(cur)
            cur = w
        if len(lines) >= max_lines - 1 and len(cur) >= max_chars - 2:
            break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines or ["முருகேசன் ஜோதிடம்"]

def make_header_png(badge_text, out_path):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    px, py, pw, ph = 34, 30, W - 68, 46
    draw.rounded_rectangle([px, py, px + pw, py + ph], radius=23, fill=(58, 10, 18, 220), outline=(245, 199, 86, 240), width=2)
    f = ImageFont.truetype(FONT_TA_SANS, 14, layout_engine=ImageFont.Layout.RAQM)
    label = clean_tamil_text(badge_text)[:28] + " - முருகேசன் ஜோதிடம்"
    draw_centered_multiline(draw, [label], f, W / 2, py + 12, (255, 238, 184, 255))
    img.save(out_path)

def make_subtitle_png(text, badge_text, out_path):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for row in range(H - 320, H):
        alpha = int(225 * ((row - (H - 320)) / 320.0) ** 1.35)
        draw.line([(0, row), (W, row)], fill=(20, 4, 8, alpha))

    bx, by, bw, bh = 26, H - 246, W - 52, 174
    draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=18, fill=(48, 8, 16, 232), outline=(242, 194, 76, 245), width=2)

    tag_w, tag_h = 250, 30
    tag_x, tag_y = (W - tag_w) // 2, by - 15
    draw.rounded_rectangle([tag_x, tag_y, tag_x + tag_w, tag_y + tag_h], radius=15, fill=(224, 152, 26, 255), outline=(255, 238, 172, 255), width=2)
    f_badge = ImageFont.truetype(FONT_TA_SANS, 13, layout_engine=ImageFont.Layout.RAQM)
    draw_centered_multiline(draw, [clean_tamil_text(badge_text)[:24] or "நேரடிப் பஞ்சாங்கச் சிறப்பு"], f_badge, W / 2, tag_y + 5, (36, 6, 10, 255), shadow=False)

    f_sub = ImageFont.truetype(FONT_TA_SANS, 16, layout_engine=ImageFont.Layout.RAQM)
    draw_centered_multiline(draw, wrap_tamil(text, 30, 3), f_sub, W / 2, by + 34, (255, 250, 235, 255), line_gap=14)

    f_wm = ImageFont.truetype(FONT_TA_SANS, 12, layout_engine=ImageFont.Layout.RAQM)
    draw_centered_multiline(draw, ["முருகேசன் ஜோதிடம் செயலி - ஜோதிடர் உலகம்"], f_wm, W / 2, H - 52, (248, 210, 112, 242))
    img.save(out_path)

def make_outro_png(out_path):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([46, 126, W - 46, H - 126], radius=18, fill=(32, 4, 10, 158))

    pw, ph = 186, 36
    px, py = (W - pw) // 2, 156
    draw.rounded_rectangle([px, py, px + pw, py + ph], radius=18, fill=(242, 188, 60, 56), outline=(248, 204, 92, 245), width=2)
    f_pow = ImageFont.truetype(FONT_EN_BOLD, 16)
    draw_centered_multiline(draw, ["POWERED BY"], f_pow, W / 2, py + 8, (255, 224, 128, 255), lang="en")

    f_title = ImageFont.truetype(FONT_TA_SERIF, 35, layout_engine=ImageFont.Layout.RAQM)
    draw_centered_multiline(draw, ["முருகேசன்", "ஜோதிடம்"], f_title, W / 2, 210, (255, 236, 162, 255), line_gap=8)

    f_app = ImageFont.truetype(FONT_EN_BOLD, 21)
    draw_centered_multiline(draw, ["MOBILE APP"], f_app, W / 2, 322, (250, 202, 78, 255), lang="en")

    draw.line([(120, 360), (W - 120, 360)], fill=(250, 204, 88, 225), width=2)

    f_hook = ImageFont.truetype(FONT_TA_SANS, 20, layout_engine=ImageFont.Layout.RAQM)
    draw_centered_multiline(draw, ["ஜோதிடர்களுக்கான நம்பர் 1", "டிஜிட்டல் ஆப்"], f_hook, W / 2, 382, (255, 250, 240, 255), line_gap=10)

    features = [
        "துல்லிய வாக்கியப் பஞ்சாங்கம் மற்றும் ஜாதகம்",
        "தினசரி கலர் ஸ்கெட்ச் ஜோதிட வீடியோக்கள்",
        "ஜோதிடர் உலகம் மற்றும் டிஜிட்டல் கார்டு",
    ]
    f_feat = ImageFont.truetype(FONT_TA_SANS, 14, layout_engine=ImageFont.Layout.RAQM)
    fy = 480
    for feat in features:
        draw.rounded_rectangle([58, fy, W - 58, fy + 44], radius=12, fill=(58, 10, 20, 228), outline=(240, 190, 76, 210), width=2)
        draw.ellipse([72, fy + 17, 81, fy + 26], fill=(248, 202, 76, 255))
        draw_centered_multiline(draw, [feat], f_feat, W / 2 + 8, fy + 12, (255, 243, 210, 255))
        fy += 56

    cta_x, cta_y, cta_w, cta_h = 62, 684, W - 124, 86
    draw.rounded_rectangle([cta_x, cta_y, cta_x + cta_w, cta_y + cta_h], radius=20, fill=(238, 178, 44, 255), outline=(255, 246, 204, 255), width=2)
    f_cta1 = ImageFont.truetype(FONT_TA_SANS, 19, layout_engine=ImageFont.Layout.RAQM)
    f_cta2 = ImageFont.truetype(FONT_TA_SANS, 20, layout_engine=ImageFont.Layout.RAQM)
    draw_centered_multiline(draw, ["இன்றே நீங்களும் இணையுங்கள்!"], f_cta1, W / 2, cta_y + 13, (42, 6, 10, 255), shadow=False)
    draw_centered_multiline(draw, ["தொடர்பு: 7418609681"], f_cta2, W / 2, cta_y + 46, (42, 6, 10, 255), shadow=False)
    img.save(out_path)

def shape_natural_tamil_speech(text):
    """Add subtle natural breathing pauses so Tamil narration flows like a human anchor."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    t = t.replace(" மற்றும் ", ", மற்றும் ")
    t = t.replace(" ஆனால் ", ", ஆனால் ")
    t = t.replace(" எனவே ", ", எனவே ")
    t = re.sub(r",\s*,", ",", t)
    return t

def synth_gemini_natural_wav(text, out_wav, voice_name="Charon", style_hint=""):
    """Tier-1 Ultra-Natural Human Tamil Voice via Gemini 2.5 Flash Native TTS (optional GEMINI_API_KEY)."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return False
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent?key={api_key}"
    prompt_dir = style_hint or "Speak warmly, naturally, and expressively like a respected Tamil astrology presenter with gentle human breathing and calm studio tone"
    payload = {
        "contents": [{"parts": [{"text": f"{prompt_dir}:\n\n{shape_natural_tamil_speech(text)}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": voice_name}
                }
            }
        }
    }
    try:
        r = requests.post(url, json=payload, timeout=45)
        if r.status_code != 200:
            print(f"[TTS] Gemini TTS HTTP {r.status_code}, falling back to Studio-Mastered Voice")
            return False
        data = r.json()
        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        inline = next((p.get("inlineData") for p in parts if p.get("inlineData")), None)
        if not inline or not inline.get("data"):
            return False
        raw_pcm = base64.b64decode(inline["data"])
        seg = AudioSegment(raw_pcm, sample_width=2, frame_rate=24000, channels=1)
        seg.export(out_wav, format="wav")
        return True
    except Exception as e:
        print(f"[TTS] Gemini TTS fallback ({e})")
        return False

async def synth_tamil_mp3(text, out_mp3, voice="ta-IN-ValluvarNeural", rate="+1%", pitch="-2Hz"):
    comm = edge_tts.Communicate(shape_natural_tamil_speech(text), voice=voice, rate=rate, pitch=pitch)
    await comm.save(out_mp3)

def master_voice_studio_wav(in_wav, out_wav):
    """Broadcast Studio Vocal Mastering: removes robotic metallic harshness (3.2k/6.2kHz), adds warm chest resonance + micro studio room ambience."""
    af = (
        "aresample=44100,"
        "highpass=f=85,"
        "equalizer=f=210:t=q:w=1.2:g=2.4,"
        "equalizer=f=3200:t=q:w=1.8:g=-2.6,"
        "equalizer=f=6200:t=q:w=2.0:g=-3.0,"
        "highshelf=f=9500:g=1.4,"
        "acompressor=threshold=-18dB:ratio=2.4:attack=12:release=120:makeup=2,"
        "aecho=0.82:0.88:18|32:0.055|0.028,"
        "alimiter=limit=0.95"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", in_wav, "-af", af, "-ar", "44100", "-ac", "2", out_wav],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

def build_bgm_audio(total_sec, bell_times):
    """Warm organic acoustic tanpura + soft temple chime bed (replaces synthetic sine beeps)."""
    sr = 44100
    n = int(total_sec * sr)
    t = np.linspace(0, total_sec, n, endpoint=False)
    # Softly plucked organic tanpura cycle (Sa-Pa-Sa-Sa) with warm harmonics
    cycle = 3.2
    ph = np.mod(t, cycle)
    env_p1 = np.exp(-1.15 * np.mod(t - 0.0, cycle)) * (1.0 - np.exp(-35.0 * np.mod(t - 0.0, cycle)))
    env_p2 = np.exp(-1.25 * np.mod(t - 0.8, cycle)) * (1.0 - np.exp(-35.0 * np.mod(t - 0.8, cycle)))
    env_p3 = np.exp(-1.25 * np.mod(t - 1.6, cycle)) * (1.0 - np.exp(-35.0 * np.mod(t - 1.6, cycle)))
    env_p4 = np.exp(-1.05 * np.mod(t - 2.4, cycle)) * (1.0 - np.exp(-35.0 * np.mod(t - 2.4, cycle)))
    tanpura = (
        0.38 * env_p1 * (np.sin(2 * np.pi * 130.81 * t) + 0.35 * np.sin(2 * np.pi * 261.63 * t))
        + 0.30 * env_p2 * (np.sin(2 * np.pi * 196.00 * t) + 0.25 * np.sin(2 * np.pi * 392.00 * t))
        + 0.26 * env_p3 * (np.sin(2 * np.pi * 261.63 * t) + 0.20 * np.sin(2 * np.pi * 523.25 * t))
        + 0.32 * env_p4 * (np.sin(2 * np.pi * 130.81 * t) + 0.25 * np.sin(2 * np.pi * 392.00 * t))
    )
    # Soft warm devotional chime (gentle decay, low amplitude)
    bells = np.zeros_like(t)
    for bt in bell_times:
        mask = t >= bt
        dt = t[mask] - bt
        bells[mask] += (
            0.40 * np.sin(2 * np.pi * 523.25 * dt) * np.exp(-2.1 * dt)
            + 0.18 * np.sin(2 * np.pi * 1046.5 * dt) * np.exp(-3.4 * dt)
        )
    arr = 0.026 * tanpura + 0.024 * bells
    arr = np.clip(arr * np.minimum(1.0, t / 0.8) * np.minimum(1.0, (total_sec - t) / 1.2), -0.95, 0.95)
    mono = AudioSegment((arr * 32767).astype(np.int16).tobytes(), frame_rate=sr, sample_width=2, channels=1)
    return mono.set_channels(2)

def render_single_video(idx, reel, today_iso):
    # v75: 2 Videos = Daily Kovil Vishesham / Panchangam, 3 Videos = Deep Jadhagam / Astrology Knowledge (ZERO mid-video promo!)
    raw_lines = [clean_tamil_text(x) for x in (reel.get("lines") or []) if clean_tamil_text(x)]
    title_ta = clean_tamil_text(reel.get("title") or "")
    hook_ta = clean_tamil_text(reel.get("hook") or "")
    # Fallbacks strictly pure astrology/kovil knowledge (never app promo!)
    astro_fallbacks = [
        ("இன்றைய கோவில் விசேஷம் மற்றும் பஞ்சாங்கச் சிறப்பு",
         "அதிகாலை சுப ஓரையில் தீபம் ஏற்றி இஷ்ட தெய்வத்தை வழிபடுவது மன அமைதியும் காரிய வெற்றியும் தரும்.",
         "நல்ல நேரம் மற்றும் திதி நட்சத்திரத்தை அறிந்து சுப காரியங்களைத் தொடங்குவது சிறந்தது."),
        ("இன்றைய விசேஷ வழிபாடு மற்றும் கோவில் பலன்கள்",
         "புண்ணிய திதி மற்றும் நட்சத்திர நாளில் கோவில் தரிசனம் செய்வது கிரக தோஷங்களைக் குறைக்கும்.",
         "குடும்ப நலனுக்கும் தொழில் வளர்ச்சிக்கும் இன்றைய சுப நேர வழிபாடு மிகுந்த பலன் தரும்."),
        ("ஜாதகத்தில் நடப்பு தசா புக்தி பலன் கணிக்கும் சூட்சுமம்",
         "லக்னாதிபதி பலமும் நடப்பு தசாநாதனின் ஆதிபத்தியமும் இணைந்தே ஒருவருக்கு யோக பலன்களைத் தரும்.",
         "கோச்சார குரு மற்றும் சனி பார்வையை தசா புக்தியுடன் இணைத்துப் பார்ப்பதே துல்லிய பலன் தரும்."),
        ("திருமணப் பொருத்தம் மற்றும் களத்திர பாவ ஆய்வு",
         "நட்சத்திரப் பொருத்தத்துடன் ஏழாம் பாவம், சுக்கிரன் மற்றும் செவ்வாய் பலத்தை ஆய்வு செய்வது மிக அவசியம்.",
         "தசா சந்திப்பு மற்றும் இருவர் ஜாதகத்தின் லக்ன பலம் ஒத்துப்போனால் இனிய இல்லறம் அமையும்."),
        ("கிரகப் பெயர்ச்சி மற்றும் வாஸ்து சூட்சுமப் பலன்கள்",
         "குரு, சனி, ராகு கேது பெயர்ச்சிகள் ராசிக்கு ஏற்ப தொழில், தன வரவு மற்றும் ஆரோக்கியத்தில் மாற்றம் தரும்.",
         "வீட்டின் ஈசானிய மூலை சுத்தமாகவும் வெளிச்சமாகவும் இருப்பது குடும்பத்திற்கு சுப அதிர்வுகளைத் தரும்.")
    ]
    fb1, fb2, fb3 = astro_fallbacks[idx % len(astro_fallbacks)]

    if len(raw_lines) >= 3:
        s1_txt = (title_ta + ". " + raw_lines[0]) if title_ta and raw_lines[0] not in title_ta else raw_lines[0]
        s2_txt = raw_lines[1] + ". " + raw_lines[2]
        s3_txt = raw_lines[3] if len(raw_lines) >= 4 else (hook_ta or fb3)
    elif len(raw_lines) == 2:
        s1_txt = title_ta or fb1
        s2_txt = raw_lines[0]
        s3_txt = raw_lines[1]
    else:
        s1_txt = title_ta or fb1
        s2_txt = hook_ta or fb2
        s3_txt = fb3

    # Strictly ~5-second premium closing ONLY at the very end (natural spoken Tamil flow)!
    outro_spoken = "முருகேசன் ஜோதிடம்! ஜோதிடர்களுக்கான நம்பர் ஒன் டிஜிட்டல் ஆப்!"

    texts = [s1_txt, s2_txt, s3_txt, outro_spoken]
    is_male = (idx % 2 == 0)
    voice = "ta-IN-ValluvarNeural" if is_male else "ta-IN-PallaviNeural"
    gemini_voices = ["Charon", "Aoede", "Fenrir", "Kore", "Puck"]
    g_voice = gemini_voices[idx % len(gemini_voices)]
    style_hints = [
        "Speak warmly and clearly like a respected Tamil devotional and astrology host opening today's episode",
        "Speak naturally in a calm, knowledgeable human Tamil voice with gentle pauses",
        "Speak warmly and reassuringly like a senior Tamil astrologer sharing a practical insight",
        "Speak proudly, warmly, and clearly like a premium Tamil broadcast closing announcement"
    ]
    edge_prosody = [
        ("+0%", "-2Hz" if is_male else "-1Hz"),
        ("+2%", "-2Hz" if is_male else "-1Hz"),
        ("+1%", "-3Hz" if is_male else "-2Hz"),
        ("+0%", "-1Hz" if is_male else "+0Hz"),
    ]

    voice_full = AudioSegment.silent(duration=320, frame_rate=44100).set_channels(2)
    ts = []
    for k, txt in enumerate(texts):
        seg_raw_wav = os.path.join(TMP_DIR, f"v{idx}_s{k}_raw.wav")
        seg_master_wav = os.path.join(TMP_DIR, f"v{idx}_s{k}_master.wav")
        used_gemini = synth_gemini_natural_wav(txt, seg_raw_wav, voice_name=g_voice, style_hint=style_hints[k])
        if not used_gemini:
            seg_mp3 = os.path.join(TMP_DIR, f"v{idx}_s{k}.mp3")
            r_val, p_val = edge_prosody[k]
            asyncio.run(synth_tamil_mp3(txt, seg_mp3, voice=voice, rate=r_val, pitch=p_val))
            AudioSegment.from_mp3(seg_mp3).set_frame_rate(44100).set_channels(1).export(seg_raw_wav, format="wav")
        master_voice_studio_wav(seg_raw_wav, seg_master_wav)
        seg = AudioSegment.from_wav(seg_master_wav).set_frame_rate(44100).set_channels(2)
        st = max(0, detect_leading_silence(seg, silence_threshold=-38.0) - 45)
        en = max(0, detect_leading_silence(seg.reverse(), silence_threshold=-38.0) - 85)
        gap_ms = 380 if k < 2 else (460 if k == 2 else 950)
        seg = seg[st:len(seg) - en] + AudioSegment.silent(duration=gap_ms, frame_rate=44100).set_channels(2)
        t0 = len(voice_full) / 1000.0
        voice_full += seg
        t1 = len(voice_full) / 1000.0
        ts.append((t0, t1))

    total_sec = max(21.0, len(voice_full) / 1000.0)
    if len(voice_full) / 1000.0 < 21.0:
        voice_full += AudioSegment.silent(duration=int((21.0 - len(voice_full) / 1000.0) * 1000), frame_rate=44100).set_channels(2)
        ts[-1] = (ts[-1][0], total_sec)

    bgm = build_bgm_audio(total_sec, [0.15, ts[1][0], ts[3][0]])
    mixed = voice_full.apply_gain(-1.2 - voice_full.max_dBFS).overlay(bgm)
    mix_wav = os.path.join(TMP_DIR, f"v{idx}_mix.wav")
    mixed.export(mix_wav, format="wav")

    badge = reel.get("badge") or "நேரடிப் பஞ்சாங்கச் சிறப்பு"
    hdr_png = os.path.join(TMP_DIR, f"v{idx}_hdr.png")
    sub1_png = os.path.join(TMP_DIR, f"v{idx}_sub1.png")
    sub2_png = os.path.join(TMP_DIR, f"v{idx}_sub2.png")
    sub3_png = os.path.join(TMP_DIR, f"v{idx}_sub3.png")
    outro_png = os.path.join(TMP_DIR, f"v{idx}_outro.png")

    make_header_png(badge, hdr_png)
    b1_lbl = "கோவில் விசேஷம்" if idx < 2 else "ஜோதிட ஆய்வு"
    b2_lbl = "வழிபாட்டுப் பலன்" if idx < 2 else "ஜாதக சூட்சுமம்"
    b3_lbl = "இன்றைய சிறப்புப் பலன்" if idx < 2 else "ஜோதிடர் குறிப்பு"
    make_subtitle_png(s1_txt, b1_lbl, sub1_png)
    make_subtitle_png(s2_txt, b2_lbl, sub2_png)
    make_subtitle_png(s3_txt, b3_lbl, sub3_png)
    make_outro_png(outro_png)

    img1 = IMG_TEMPLE if idx % 2 == 0 else IMG_ZODIAC
    img2 = IMG_ZODIAC if idx % 2 == 0 else IMG_TEMPLE

    xf = 0.5
    t_s1_end, t_s2_end = ts[1][0], ts[3][0]
    d1, d2, d3 = t_s1_end + xf, (t_s2_end - t_s1_end) + xf, (total_sec - t_s2_end) + 0.2
    c1, c2, c3 = os.path.join(TMP_DIR, f"v{idx}_c1.mp4"), os.path.join(TMP_DIR, f"v{idx}_c2.mp4"), os.path.join(TMP_DIR, f"v{idx}_c3.mp4")

    subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", img1, "-vf", f"scale=810:1440:force_original_aspect_ratio=increase,crop=810:1440,zoompan=z='min(zoom+0.0005,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)-on*0.14':d={int(d1*FPS)}:s={W}x{H}:fps={FPS},format=yuv420p", "-t", f"{d1:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", c1], check=True)
    subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", img2, "-vf", f"scale=810:1440:force_original_aspect_ratio=increase,crop=810:1440,zoompan=z='if(eq(on,1),1.12,max(zoom-0.00035,1.0))':x='iw/2-(iw/zoom/2)+sin(on/40)*8':y='ih/2-(ih/zoom/2)':d={int(d2*FPS)}:s={W}x{H}:fps={FPS},format=yuv420p", "-t", f"{d2:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", c2], check=True)
    subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", IMG_OUTRO, "-vf", f"scale=810:1440:force_original_aspect_ratio=increase,crop=810:1440,zoompan=z='min(zoom+0.0003,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={int(d3*FPS)}:s={W}x{H}:fps={FPS},format=yuv420p", "-t", f"{d3:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", c3], check=True)

    fc = (
        f"[0:v][1:v]xfade=transition=fade:duration={xf}:offset={t_s1_end:.3f}[v01];"
        f"[v01][2:v]xfade=transition=fade:duration={xf}:offset={t_s2_end:.3f}[vbase];"
        f"[vbase][3:v]overlay=0:0:enable='lt(t,{ts[3][0]:.3f})'[vhdr];"
        f"[vhdr][4:v]overlay=0:0:enable='between(t,{ts[0][0]:.3f},{ts[0][1]:.3f})'[vs1];"
        f"[vs1][5:v]overlay=0:0:enable='between(t,{ts[1][0]:.3f},{ts[1][1]:.3f})'[vs2];"
        f"[vs2][6:v]overlay=0:0:enable='between(t,{ts[2][0]:.3f},{ts[2][1]:.3f})'[vs3];"
        f"[vs3][7:v]overlay=0:0:enable='gte(t,{ts[3][0]:.3f})'[vfinal]"
    )
    out_mp4 = os.path.join(OUT_DIR, f"daily_colorsketch_{idx+1:02d}.mp4")
    out_jpg = os.path.join(OUT_DIR, f"daily_colorsketch_{idx+1:02d}.jpg")
    subprocess.run([
        "ffmpeg", "-y", "-i", c1, "-i", c2, "-i", c3,
        "-i", hdr_png, "-i", sub1_png, "-i", sub2_png, "-i", sub3_png, "-i", outro_png, "-i", mix_wav,
        "-filter_complex", fc, "-map", "[vfinal]", "-map", "8:a",
        "-c:v", "libx264", "-profile:v", "main", "-level", "3.1", "-pix_fmt", "yuv420p", "-preset", "fast", "-crf", "26",
        "-c:a", "aac", "-b:a", "96k", "-ar", "44100", "-movflags", "+faststart", "-shortest", out_mp4
    ], check=True)
    subprocess.run(["ffmpeg", "-y", "-ss", "2.0", "-i", out_mp4, "-vframes", "1", "-q:v", "3", out_jpg], check=True)

    rel_base = f"https://github.com/{GITHUB_REPO}/releases/download/daily-colorsketch-{today_iso}"
    return {
        "id": f"cs_{today_iso}_{idx+1:02d}",
        "title": reel.get("title") or f"இன்றைய ஜோதிடச் சிறப்பு வீடியோ #{idx+1}",
        "summary": reel.get("summary") or "கலர் ஸ்கெட்ச் அனிமேஷன், தமிழ் குரல் மற்றும் சப்டைட்டிலுடன் நேரடிப் பஞ்சாங்க சரிபார்ப்பு வீடியோ.",
        "badge": reel.get("badge") or "🎨 கலர் ஸ்கெட்ச் வீடியோ",
        "date": today_iso,
        "durationSec": int(round(total_sec)),
        "mp4Url": f"{rel_base}/daily_colorsketch_{idx+1:02d}.mp4",
        "posterUrl": f"{rel_base}/daily_colorsketch_{idx+1:02d}.jpg"
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["generate", "publish"], required=True)
    args = ap.parse_args()
    manifest_path = os.path.join(OUT_DIR, "manifest.json")

    if args.mode == "generate":
        r = requests.get(f"{WORKER_URL}/ulagam/daily-videos?force=1", headers={"User-Agent": UA}, timeout=30)
        r.raise_for_status()
        data = r.json()
        today_iso = data.get("date") or "2026-12-23"
        reels = (data.get("motionReels") or [])[:5]
        published = []
        for idx, reel in enumerate(reels):
            print(f"Rendering daily Color-Sketch video {idx+1}/{len(reels)}...")
            published.append(render_single_video(idx, reel, today_iso))
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump({"date": today_iso, "mp4Videos": published}, f, ensure_ascii=False, indent=2)
        print("Generated manifest:", manifest_path)
    else:
        with open(manifest_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        payload["ownerPhone"] = "7418609681"
        headers = {"Content-Type": "application/json", "User-Agent": UA}
        if MASTER_SECRET:
            headers["X-Master-Secret"] = MASTER_SECRET
        r = requests.post(f"{WORKER_URL}/ulagam/publish-daily-videos", headers=headers, json=payload, timeout=30)
        print("Publish status:", r.status_code, r.text)
        r.raise_for_status()

if __name__ == "__main__":
    main()
