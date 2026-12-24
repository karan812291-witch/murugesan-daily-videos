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

# Bot v80: 20-Artwork Curated Tamil Watercolor-Sketch Vault (10 Kovil/Devotional + 10 Astrology/Jadhagam/Vasthu)
# For 10 videos/day -> 20 scenes/day -> ALL 20 artworks used with ZERO same-day repetition!
KOVIL_VAULT = [os.path.join(ASSETS_DIR, f"kovil_{i:02d}.jpg") for i in range(1, 11)]
ASTRO_VAULT = [os.path.join(ASSETS_DIR, f"astro_{i:02d}.jpg") for i in range(1, 11)]

DAILY_VIDEO_COUNT = 10

FONT_TA_SANS  = "/usr/share/fonts/truetype/noto/NotoSansTamil-Bold.ttf"
FONT_TA_SERIF = "/usr/share/fonts/truetype/noto/NotoSerifTamil-Bold.ttf"
FONT_EN_BOLD  = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

W, H, FPS = 540, 960, 24

GEMINI_TTS_MODELS = [
    "gemini-2.5-flash-preview-tts",
    "gemini-3.1-flash-tts-preview",
]
# 10 natural Chirp 3 HD voices rotated across the 10 daily videos
GEMINI_TAMIL_VOICES = [
    ("Charon", "warm, deep, composed Tamil male"),
    ("Kore", "clear, expressive, warm Tamil female"),
    ("Gacrux", "mature, dignified Tamil male"),
    ("Sulafar", "gentle, soothing, clear Tamil female"),
    ("Orus", "confident, calm Tamil male"),
    ("Vindemiatrix", "soft, graceful, devotional Tamil female"),
    ("Puck", "bright, energetic, clear Tamil male"),
    ("Zephyr", "crisp, pleasant, modern Tamil female"),
    ("Fenrir", "rich, resonant, authoritative Tamil male"),
    ("Leda", "warm, melodic, articulate Tamil female"),
]

# 8 Distinct Rich Color Themes
VIDEO_THEMES = [
    {"hdr_bg": (58, 10, 18, 224), "box_bg": (48, 8, 16, 234), "border": (245, 199, 86, 245), "tag_bg": (224, 152, 26, 255), "tag_fg": (36, 6, 10, 255), "grad": (20, 4, 8)},
    {"hdr_bg": (14, 28, 68, 224), "box_bg": (10, 22, 56, 234), "border": (244, 204, 102, 245), "tag_bg": (232, 174, 42, 255), "tag_fg": (12, 20, 46, 255), "grad": (6, 12, 32)},
    {"hdr_bg": (12, 52, 38, 224), "box_bg": (8, 42, 30, 234), "border": (242, 202, 94, 245), "tag_bg": (228, 166, 36, 255), "tag_fg": (10, 34, 22, 255), "grad": (5, 24, 16)},
    {"hdr_bg": (92, 30, 10, 224), "box_bg": (74, 22, 8, 234), "border": (252, 210, 104, 245), "tag_bg": (242, 162, 28, 255), "tag_fg": (48, 12, 4, 255), "grad": (34, 10, 4)},
    {"hdr_bg": (54, 14, 62, 224), "box_bg": (44, 10, 52, 234), "border": (246, 202, 108, 245), "tag_bg": (230, 162, 48, 255), "tag_fg": (32, 6, 38, 255), "grad": (22, 5, 28)},
    {"hdr_bg": (10, 54, 64, 224), "box_bg": (8, 44, 54, 234), "border": (248, 208, 102, 245), "tag_bg": (234, 172, 42, 255), "tag_fg": (8, 32, 38, 255), "grad": (4, 22, 28)},
    {"hdr_bg": (66, 36, 14, 224), "box_bg": (54, 28, 10, 234), "border": (248, 206, 98, 245), "tag_bg": (236, 168, 36, 255), "tag_fg": (38, 18, 6, 255), "grad": (28, 14, 5)},
    {"hdr_bg": (22, 18, 64, 224), "box_bg": (16, 14, 52, 234), "border": (228, 212, 164, 245), "tag_bg": (218, 184, 88, 255), "tag_fg": (16, 14, 42, 255), "grad": (10, 8, 30)},
]

XFADE_STYLES = ["fade", "smoothleft", "smoothright", "dissolve"]

# 10 rich daily Tamil topic blueprints (4 Kovil/Panchangam + 6 Deep Astrology)
DAILY_TOPIC_BLUEPRINTS = [
    ("தினசரி கோவில் விசேஷம் மற்றும் பஞ்சாங்கச் சிறப்பு", "கோவில் விசேஷம்", "வழிபாட்டுப் பலன்", "இன்றைய சிறப்புப் பலன்"),
    ("இன்றைய திதி நட்சத்திரம் மற்றும் சுப ஓரை வழிபாடு", "சுப ஓரை சிறப்பு", "ஆலய தரிசன பலன்", "இன்றைய ஆன்மீகக் குறிப்பு"),
    ("ஆலய தீப வழிபாடும் கிரக தோஷ நிவர்த்தி பலனும்", "தீப வழிபாடு", "தோஷ நிவர்த்தி", "வழிபாட்டு ஆலோசனை"),
    ("இன்றைய விரத மகிமையும் இஷ்ட தெய்வ அருளும்", "விரத மகிமை", "அருள் பலன்", "பக்தி வழிமுறை"),
    ("ஜாதகத்தில் நடப்பு தசா புக்தி பலன் கணிக்கும் சூட்சுமம்", "ஜோதிட ஆய்வு", "தசா புக்தி சூட்சுமம்", "ஜோதிடர் குறிப்பு"),
    ("திருமணப் பொருத்தம் மற்றும் ஏழாம் பாவ களத்திர ஆய்வு", "திருமணப் பொருத்தம்", "களத்திர பாவ பலன்", "இல்லற ஜோதிடக் குறிப்பு"),
    ("குரு சனி ராகு கேது கிரகப் பெயர்ச்சிப் பலன்கள்", "கிரகப் பெயர்ச்சி", "கோச்சாரப் பலன்", "ராசி ஆலோசனை"),
    ("வீட்டு வாஸ்து சூட்சுமமும் ஈசானிய மூலை சுப அதிர்வும்", "வாஸ்து சூட்சுமம்", "இல்ல வளர்ச்சி", "வாஸ்து ஆலோசனை"),
    ("நவாம்ச கட்டமும் வர்க்கோத்தம கிரக யோகப் பலனும்", "நவாம்ச ஆய்வு", "வர்க்கோத்தம யோகம்", "ஜாதகக் குறிப்பு"),
    ("தன யோகம், தொழில் வளர்ச்சி மற்றும் எளிய ஜோதிடப் பரிகாரம்", "தன யோக ஆய்வு", "தொழில் வளர்ச்சி", "எளிய பரிகாரம்"),
]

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

