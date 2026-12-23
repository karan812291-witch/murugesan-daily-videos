import os
import re
import io
import json
import time
import wave
import base64
import math
import random
import hashlib
import asyncio
import argparse
import subprocess
import requests
import numpy as np
import edge_tts
from pydub import AudioSegment
from pydub.silence import detect_leading_silence, detect_silence
from PIL import Image, ImageDraw, ImageFont

WORKER_URL = os.environ.get("WORKER_BASE_URL", "https://murugesan-razorpay-worker.karan812291.workers.dev").rstrip("/")
GITHUB_REPO = os.environ.get("GITHUB_REPO", "karan812291-witch/murugesan-daily-videos")
MASTER_SECRET = os.environ.get("MASTER_ADMIN_SECRET", "").strip()
UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")
OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "out_daily_videos")
TMP_DIR = os.path.join(os.path.dirname(__file__), "..", "tmp_daily_videos")
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(TMP_DIR, exist_ok=True)

IMG_OUTRO = os.path.join(ASSETS_DIR, "colorsketch_outro.png")

# Bot v79: 20-Artwork Curated Tamil Watercolor-Sketch Vault (10 Kovil/Devotional + 10 Astrology/Jadhagam/Vasthu)
KOVIL_VAULT = [os.path.join(ASSETS_DIR, f"kovil_{i:02d}.jpg") for i in range(1, 11)]
ASTRO_VAULT = [os.path.join(ASSETS_DIR, f"astro_{i:02d}.jpg") for i in range(1, 11)]

FONT_TA_SANS  = "/usr/share/fonts/truetype/noto/NotoSansTamil-Bold.ttf"
FONT_TA_SERIF = "/usr/share/fonts/truetype/noto/NotoSerifTamil-Bold.ttf"
FONT_EN_BOLD  = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

W, H, FPS = 540, 960, 24

# Gemini 2.5 / 3.1 TTS models (waterfall for long-term reliability)
GEMINI_TTS_MODELS = [
    "gemini-2.5-flash-preview-tts",
    "gemini-3.1-flash-tts-preview",
]
# 5 natural Chirp 3 HD voices rotated across the 5 daily videos
GEMINI_TAMIL_VOICES = [
    ("Charon", "warm, deep, composed Tamil male"),
    ("Kore", "clear, expressive, warm Tamil female"),
    ("Gacrux", "mature, dignified Tamil male"),
    ("Sulafar", "gentle, soothing, clear Tamil female"),
    ("Orus", "confident, calm Tamil male"),
]

# Bot v79: 8 Distinct Rich Color Themes so every daily video has its own visual identity
VIDEO_THEMES = [
    {"hdr_bg": (58, 10, 18, 224), "box_bg": (48, 8, 16, 234), "border": (245, 199, 86, 245), "tag_bg": (224, 152, 26, 255), "tag_fg": (36, 6, 10, 255), "grad": (20, 4, 8)},       # Royal Maroon-Gold
    {"hdr_bg": (14, 28, 68, 224), "box_bg": (10, 22, 56, 234), "border": (244, 204, 102, 245), "tag_bg": (232, 174, 42, 255), "tag_fg": (12, 20, 46, 255), "grad": (6, 12, 32)},     # Deep Sapphire-Gold
    {"hdr_bg": (12, 52, 38, 224), "box_bg": (8, 42, 30, 234), "border": (242, 202, 94, 245), "tag_bg": (228, 166, 36, 255), "tag_fg": (10, 34, 22, 255), "grad": (5, 24, 16)},       # Temple Emerald-Gold
    {"hdr_bg": (92, 30, 10, 224), "box_bg": (74, 22, 8, 234), "border": (252, 210, 104, 245), "tag_bg": (242, 162, 28, 255), "tag_fg": (48, 12, 4, 255), "grad": (34, 10, 4)},       # Saffron Vermilion
    {"hdr_bg": (54, 14, 62, 224), "box_bg": (44, 10, 52, 234), "border": (246, 202, 108, 245), "tag_bg": (230, 162, 48, 255), "tag_fg": (32, 6, 38, 255), "grad": (22, 5, 28)},      # Sacred Plum-Gold
    {"hdr_bg": (10, 54, 64, 224), "box_bg": (8, 44, 54, 234), "border": (248, 208, 102, 245), "tag_bg": (234, 172, 42, 255), "tag_fg": (8, 32, 38, 255), "grad": (4, 22, 28)},       # Peacock Teal-Gold
    {"hdr_bg": (66, 36, 14, 224), "box_bg": (54, 28, 10, 234), "border": (248, 206, 98, 245), "tag_bg": (236, 168, 36, 255), "tag_fg": (38, 18, 6, 255), "grad": (28, 14, 5)},       # Ancient Bronze-Amber
    {"hdr_bg": (22, 18, 64, 224), "box_bg": (16, 14, 52, 234), "border": (228, 212, 164, 245), "tag_bg": (218, 184, 88, 255), "tag_fg": (16, 14, 42, 255), "grad": (10, 8, 30)},     # Midnight Indigo-Silver
]

