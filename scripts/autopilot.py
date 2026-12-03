#!/usr/bin/env python3
"""MyuuAI free-first daily Shorts autopilot.

Uses Cloudflare Workers AI for the script/plan, Wikimedia Commons for reusable
licensed stills when available, Piper offline Indonesian TTS, Pillow and FFmpeg
for motion-graphic assembly, then the connected MyuuAI Worker for YouTube upload.
No Magic Hour, ElevenLabs, or paid video-generation API is called here.
"""
from __future__ import annotations

import html
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent.parent
WORKER = os.getenv("MYUUAI_WORKER_URL", "https://myuuai.muhmusin13.workers.dev").rstrip("/")
TOKEN = os.getenv("MYUUAI_ACCESS_TOKEN", "").strip()
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "MyuuAI-Free-Autopilot/1.0"})
if TOKEN:
    SESSION.headers["X-MyuuAI-Token"] = TOKEN

WIDTH, HEIGHT, FPS = 720, 1280, 24
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
PIPER_MODEL_NAME = "id_ID-news_tts-medium"
PIPER_MODEL_URL = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
    "id/id_ID/news_tts/medium/id_ID-news_tts-medium.onnx"
)
PIPER_CONFIG_URL = PIPER_MODEL_URL + ".json"
SAFE_BLOCK = re.compile(
    r"\b(perang|war|terror|teroris|pembunuhan|dibunuh|tewas|meninggal|"
    r"kecelakaan|bencana|gempa|banjir|ledakan|bom|pemilu|pilpres|"
    r"presiden|politik|konflik|serangan|tragedi|bunuh diri)\b",
    re.I,
)
STOP = {
    "dan", "yang", "dari", "untuk", "dengan", "dalam", "pada", "atau",
    "adalah", "sebuah", "tentang", "bagaimana", "mengapa", "kenapa",
    "cara", "proses", "sistem", "ilustrasi", "visual", "editorial",
    "cinematic", "vertical", "composition", "high", "quality", "close",
    "up", "wide", "shot", "background", "collage", "paper", "style",
    "scene", "show", "showing", "the", "and", "with", "from", "into",
    "this", "that", "its", "for", "are", "was", "how", "why",
}
FALLBACK_TOPICS = [
    "Kenapa mesin jahit bisa membuat jahitan begitu cepat?",
    "Bagaimana layar sentuh mengenali sentuhan jari?",
    "Kenapa pesawat bisa terbang meski sangat berat?",
    "Bagaimana QR code menyimpan begitu banyak informasi?",
    "Kenapa es bisa mengapung di atas air?",
    "Bagaimana satelit mengirim data ke ponsel?",
    "Kenapa kipas angin membuat tubuh terasa lebih sejuk?",
]


def log(message: str) -> None:
    print(f"[MyuuAI] {message}", flush=True)


def api(method: str, path: str, *, json_body=None, files=None, data=None, timeout=120):
    url = WORKER + path
    response = SESSION.request(
        method, url, json=json_body, files=files, data=data, timeout=timeout
    )
    try:
        payload = response.json()
    except ValueError:
        payload = {"error": response.text[:600]}
    if not response.ok or (isinstance(payload, dict) and payload.get("success") is False):
        raise RuntimeError(
            f"MyuuAI API {path} gagal (HTTP {response.status_code}): "
            f"{payload.get('error', 'respons tidak valid') if isinstance(payload, dict) else payload}"
        )
    return payload


def get_trend() -> tuple[str, str, list[str]]:
    """Read the currently trending Indonesia RSS feed; never scrape private accounts."""
    feed_urls = [
        "https://trends.google.co.id/trending/rss?geo=ID",
        "https://trends.google.com/trending/rss?geo=ID",
    ]
    for feed_url in feed_urls:
        try:
            response = SESSION.get(feed_url, timeout=25)
            response.raise_for_status()
            root = ET.fromstring(response.content)
            candidates = []
            for item in root.findall(".//item"):
                title = html.unescape((item.findtext("title") or "").strip())
                if not title or SAFE_BLOCK.search(title):
                    continue
                traffic = 0
                for child in item:
                    if child.tag.endswith("approx_traffic"):
                        digits = re.sub(r"\D", "", child.text or "")
                        traffic = int(digits or 0)
                news = []
                for child in item:
                    if child.tag.endswith("news_item"):
                        ntitle = ""
                        for part in child:
                            if part.tag.endswith("news_item_title"):
                                ntitle = (part.text or "").strip()
                        if ntitle:
                            news.append(ntitle)
                candidates.append((traffic, title, news[:3]))
            if candidates:
                candidates.sort(key=lambda x: x[0], reverse=True)
                traffic, title, headlines = candidates[0]
                return title, f"Google Trends Indonesia (perkiraan traffic {traffic or 'tidak tersedia'})", headlines
        except Exception as exc:
            log(f"Feed tren tidak tersedia: {exc}")
    index = datetime.now(ZoneInfo("Asia/Jakarta")).timetuple().tm_yday
    topic = FALLBACK_TOPICS[(index - 1) % len(FALLBACK_TOPICS)]
    return topic, "Daftar topik evergreen cadangan", []