def build_daily_scene_plan(today_iso, count=DAILY_VIDEO_COUNT):
    """
    Bot v80: Deterministic Day-of-Year shuffle over ALL 20 artworks!
    For 10 videos/day: 4 Kovil videos use 8 unique kovil scenes + 6 Astro videos use 10 unique astro + 2 remaining kovil scenes
    = ALL 20 unique scenes used across the 10 daily videos with ZERO duplicate artwork on the same day!
    """
    seed = int(hashlib.sha256(f"mj_v80_{today_iso}".encode()).hexdigest()[:12], 16)
    rng = random.Random(seed)
    kovil_pool = [p for p in KOVIL_VAULT if os.path.exists(p)]
    astro_pool = [p for p in ASTRO_VAULT if os.path.exists(p)]
    rng.shuffle(kovil_pool)
    rng.shuffle(astro_pool)

    # First 4 videos = Kovil/Devotional (8 unique kovil images)
    # Videos 5..9 = Pure Astro (10 unique astro images)
    # Video 10 = Remaining 2 unique kovil images (devotional/remedy blend) -> ALL 20 images used with 0 repeat!
    plan = [
        (kovil_pool[0], kovil_pool[1]),
        (kovil_pool[2], kovil_pool[3]),
        (kovil_pool[4], kovil_pool[5]),
        (kovil_pool[6], kovil_pool[7]),
        (astro_pool[0], astro_pool[1]),
        (astro_pool[2], astro_pool[3]),
        (astro_pool[4], astro_pool[5]),
        (astro_pool[6], astro_pool[7]),
        (astro_pool[8], astro_pool[9]),
        (kovil_pool[8], kovil_pool[9]),
    ]
    return plan[:count]

def maybe_generate_live_gemini_art(idx, topic_hint, out_jpg):
    global LIVE_ART_ENABLED
    if not LIVE_ART_ENABLED:
        return None
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        LIVE_ART_ENABLED = False
        return None

    style_kind = "South Indian devotional temple scene" if idx < 4 else "South Indian Vedic astrology cosmic and heritage scene"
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

def tighten_speech_pauses(seg, max_pause_ms=360, target_pause_ms=240):
    """
    Bot v80 Timing Fix: Automatically compresses any long 1.5s–3.5s awkward dead-air gaps
    inserted by Gemini TTS down to a crisp, natural 240ms human breath pause!
    """
    if len(seg) < 2000:
        return seg
    sil_thresh = max(-44.0, seg.dBFS - 15.0) if seg.dBFS > -60 else -38.0
    silences = detect_silence(seg, min_silence_len=max_pause_ms, silence_thresh=sil_thresh)
    if not silences:
        return seg

    out = AudioSegment.empty()
    cursor = 0
    keep_half = target_pause_ms // 2
    for s_start, s_end in silences:
        if s_start < cursor:
            continue
        # Keep speech up to s_start + tiny natural tail
        cut_a = min(s_end, s_start + keep_half)
        cut_b = max(cut_a, s_end - keep_half)
        out += seg[cursor:cut_a]
        cursor = cut_b
    out += seg[cursor:]
    # Trim outer leading/trailing silence cleanly
    st = max(0, detect_leading_silence(out, silence_threshold=-40.0) - 35)
    en = max(0, detect_leading_silence(out.reverse(), silence_threshold=-40.0) - 60)
    if len(out) - en > st + 3000:
        out = out[st:len(out) - en]
    return out