XFADE_STYLES = ["fade", "smoothleft", "smoothright", "dissolve"]

# Runtime flag: if Gemini live image-gen returns 403/429 (free-tier image quota), skip remaining calls immediately and use the 20-Artwork Vault
LIVE_ART_ENABLED = True

def clean_tamil_text(s):
    s = re.sub(r"[^\u0B80-\u0BFF0-9\s.,!?:;\-()]", " ", str(s or ""))
    return re.sub(r"\s+", " ", s).strip()

def clean_spoken_tamil(s):
    t = re.sub(r"[^\u0B80-\u0BFF\s.,!?]", " ", str(s or ""))
    return re.sub(r"\s+", " ", t).strip()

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

def make_header_png(badge_text, theme, out_path):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    px, py, pw, ph = 34, 30, W - 68, 46
    draw.rounded_rectangle([px, py, px + pw, py + ph], radius=23, fill=theme["hdr_bg"], outline=theme["border"], width=2)
    f = ImageFont.truetype(FONT_TA_SANS, 14, layout_engine=ImageFont.Layout.RAQM)
    label = clean_tamil_text(badge_text)[:28] + " - முருகேசன் ஜோதிடம்"
    draw_centered_multiline(draw, [label], f, W / 2, py + 12, (255, 242, 198, 255))
    img.save(out_path)

def make_subtitle_png(text, badge_text, theme, out_path):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    gr, gg, gb = theme["grad"]
    for row in range(H - 320, H):
        alpha = int(228 * ((row - (H - 320)) / 320.0) ** 1.35)
        draw.line([(0, row), (W, row)], fill=(gr, gg, gb, alpha))

    bx, by, bw, bh = 26, H - 246, W - 52, 174
    draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=18, fill=theme["box_bg"], outline=theme["border"], width=2)

    tag_w, tag_h = 250, 30
    tag_x, tag_y = (W - tag_w) // 2, by - 15
    draw.rounded_rectangle([tag_x, tag_y, tag_x + tag_w, tag_y + tag_h], radius=15, fill=theme["tag_bg"], outline=(255, 244, 194, 255), width=2)
    f_badge = ImageFont.truetype(FONT_TA_SANS, 13, layout_engine=ImageFont.Layout.RAQM)
    draw_centered_multiline(draw, [clean_tamil_text(badge_text)[:24] or "நேரடிப் பஞ்சாங்கச் சிறப்பு"], f_badge, W / 2, tag_y + 5, theme["tag_fg"], shadow=False)

    f_sub = ImageFont.truetype(FONT_TA_SANS, 16, layout_engine=ImageFont.Layout.RAQM)
    draw_centered_multiline(draw, wrap_tamil(text, 30, 3), f_sub, W / 2, by + 34, (255, 250, 238, 255), line_gap=14)

    f_wm = ImageFont.truetype(FONT_TA_SANS, 12, layout_engine=ImageFont.Layout.RAQM)
    draw_centered_multiline(draw, ["முருகேசன் ஜோதிடம் செயலி - ஜோதிடர் உலகம்"], f_wm, W / 2, H - 52, (248, 214, 122, 245))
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

def build_daily_scene_plan(today_iso):
    """
    Bot v79: Deterministic Day-of-Year shuffle over the 20-Artwork Vault!
    Guarantees ALL 10 scenes across today's 5 videos are 100% distinct (ZERO repetition in a day)
    and consecutive days rotate into completely fresh pairs!
    """
    seed = int(hashlib.sha256(f"mj_v79_{today_iso}".encode()).hexdigest()[:12], 16)
    rng = random.Random(seed)
    kovil_pool = [p for p in KOVIL_VAULT if os.path.exists(p)]
    astro_pool = [p for p in ASTRO_VAULT if os.path.exists(p)]
    rng.shuffle(kovil_pool)
    rng.shuffle(astro_pool)

    # 2 Kovil videos -> 4 distinct kovil scenes; 3 Astro videos -> 6 distinct astro scenes
    plan = [
        (kovil_pool[0], kovil_pool[1]),
        (kovil_pool[2], kovil_pool[3]),
        (astro_pool[0], astro_pool[1]),
        (astro_pool[2], astro_pool[3]),
        (astro_pool[4], astro_pool[5]),
    ]
    return plan