def safe_text(value: str, limit=180) -> str:
    value = re.sub(r"\s+", " ", str(value or "")).strip()
    return value[:limit]


def choose_topic(trend: str, niche: str, headlines: list[str]) -> tuple[str, str]:
    # A trend is only a signal for topic selection, not proof of factual claims.
    if SAFE_BLOCK.search(trend):
        trend = FALLBACK_TOPICS[datetime.now(ZoneInfo("Asia/Jakarta")).timetuple().tm_yday % len(FALLBACK_TOPICS)]
    brief = (
        f"Niche channel: {niche}. Sinyal pencarian Indonesia: {trend}. "
        "Buat satu video explainer original yang relevan dengan sinyal tersebut. "
        "Jangan merangkum atau menyalin berita, jangan mengarang kejadian terkini, "
        "angka, kutipan, atau klaim ilmiah spesifik. Pilih penjelasan latar belakang "
        "yang stabil dan aman. Jika topik tidak cocok untuk niche, ubah menjadi "
        "pertanyaan edukatif yang masih berkaitan. Format Shorts 9:16."
    )
    if headlines:
        brief += " Judul artikel yang terkait (hanya konteks, bukan sumber fakta terverifikasi): " + " | ".join(headlines[:2])
    return brief, trend


def download_commons_image(query: str, out_path: Path) -> tuple[bool, str]:
    """Use Wikimedia Commons only when the file declares a reusable open license."""
    query = safe_text(query, 150)
    if not query:
        return False, ""
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": "filetype:bitmap " + query,
        "gsrnamespace": "6",
        "gsrlimit": "7",
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": "1200",
        "format": "json",
    }
    try:
        response = SESSION.get(
            "https://commons.wikimedia.org/w/api.php", params=params, timeout=30
        )
        response.raise_for_status()
        pages = response.json().get("query", {}).get("pages", {})
        for page in pages.values():
            info = (page.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata") or {}
            license_name = html.unescape(meta.get("LicenseShortName", {}).get("value", ""))
            normalized = license_name.lower()
            if not any(x in normalized for x in ("cc0", "public domain", "cc by", "cc-by")):
                continue
            license_flags = normalized.replace("-", " ").replace("_", " ")
            if re.search(r"\bNC\b|\bND\b|non.?commercial|no.?derivatives", license_flags, re.I):
                continue
            image_url = info.get("thumburl") or info.get("url")
            if not image_url:
                continue
            image = SESSION.get(image_url, timeout=35)
            image.raise_for_status()
            if len(image.content) > 14 * 1024 * 1024:
                continue
            out_path.write_bytes(image.content)
            if out_path.stat().st_size < 4000:
                out_path.unlink(missing_ok=True)
                continue
            author = html.unescape(meta.get("Artist", {}).get("value", "Author not stated"))
            author = re.sub(r"<[^>]+>", " ", author)
            source = info.get("descriptionurl", "")
            credit = f'{page.get("title","Wikimedia Commons")} — {license_name} — {author} — {source}'
            return True, safe_text(credit, 500)
    except Exception as exc:
        log(f"Commons image fallback: {exc}")
    return False, ""


def font(size: int, bold=False):
    path = FONT_BOLD if bold else FONT_REG
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def fit_text(draw, text, max_width, start_size, min_size=25, bold=True):
    for size in range(start_size, min_size - 1, -1):
        f = font(size, bold)
        box = draw.multiline_textbbox((0, 0), text, font=f, spacing=8, align="left")
        if box[2] - box[0] <= max_width:
            return f
    return font(min_size, bold)


def image_terms(prompt: str, topic: str) -> str:
    words = re.findall(r"[A-Za-zÀ-ÿ0-9-]+", (topic + " " + prompt).lower())
    terms = []
    for word in words:
        if len(word) < 4 or word in STOP or word.isdigit():
            continue
        if word not in terms:
            terms.append(word)
        if len(terms) == 6:
            break
    return " ".join(terms) or topic


def draw_scene(plan: dict, beat: dict, index: int, image_file: Path | None, out_file: Path, trend: str):
    random.seed(index * 271 + len(str(beat.get("caption", ""))))
    palette = [
        ((16, 24, 44), (26, 77, 91), (89, 224, 190)),
        ((28, 21, 47), (72, 48, 104), (255, 198, 92)),
        ((16, 36, 48), (32, 93, 102), (255, 132, 112)),
        ((34, 25, 48), (91, 53, 103), (149, 184, 255)),
        ((20, 30, 48), (63, 67, 110), (255, 213, 126)),
    ]
    top, bottom, accent = palette[index % len(palette)]
    canvas = Image.new("RGB", (WIDTH, HEIGHT), top)
    px = canvas.load()
    for y in range(HEIGHT):
        t = y / max(1, HEIGHT - 1)
        c = tuple(int(top[k] * (1-t) + bottom[k] * t) for k in range(3))
        for x in range(WIDTH):
            px[x, y] = c
    d = ImageDraw.Draw(canvas, "RGBA")
    # Background rings and editorial grid
    for radius in (160, 250, 340):
        d.ellipse((520-radius, 500-radius, 520+radius, 500+radius), outline=(*accent, 45), width=3)
    for x in range(30, WIDTH, 54):
        d.line((x, 130, x, 1080), fill=(255,255,255,14), width=1)
    d.rounded_rectangle((32, 36, 688, 106), radius=24, fill=(9, 12, 27, 180), outline=(255,255,255,40), width=2)
    d.text((56, 55), "MYUUAI  /  DAILY EXPLAINER", font=font(21, True), fill=(250,250,255))
    d.text((650, 58), f"{index+1:02d}/05", font=font(20, True), fill=(*accent,255), anchor="ra")
    d.text((42, 148), safe_text(trend.upper(), 52), font=font(18, True), fill=(*accent,255))
    caption = safe_text(beat.get("caption") or beat.get("narration"), 130)
    title_font = fit_text(d, caption, 628, 46, 30, True)
    d.multiline_text((42, 198), textwrap.fill(caption, width=24), font=title_font, fill=(255,255,255), spacing=12)

    # Main visual panel
    panel = (38, 400, 682, 965)
    d.rounded_rectangle(panel, radius=38, fill=(245, 242, 231, 255), outline=(255,255,255,170), width=3)
    if image_file and image_file.exists():
        try:
            photo = Image.open(image_file).convert("RGB")
            photo = ImageOps.fit(photo, (600, 500), method=Image.Resampling.LANCZOS, centering=(0.5,0.48))
            photo = ImageEnhance.Color(photo).enhance(0.92)
            photo = ImageEnhance.Contrast(photo).enhance(1.06)
            mask = Image.new("L", photo.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle((0,0,599,499), radius=26, fill=255)
            canvas.paste(photo, (60, 420), mask)
            d = ImageDraw.Draw(canvas, "RGBA")
            d.rounded_rectangle((60, 420, 660, 920), radius=26, outline=(23,20,35,100), width=3)
        except Exception as exc:
            log(f"Photo decode failed; render vector panel: {exc}")
            image_file = None
    if not image_file or not image_file.exists():
        d = ImageDraw.Draw(canvas, "RGBA")
        # Create a topic-linked infographic card without pretending it is AI footage.
        cx, cy = 360, 660
        d.ellipse((cx-170, cy-170, cx+170, cy+170), fill=(*accent,65), outline=(*accent,235), width=8)
        d.ellipse((cx-105, cy-105, cx+105, cy+105), fill=(18,25,43,245), outline=(255,255,255,220), width=5)
        tokens = [w for w in re.findall(r"[A-Za-zÀ-ÿ0-9-]+", caption) if len(w)>3 and w.lower() not in STOP][:3]
        for j, word in enumerate(tokens or ["IDEA","PROSES","HASIL"]):
            angle = (j * 2.094) - 1.57
            x = cx + int(220 * __import__("math").cos(angle))
            y = cy + int(220 * __import__("math").sin(angle))
            d.rounded_rectangle((x-74,y-40,x+74,y+40), radius=18, fill=(*accent,240), outline=(255,255,255,230), width=3)
            d.text((x,y), word[:12].upper(), font=font(18,True), fill=(12,17,30), anchor="mm")
            d.line((cx,cy,x,y), fill=(255,255,255,175), width=7)
        d.ellipse((cx-60,cy-60,cx+60,cy+60), fill=(255,255,255,255))
        d.text((cx,cy), str(index+1), font=font(54,True), fill=top, anchor="mm")
    d = ImageDraw.Draw(canvas, "RGBA")
    d.rounded_rectangle((54, 890, 666, 938), radius=18, fill=(9,12,27,225))
    d.text((76, 903), "VISUAL EXPLAINER  •  ORIGINAL STORY", font=font(16, True), fill=(255,255,255,240))
    # Bottom story takeaway
    d.rounded_rectangle((32, 1000, 688, 1215), radius=32, fill=(8,12,28,220), outline=(*accent,190), width=3)
    d.text((58, 1030), "POIN UTAMA", font=font(19, True), fill=(*accent,255))
    takeaway = safe_text(beat.get("caption") or beat.get("narration"), 150)
    takeaway = textwrap.fill(takeaway, width=31)
    takeaway_font = fit_text(d, takeaway, 590, 32, 23, True)
    d.multiline_text((58, 1080), takeaway, font=takeaway_font, fill=(255,255,255), spacing=8)
    d.text((42, 1240), "MYUUAI  •  AUTO-PRODUCED", font=font(14, True), fill=(210,214,230,220))
    canvas.save(out_file, "PNG", optimize=True)


def ensure_piper(workdir: Path) -> tuple[str, Path]:
    model = workdir / (PIPER_MODEL_NAME + ".onnx")
    config = workdir / (PIPER_MODEL_NAME + ".onnx.json")
    if not model.exists():
        log("Mengunduh model suara offline Bahasa Indonesia (Piper)...")
        for url, target in ((PIPER_MODEL_URL, model), (PIPER_CONFIG_URL, config)):
            response = SESSION.get(url, timeout=90)
            response.raise_for_status()
            target.write_bytes(response.content)
    elif not config.exists():
        response = SESSION.get(PIPER_CONFIG_URL, timeout=60)
        response.raise_for_status()
        config.write_bytes(response.content)
    return model.as_posix(), config


def synthesize_voice(narration: str, workdir: Path) -> Path:
    output = workdir / "narration.wav"
    piper = shutil.which("piper")
    if piper:
        try:
            model_path, _ = ensure_piper(workdir)
            result = subprocess.run(
                [piper, "--model", model_path, "--output_file", output.as_posix()],
                input=narration, text=True, capture_output=True, timeout=240,
            )
            if result.returncode == 0 and output.exists() and output.stat().st_size > 10000:
                return output
            log("Piper tidak berhasil: " + (result.stderr[-500:] if result.stderr else "unknown"))
        except Exception as exc:
            log("Piper model tidak tersedia; beralih ke eSpeak: " + str(exc))
    espeak = shutil.which("espeak-ng") or shutil.which("espeak")
    if espeak:
        log("Menggunakan eSpeak offline Bahasa Indonesia sebagai fallback.")
        subprocess.run([espeak, "-v", "id", "-s", "150", "-w", output.as_posix(), narration],
                       check=True, timeout=180, capture_output=True)
        return output
    raise RuntimeError("Tidak ada TTS offline. Piper gagal dan eSpeak tidak tersedia.")


def probe_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path.as_posix()],
        capture_output=True, text=True, check=True,
    )
    return max(1.0, float(result.stdout.strip()))