def polish_tamil_script_with_gemini(idx, title_ta, raw_lines, hook_ta, fb1, fb2, fb3, today_iso, live_brief=""):
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    topic_type = DAILY_TOPIC_BLUEPRINTS[idx % len(DAILY_TOPIC_BLUEPRINTS)][0]
    raw_info = " | ".join([x for x in ([title_ta] + raw_lines + [hook_ta]) if x])
    if live_brief and idx in (0, 1):
        raw_info = raw_info + f" || TODAY_VERIFIED_LIVE_FACTS ({today_iso}): {live_brief[:900]}"
    if not api_key:
        return [clean_spoken_tamil(fb1), clean_spoken_tamil(fb2), clean_spoken_tamil(fb3)]

    prompt = (
        f"நீங்கள் தமிழ்நாட்டின் பிரபலமான, சுறுசுறுப்பாகவும் இனிமையாகவும் பேசும் ஜோதிட மற்றும் ஆன்மிக தொலைக்காட்சி தொகுப்பாளர்.\n"
        f"இன்றைய நாள் ({today_iso}) வீடியோ எண் {idx+1}-க்காக '{topic_type}' என்ற தலைப்பில் 15 வினாடி தமிழ் வீடியோவிற்கு 3 இயல்பான, தனித்துவமான பேச்சுத் தமிழ் வாக்கியங்கள் எழுதுங்கள்.\n"
        f"கட்டாய விதிகள்:\n"
        f"1. ஒவ்வொரு வாக்கியமும் 10 முதல் 14 தமிழ் வார்த்தைகளுக்குள், மனிதர் இயல்பாகத் தொடர்ந்து பேசுவது போல் இருக்க வேண்டும்.\n"
        f"2. எண்கள் (0-9), தேதி வடிவம் (24-12-2026), ஆங்கில வார்த்தைகள், முக்காற்புள்ளி (:), அடைப்புக்குறிகள் எதுவும் இருக்கக் கூடாது. எண்கள் தேவைப்பட்டால் தமிழ் எழுத்தில் மட்டும் எழுதவும்.\n"
        f"3. முதல் வாக்கியம் 'வணக்கம்!' எனத் தொடங்கி தலைப்பின் சிறப்பைச் சொல்ல வேண்டும்; இரண்டாவது வாக்கியம் அதன் ஆழமான பலன்/சூட்சுமத்தைச் சொல்ல வேண்டும்; மூன்றாவது வாக்கியம் பயனுள்ள வழிபாட்டு/ஜோதிட ஆலோசனையைச் சொல்ல வேண்டும்.\n"
        f"4. இந்த 3 வாக்கியங்களில் ஆப் விளம்பரம் எதுவும் சேர்க்க வேண்டாம்.\n"
        f"5. JSON array ஆக மட்டும் பதில் தாருங்கள்: [\"வாக்கியம் 1\", \"வாக்கியம் 2\", \"வாக்கியம் 3\"]\n\n"
        f"தகவல்: {raw_info or fb1 + ' ' + fb2}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.55, "responseMimeType": "application/json"}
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
    # Join with single space (NOT \n\n!) so Gemini speaks continuously without 2-3s dead-air breaks!
    joined_script = " ".join(clean_parts)

    tts_prompt = (
        f"Speak the following Tamil script in a 100% authentic native Tamil Nadu (Chennai / Madurai) Tamil accent — "
        f"{voice_desc}, lively, warm, clear Tamil devotional and astrology television presenter voice. "
        f"Pronounce every Tamil word naturally with native Tamil phonology (never foreign, English, or Hindi accent). "
        f"Speak smoothly and continuously at a brisk, engaging pace with only brief natural breath pauses between sentences — NO long pauses or silences. "
        f"Read ONLY the Tamil text below without adding or skipping any words:\n"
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
                                print(f"[TTS] Gemini Native Tamil OK ({model_id} / {voice_name} / raw {len(chk)/1000.0:.1f}s)")
                                return True
                            else:
                                print(f"[TTS] {model_id} returned short audio ({len(chk)}ms), retrying...")
                elif r.status_code in (429, 503, 500):
                    wait_s = 16 * (attempt + 1)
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

def align_four_segments(voice_seg, texts, lead_pad_ms=220):
    total_ms = len(voice_seg)
    weights = [max(8, len(clean_spoken_tamil(t))) for t in texts]
    total_w = float(sum(weights))

    sil_thresh = max(-45.0, voice_seg.dBFS - 14.0) if voice_seg.dBFS > -60 else -38.0
    silences = detect_silence(voice_seg, min_silence_len=140, silence_thresh=sil_thresh)
    midpoints = [int((a + b) / 2) for a, b in silences if 1200 < (a + b) / 2 < total_ms - 1200]

    cum = 0.0
    targets = []
    for w in weights[:3]:
        cum += w
        targets.append(int(total_ms * (cum / total_w)))

    splits = []
    prev_ms = 0
    for idx_s, target in enumerate(targets):
        remaining_segs = 3 - idx_s
        min_allowed = prev_ms + 2000
        max_allowed = total_ms - (remaining_segs * 2000)
        candidates = [m for m in midpoints if min_allowed <= m <= max_allowed and abs(m - target) <= 2200]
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

async def synth_tamil_mp3(text, out_mp3, voice="ta-IN-ValluvarNeural", rate="+3%", pitch="-1Hz"):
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

def render_single_video(idx, reel, today_iso, scene_pair, live_brief=""):
    raw_lines = [clean_tamil_text(x) for x in (reel.get("lines") or []) if clean_tamil_text(x)]
    title_ta = clean_tamil_text(reel.get("title") or "")
    hook_ta = clean_tamil_text(reel.get("hook") or "")

    astro_fallbacks = [
        ("வணக்கம்! இன்றைய கோவில் விசேஷமும் பஞ்சாங்கச் சிறப்பும் நம் வாழ்வில் நன்மைகளைக் கொண்டு வரும்.",
         "அதிகாலை சுப ஓரையில் தீபம் ஏற்றி இஷ்ட தெய்வத்தை வழிபடுவது மன அமைதியும் காரிய வெற்றியும் தரும்.",
         "நல்ல நேரம் மற்றும் திதி நட்சத்திரத்தை அறிந்து சுப காரியங்களைத் தொடங்குவது மிகச் சிறந்தது."),
        ("வணக்கம்! இன்றைய புண்ணிய நாளின் சுப ஓரை வழிபாடும் ஆலய தரிசனமும் மிக உயர்வானவை.",
         "புண்ணிய திதி மற்றும் நட்சத்திர நாளில் கோவில் தரிசனம் செய்வது கிரக தோஷங்களைக் குறைக்கும்.",
         "குடும்ப நலனுக்கும் தொழில் வளர்ச்சிக்கும் இன்றைய சுப நேர வழிபாடு மிகுந்த பலன் தரும்."),
        ("வணக்கம்! மாலை வேளையில் ஆலய தீபம் ஏற்றி வழிபடுவது வாழ்வில் உள்ள தடைகளை நீக்கும்.",
         "நல்லெண்ணெய் மற்றும் நெய் தீப வழிபாடு நவக்கிரக தோஷங்களைத் தணித்து மன நிம்மதி தரும்.",
         "குலதெய்வத்தையும் இஷ்ட தெய்வத்தையும் மனதார நினைத்துப் பிரார்த்தனை செய்வது சுப பலன் தரும்."),
        ("வணக்கம்! இன்றைய விரத மகிமையும் பக்தி வழிபாடும் குடும்பத்தில் அமைதியை வளர்க்கும்.",
         "பழங்கள் மற்றும் மலர்கள் சமர்ப்பித்து அர்ச்சனை செய்வது புண்ணிய பலன்களைப் பெருக்கும்.",
         "பெரியோர்களின் ஆசியோடு இன்றைய நற்காரியங்களைத் தொடங்கினால் சிறப்பான வெற்றி கிட்டும்."),
        ("வணக்கம்! ஜாதகத்தில் நடப்பு தசா புக்தி பலனைத் துல்லியமாகக் கணிக்கும் சூட்சுமத்தைப் பார்ப்போம்.",
         "லக்னாதிபதி பலமும் நடப்பு தசாநாதனின் ஆதிபத்தியமும் இணைந்தே ஒருவருக்கு யோக பலன்களைத் தரும்.",
         "கோச்சார குரு மற்றும் சனி பார்வையை தசா புக்தியுடன் இணைத்துப் பார்ப்பதே துல்லிய பலன் தரும்."),
        ("வணக்கம்! திருமணப் பொருத்தம் பார்க்கும்போது களத்திர பாவ ஆய்வு எவ்வளவு முக்கியம் தெரியுமா?",
         "நட்சத்திரப் பொருத்தத்துடன் ஏழாம் பாவம், சுக்கிரன் மற்றும் செவ்வாய் பலத்தை ஆய்வு செய்வது மிக அவசியம்.",
         "தசா சந்திப்பு மற்றும் இருவர் ஜாதகத்தின் லக்ன பலம் ஒத்துப்போனால் இனிய இல்லறம் அமையும்."),
        ("வணக்கம்! குரு, சனி மற்றும் ராகு கேது பெயர்ச்சிகள் நம் ராசியில் முக்கிய மாற்றங்களைத் தரும்.",
         "சுப கிரகப் பார்வை இருக்கும் காலத்தில் புதிய தொழில் முயற்சிகள் மிகச் சிறப்பாகக் கைகூடும்.",
         "பெயர்ச்சிக் காலத்தில் பொறுமையுடன் திட்டமிட்டுச் செயல்பட்டால் நிரந்தர வளர்ச்சி கிடைக்கும்."),
        ("வணக்கம்! வீட்டின் வாஸ்து அமைப்பு குடும்பத்தின் ஆரோக்கியத்தையும் செல்வ வளத்தையும் தீர்மானிக்கிறது.",
         "வீட்டின் ஈசானிய மூலை சுத்தமாகவும் வெளிச்சமாகவும் இருப்பது சுப அதிர்வுகளைத் தரும்.",
         "தலைவாசலில் அதிகாலை தீபம் ஏற்றுவதும் சுத்தமாக வைத்திருப்பதும் மங்களத்தைக் கொண்டு வரும்."),
        ("வணக்கம்! ஜாதகத்தில் நவாம்ச கட்டம் கிரகங்களின் உண்மையான உள்ளார்ந்த பலத்தைக் காட்டும்.",
         "ராசியிலும் நவாம்சத்திலும் ஒரே வீட்டில் அமரும் வர்க்கோத்தம கிரகம் மிக உயர்ந்த யோகப் பலன் தரும்.",
         "லக்ன பலத்துடன் நவாம்ச அதிபதியையும் இணைத்துப் பார்ப்பதே அனுபவ ஜோதிட முறையாகும்."),
        ("வணக்கம்! ஜாதகத்தில் தன யோகமும் தொழில் வளர்ச்சியும் எப்போது கைகூடும் என்று பார்ப்போம்.",
         "இரண்டாம் மற்றும் பதினொன்றாம் பாவ அதிபதிகள் பலமாக இருந்தால் நிலையான வருமானம் உயரும்.",
         "வெள்ளிக்கிழமை சுப ஓரையில் மகாலட்சுமி தீபம் ஏற்றி வழிபடுவது செல்வ வளத்தைப் பெருக்கும்.")
    ]
    fb1, fb2, fb3 = astro_fallbacks[idx % len(astro_fallbacks)]

    # 1. Pure spoken Tamil script
    s1_txt, s2_txt, s3_txt = polish_tamil_script_with_gemini(idx, title_ta, raw_lines, hook_ta, fb1, fb2, fb3, today_iso, live_brief=live_brief)
    outro_spoken = "முருகேசன் ஜோதிடம்! ஜோதிடர்களுக்கான நம்பர் ஒன் டிஜிட்டல் ஆப்!"
    texts = [s1_txt, s2_txt, s3_txt, outro_spoken]

    # 2. Single-Call Native Tamil Gemini 2.5 TTS + Bot v80 Pause Tightener!
    gem_raw_wav = os.path.join(TMP_DIR, f"v{idx}_gem_raw.wav")
    gem_master_wav = os.path.join(TMP_DIR, f"v{idx}_gem_master.wav")
    used_gemini = synth_gemini_single_call_wav(idx, texts, gem_raw_wav)

    if used_gemini:
        master_voice_studio_wav(gem_raw_wav, gem_master_wav, is_gemini=True)
        seg = AudioSegment.from_wav(gem_master_wav).set_frame_rate(44100).set_channels(2)
        # Bot v80: Eliminate any 2-3s awkward dead-air gaps -> crisp 240ms natural breaths!
        trimmed = tighten_speech_pauses(seg, max_pause_ms=360, target_pause_ms=240)
        print(f"[TTS] Tightened speech duration: {len(seg)/1000.0:.1f}s -> {len(trimmed)/1000.0:.1f}s")
        lead_ms = 220
        tail_ms = 750
        ts = align_four_segments(trimmed, texts, lead_pad_ms=lead_ms)
        voice_full = (
            AudioSegment.silent(duration=lead_ms, frame_rate=44100).set_channels(2)
            + trimmed
            + AudioSegment.silent(duration=tail_ms, frame_rate=44100).set_channels(2)
        )
        outro_dur = (len(voice_full) / 1000.0) - ts[3][0]
        if outro_dur < 4.0:
            extra_ms = int((4.0 - outro_dur) * 1000)
            voice_full += AudioSegment.silent(duration=extra_ms, frame_rate=44100).set_channels(2)
        ts[3] = (ts[3][0], len(voice_full) / 1000.0)
    else:
        is_male = (idx % 2 == 0)
        voice = "ta-IN-ValluvarNeural" if is_male else "ta-IN-PallaviNeural"
        edge_prosody = [
            ("+4%", "-1Hz" if is_male else "+0Hz"),
            ("+5%", "-1Hz" if is_male else "+0Hz"),
            ("+4%", "-2Hz" if is_male else "-1Hz"),
            ("+3%", "+0Hz"),
        ]
        voice_full = AudioSegment.silent(duration=220, frame_rate=44100).set_channels(2)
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
            st = max(0, detect_leading_silence(seg, silence_threshold=-38.0) - 35)
            en = max(0, detect_leading_silence(seg.reverse(), silence_threshold=-38.0) - 60)
            gap_ms = 220 if k < 2 else (280 if k == 2 else 750)
            seg = seg[st:len(seg) - en] + AudioSegment.silent(duration=gap_ms, frame_rate=44100).set_channels(2)
            t0 = len(voice_full) / 1000.0
            voice_full += seg
            t1 = len(voice_full) / 1000.0
            ts.append((t0, t1))

    total_sec = max(19.0, len(voice_full) / 1000.0)
    if len(voice_full) / 1000.0 < 19.0:
        voice_full += AudioSegment.silent(duration=int((19.0 - len(voice_full) / 1000.0) * 1000), frame_rate=44100).set_channels(2)
        ts[-1] = (ts[-1][0], total_sec)

    bgm = build_bgm_audio(total_sec, [0.15, ts[1][0], ts[3][0]])
    mixed = voice_full.apply_gain(-1.2 - voice_full.max_dBFS).overlay(bgm)
    mix_wav = os.path.join(TMP_DIR, f"v{idx}_mix.wav")
    mixed.export(mix_wav, format="wav")

    # 3. Distinct Theme + Distinct Art Pair
    day_offset = int(hashlib.md5(today_iso.encode()).hexdigest()[:6], 16)
    theme = VIDEO_THEMES[(day_offset + idx) % len(VIDEO_THEMES)]
    bp = DAILY_TOPIC_BLUEPRINTS[idx % len(DAILY_TOPIC_BLUEPRINTS)]

    badge = reel.get("badge") or bp[1]
    hdr_png = os.path.join(TMP_DIR, f"v{idx}_hdr.png")
    sub1_png = os.path.join(TMP_DIR, f"v{idx}_sub1.png")
    sub2_png = os.path.join(TMP_DIR, f"v{idx}_sub2.png")
    sub3_png = os.path.join(TMP_DIR, f"v{idx}_sub3.png")
    outro_png = os.path.join(TMP_DIR, f"v{idx}_outro.png")

    make_header_png(badge, theme, hdr_png)
    make_subtitle_png(s1_txt, bp[1], theme, sub1_png)
    make_subtitle_png(s2_txt, bp[2], theme, sub2_png)
    make_subtitle_png(s3_txt, bp[3], theme, sub3_png)
    make_outro_png(outro_png)

    live_art_path = os.path.join(TMP_DIR, f"v{idx}_live_art.jpg")
    live_img = maybe_generate_live_gemini_art(idx, f"{title_ta or bp[0]} {s1_txt}", live_art_path)
    img1 = live_img if live_img else scene_pair[0]
    img2 = scene_pair[1]
    print(f"[Visual] Video #{idx+1}: Scene1={os.path.basename(img1)} | Scene2={os.path.basename(img2)} | Theme=#{(day_offset + idx) % len(VIDEO_THEMES)}")

    xf = 0.45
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
        "title": reel.get("title") or bp[0],
        "summary": reel.get("summary") or "கலர் ஸ்கெட்ச் அனிமேஷன், இயல்பான தமிழ் குரல் மற்றும் சப்டைட்டிலுடன் நேரடிப் பஞ்சாங்க சரிபார்ப்பு வீடியோ.",
        "badge": f"🎨 {bp[1]}",
        "date": today_iso,
        "durationSec": int(round(total_sec)),
        "mp4Url": f"{rel_base}/daily_colorsketch_{idx+1:02d}.mp4",
        "posterUrl": f"{rel_base}/daily_colorsketch_{idx+1:02d}.jpg"
    }


def fetch_live_realtime_panchangam_brief(today_iso, api_key):
    """Uses Gemini 2.5 Flash + Live Google Search Grounding to verify today's real Tamil Nadu Panchangam & Kovil Vishesham."""
    if not api_key:
        return ""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    prompt = (
        f"Today is {today_iso} (IST, Tamil Nadu). Use Google Search to verify ONLY factual live information:\n"
        f"1. Today's exact Tamil calendar month & date, Tithi, Nakshatra, and any major Viratham/Festival today or within next 5 days (Pradosham, Ekadasi, Sashti, Pournami, Amavasai, Krithigai, Arudra, etc.).\n"
        f"2. Any confirmed Tamil Nadu major temple festival (Kovil Vishesham) happening today or this week (Tiruvannamalai, Palani, Tiruchendur, Srirangam, Madurai, Chidambaram, Rameswaram).\n"
        f"STRICT: Report ONLY verified facts from search results. Never fabricate dates. Reply concisely in Tamil bullets."
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0.15}
    }
    try:
        r = requests.post(url, json=payload, timeout=30)
        if r.status_code == 200:
            parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
            txt = "\n".join([x.get("text", "") for x in parts if x.get("text")]).strip()
            if len(txt) > 30:
                print(f"[DailyAI] Live Google Search Panchangam/Kovil brief fetched ({len(txt)} chars)")
                return txt[:1800]
    except Exception as e:
        print(f"[DailyAI] Live search skipped ({e})")
    return ""