def maybe_generate_live_gemini_art(idx, topic_hint, out_jpg):
    """
    Bot v79 Bonus: Tries generating a brand-new, topic-matched 9:16 watercolor-sketch artwork via Gemini Image API
    using the user's GEMINI_API_KEY. If free-tier quota doesn't include image-gen, disables gracefully for this run
    and falls back instantly to the 20-Artwork Vault!
    """
    global LIVE_ART_ENABLED
    if not LIVE_ART_ENABLED:
        return None
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        LIVE_ART_ENABLED = False
        return None

    style_kind = "South Indian devotional temple scene" if idx < 2 else "South Indian Vedic astrology cosmic and heritage scene"
    prompt = (
        f"Create a vertical 9:16 traditional watercolor and fine ink color-sketch illustration of a {style_kind} "
        f"inspired by this Tamil theme: {topic_hint[:140]}. "
        f"Rich vibrant devotional colors, warm golden light, museum-grade artistic brushwork. "
        f"Strictly NO text, NO letters, NO numbers, NO watermarks."
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {"aspectRatio": "9:16"}
        }
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-image:generateContent?key={api_key}"
    try:
        r = requests.post(url, json=payload, timeout=35)
        if r.status_code == 200:
            parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
            for p in parts:
                inline = p.get("inlineData") or p.get("inline_data")
                if inline and inline.get("data"):
                    raw = base64.b64decode(inline["data"])
                    im = Image.open(io.BytesIO(raw)).convert("RGB").resize((720, 1280), Image.Resampling.LANCZOS)
                    im.save(out_jpg, "JPEG", quality=88, optimize=True)
                    print(f"[Art] Live Gemini AI Color-Sketch OK for video #{idx+1}!")
                    return out_jpg
        elif r.status_code in (400, 403, 404, 429):
            print(f"[Art] Live Gemini Image HTTP {r.status_code} -> switching to 20-Artwork Curated Vault for this run.")
            LIVE_ART_ENABLED = False
    except Exception as e:
        print(f"[Art] Live Gemini Image skipped ({e}) -> using 20-Artwork Vault.")
    return None

def build_zoompan_filter(motion_id, dur_sec):
    """6 distinct cinematic Ken Burns camera motions so videos never feel static or identical."""
    frames = max(24, int(dur_sec * FPS))
    presets = [
        f"zoompan=z='min(zoom+0.00055,1.13)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)-on*0.14':d={frames}:s={W}x{H}:fps={FPS}",
        f"zoompan=z='if(eq(on,1),1.13,max(zoom-0.00045,1.0))':x='iw/2-(iw/zoom/2)+sin(on/36)*10':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}",
        f"zoompan=z='min(zoom+0.00045,1.11)':x='iw/2-(iw/zoom/2)+on*0.16':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}",
        f"zoompan=z='min(zoom+0.00045,1.11)':x='iw/2-(iw/zoom/2)-on*0.16':y='ih/2-(ih/zoom/2)+on*0.08':d={frames}:s={W}x{H}:fps={FPS}",
        f"zoompan=z='if(eq(on,1),1.12,max(zoom-0.00040,1.0))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)+on*0.12':d={frames}:s={W}x{H}:fps={FPS}",
        f"zoompan=z='min(zoom+0.00050,1.12)':x='iw/2-(iw/zoom/2)+sin(on/28)*9':y='ih/2-(ih/zoom/2)-on*0.10':d={frames}:s={W}x{H}:fps={FPS}",
    ]
    return f"scale=810:1440:force_original_aspect_ratio=increase,crop=810:1440,{presets[motion_id % len(presets)]},format=yuv420p"

def shape_natural_tamil_speech(text):
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    t = t.replace(" மற்றும் ", ", மற்றும் ")
    t = t.replace(" ஆனால் ", ", ஆனால் ")
    t = t.replace(" எனவே ", ", எனவே ")
    t = re.sub(r",\s*,", ",", t)
    return t