def ass_time(seconds: float) -> str:
    centis = max(0, round(seconds * 100))
    h, rem = divmod(centis, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def make_ass(plan: dict, beat_durations: list[float], path: Path) -> None:
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,38,&H00FFFFFF,&H0000FFFF,&H00101420,&HAA101420,-1,0,0,0,100,100,0,0,1,3,1,2,52,52,160,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    cursor = 0.0
    for beat, duration in zip(plan.get("beats", []), beat_durations):
        narration = safe_text(beat.get("narration") or beat.get("caption"), 1100)
        words = narration.split()
        chunks = [" ".join(words[i:i+9]) for i in range(0, len(words), 9)] or [safe_text(beat.get("caption"))]
        weights = [max(1, len(x.split())) for x in chunks]
        total = sum(weights) or 1
        local = cursor
        for i, (chunk, weight) in enumerate(zip(chunks, weights)):
            end = cursor + duration if i == len(chunks)-1 else local + duration * weight / total
            clean = chunk.replace("\\", "").replace("{", "").replace("}", "").replace("\n", " ")
            lines.append(f"Dialogue: 0,{ass_time(local)},{ass_time(end)},Default,,0,0,0,,{clean}\n")
            local = end
        cursor += duration
    path.write_text("".join(lines), encoding="utf-8")


def render_video(plan: dict, trend: str, image_credits: list[str], workdir: Path) -> Path:
    beats = plan["beats"]
    if len(beats) != 5:
        raise RuntimeError("Rencana AI harus memiliki tepat 5 adegan.")
    voice = synthesize_voice(plan["narration"], workdir)
    voice_duration = probe_duration(voice)
    # Shorts target: never pad a short narration with silent footage.
    total_duration = min(90.0, max(20.0, voice_duration))
    weights = [max(1.0, float(b.get("duration_seconds") or 1)) for b in beats]
    weight_sum = sum(weights)
    durations = [total_duration * w / weight_sum for w in weights]
    durations[-1] += total_duration - sum(durations)

    images = []
    for i, beat in enumerate(beats):
        img = workdir / f"scene-{i+1}.png"
        query = image_terms(str(beat.get("image_prompt", "")), trend)
        raw = workdir / f"commons-{i+1}.jpg"
        ok, credit = download_commons_image(query, raw)
        image_file = raw if ok else None
        if credit:
            image_credits.append(credit)
        draw_scene(plan, beat, i, image_file, img, trend)
        images.append(img)

    captions = workdir / "captions.ass"
    make_ass(plan, durations, captions)
    output = workdir / "myuuai-autopilot.mp4"
    command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    frames = []
    for img in images:
        command += ["-loop", "1", "-framerate", "1", "-t", "1", "-i", img.as_posix()]
    command += ["-i", voice.as_posix()]
    filters = []
    for i, duration in enumerate(durations):
        count = max(1, round(duration * FPS))
        filters.append(
            f"[{i}:v]zoompan=z='min(zoom+0.00065,1.10)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={count}:s={WIDTH}x{HEIGHT}:fps={FPS},"
            f"trim=duration={duration:.3f},setpts=PTS-STARTPTS,setsar=1[v{i}]"
        )
        frames.append(f"[v{i}]")
    filters.append(
        "".join(frames) + f"concat=n={len(images)}:v=1:a=0,"
        f"ass={captions.as_posix()},format=yuv420p[vout]"
    )
    command += [
        "-filter_complex", ";".join(filters), "-map", "[vout]",
        "-map", "5:a:0", "-t", f"{total_duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
        "-r", str(FPS), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", "-ar", "44100",
        "-movflags", "+faststart", output.as_posix(),
    ]
    log("Merakit lima adegan, gerakan kamera, narasi dan subtitle...")
    subprocess.run(command, check=True, timeout=600)
    if output.stat().st_size > 60_000_000:
        raise RuntimeError("File hasil lebih dari 60 MB; upload dibatalkan agar tidak melewati batas Worker.")
    return output


def main() -> None:
    if not WORKER.startswith("https://"):
        raise RuntimeError("MYUUAI_WORKER_URL harus berupa URL HTTPS.")
    if not TOKEN:
        raise RuntimeError("Secret GitHub MYUUAI_ACCESS_TOKEN belum diisi.")
    log("Memeriksa Worker, D1, Workers AI, dan token...")
    health_response = SESSION.get(WORKER + "/api/health", timeout=30)
    health_response.raise_for_status()
    health = health_response.json()
    services = health.get("services") or {}
    if not services.get("autopilot_db"):
        raise RuntimeError(health.get("autopilot_db_error") or "D1 Autopilot belum siap. Terapkan migrasi 0001_autopilot.sql.")
    if not services.get("workers_ai_subtitle"):
        raise RuntimeError("Binding Workers AI bernama AI belum aktif di Cloudflare.")
    if not health.get("auth_required"):
        raise RuntimeError("Secret APP_ACCESS_TOKEN belum terpasang di Cloudflare Worker.")
    log("D1, Workers AI, dan proteksi token terdeteksi siap.")
    log("Memeriksa pengaturan dan koneksi YouTube...")
    settings_data = api("GET", "/api/autopilot/settings")
    settings = settings_data.get("settings") or {}
    if not settings.get("enabled"):
        log("Autopilot masih OFF. Aktifkan dari panel YouTube Studio MyuuAI.")
        return
    yt = SESSION.get(WORKER + "/api/youtube/status", timeout=30).json()
    if not yt.get("connected"):
        raise RuntimeError("YouTube belum terhubung. Login sekali melalui panel YouTube Studio.")

    trend, source, headlines = get_trend()
    brief, clean_trend = choose_topic(trend, settings.get("niche", "animasi explainer edukatif"), headlines)
    day = datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()
    claim = api("POST", "/api/autopilot/claim", json_body={"day": day, "topic": clean_trend, "source": source})
    if not claim.get("claimed"):
        log("Tidak membuat video: " + str(claim.get("reason", "run hari ini sudah diproses")))
        return
    job_id = claim["id"]
    try:
        log("Memilih topik: " + clean_trend + " • sumber: " + source)
        plan_data = api("POST", "/api/vox/plan", json_body={
            "topic": brief,
            "duration_seconds": 60,
            "language": "Bahasa Indonesia",
            "visual_style": "Editorial motion-graphics explainer, dark cinematic infographic, open-licensed documentary stills, clean readable design",
            "model": "llama-small",
        })
        plan = plan_data.get("plan")
        if not plan or len(plan.get("beats", [])) != 5 or not plan.get("narration"):
            raise RuntimeError("AI belum menghasilkan storyboard yang lengkap.")
        log("Skill terpilih: " + ", ".join(x.get("name", "") for x in plan_data.get("selected_skills", [])))
        credits = []
        with tempfile.TemporaryDirectory(prefix="myuuai-") as temp:
            workdir = Path(temp)
            video = render_video(plan, clean_trend, credits, workdir)
            artifact_dir = ROOT / "artifacts"
            artifact_dir.mkdir(parents=True, exist_ok=True)
            artifact_path = artifact_dir / f"myuuai-short-{day}.mp4"
            shutil.copy2(video, artifact_path)
            log("Salinan video disimpan sebagai artifact: " + artifact_path.name)
            title = safe_text(plan.get("title") or f"Kenapa {clean_trend} menarik?", 92)
            if "#Shorts" not in title:
                title = title[:83].rstrip() + " #Shorts"
            description = safe_text(plan.get("description") or "", 800)
            description += (
                "\n\nVideo dibuat otomatis oleh MyuuAI menggunakan workflow motion-graphics, "
                "Piper Indonesian TTS offline, dan FFmpeg. Bukan rekaman video AI diffusion."
            )
            description += f"\n\nSinyal topik: {clean_trend} ({source})."
            if credits:
                description += "\n\nKredit visual Wikimedia Commons:\n" + "\n".join(credits[:5])
            description += "\n\n#Shorts #Edukasi #Animasi"
            privacy = settings.get("privacy_status", "private")
            if privacy not in ("private", "unlisted", "public"):
                privacy = "private"
            log(f"Mengunggah ke YouTube dengan privasi {privacy}...")
            with video.open("rb") as handle:
                uploaded = api(
                    "POST", "/api/youtube/upload",
                    data={"title": title, "description": description, "privacyStatus": privacy},
                    files={"video": (video.name, handle, "video/mp4")},
                    timeout=600,
                )
            result = {
                "video_id": uploaded.get("id"),
                "url": uploaded.get("url"),
                "title": title,
                "topic": clean_trend,
                "privacy_status": privacy,
                "duration_seconds": round(probe_duration(video), 2),
                "workflow": "GitHub Actions + Piper + FFmpeg + Cloudflare Workers AI",
            }
            api("POST", "/api/autopilot/finish", json_body={
                "id": job_id, "status": "complete", "result": result,
            })
            log("BERHASIL: " + str(result.get("url")))
    except Exception as exc:
        try:
            api("POST", "/api/autopilot/finish", json_body={
                "id": job_id, "status": "failed", "error": str(exc),
            })
        except Exception as finish_error:
            log("Gagal mencatat status job: " + str(finish_error))
        raise


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        log("GAGAL: " + str(exc))
        sys.exit(1)