def get_365_day_curriculum_topics(today_iso):
    """
    Bot v82: 365-Day Zero-Repeat Classical Tamil Astrology Curriculum!
    Rotates across 12 Lagnams, 27 Nakshatras, 9 Grahas x 12 Bhavas (108), Yogas, Porutham, Vasthu & Dasa-Bukthi
    so users NEVER see the same lesson repeating day after day!
    """
    from datetime import datetime
    try:
        dt = datetime.strptime(today_iso[:10], "%Y-%m-%d")
        doy = dt.timetuple().tm_yday
    except Exception:
        doy = 1

    lagnams = ["மேஷம்", "ரிஷபம்", "மிதுனம்", "கடகம்", "சிம்மம்", "கன்னி", "துலாம்", "விருச்சிகம்", "தனுசு", "மகரம்", "கும்பம்", "மீனம்"]
    nakshatras = [
        "அசுவினி", "பரணி", "கார்த்திகை", "ரோகிணி", "மிருகசீரிடம்", "திருவாதிரை", "புனர்பூசம்", "பூசம்", "ஆயில்யம்",
        "மகம்", "பூரம்", "உத்திரம்", "அஸ்தம்", "சித்திரை", "சுவாதி", "விசாகம்", "அனுஷம்", "கேட்டை",
        "மூலம்", "பூராடம்", "உத்திராடம்", "திருவோணம்", "அவிட்டம்", "சதயம்", "பூரட்டாதி", "உத்திரட்டாதி", "ரேவதி"
    ]
    grahas = ["சூரியன்", "சந்திரன்", "செவ்வாய்", "புதன்", "குரு", "சுக்கிரன்", "சனி", "ராகு", "கேது"]
    bhavas = ["முதல் (லக்னம்)", "இரண்டாம் (தனம்)", "மூன்றாம் (தைரியம்)", "நான்காம் (சுகம்)", "ஐந்தாம் (பூர்வ புண்ணியம்)", "ஆறாம் (ருண ரோக சத்ரு)", "ஏழாம் (களத்திரம்)", "எட்டாம் (ஆயுள்)", "ஒன்பதாம் (பாக்கியம்)", "பத்தாம் (தொழில்)", "பதினொன்றாம் (லாபம்)", "பன்னிரண்டாம் (விரயம்)"]
    yogas = [
        "கஜகேசரி யோகம்", "நீசபங்க ராஜயோகம்", "பஞ்சமகா புருஷ யோகம் (ருசக/பத்ர/ஹம்ச/மாளவ்ய/சச)",
        "விபரீத ராஜயோகம்", "புதாதித்ய யோகம்", "தர்ம கர்மாதிபதி யோகம்", "சந்திர மங்கள யோகம்",
        "அமல கீர்த்தி யோகம்", "லட்சுமி யோகம்", "பரிவர்த்தனை யோகம்", "வர்க்கோத்தம பலம்", "அஷ்டகவர்க்க பரல் கணிதம்"
    ]
    porutham_topics = [
        "ரஜ்ஜு பொருத்தம் மற்றும் அதன் விதிவிலக்குகள்", "செவ்வாய் தோஷம் எப்போது நிவர்த்தியாகும்?",
        "தசா சந்திப்பு கணிக்கும் எளிய முறை", "ஏழாம் அதிபதி மற்றும் சுக்கிரன் பலம்",
        "வேதை மற்றும் நாடி பொருத்த சூட்சுமம்", "நவாம்சத்தில் திருமண வாழ்க்கை ஆய்வு",
        "களத்திர காரகன் மற்றும் 2, 7, 11 பாவ இணைவு", "காதல் திருமணமா நிச்சயிக்கப்பட்ட திருமணமா? ஜாதக விதி"
    ]
    vasthu_topics = [
        "ஈசானிய மூலை (வடகிழக்கு) வாஸ்து விதிகள்", "அக்னி மூலை (தென்கிழக்கு) சமையலறை அமைப்பு",
        "நைருதி மூலை (தென்மேற்கு) படுக்கையறை பலம்", "வாயு மூலை (வடமேற்கு) அமைப்பு மற்றும் பயண யோகம்",
        "தலைவாசல் உச்சம் மற்றும் நீசப் பகுதிகள்", "வீட்டில் போர்வெல், கிணறு மற்றும் செப்டிக் டேங்க் வாஸ்து",
        "கடை மற்றும் அலுவலகம் (வணிக வாஸ்து) பணப்பெட்டி திசை", "பிரம்மஸ்தானம் (வீட்டின் மையப்பகுதி) சுப அதிர்வு"
    ]
    dasa_topics = [
        "நடப்பு தசாநாதன் ஆட்சி/உச்சம் vs நீசம் பலன் வேறுபாடு", "தசா புக்தி நாதர்கள் 6/8 அல்லது 2/12 நிலையில் இருந்தால் என்ன பலன்?",
        "கோச்சார குரு பார்வையும் நடப்பு புக்தியும் இணையும் அற்புதம்", "அந்தர நாதனின் நட்சத்திர சாரம் தரும் துல்லிய பலன்",
        "பாதகாதிபதி மற்றும் மாரகாதிபதி தசைகளைக் கணிக்கும் முறை", "ராகு-கேது தசைகள் எப்போது கோடீஸ்வர யோகம் தரும்?"
    ]

    lag = lagnams[doy % len(lagnams)]
    nak = nakshatras[doy % len(nakshatras)]
    g_idx = (doy * 3) % len(grahas)
    b_idx = (doy * 5 + 1) % len(bhavas)
    gr = grahas[g_idx]
    bh = bhavas[b_idx]
    yog = yogas[doy % len(yogas)]
    por = porutham_topics[doy % len(porutham_topics)]
    vas = vasthu_topics[doy % len(vasthu_topics)]
    das = dasa_topics[doy % len(dasa_topics)]

    return [
        ("panchangam", "📅 இன்றைய நேரடிப் பஞ்சாங்கம்", f"இன்றைய ({today_iso}) நேரடிப் பஞ்சாங்கம், சுப ஓரை மற்றும் நற்காரிய நேரம்"),
        ("kovil", "🏛️ நேரடி கோவில் விசேஷம்", f"இன்றைய ({today_iso}) தமிழ்நாடு கோவில் விசேஷம் மற்றும் வழிபாட்டுப் பலன்"),
        ("kanitham", "📐 லக்ன சிறப்புப் பாடம்", f"{lag} லக்ன ஜாதகத்தின் யோககாரகர், பாதகாதிபதி மற்றும் முக்கிய சூட்சுமம்"),
        ("kanitham", "⭐ நட்சத்திரப் பாதப் பாடம்", f"{nak} நட்சத்திரம் 4 பாதங்களின் குணநலன், தசா இருப்பு மற்றும் தொழில் யோகம்"),
        ("transit", "🪐 கிரக-பாவ ஆய்வு", f"ஜாதகத்தில் {bh} வீட்டில் {gr} அமர்ந்தால் கிடைக்கும் முழுமையான பலன்கள்"),
        ("dasa", "⏳ தசா-புக்தி குரு பாடம்", das),
        ("porutham", "💍 திருமணப் பொருத்தப் பாடம்", por),
        ("vasthu", "🏠 வாஸ்து சாஸ்திரப் பாடம்", vas),
        ("kanitham", "✨ ராஜயோக ஆய்வு", f"{yog} — ஜாதகத்தில் இதை எப்படிக் கண்டுபிடிப்பது மற்றும் பலன் கணிப்பது?"),
        ("quiz", "🧠 இன்றைய ஜோதிட வினா", f"{lag} லக்னம் மற்றும் {gr} கிரகம் சார்ந்த சுவாரசிய ஜோதிடக் கேள்வி")
    ]