def polish_tamil_script_with_gemini(idx, title_ta, raw_lines, hook_ta, fb1, fb2, fb3):
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    topic_type = "தினசரி கோவில் விசேஷம் மற்றும் வழிபாட்டுப் பலன்" if idx < 2 else "ஜோதிடம், ஜாதகம், தசா புக்தி மற்றும் கிரகப் பலன்"
    raw_info = " | ".join([x for x in ([title_ta] + raw_lines + [hook_ta]) if x])
    if not api_key:
        return [clean_spoken_tamil(fb1), clean_spoken_tamil(fb2), clean_spoken_tamil(fb3)]

    prompt = (
        f"நீங்கள் தமிழ்நாட்டின் பிரபலமான, இனிமையாகப் பேசும் ஜோதிட மற்றும் ஆன்மிக தொலைக்காட்சி தொகுப்பாளர்.\n"
        f"கீழே உள்ள தகவலை வைத்து '{topic_type}' என்ற தலைப்பில் 15 வினாடி தமிழ் வீடியோவிற்கு 3 இயல்பான, இனிமையான, முழுமையான பேச்சுத் தமிழ் வாக்கியங்கள் எழுதுங்கள்.\n"
        f"கட்டாய விதிகள்:\n"
        f"1. ஒவ்வொரு வாக்கியமும் 10 முதல் 15 தமிழ் வார்த்தைகளுக்குள், மனிதர் இயல்பாகப் பேசுவது போல் இருக்க வேண்டும்.\n"
        f"2. எண்கள் (0-9), தேதி வடிவம் (24-12-2026), ஆங்கில வார்த்தைகள், முக்காற்புள்ளி (:), அடைப்புக்குறிகள் எதுவும் இருக்கக் கூடாது. எண்கள் தேவைப்பட்டால் தமிழ் எழுத்தில் மட்டும் எழுதவும் (உதாரணம்: ஏழாம், ஒன்பதாம், இருபத்து நான்கு).\n"
        f"3. முதல் வாக்கியம் 'வணக்கம்!' எனத் தொடங்கி இன்றைய சிறப்பைச் சொல்ல வேண்டும்; இரண்டாவது வாக்கியம் அதன் ஆழமான பலன் அல்லது சூட்சுமத்தைச் சொல்ல வேண்டும்; மூன்றாவது வாக்கியம் நேயர்களுக்குப் பயனுள்ள வழிபாட்டு அல்லது ஜோதிட ஆலோசனையைச் சொல்ல வேண்டும்.\n"
        f"4. இந்த 3 வாக்கியங்களில் ஆப் விளம்பரம் எதுவும் சேர்க்க வேண்டாம்.\n"
        f"5. JSON array ஆக மட்டும் பதில் தாருங்கள்: [\"வாக்கியம் 1\", \"வாக்கியம் 2\", \"வாக்கியம் 3\"]\n\n"
        f"தகவல்: {raw_info or fb1 + ' ' + fb2}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"}
    }
    for text_model in ["gemini-2.5-flash", "gemini-2.5-flash-lite"]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{text_model}:generateContent?key={api_key}"
        try:
            r = requests.post(url, json=payload, timeout=22)
            if r.status_code == 200:
                txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                arr = json.loads(txt)
                if isinstance(arr, list) and len(arr) >= 3:
                    cleaned = [clean_spoken_tamil(x) for x in arr[:3] if clean_spoken_tamil(x)]
                    if len(cleaned) == 3:
                        return cleaned
        except Exception as e:
            print(f"[Script] {text_model} fallback ({e})")
    return [clean_spoken_tamil(fb1), clean_spoken_tamil(fb2), clean_spoken_tamil(fb3)]