def generate_daily_ai_posts_pack(today_iso, scene_plan, pre_live_brief=None):
    """
    Bot v82:
    - Live Google Search grounded Panchangam & Kovil Vishesham
    - 365-Day Non-Repeating Astrology Curriculum (8 fresh classical topics/day)
    - Two-layer content: crisp 3-bullet summary (body) + full Guru-to-Student step-by-step explanation (detailGuide)
    - Automatic daily fresh AI image generation via gemini-2.5-flash-image (uploaded to GitHub Release), with 20-Artwork Vault fallback!
    """
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    raw_base = f"https://raw.githubusercontent.com/{GITHUB_REPO}/main/assets"
    rel_base = f"https://github.com/{GITHUB_REPO}/releases/download/daily-colorsketch-{today_iso}"
    topics = get_365_day_curriculum_topics(today_iso)

    # 1. Live Google Search grounding for real-time Tamil Nadu Panchangam + Kovil Vishesham
    live_brief = pre_live_brief if pre_live_brief is not None else fetch_live_realtime_panchangam_brief(today_iso, api_key)

    # 2. Try generating fresh daily AI images for posts (saved as out_daily_videos/ai_post_XX.jpg -> auto-uploaded to GitHub Release!)
    post_img_urls = []
    for i, (cat, badge, topic_title) in enumerate(topics):
        fallback_art = f"{raw_base}/{os.path.basename(scene_plan[i % len(scene_plan)][0])}"
        post_jpg = os.path.join(OUT_DIR, f"ai_post_{i+1:02d}.jpg")
        live_img = maybe_generate_live_gemini_art(i, topic_title, post_jpg)
        if live_img and os.path.exists(post_jpg):
            post_img_urls.append(f"{rel_base}/ai_post_{i+1:02d}.jpg")
        else:
            post_img_urls.append(fallback_art)

    # 3. Build rich Guru-Shishya fallback items in case API fails
    fallback_items = []
    for i, (cat, badge, topic_title) in enumerate(topics):
        fallback_items.append({
            "cat": cat,
            "badge": badge,
            "title": topic_title[:68],
            "body": "• இந்தப் பாரம்பரிய ஜோதிட சூட்சுமம் பலன் கணிப்பில் மிக முக்கியப் பங்கு வகிக்கிறது.\n• ராசி கட்டத்துடன் நவாம்சம் மற்றும் நடப்பு தசா புக்தியை இணைத்துப் பார்ப்பது அவசியம்.\n• முழுமையான எளிய விளக்கம் மற்றும் ஜாதக உதாரணத்தை உள்ளே படிக்கவும்.",
            "detailGuide": (
                f"🧠 எளிய விளக்கம் (குரு பாடம்):\n{topic_title} என்பது ஜோதிடம் கற்கும் புதிய மாணவர்களும் அனுபவ ஜோதிடர்களும் அவசியம் அறிந்திருக்க வேண்டிய அடிப்படை சூட்சுமம். ஒரு கிரகத்தின் ஆட்சி, உச்சம், நட்பு, பகை மற்றும் பார்வை பலத்தைப் பொறுத்தே அதன் முழுப் பலனும் வெளிப்படும்.\n\n"
                f"📐 சாஸ்திர விதி & ஜாதக உதாரணம்:\nமுதலில் லக்னாதிபதி பலத்தை உறுதி செய்துகொண்டு, சம்பந்தப்பட்ட பாவ அதிபதி 6, 8, 12-இல் மறையாமல் கேந்திரம் (1,4,7,10) அல்லது திரிகோணத்தில் (1,5,9) இருக்கிறாரா என்று பார்க்க வேண்டும். சுப கிரகமான குருவின் பார்வை இருந்தால் தோஷம் நீங்கி சுப பலன் இரட்டிப்பாகும்.\n\n"
                f"⚠️ ஜோதிடர் கவனிக்க வேண்டிய தவறு:\nராசி கட்டத்தை மட்டும் பார்த்து உடனே பலன் சொல்லக் கூடாது; நடப்பு தசா-புக்தி நாதர்களின் நட்சத்திர சாரம் மற்றும் நவாம்ச பலத்தையும் சரிபார்க்க வேண்டும்.\n\n"
                f"🪔 நடைமுறை ஆலோசனை:\nதினசரி சுப ஓரையில் இஷ்ட தெய்வ தீப வழிபாடும், நேர்மையான முயற்சியும் ஜாதக யோகங்களை விரைந்து செயல்படுத்தும்."
            ),
            "qAns": "லக்னாதிபதி பலமும் சுப கிரகப் பார்வையும் இணைந்து செயல்படும்போது உயர்ந்த யோகப் பலன் கிடைக்கும்." if cat == "quiz" else ""
        })

    fallback_poll = {
        "id": f"ai_poll_{today_iso}",
        "aiGenerated": True,
        "title": f"📊 இன்றைய மூத்த ஜோதிட ஆய்வு ({today_iso})",
        "caseText": f"{topics[2][2]} — இதில் லக்னாதிபதி கேந்திரத்தில் ஆட்சி பெற்று குரு பார்வை பெற்றால் முதன்மைப் பலன் என்ன?",
        "options": [
            "தொழில் மற்றும் வாழ்க்கையில் நிலையான உயர்வு",
            "அடிக்கடி தடைகள் மட்டுமே வரும்",
            "எந்தப் பலனும் செயல்படாது",
            "பயணங்கள் மட்டும் அதிகரிக்கும்"
        ],
        "correctIdx": 0,
        "explain": "லக்னாதிபதி கேந்திரத்தில் ஆட்சி பெற்று சுப குரு பார்வை பெறுவது ஜாதகத்திற்கு மிக வலிமையான அடித்தளத்தையும் உயர்வையும் தரும்."
    }

    items = fallback_items
    poll = fallback_poll

    if api_key:
        topic_list_str = "\n".join([f"{i+1}. [cat={c}] [badge={b}] தலைப்பு: {t}" for i, (c, b, t) in enumerate(topics)])
        prompt = (
            f"நீங்கள் 40 ஆண்டு பாரம்பரிய அனுபவம் கொண்ட மூத்த தமிழ் ஜோதிட ஆச்சார்யா (குரு). இன்று தேதி: {today_iso}.\n"
            + (f"[நேரடி Google Search மூலம் உறுதிப்படுத்தப்பட்ட இன்றைய பஞ்சாங்கம் & கோவில் விசேஷம்]:\n{live_brief}\n\n" if live_brief else "")
            + f"கீழே கொடுக்கப்பட்டுள்ள இன்றைய 10 தனித்துவமான தலைப்புகளுக்கும் ஆழமான, 100% சாஸ்திரப் பிழையற்ற, ஜோதிடர்கள் மற்றும் புதிய மாணவர்களுக்குப் பயன்படும் பதிவுகளை உருவாக்குங்கள்:\n{topic_list_str}\n\n"
            f"கட்டாய விதிகள்:\n"
            f"1. ஒவ்வொரு பதிவிலும் இரண்டு பகுதிகள் இருக்க வேண்டும்:\n"
            f"   - 'body' (Feed-இல் தெரியும் சுருக்கம்): ஆர்வத்தைத் தூண்டும் சரியாக 3 சுருக்கமான புள்ளிவிவர வரிகள் ('• ' எனத் தொடங்கி '\n' கொண்டு பிரித்து).\n"
            f"   - 'detailGuide' (பதிவைத் திறந்து படிக்கும் முழு குரு பாடம்): ஒரு அனுபவமிக்க ஜோதிட குரு புதிதாகக் கற்றுக்கொள்ளும் மாணவருக்கு மிக எளிமையாகப் புரியும்படி சொல்லித்தரும் 4 பகுதிகள்:\n"
            f"     🧠 எளிய விளக்கம் (குரு பாடம்): (3-4 எளிய வாக்கியங்கள்)\n\n"
            f"     📐 சாஸ்திர விதி & ஜாதக உதாரணம்: (தெளிவான ஜாதக உதாரணத்துடன் 3-4 வாக்கியங்கள்)\n\n"
            f"     ⚠️ கவனிக்க வேண்டிய தவறுகள்: (ஜோதிடர் தவிர்க்க வேண்டிய 1-2 தவறுகள்)\n\n"
            f"     🪔 நடைமுறை ஆலோசனை / பரிகாரம்: (பயனுள்ள 1-2 வாக்கியங்கள்)\n"
            f"2. கிரக ஆட்சி/உச்சம்/நீசம்/பார்வை விதிகளில் 1% கூட தவறு இருக்கக் கூடாது; கற்பனையான கோவில் திருவிழா தேதிகளை எழுத வேண்டாம்.\n"
            f"3. 10-ஆவது பதிவு cat='quiz' ஆகவும் 'qAns' தெளிவான விடையுடனும் இருக்க வேண்டும்.\n"
            f"4. கீழ்கண்ட JSON வடிவத்தில் மட்டும் பதில் தாருங்கள்:\n"
            '{"items":[{"cat":"...","badge":"...","title":"சுருக்கமான கவர்ச்சியான தலைப்பு","body":"• வரி 1\\n• வரி 2\\n• வரி 3","detailGuide":"🧠 எளிய விளக்கம் (குரு பாடம்):\\n...\\n\\n📐 சாஸ்திர விதி & ஜாதக உதாரணம்:\\n...\\n\\n⚠️ கவனிக்க வேண்டிய தவறுகள்:\\n...\\n\\n🪔 நடைமுறை ஆலோசனை / பரிகாரம்:\\n...","qAns":""}],"poll":{"title":"...","caseText":"...","options":["...","...","...","..."],"correctIdx":0,"explain":"..."}}'
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"}
        }
        for model_id in ["gemini-2.5-flash", "gemini-2.5-flash-lite"]:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={api_key}"
            try:
                r = requests.post(url, json=payload, timeout=55)
                if r.status_code == 200:
                    txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    parsed = json.loads(txt)
                    gen_items = parsed.get("items") or []
                    if isinstance(gen_items, list) and len(gen_items) >= 6:
                        items = gen_items[:10]
                        if isinstance(parsed.get("poll"), dict) and len(parsed["poll"].get("options") or []) == 4:
                            poll = parsed["poll"]
                        print(f"[DailyAI] Bot v82 Generated {len(items)} deep Guru-Lesson AI posts + Poll via {model_id}!")
                        break
            except Exception as e:
                print(f"[DailyAI] {model_id} fallback ({e})")

    final_items = []
    for i, it in enumerate(items[:10]):
        fb = fallback_items[i % len(fallback_items)]
        final_items.append({
            "id": f"v82_ai_{today_iso}_{i+1:02d}",
            "aiGenerated": True,
            "groundedLive": bool(live_brief),
            "cat": str(it.get("cat") or fb["cat"]),
            "badge": str(it.get("badge") or fb["badge"]),
            "title": str(it.get("title") or fb["title"]),
            "body": str(it.get("body") or fb["body"]),
            "detailGuide": str(it.get("detailGuide") or fb["detailGuide"]),
            "qAns": str(it.get("qAns") or fb["qAns"]),
            "aiImageDataUrl": post_img_urls[i % len(post_img_urls)]
        })
    poll["id"] = f"ai_poll_{today_iso}"
    poll["aiGenerated"] = True
    return {"dateStr": today_iso, "items": final_items, "poll": poll}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["generate", "publish"], required=True)
    args = ap.parse_args()
    manifest_path = os.path.join(OUT_DIR, "manifest.json")

    if args.mode == "generate":
        from datetime import datetime, timedelta, timezone
        ist_now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
        today_iso = ist_now.strftime("%Y-%m-%d")
        try:
            r = requests.get(f"{WORKER_URL}/ulagam/daily-videos?force=1", headers={"User-Agent": UA}, timeout=30)
            if r.ok:
                data = r.json()
                if data.get("date") and len(str(data.get("date"))) == 10:
                    today_iso = str(data.get("date"))
        except Exception as e:
            print(f"[Bot v83] Worker pre-check skipped ({e}); using IST date {today_iso}")

        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        # Bot v83: Fetch TODAY's live Google Search grounded Panchangam & Kovil Vishesham ONCE
        live_brief = fetch_live_realtime_panchangam_brief(today_iso, api_key)
        # Bot v83: Build ALL 10 videos from 365-Day Zero-Repeat Curriculum + Live Daily Facts (ZERO static repeats!)
        curriculum = get_365_day_curriculum_topics(today_iso)
        reels = []
        for i in range(DAILY_VIDEO_COUNT):
            cat, badge, topic_title = curriculum[i % len(curriculum)]
            lines_seed = [topic_title]
            if i == 0 and live_brief:
                lines_seed.append(f"நேரடிப் பஞ்சாங்கச் சரிபார்ப்பு ({today_iso}): " + live_brief.splitlines()[0][:120])
            elif i == 1 and live_brief:
                lb_lines = [x.strip() for x in live_brief.splitlines() if x.strip()]
                lines_seed.append(lb_lines[min(1, len(lb_lines) - 1)][:120] if lb_lines else topic_title)
            reels.append({
                "title": topic_title,
                "badge": badge,
                "lines": lines_seed,
                "summary": f"{topic_title} — ({today_iso}) நேரடிப் பஞ்சாங்கம் மற்றும் 365-நாள் ஜோதிட குரு பாடம்."
            })

        scene_plan = build_daily_scene_plan(today_iso, DAILY_VIDEO_COUNT)
        published = []
        for idx, reel in enumerate(reels):
            if idx > 0 and api_key:
                print("[TTS] Cooldown 10s before next video...")
                time.sleep(10)
            print(f"[Bot v83] Rendering live zero-repeat video {idx+1}/{len(reels)}: {reel['title'][:50]}...")
            published.append(render_single_video(idx, reel, today_iso, scene_plan[idx], live_brief=live_brief))
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump({"date": today_iso, "mp4Videos": published}, f, ensure_ascii=False, indent=2)
        print("Generated manifest:", manifest_path)

        # Bot v84: Build 3-Day Rolling daily_videos_latest.json (ZERO Firestore!)
        cutoff_iso = (ist_now - timedelta(days=2)).strftime("%Y-%m-%d")
        prev_vids = []
        try:
            prev_url = f"https://github.com/{GITHUB_REPO}/releases/download/daily-feed-latest/daily_videos_latest.json"
            pr = requests.get(prev_url, headers={"User-Agent": UA}, timeout=20)
            if pr.status_code == 200:
                pj = pr.json()
                if isinstance(pj.get("mp4Videos"), list):
                    prev_vids = pj["mp4Videos"]
        except Exception as e:
            print(f"[Bot v84] Previous rolling videos fetch skipped ({e})")

        merged_vids = list(published)
        seen_ids = {str(v.get("id", "")) for v in merged_vids}
        for pv in prev_vids:
            if not isinstance(pv, dict) or not pv.get("mp4Url"):
                continue
            pv_id = str(pv.get("id", ""))
            pv_date = str(pv.get("date", ""))[:10]
            if pv_id in seen_ids:
                continue
            if pv_date and pv_date < cutoff_iso:
                continue
            seen_ids.add(pv_id)
            merged_vids.append(pv)
        merged_vids = merged_vids[:30]

        videos_latest_path = os.path.join(OUT_DIR, "daily_videos_latest.json")
        with open(videos_latest_path, "w", encoding="utf-8") as f:
            json.dump({
                "ok": True,
                "date": today_iso,
                "storage": "GH_RELEASE",
                "updatedAt": ist_now.isoformat(),
                "mp4Videos": merged_vids
            }, f, ensure_ascii=False, indent=2)
        print("Generated 3-Day Rolling daily_videos_latest.json:", len(merged_vids), "videos")

        # Bot v84: Generate daily_ai_pack_latest.json (ZERO Firestore!)
        ai_pack = generate_daily_ai_posts_pack(today_iso, scene_plan, pre_live_brief=live_brief)
        ai_pack["updatedAt"] = ist_now.isoformat()
        ai_pack["storage"] = "GH_RELEASE"
        ai_pack_path = os.path.join(OUT_DIR, "daily_ai_pack_latest.json")
        with open(ai_pack_path, "w", encoding="utf-8") as f:
            json.dump(ai_pack, f, ensure_ascii=False, indent=2)
        print("Generated daily_ai_pack_latest.json:", ai_pack_path, f"({len(ai_pack['items'])} posts)")
    else:
        # Bot v84: ZERO Firestore writes! Only send instant Cloudflare Edge Cache purge ping!
        headers = {"Content-Type": "application/json", "User-Agent": UA}
        if MASTER_SECRET:
            headers["X-Master-Secret"] = MASTER_SECRET
        ping_body = {"ownerPhone": "7418609681", "source": "github_actions_bot_v84"}
        r = requests.post(f"{WORKER_URL}/ulagam/purge-daily-cache", headers=headers, json=ping_body, timeout=30)
        print("Worker Edge Cache Purge status:", r.status_code, r.text)
        r.raise_for_status()

if __name__ == "__main__":
    main()