def decode_gemini_audio_to_wav(b64_data, mime_type, out_wav):
    raw = base64.b64decode(b64_data)
    mt = (mime_type or "").lower()
    if "pcm" in mt or "l16" in mt or not mt:
        rate_m = re.search(r"rate=(\d+)", mt)
        sr = int(rate_m.group(1)) if rate_m else 24000
        with wave.open(out_wav, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(raw)
        return out_wav
    fmt = "wav" if "wav" in mt else ("mp3" if "mpeg" in mt or "mp3" in mt else "ogg")
    seg = AudioSegment.from_file(io.BytesIO(raw), format=fmt)
    seg.set_frame_rate(24000).set_channels(1).export(out_wav, format="wav")
    return out_wav

def synth_gemini_single_call_wav(idx, texts, out_raw_wav):
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("[TTS] GEMINI_API_KEY missing -> using edge-tts fallback")
        return False

    voice_name, voice_desc = GEMINI_TAMIL_VOICES[idx % len(GEMINI_TAMIL_VOICES)]
    clean_parts = [clean_spoken_tamil(t) for t in texts]
    joined_script = "\n\n".join(clean_parts)

    tts_prompt = (
        f"Speak the following Tamil script in a 100% authentic native Tamil Nadu (Chennai / Madurai) Tamil accent — "
        f"{voice_desc}, calm, warm, devotional and astrology television presenter voice. "
        f"Pronounce every Tamil word naturally with native Tamil phonology (never foreign, English, or Hindi accent). "
        f"Pause gently for about half a second between each paragraph. "
        f"Read ONLY the Tamil lines below, cleanly and naturally, without adding or skipping any words:\n\n"
        f"{joined_script}"
    )

    payload = {
        "contents": [{"parts": [{"text": tts_prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {
                        "voiceName": voice_name
                    }
                }
            }
        }
    }

    for model_id in GEMINI_TTS_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={api_key}"
        for attempt in range(2):
            try:
                r = requests.post(url, json=payload, timeout=75)
                if r.status_code == 200:
                    data = r.json()
                    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                    for p in parts:
                        inline = p.get("inlineData") or p.get("inline_data")
                        if inline and inline.get("data"):
                            mime = inline.get("mimeType") or inline.get("mime_type") or "audio/L16;codec=pcm;rate=24000"
                            decode_gemini_audio_to_wav(inline["data"], mime, out_raw_wav)
                            chk = AudioSegment.from_wav(out_raw_wav)
                            if len(chk) >= 8000:
                                print(f"[TTS] Gemini Native Tamil OK ({model_id} / {voice_name} / {len(chk)/1000.0:.1f}s)")
                                return True
                            else:
                                print(f"[TTS] {model_id} returned short audio ({len(chk)}ms), retrying...")
                elif r.status_code in (429, 503, 500):
                    wait_s = 18 * (attempt + 1)
                    print(f"[TTS] {model_id} HTTP {r.status_code}, waiting {wait_s}s before retry...")
                    time.sleep(wait_s)
                    continue
                else:
                    print(f"[TTS] {model_id} HTTP {r.status_code}: {r.text[:200]}")
                    break
            except Exception as e:
                print(f"[TTS] {model_id} error ({e})")
                if attempt == 0:
                    time.sleep(8)
    return False

def align_four_segments(voice_seg, texts, lead_pad_ms=280):
    total_ms = len(voice_seg)
    weights = [max(8, len(clean_spoken_tamil(t))) for t in texts]
    total_w = float(sum(weights))

    sil_thresh = max(-45.0, voice_seg.dBFS - 14.0) if voice_seg.dBFS > -60 else -38.0
    silences = detect_silence(voice_seg, min_silence_len=200, silence_thresh=sil_thresh)
    midpoints = [int((a + b) / 2) for a, b in silences if 1500 < (a + b) / 2 < total_ms - 1500]

    cum = 0.0
    targets = []
    for w in weights[:3]:
        cum += w
        targets.append(int(total_ms * (cum / total_w)))

    splits = []
    prev_ms = 0
    for idx_s, target in enumerate(targets):
        remaining_segs = 3 - idx_s
        min_allowed = prev_ms + 2200
        max_allowed = total_ms - (remaining_segs * 2200)
        candidates = [m for m in midpoints if min_allowed <= m <= max_allowed and abs(m - target) <= 2600]
        if candidates:
            chosen = min(candidates, key=lambda m: abs(m - target))
        else:
            chosen = max(min_allowed, min(max_allowed, target))
        splits.append(chosen)
        prev_ms = chosen

    bounds = [0] + splits + [total_ms]
    ts = []
    for i in range(4):
        t0 = (lead_pad_ms + bounds[i]) / 1000.0
        t1 = (lead_pad_ms + bounds[i + 1]) / 1000.0
        ts.append((t0, t1))
    return ts

async def synth_tamil_mp3(text, out_mp3, voice="ta-IN-ValluvarNeural", rate="+1%", pitch="-2Hz"):
    comm = edge_tts.Communicate(shape_natural_tamil_speech(text), voice=voice, rate=rate, pitch=pitch)
    await comm.save(out_mp3)

def master_voice_studio_wav(in_wav, out_wav, is_gemini=True):
    if is_gemini:
        af = (
            "aresample=44100,"
            "highpass=f=75,"
            "equalizer=f=220:t=q:w=1.2:g=1.4,"
            "equalizer=f=4200:t=q:w=1.6:g=-1.0,"
            "acompressor=threshold=-18dB:ratio=2.0:attack=15:release=140:makeup=1.5,"
            "alimiter=limit=0.95"
        )
    else:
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
    sr = 44100
    n = int(total_sec * sr)
    t = np.linspace(0, total_sec, n, endpoint=False)
    cycle = 3.2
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
    bells = np.zeros_like(t)
    for bt in bell_times:
        mask = t >= bt
        dt = t[mask] - bt
        bells[mask] += (
            0.40 * np.sin(2 * np.pi * 523.25 * dt) * np.exp(-2.1 * dt)
            + 0.18 * np.sin(2 * np.pi * 1046.5 * dt) * np.exp(-3.4 * dt)
        )
    arr = 0.024 * tanpura + 0.022 * bells
    arr = np.clip(arr * np.minimum(1.0, t / 0.8) * np.minimum(1.0, (total_sec - t) / 1.2), -0.95, 0.95)
    mono = AudioSegment((arr * 32767).astype(np.int16).tobytes(), frame_rate=sr, sample_width=2, channels=1)
    return mono.set_channels(2)

def render_single_video(idx, reel, today_iso, scene_pair):
    raw_lines = [clean_tamil_text(x) for x in (reel.get("lines") or []) if clean_tamil_text(x)]
    title_ta = clean_tamil_text(reel.get("title") or "")
    hook_ta = clean_tamil_text(reel.get("hook") or "")

    astro_fallbacks = [
        ("வணக்கம்! இன்றைய கோவில் விசேஷமும் பஞ்சாங்கச் சிறப்பும் நம் வாழ்வில் நன்மைகளைக் கொண்டு வரும்.",
         "அதிகாலை சுப ஓரையில் தீபம் ஏற்றி இஷ்ட தெய்வத்தை வழிபடுவது மன அமைதியும் காரிய வெற்றியும் தரும்.",
         "நல்ல நேரம் மற்றும் திதி நட்சத்திரத்தை அறிந்து சுப காரியங்களைத் தொடங்குவது மிகச் சிறந்தது."),
        ("வணக்கம்! இன்றைய புண்ணிய நாளின் விசேஷ வழிபாடும் கோவில் தரிசனப் பலன்களும் மிக உயர்வானவை.",
         "புண்ணிய திதி மற்றும் நட்சத்திர நாளில் கோவில் தரிசனம் செய்வது கிரக தோஷங்களைக் குறைக்கும்.",
         "குடும்ப நலனுக்கும் தொழில் வளர்ச்சிக்கும் இன்றைய சுப நேர வழிபாடு மிகுந்த பலன் தரும்."),
        ("வணக்கம்! ஜாதகத்தில் நடப்பு தசா புக்தி பலனைத் துல்லியமாகக் கணிக்கும் சூட்சுமத்தைப் பார்ப்போம்.",
         "லக்னாதிபதி பலமும் நடப்பு தசாநாதனின் ஆதிபத்தியமும் இணைந்தே ஒருவருக்கு யோக பலன்களைத் தரும்.",
         "கோச்சார குரு மற்றும் சனி பார்வையை தசா புக்தியுடன் இணைத்துப் பார்ப்பதே துல்லிய பலன் தரும்."),
        ("வணக்கம்! திருமணப் பொருத்தம் பார்க்கும்போது களத்திர பாவ ஆய்வு எவ்வளவு முக்கியம் தெரியுமா?",
         "நட்சத்திரப் பொருத்தத்துடன் ஏழாம் பாவம், சுக்கிரன் மற்றும் செவ்வாய் பலத்தை ஆய்வு செய்வது மிக அவசியம்.",
         "தசா சந்திப்பு மற்றும் இருவர் ஜாதகத்தின் லக்ன பலம் ஒத்துப்போனால் இனிய இல்லறம் அமையும்."),
        ("வணக்கம்! கிரகப் பெயர்ச்சி மற்றும் வாஸ்து சூட்சுமப் பலன்கள் நம் குடும்ப வளர்ச்சியைத் தீர்மானிக்கின்றன.",
         "குரு, சனி, ராகு கேது பெயர்ச்சிகள் ராசிக்கு ஏற்ப தொழில், தன வரவு மற்றும் ஆரோக்கியத்தில் மாற்றம் தரும்.",
         "வீட்டின் ஈசானிய மூலை சுத்தமாகவும் வெளிச்சமாகவும் இருப்பது குடும்பத்திற்கு சுப அதிர்வுகளைத் தரும்.")
    ]
    fb1, fb2, fb3 = astro_fallbacks[idx % len(astro_fallbacks)]

    # 1. Pure spoken Tamil script
    s1_txt, s2_txt, s3_txt = polish_tamil_script_with_gemini(idx, title_ta, raw_lines, hook_ta, fb1, fb2, fb3)
    outro_spoken = "முருகேசன் ஜோதிடம்! ஜோதிடர்களுக்கான நம்பர் ஒன் டிஜிட்டல் ஆப்!"
    texts = [s1_txt, s2_txt, s3_txt, outro_spoken]

    # 2. Single-Call Native Tamil Gemini 2.5 TTS
    gem_raw_wav = os.path.join(TMP_DIR, f"v{idx}_gem_raw.wav")
    gem_master_wav = os.path.join(TMP_DIR, f"v{idx}_gem_master.wav")
    used_gemini = synth_gemini_single_call_wav(idx, texts, gem_raw_wav)

    if used_gemini:
        master_voice_studio_wav(gem_raw_wav, gem_master_wav, is_gemini=True)
        seg = AudioSegment.from_wav(gem_master_wav).set_frame_rate(44100).set_channels(2)
        st = max(0, detect_leading_silence(seg, silence_threshold=-40.0) - 40)
        en = max(0, detect_leading_silence(seg.reverse(), silence_threshold=-40.0) - 80)
        trimmed = seg[st:len(seg) - en] if (len(seg) - en > st + 4000) else seg
        lead_ms = 280
        tail_ms = 900
        ts = align_four_segments(trimmed, texts, lead_pad_ms=lead_ms)
        voice_full = (
            AudioSegment.silent(duration=lead_ms, frame_rate=44100).set_channels(2)
            + trimmed
            + AudioSegment.silent(duration=tail_ms, frame_rate=44100).set_channels(2)
        )
        outro_dur = (len(voice_full) / 1000.0) - ts[3][0]
        if outro_dur < 4.2:
            extra_ms = int((4.2 - outro_dur) * 1000)
            voice_full += AudioSegment.silent(duration=extra_ms, frame_rate=44100).set_channels(2)
        ts[3] = (ts[3][0], len(voice_full) / 1000.0)
    else:
        is_male = (idx % 2 == 0)
        voice = "ta-IN-ValluvarNeural" if is_male else "ta-IN-PallaviNeural"
        edge_prosody = [
            ("+3%", "-1Hz" if is_male else "+0Hz"),
            ("+4%", "-1Hz" if is_male else "+0Hz"),
            ("+3%", "-2Hz" if is_male else "-1Hz"),
            ("+2%", "+0Hz"),
        ]
        voice_full = AudioSegment.silent(duration=280, frame_rate=44100).set_channels(2)
        ts = []
        for k, txt in enumerate(texts):
            seg_raw_wav = os.path.join(TMP_DIR, f"v{idx}_s{k}_raw.wav")
            seg_master_wav = os.path.join(TMP_DIR, f"v{idx}_s{k}_master.wav")
            seg_mp3 = os.path.join(TMP_DIR, f"v{idx}_s{k}.mp3")
            r_val, p_val = edge_prosody[k]
            asyncio.run(synth_tamil_mp3(txt, seg_mp3, voice=voice, rate=r_val, pitch=p_val))
            AudioSegment.from_mp3(seg_mp3).set_frame_rate(44100).set_channels(1).export(seg_raw_wav, format="wav")
            master_voice_studio_wav(seg_raw_wav, seg_master_wav, is_gemini=False)
            seg = AudioSegment.from_wav(seg_master_wav).set_frame_rate(44100).set_channels(2)
            st = max(0, detect_leading_silence(seg, silence_threshold=-38.0) - 40)
            en = max(0, detect_leading_silence(seg.reverse(), silence_threshold=-38.0) - 70)
            gap_ms = 280 if k < 2 else (360 if k == 2 else 850)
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

    # 3. Bot v79: Distinct Theme + Distinct Art Pair (Live AI Art if available + 20-Artwork Vault!)
    day_offset = int(hashlib.md5(today_iso.encode()).hexdigest()[:6], 16)
    theme = VIDEO_THEMES[(day_offset + idx) % len(VIDEO_THEMES)]

    badge = reel.get("badge") or "நேரடிப் பஞ்சாங்கச் சிறப்பு"
    hdr_png = os.path.join(TMP_DIR, f"v{idx}_hdr.png")
    sub1_png = os.path.join(TMP_DIR, f"v{idx}_sub1.png")
    sub2_png = os.path.join(TMP_DIR, f"v{idx}_sub2.png")
    sub3_png = os.path.join(TMP_DIR, f"v{idx}_sub3.png")
    outro_png = os.path.join(TMP_DIR, f"v{idx}_outro.png")

    make_header_png(badge, theme, hdr_png)
    b1_lbl = "கோவில் விசேஷம்" if idx < 2 else "ஜோதிட ஆய்வு"
    b2_lbl = "வழிபாட்டுப் பலன்" if idx < 2 else "ஜாதக சூட்சுமம்"
    b3_lbl = "இன்றைய சிறப்புப் பலன்" if idx < 2 else "ஜோதிடர் குறிப்பு"
    make_subtitle_png(s1_txt, b1_lbl, theme, sub1_png)
    make_subtitle_png(s2_txt, b2_lbl, theme, sub2_png)
    make_subtitle_png(s3_txt, b3_lbl, theme, sub3_png)
    make_outro_png(outro_png)

    live_art_path = os.path.join(TMP_DIR, f"v{idx}_live_art.jpg")
    live_img = maybe_generate_live_gemini_art(idx, f"{title_ta} {s1_txt}", live_art_path)
    img1 = live_img if live_img else scene_pair[0]
    img2 = scene_pair[1]
    print(f"[Visual] Video #{idx+1}: Scene1={os.path.basename(img1)} | Scene2={os.path.basename(img2)} | Theme=#{(day_offset + idx) % len(VIDEO_THEMES)}")

    xf = 0.5
    t_s1_end, t_s2_end = ts[1][0], ts[3][0]
    d1, d2, d3 = t_s1_end + xf, (t_s2_end - t_s1_end) + xf, (total_sec - t_s2_end) + 0.2
    c1, c2, c3 = os.path.join(TMP_DIR, f"v{idx}_c1.mp4"), os.path.join(TMP_DIR, f"v{idx}_c2.mp4"), os.path.join(TMP_DIR, f"v{idx}_c3.mp4")

    vf1 = build_zoompan_filter(day_offset + idx * 2, d1)
    vf2 = build_zoompan_filter(day_offset + idx * 2 + 1, d2)
    vf3 = f"scale=810:1440:force_original_aspect_ratio=increase,crop=810:1440,zoompan=z='min(zoom+0.0003,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={max(24, int(d3*FPS))}:s={W}x{H}:fps={FPS},format=yuv420p"

    subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", img1, "-vf", vf1, "-t", f"{d1:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", c1], check=True)
    subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", img2, "-vf", vf2, "-t", f"{d2:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", c2], check=True)
    subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", IMG_OUTRO, "-vf", vf3, "-t", f"{d3:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", c3], check=True)

    xf_style = XFADE_STYLES[(day_offset + idx) % len(XFADE_STYLES)]
    fc = (
        f"[0:v][1:v]xfade=transition={xf_style}:duration={xf}:offset={t_s1_end:.3f}[v01];"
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
        "summary": reel.get("summary") or "கலர் ஸ்கெட்ச் அனிமேஷன், இயல்பான தமிழ் குரல் மற்றும் சப்டைட்டிலுடன் நேரடிப் பஞ்சாங்க சரிபார்ப்பு வீடியோ.",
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
        scene_plan = build_daily_scene_plan(today_iso)
        published = []
        for idx, reel in enumerate(reels):
            if idx > 0 and os.environ.get("GEMINI_API_KEY", "").strip():
                print("[TTS] Cooldown 13s before next video...")
                time.sleep(13)
            print(f"Rendering daily Color-Sketch video {idx+1}/{len(reels)}...")
            published.append(render_single_video(idx, reel, today_iso, scene_plan[idx]))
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
