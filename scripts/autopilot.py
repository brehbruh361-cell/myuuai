#!/usr/bin/env python3
"""MyuuAI free-first daily Shorts autopilot.

Uses Cloudflare Workers AI for story planning, Indonesian Gemini/Edge Neural
TTS with Piper/eSpeak fallbacks, and a local layered 2D cartoon character rig
renderer. FFmpeg assembles moving scenes, timed subtitles and sound before
YouTube upload. No Agnes, Magic Hour, ElevenLabs or video-generation API is called.
"""
from __future__ import annotations

import base64
import html
import math
import struct
import wave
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
sys.path.insert(0, str(ROOT / "scripts"))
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



STORY_UNIVERSE = [
    {"key": "midnight_station", "title": "Misteri Stasiun Terakhir", "genre": "Misteri, petualangan, persahabatan", "premise": "Raka dan Biru menemukan kereta yang hanya muncul tengah malam. Setiap stasiun menghapus satu kenangan penumpang, sementara Merah mengetahui tujuan terakhir kereta."},
    {"key": "missing_shadows", "title": "Kota yang Kehilangan Bayangan", "genre": "Fantasi, misteri, komedi", "premise": "Semua bayangan warga menghilang dan mulai bergerak sendiri. Raka, Biru, dan Merah mencari sumbernya sebelum bayangan mengambil alih pemiliknya."},
    {"key": "night_shop", "title": "Rahasia Toko Tengah Malam", "genre": "Komedi, misteri, drama", "premise": "Raka bekerja di toko yang hanya buka pukul dua belas malam. Setiap pelanggan membawa benda dari masa depan, dan satu paket berisi pesan untuk Raka."},
    {"key": "sky_race", "title": "Balapan Menuju Langit", "genre": "Komedi, aksi, persahabatan", "premise": "Raka dan Biru mengikuti lomba kendaraan rakitan menuju pulau terapung. Rival mereka, Merah, ternyata menyimpan rahasia tentang kendaraan itu."},
    {"key": "moving_island", "title": "Pulau yang Selalu Berpindah", "genre": "Fantasi, petualangan, misteri", "premise": "Sebuah pulau muncul di lokasi berbeda setiap matahari terbit. Raka, Biru, dan Merah mencari ruang rahasia sebelum pulau itu menghilang."}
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
    """Use YouTube Indonesia popularity research from MyuuAI Worker, never Google Trends."""
    try:
        data = api("GET", "/api/trends")
        topics = data.get("topics") or []
        analysis = safe_text(data.get("analysis") or "", 3500)
        usable = [item for item in topics if item.get("title") and not SAFE_BLOCK.search(item.get("title", ""))]
        if usable:
            ranked = sorted(usable, key=lambda item:
                float(item.get("views_per_day") or 0) * max(0.2, 1 + float(item.get("engagement_pct") or 0) / 100),
                reverse=True)
            sample = ranked[:20]
            chosen = random.choice(sample[:min(8, len(sample))])
            title = safe_text(chosen.get("title"), 180)
            context = [safe_text(x.get("title"), 160) for x in sample[:10] if x.get("title")]
            if analysis:
                context.insert(0, "Analisis pola YouTube: " + analysis)
            return title, "YouTube Data API • Most Popular Indonesia", context
    except Exception as exc:
        log("Riset YouTube gagal; fallback ide lokal: " + str(exc)[:180])
    day = datetime.now(ZoneInfo("Asia/Jakarta")).timetuple().tm_yday
    return FALLBACK_TOPICS[day % len(FALLBACK_TOPICS)], "Bank ide lokal (fallback)", ["Ide cerita orisinal MyuuAI"]

def safe_text(value: str, limit=180) -> str:
    value = re.sub(r"\s+", " ", str(value or "")).strip()
    return value[:limit]


def choose_topic(trend: str, niche: str, headlines: list[str]) -> tuple[str, str]:
    # A trend is only a signal for topic selection, not proof of factual claims.
    if SAFE_BLOCK.search(trend):
        trend = FALLBACK_TOPICS[datetime.now(ZoneInfo("Asia/Jakarta")).timetuple().tm_yday % len(FALLBACK_TOPICS)]
    brief = (
        f"Niche channel: {niche}. Sinyal tren YouTube Indonesia: {trend}. "
        "Gunakan tren YouTube hanya untuk membaca minat penonton, bukan meniru judul atau isi video. " +
        "Pilih ide edukatif original lintas teknologi, sains, sejarah, gaming, budaya pop, dan hal sehari-hari. " +
        "Hindari berita pertandingan, skor, selebritas, dan topik sesaat kecuali diminta khusus. "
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
    d.text((56, 55), "MYUUAI  /  STICKMAN STORY", font=font(21, True), fill=(250,250,255))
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
        # Scene-specific local vector backgrounds: no image API or paid generator.
        mode = index % 5
        scene_text = " ".join([
            str(plan.get("title", "")),
            str(beat.get("caption", "")),
            str(beat.get("narration", "")),
            str(beat.get("image_prompt", "")),
        ]).lower()
        if any(word in scene_text for word in ("stasiun", "kereta", "train", "platform")):
            theme = "station"
        elif any(word in scene_text for word in ("bayangan", "shadow", "menara jam", "clock tower")):
            theme = "shadows"
        elif any(word in scene_text for word in ("toko", "paket", "kasir", "shop", "store")):
            theme = "shop"
        elif any(word in scene_text for word in ("balapan", "lomba", "kendaraan", "langit", "race", "floating island")):
            theme = "sky"
        elif any(word in scene_text for word in ("pulau", "pantai", "kompas", "laut", "island", "beach")):
            theme = "island"
        else:
            theme = "city"

        d.rounded_rectangle((60,430,660,920),radius=28,fill=(18,25,42,255))
        # Different environments are drawn from the selected story/scene prompt.
        if theme == "station":
            d.rectangle((60,700,660,920),fill=(38,47,66,255))
            d.rounded_rectangle((100,525,620,785),radius=24,fill=(35,54,78,255),outline=(180,205,230,220),width=5)
            for wx in (145,255,365,475):
                d.rounded_rectangle((wx,565,wx+78,660),radius=12,fill=(110,190,220,220),outline=(220,235,245,240),width=4)
            d.polygon([(100,785),(620,785),(660,920),(60,920)],fill=(72,76,88,255))
            d.line((60,850,660,850),fill=(225,190,110,230),width=7)
            d.line((85,890,635,890),fill=(180,195,210,210),width=5)
            d.rounded_rectangle((170,455,550,510),radius=15,fill=(8,14,28,230))
            d.text((360,482),"STASIUN TERAKHIR",font=font(20,True),fill=(255,255,255),anchor="mm")
        elif theme == "shadows":
            d.rectangle((60,760,660,920),fill=(33,38,62,255))
            for j in range(5):
                bx=75+j*112; bh=110+((j*53+index*17)%180)
                d.rectangle((bx,760-bh,bx+84,760),fill=(30,35,58,255))
                for wy in range(760-bh+18,745,35):
                    d.rectangle((bx+15,wy,bx+25,wy+12),fill=(*accent,180))
                    d.rectangle((bx+48,wy,bx+58,wy+12),fill=(255,255,255,110))
            d.rectangle((300,520,415,785),fill=(45,48,76,255))
            d.polygon([(285,540),(357,455),(430,540)],fill=(80,73,112,255))
            d.ellipse((520,465,590,535),fill=(255,225,160,220))
            d.polygon([(170,800),(260,800),(320,920),(130,920)],fill=(5,8,22,230))
            d.polygon([(440,795),(505,795),(570,920),(395,920)],fill=(5,8,22,230))
        elif theme == "shop":
            d.rectangle((60,760,660,920),fill=(68,49,55,255))
            d.rectangle((95,480,625,760),fill=(43,35,51,255),outline=(196,145,95,230),width=8)
            for sy in (565,655):
                d.line((110,sy,610,sy),fill=(215,178,130,230),width=8)
                for sx in (145,245,345,445,545):
                    d.rounded_rectangle((sx,sy-68,sx+48,sy-12),radius=8,fill=(*accent,190),outline=(255,235,210,180),width=3)
            d.rounded_rectangle((130,770,570,840),radius=12,fill=(128,82,60,255),outline=(235,195,145,220),width=5)
            d.rectangle((280,695,440,775),fill=(190,132,85,255),outline=(255,225,175,240),width=4)
            d.line((360,695,360,775),fill=(95,54,36,255),width=4)
            d.ellipse((520,465,590,535),fill=(255,216,135,230))
        elif theme == "sky":
            d.rectangle((60,790,660,920),fill=(45,62,91,255))
            for cx,cy,rad in ((150,545,54),(480,505,65),(330,650,42)):
                d.ellipse((cx-rad,cy-rad,cx+rad,cy+rad),fill=(218,231,248,220))
                d.ellipse((cx-rad-28,cy+8,cx+rad+22,cy+rad+42),fill=(218,231,248,220))
            d.polygon([(95,790),(240,720),(365,790),(505,720),(640,790),(640,875),(95,875)],fill=(47,94,86,255))
            d.line((90,870,640,870),fill=(255,225,125,220),width=7)
            for fx in (150,530):
                d.line((fx,520,fx,690),fill=(245,245,255,220),width=5)
                d.polygon([(fx,522),(fx+58,545),(fx,568)],fill=(*accent,240))
        elif theme == "island":
            d.rectangle((60,650,660,920),fill=(29,112,145,255))
            for wy in (700,750,800,850):
                d.arc((80,wy-20,640,wy+45),0,180,fill=(140,220,235,220),width=5)
            d.polygon([(60,740),(180,670),(300,730),(410,650),(660,730),(660,920),(60,920)],fill=(184,154,102,255))
            d.rectangle((285,555,435,785),fill=(32,39,55,255),outline=(255,220,145,255),width=8)
            d.arc((315,575,405,750),180,360,fill=(255,220,145,230),width=5)
            d.ellipse((470,485,535,550),fill=(255,225,160,230))
        else:
            horizon = 790
            for j in range(6):
                bx=70+j*100; bh=100+((j*47+index*29)%160)
                d.rectangle((bx,horizon-bh,bx+72,horizon),fill=(31+j*2,43+j*2,65+j*2,255))
                for wy in range(horizon-bh+18,horizon-12,35):
                    d.rectangle((bx+12,wy,bx+21,wy+12),fill=(*accent,150))
                    d.rectangle((bx+42,wy,bx+51,wy+12),fill=(255,255,255,90))
            d.rectangle((60,horizon,660,920),fill=(37,43,59,255))

        def stick(cx,cy,scale,color,pose):
            sw=max(5,int(9*scale)); head=int(37*scale)
            d.ellipse((cx-head,cy-head,cx+head,cy+head),outline=(*color,255),width=sw)
            d.ellipse((cx-int(13*scale),cy-int(5*scale),cx-int(5*scale),cy+int(3*scale)),fill=(*color,255))
            d.ellipse((cx+int(5*scale),cy-int(5*scale),cx+int(13*scale),cy+int(3*scale)),fill=(*color,255))
            d.arc((cx-int(15*scale),cy+int(3*scale),cx+int(15*scale),cy+int(23*scale)),180,350,fill=(*color,255),width=max(3,sw//2))
            hip=(cx,cy+int(150*scale))
            d.line((cx,cy+head,*hip),fill=(*color,255),width=sw)
            if pose in (0,3): arms=[(cx-int(78*scale),cy+int(95*scale)),(cx+int(82*scale),cy+int(55*scale))]
            elif pose in (1,4): arms=[(cx-int(85*scale),cy+int(35*scale)),(cx+int(85*scale),cy+int(35*scale))]
            else: arms=[(cx-int(75*scale),cy+int(120*scale)),(cx+int(75*scale),cy+int(120*scale))]
            d.line((cx,cy+int(65*scale),*arms[0]),fill=(*color,255),width=sw)
            d.line((cx,cy+int(65*scale),*arms[1]),fill=(*color,255),width=sw)
            d.line((hip[0],hip[1],cx-int(58*scale),cy+int(255*scale)),fill=(*color,255),width=sw)
            d.line((hip[0],hip[1],cx+int(58*scale),cy+int(255*scale)),fill=(*color,255),width=sw)

        hero_x = (230,275,215,325,280)[mode]
        friend_x = (465,490,460,435,485)[mode]
        stick(hero_x,610,0.82,(250,250,255),mode)
        stick(friend_x,645,0.68,(105,180,255),1 if mode in (0,3) else 2)
        if "merah" in scene_text or "rival" in scene_text:
            stick(545,635,0.56,(255,112,130),3 if mode in (1,4) else 2)
        # Small action streaks reinforce movement and give each panel a distinct beat.
        for j in range(5):
            sx=95+((j*91+index*57)%490)
            sy=500+((j*73+index*39)%300)
            d.line((sx,sy,sx+34,sy-12),fill=(*accent,110),width=3)
        d.rounded_rectangle((90,850,630,900),radius=16,fill=(8,12,27,225))
        labels = {
            "station":"STASIUN TENGAH MALAM",
            "shadows":"KOTA TANPA BAYANGAN",
            "shop":"TOKO TENGAH MALAM",
            "sky":"BALAPAN DI LANGIT",
            "island":"PULAU MISTERIUS",
            "city":"PETUALANGAN BARU",
        }
        d.text((360,875),labels[theme],font=font(20,True),fill=(255,255,255),anchor="mm")
    d = ImageDraw.Draw(canvas, "RGBA")
    d.rounded_rectangle((54, 890, 666, 938), radius=18, fill=(9,12,27,225))
    d.text((76, 903), "SERIAL STICKMAN  •  ORIGINAL STORY", font=font(16, True), fill=(255,255,255,240))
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
    """Use expressive Gemini TTS first, then Edge Neural and offline fallbacks."""
    output = workdir / "narration-gemini.wav"
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()

    # Official Gemini TTS has a free API tier and controllable narration style.
    if gemini_key and os.getenv("MYUUAI_FORCE_LOCAL_TTS", "0") != "1":
        try:
            voice = os.getenv("MYUUAI_GEMINI_TTS_VOICE", "Fenrir").strip() or "Fenrir"
            models = list(dict.fromkeys([
                os.getenv("MYUUAI_GEMINI_TTS_MODEL", "gemini-3.8-flash-tts").strip(),
                "gemini-3.8-flash-lite-tts",
            ]))
            data = None
            last_error = None
            for model_name in models:
                payload = {
                    "contents": [{
                        "role": "user",
                        "parts": [{
                            "text": narration,
                            "speechMetadata": {
                                "style": (
                                    "Native Bahasa Indonesia storyteller. Warm, lively, expressive and "
                                    "cinematic, with natural conversational pacing, clear pronunciation, "
                                    "varied intonation and short dramatic pauses. Sound like a skilled "
                                    "human narrator, not a robotic announcement. Clean dry studio voice."
                                )
                            }
                        }]
                    }],
                    "generationConfig": {
                        "responseModalities": ["AUDIO"],
                        "speechConfig": {
                            "voiceConfig": {
                                "prebuiltVoiceConfig": {"voiceName": voice}
                            },
                            "languageCode": "id-ID"
                        }
                    }
                }
                response = SESSION.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent",
                    headers={"x-goog-api-key": gemini_key, "Content-Type": "application/json"},
                    json=payload, timeout=240,
                )
                if response.ok:
                    data = response.json()
                    break
                last_error = f"{model_name} HTTP {response.status_code}: {response.text[:300]}"
                log("Gemini TTS model tidak tersedia; mencoba model cadangan: " + last_error[:180])
            if data is None:
                raise RuntimeError(last_error or "Semua model Gemini TTS gagal.")
            audio_b64 = None
            for candidate in data.get("candidates", []):
                for part in (candidate.get("content") or {}).get("parts", []):
                    inline = part.get("inlineData") or part.get("inline_data") or {}
                    if str(inline.get("mimeType") or inline.get("mime_type") or "").startswith("audio/") and inline.get("data"):
                        audio_b64 = inline["data"]
                        break
                if audio_b64:
                    break
            if not audio_b64:
                feedback = data.get("promptFeedback") or {}
                raise RuntimeError("Gemini tidak mengembalikan audio WAV: " + safe_text(feedback, 240))
            audio_bytes = base64.b64decode(audio_b64)
            if len(audio_bytes) < 20000 or audio_bytes[:4] != b"RIFF":
                raise RuntimeError("Audio Gemini kosong atau format WAV tidak valid.")
            output.write_bytes(audio_bytes)
            duration = probe_duration(output)
            if duration < 8:
                raise RuntimeError(f"Audio Gemini terlalu pendek ({duration:.1f} detik).")

            # Whisper on Cloudflare Workers AI supplies real segment timestamps for captions.
            try:
                transcription = api(
                    "POST", "/api/subtitle",
                    json_body={
                        "audio_base64": base64.b64encode(audio_bytes).decode("ascii"),
                        "language": "id",
                    },
                    timeout=240,
                )
                segments = [
                    {
                        "type": "WhisperSegment",
                        "start": float(s.get("start") or 0),
                        "end": float(s.get("end") or 0),
                        "text": safe_text(s.get("text"), 500),
                    }
                    for s in (transcription.get("segments") or [])
                    if float(s.get("end") or 0) > float(s.get("start") or 0) and safe_text(s.get("text"), 500)
                ]
                if segments:
                    (workdir / "narration-edge.jsonl").write_text(
                        "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in segments),
                        encoding="utf-8",
                    )
                    log(f"SUBTITLE ALIGNMENT: Whisper mengembalikan {len(segments)} segmen bertimestamp.")
                else:
                    log("SUBTITLE ALIGNMENT: Whisper tidak mengembalikan segmen; memakai timing adegan.")
            except Exception as align_error:
                log("Whisper timing gagal; subtitle memakai timing fallback: " + str(align_error)[:180])

            (workdir / "tts-provider.txt").write_text(
                f"Google Gemini 3.8 Flash TTS ({voice}; Bahasa Indonesia; 24kHz)",
                encoding="utf-8",
            )
            log(f"TTS PRIMARY: Gemini 3.8 Flash TTS, voice {voice}, durasi {duration:.1f} detik.")
            return output
        except Exception as exc:
            output.unlink(missing_ok=True)
            log("Gemini Neural TTS gagal; mencoba Edge Neural: " + str(exc)[:220])

    requested = os.getenv("MYUUAI_TTS_VOICE", "id-ID-ArdiNeural").strip()
    voices = list(dict.fromkeys([requested, "id-ID-ArdiNeural", "id-ID-GadisNeural"]))
    rate = os.getenv("MYUUAI_TTS_RATE", "+8%").strip()
    pitch = os.getenv("MYUUAI_TTS_PITCH", "+1Hz").strip()

    if os.getenv("MYUUAI_FORCE_LOCAL_TTS", "0") != "1":
        try:
            import edge_tts
            for voice_name in voices:
                edge_audio = workdir / ("narration-edge-" + voice_name.lower().replace("-", "_") + ".mp3")
                edge_meta = workdir / ("narration-edge-" + voice_name.lower().replace("-", "_") + ".jsonl")
                try:
                    communicate = edge_tts.Communicate(
                        narration, voice_name, rate=rate, volume="+0%", pitch=pitch,
                        boundary="WordBoundary", max_retries=3, retry_delay=1.5,
                    )
                    communicate.save_sync(edge_audio.as_posix(), edge_meta.as_posix())
                    if not edge_audio.exists() or edge_audio.stat().st_size <= 10000:
                        raise RuntimeError("audio kosong atau terlalu kecil")
                    duration = probe_duration(edge_audio)
                    if duration < 8:
                        raise RuntimeError(f"audio terlalu pendek ({duration:.1f} detik)")
                    metadata_count = 0
                    if edge_meta.exists():
                        for raw in edge_meta.read_text(encoding="utf-8").splitlines():
                            try:
                                if json.loads(raw).get("type") == "WordBoundary":
                                    metadata_count += 1
                            except (ValueError, AttributeError):
                                continue
                    if metadata_count < max(8, len(narration.split()) // 3):
                        raise RuntimeError(f"metadata timing kata tidak lengkap ({metadata_count})")
                    (workdir / "tts-provider.txt").write_text(
                        f"Microsoft Edge Neural TTS ({voice_name}; {rate}; {pitch}; {metadata_count} word boundaries)",
                        encoding="utf-8",
                    )
                    (workdir / "narration-edge.jsonl").write_text(
                        edge_meta.read_text(encoding="utf-8"), encoding="utf-8"
                    )
                    log(f"TTS FALLBACK: Edge Neural {voice_name}; {duration:.1f} detik; {metadata_count} batas kata.")
                    return edge_audio
                except Exception as voice_error:
                    edge_audio.unlink(missing_ok=True)
                    edge_meta.unlink(missing_ok=True)
                    log(f"TTS {voice_name} gagal; mencoba suara Indonesia berikutnya: {str(voice_error)[:160]}")
        except Exception as exc:
            log("Edge Neural TTS tidak tersedia; memakai fallback offline: " + str(exc)[:200])

    piper = shutil.which("piper")
    fallback = workdir / "narration-fallback.wav"
    if piper:
        try:
            model_path, _ = ensure_piper(workdir)
            result = subprocess.run(
                [piper, "--model", model_path, "--length_scale", "0.92",
                 "--noise_scale", "0.58", "--noise_w", "0.72",
                 "--output_file", fallback.as_posix()],
                input=narration, text=True, capture_output=True, timeout=300,
            )
            if result.returncode == 0 and fallback.exists() and fallback.stat().st_size > 10000:
                (workdir / "tts-provider.txt").write_text("Piper Indonesian offline fallback", encoding="utf-8")
                log("TTS FALLBACK: Piper Bahasa Indonesia offline.")
                return fallback
            log("Piper tidak berhasil: " + (result.stderr[-500:] if result.stderr else "unknown"))
        except Exception as exc:
            log("Piper model tidak tersedia: " + str(exc)[:180])

    espeak = shutil.which("espeak-ng") or shutil.which("espeak")
    if espeak:
        log("TTS LAST FALLBACK: eSpeak offline Bahasa Indonesia.")
        subprocess.run(
            [espeak, "-v", "id", "-s", "170", "-w", fallback.as_posix(), narration],
            check=True, timeout=180, capture_output=True,
        )
        (workdir / "tts-provider.txt").write_text("eSpeak Indonesian emergency fallback", encoding="utf-8")
        return fallback
    raise RuntimeError("TTS gagal: Gemini, Edge Neural, Piper, dan eSpeak tidak tersedia.")

def probe_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path.as_posix()],
        capture_output=True, text=True, check=True,
    )
    return max(1.0, float(result.stdout.strip()))


def inspect_video(path: Path) -> dict:
    """Reject short, malformed, non-vertical or oversized Shorts."""
    if not path.exists() or path.stat().st_size < 10000:
        raise RuntimeError("Quality Inspector: file MP4 kosong atau terlalu kecil.")
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,width,height:format=duration,size",
         "-of", "json", path.as_posix()],
        capture_output=True, text=True, check=True, timeout=30,
    )
    metadata = json.loads(probe.stdout or "{}")
    streams = metadata.get("streams") or []
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float((metadata.get("format") or {}).get("duration") or 0)
    errors = []
    if not video_stream:
        errors.append("track video tidak ditemukan")
    if not audio_stream:
        errors.append("track audio/narasi tidak ditemukan")
    if video_stream and (int(video_stream.get("width") or 0), int(video_stream.get("height") or 0)) != (1080, 1920):
        errors.append("resolusi bukan 1080x1920")
    if not 45 <= duration <= 60:
        errors.append(f"durasi bukan target Shorts 45–60 detik ({duration:.1f} detik)")
    if path.stat().st_size > 60000000:
        errors.append("file melebihi batas upload 60 MB")
    return {
        "status": "passed" if not errors else "failed",
        "duration_seconds": round(duration, 2),
        "width": int(video_stream.get("width") or 0) if video_stream else 0,
        "height": int(video_stream.get("height") or 0) if video_stream else 0,
        "has_video": bool(video_stream),
        "has_audio": bool(audio_stream),
        "size_bytes": path.stat().st_size,
        "errors": errors,
        "checked_at": datetime.now(ZoneInfo("Asia/Jakarta")).isoformat(),
    }


def ass_time(seconds: float) -> str:
    centis = max(0, round(seconds * 100))
    h, rem = divmod(centis, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _subtitle_layout(text: str, max_width: int = 600) -> tuple[str, int]:
    """Return ASS line breaks and the exact font size used for on-screen rendering."""
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    clean = clean.replace("\\", "").replace("{", "").replace("}", "")
    if not clean:
        return "", 42
    words = clean.split()

    def wrap_at(size: int, max_lines: int):
        f = font(size, True)
        lines: list[str] = []
        current = ""
        for word in words:
            # Break a single unusually long word into measured chunks.
            pieces = []
            piece = ""
            for char in word:
                test_piece = piece + char
                if f.getlength(test_piece) <= max_width or not piece:
                    piece = test_piece
                else:
                    pieces.append(piece)
                    piece = char
            if piece:
                pieces.append(piece)
            for part in pieces:
                candidate = (current + " " + part).strip()
                if f.getlength(candidate) <= max_width:
                    current = candidate
                else:
                    if current:
                        lines.append(current)
                    current = part
                if len(lines) > max_lines:
                    return None
        if current:
            lines.append(current)
        if len(lines) <= max_lines and all(f.getlength(line) <= max_width for line in lines):
            return lines
        return None

    # Prefer large two-line captions; shrink only when needed. Three lines are
    # allowed only at smaller sizes, with a safe bottom margin in the ASS style.
    for size in (42, 40, 38, 36, 34, 32, 30, 28, 26, 24):
        lines = wrap_at(size, 2)
        if lines:
            return r"\N".join(lines), size
    for size in (24, 22, 20, 18):
        lines = wrap_at(size, 4)
        if lines:
            return r"\N".join(lines), size
    # Last resort: preserve every word and force-wrap into a readable safe-area block.
    f = font(16, True)
    lines: list[str] = []
    current = ""
    for word in words:
        parts = []
        part = ""
        for char in word:
            if f.getlength(part + char) <= max_width or not part:
                part += char
            else:
                parts.append(part)
                part = char
        if part:
            parts.append(part)
        for piece in parts:
            candidate = (current + " " + piece).strip()
            if current and f.getlength(candidate) > max_width:
                lines.append(current)
                current = piece
            else:
                current = candidate
    if current:
        lines.append(current)
    # The cue builder limits words per cue; if an extreme token still creates
    # more than four lines, retain the text rather than silently deleting it.
    return r"\N".join(lines), 16


def _subtitle_wrap(text: str, max_width: int = 620) -> str:
    """Compatibility helper for call sites that only need the wrapped text."""
    return _subtitle_layout(text, max_width)[0]


def _subtitle_emphasize(text: str) -> str:
    """Tint story-critical words red like the supplied short's captions."""
    emphasis = (
        "jangan", "jendela", "sosok", "hitam", "ketakutan", "belakang",
        "menghilang", "retak", "terkejut", "misterius", "menunjuk",
        "ketukan", "berdarah", "kamera", "sendirian", "lantai"
    )
    pattern = re.compile(r"\\b(" + "|".join(re.escape(word) for word in emphasis) + r")\\b", re.I)
    return pattern.sub(
        lambda match: r"{\\1c&H000000FF&}" + match.group(0) + r"{\\rDefault}",
        text,
    )


def make_ass(plan: dict, beat_durations: list[float], path: Path,
             metadata_path: Path | None = None) -> None:
    """Use Whisper segment timestamps, Edge word boundaries, or safe per-scene timing."""
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,DejaVu Sans,42,&H00FFFFFF,&H0000FFFF,&H00101420,&HCC101420,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,230,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    cues: list[tuple[float, float, str]] = []
    word_events = []
    whisper_segments = []
    if metadata_path and metadata_path.exists():
        for raw in metadata_path.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(raw)
                if event.get("type") == "WhisperSegment":
                    start = float(event.get("start") or 0)
                    end = float(event.get("end") or 0)
                    text_value = safe_text(event.get("text"), 500)
                    if text_value and end > start:
                        whisper_segments.append((start, end, text_value))
                    continue
                if event.get("type") != "WordBoundary":
                    continue
                word = safe_text(event.get("text"), 80)
                start = float(event.get("offset") or 0) / 10_000_000
                end = (float(event.get("offset") or 0) + float(event.get("duration") or 0)) / 10_000_000
                if word and end > start:
                    word_events.append((start, end, word))
            except (ValueError, TypeError, AttributeError):
                continue

    if whisper_segments:
        cues.extend(whisper_segments)
        log(f"SUBTITLE: {len(whisper_segments)} segmen Whisper dengan timestamp audio asli dipakai.")
    elif word_events:
        group = []
        for event in word_events:
            candidate = group + [event]
            text_value = " ".join(x[2] for x in candidate)
            if group and (len(candidate) > 4 or len(text_value) > 30 or len(_subtitle_wrap(text_value).split(r"\N")) > 2):
                cues.append((group[0][0], group[-1][1], " ".join(x[2] for x in group)))
                group = [event]
            else:
                group = candidate
        if group:
            cues.append((group[0][0], group[-1][1], " ".join(x[2] for x in group)))
        log(f"SUBTITLE: {len(word_events)} batas kata asli dari Edge TTS dipakai.")
    else:
        cursor = 0.0
        for beat, duration in zip(plan.get("beats", []), beat_durations):
            words = safe_text(beat.get("narration") or beat.get("caption"), 1400).split()
            groups = [" ".join(words[i:i+4]) for i in range(0, len(words), 4)] or [safe_text(beat.get("caption"))]
            weights = [max(1, len(x.replace(" ", ""))) for x in groups]
            weight_sum = sum(weights) or 1
            local = cursor
            for i, (chunk, weight) in enumerate(zip(groups, weights)):
                end = cursor + duration if i == len(groups)-1 else local + duration * weight / weight_sum
                cues.append((local, end, chunk))
                local = end
            cursor += duration
        log("SUBTITLE: fallback timestamp proporsional per adegan; Edge word-boundary tidak tersedia.")

    lines = [header]
    last_end = 0.0
    for start, end, chunk in cues:
        start = max(last_end, max(0.0, start))
        end = max(start + 0.16, end)
        wrapped, cue_font_size = _subtitle_layout(chunk)
        if not wrapped:
            continue
        wrapped = _subtitle_emphasize(wrapped)
        lines.append(
            f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Default,,0,0,0,,{{\\fs{cue_font_size}}}{wrapped}\n"
        )
        last_end = end
    if len(lines) == 1:
        raise RuntimeError("Subtitle QC: tidak ada teks subtitle yang dapat dirender.")
    path.write_text("".join(lines), encoding="utf-8")


def fallback_story_plan(series: dict, episode: int) -> dict:
    """Eight-scene, locally available story fallback with enough speech for 60–90 s."""
    recap = safe_text(series.get("recap", "Petualangan baru dimulai"), 180)
    if episode == 1:
        openings = {
            "midnight_station": [
                ("Jam stasiun berhenti tepat pukul dua belas. Kereta tanpa masinis masuk tanpa suara, dan tiket Raka berubah sendiri.", "KERETA TANPA MASINIS", "A mysterious train arrives at an empty midnight station while Raka holds a glowing ticket."),
                ("Raka mendekat ke loket. Jarum jam bergerak mundur setiap kali suara roda kereta terdengar semakin dekat.", "JAM BERPUTAR BALIK", "Raka steps toward the station clock as its hands spin backward."),
                ("Biru menemukan peta rute yang berakhir di Stasiun Terakhir. Tidak ada nama kota lain di sana.", "PETA RAHASIA", "Biru unfolds a glowing secret railway map beside Raka."),
                ("Merah muncul dengan tiket yang mencantumkan namanya sebagai penumpang terakhir. Ia terlihat menyembunyikan sesuatu.", "TIKET MERAH", "Red rival arrives holding a ticket, looking nervous and secretive."),
                ("Lampu platform padam satu demi satu. Biru menunjuk sosok gelap yang berdiri di dalam gerbong kosong.", "SOSOK DI GERBONG", "A shadowy silhouette appears inside a dark train carriage as the lights go out."),
                ("Pintu kereta tertutup. Dari dalam terdengar suara yang memanggil nama Raka, padahal tak ada penumpang.", "ADA YANG MEMANGGIL", "Raka reacts in shock as the train doors close and a mysterious voice calls him."),
                ("Kereta mulai bergerak. Raka berlari mengejar pintu sementara Biru mencoba menariknya kembali ke peron.", "JANGAN NAIK!", "Raka runs along the platform beside the moving train while Biru reaches for his arm."),
                ("Di jendela, Raka melihat bayangan dirinya yang jauh lebih tua. Bayangan itu menggeleng dan menunjuk kursi kosong.", "MASA DEPAN?", "An older reflection of Raka appears in the train window, pointing toward an empty seat.")
            ],
            "missing_shadows": [
                ("Bayangan Raka tetap berdiri di depan rumah dan melambaikan tangan saat tubuhnya pergi. Raka langsung berbalik.", "BAYANGAN BERGERAK", "Raka turns around as his shadow waves independently in the street."),
                ("Raka berlari mendekat, tetapi bayangannya justru mundur dan menunjuk ke menara jam di kejauhan.", "MENUNJUK MENARA", "Raka runs toward his moving shadow as it points to a distant clock tower."),
                ("Biru merekam semua bayangan warga menghadap ke arah yang sama. Tak satu pun bergerak mengikuti pemiliknya.", "SEMUA MENGHADAP", "Biru films a crowd whose shadows all point in one direction."),
                ("Merah menyimpan satu bayangan kecil di dalam botol. Ia menyuruh mereka menjauh sebelum tutupnya terbuka.", "BAYANGAN DALAM BOTOL", "Merah protects a tiny living shadow trapped inside a glass bottle."),
                ("Botol bergetar dan retak. Cahaya hitam melesat ke langit, membuat seluruh jalan mendadak gelap.", "BOTOL RETAK", "A glass bottle cracks as a dark shadow escapes in a streak of light."),
                ("Bayangan-bayangan berlari menuju menara jam. Raka dan Biru mengejar sementara Merah tertinggal.", "MENUJU MENARA", "Raka and Biru chase multiple shadows racing toward a clock tower."),
                ("Di puncak menara, bayangan Raka memberi isyarat agar ia pergi. Tangannya menunjuk sesuatu di belakang mereka.", "JANGAN MENDEKAT", "Raka sees his shadow warning him from the top of a tower."),
                ("Saat mereka menoleh, semua bayangan warga sudah berdiri tepat di belakang mereka dan mulai bergerak serempak.", "MEREKA KEMBALI", "A crowd of detached shadows gathers behind the startled friends.")
            ],
            "night_shop": [
                ("Bel toko berbunyi saat tengah malam, padahal pintunya terkunci dan tak ada pelanggan. Raka memeriksa kamera.", "PELANGGAN PERTAMA", "Raka looks toward a ringing bell inside a locked midnight shop."),
                ("Paket di meja kasir mencantumkan nama Raka dan tanggal sepuluh tahun mendatang. Segelnya berdenyut pelan.", "PAKET MASA DEPAN", "A mysterious parcel with Raka's name glows on the shop counter."),
                ("Biru memperbesar rekaman kamera. Sosok pelanggan terlihat di layar, tetapi kursi di toko tetap kosong.", "SOSOK DI KAMERA", "Biru studies a security monitor showing an invisible customer."),
                ("Merah membawa kunci toko yang sama dan berkata toko itu milik Raka di masa depan. Raka tidak percaya.", "KUNCI MISTERIUS", "Merah shows an old brass key while Raka reacts with disbelief."),
                ("Rak-rak bergetar dan semua jam berhenti bersamaan. Sebuah lorong rahasia terbuka di balik lemari.", "LORONG RAHASIA", "A hidden passage opens behind shelves as clocks stop in the shop."),
                ("Paket terbuka sendiri. Dari dalam terdengar suara mereka bertiga meminta pertolongan dengan nada panik.", "SUARA DARI PAKET", "The parcel opens as the friends hear their own voices calling for help."),
                ("Raka menarik Biru menjauh dari meja. Merah justru memasukkan kunci ke lubang kecil di paket itu.", "KUNCI DIMASUKKAN", "Raka pulls Biru back while Merah inserts the brass key into the parcel."),
                ("Di dalamnya ada foto mereka bertiga di depan toko yang terbakar, dengan satu sosok asing berdiri di belakang.", "FOTO MASA DEPAN", "A photograph shows the three friends before a burning shop and a mysterious figure.")
            ],
            "sky_race": [
                ("Raka mendaftar lomba kendaraan rakitan dengan sepeda yang hampir tak punya rem. Peserta lain menertawakannya.", "LOMBA GILA", "Raka stands beside a patched bicycle at a floating-island race starting line."),
                ("Biru memasang baling-baling dari kipas rusak. Kendaraan melompat sebelum mesinnya sempat dinyalakan.", "MESIN LIAR", "Biru attaches a propeller as the homemade bike suddenly bounces upward."),
                ("Merah menantang Raka bertaruh satu hal paling berharga. Raka menerima tanpa mengetahui risikonya.", "TANTANGAN MERAH", "Red rival challenges Raka beside racing machines above the clouds."),
                ("Biru mengencangkan tali pengaman dan memberi aba-aba. Awan di belakang mereka mulai berputar kencang.", "SIAP MELUNCUR", "Biru tightens the safety straps as clouds swirl behind the racers."),
                ("Semua kendaraan terbang kecuali sepeda Raka, yang tiba-tiba berlari sendiri dan menyeretnya di lintasan.", "SEPEDA HIDUP", "Raka is dragged by a runaway bicycle along a sky race track."),
                ("Raka melompat ke atas sadel. Biru mengejar dari belakang sambil berteriak agar ia menarik tuas merah.", "TARIK TUAS!", "Raka jumps onto the moving bicycle while Biru runs after him."),
                ("Sepeda menukik di antara awan dan hampir menabrak gerbang batu. Raka memutar setang pada detik terakhir.", "NYARIS MENABRAK", "The bicycle dives through clouds and narrowly avoids a stone gate."),
                ("Pulau terapung membuka gerbang raksasa tepat di garis akhir. Dari dalam muncul kendaraan yang sama persis.", "GERBANG DI LANGIT", "A giant floating-island gate opens to reveal an identical mysterious vehicle.")
            ],
            "moving_island": [
                ("Raka menemukan pulau yang berpindah tempat setiap kali ia berkedip. Biru memastikan pantainya benar-benar bergerak.", "PULAU BERPINDAH", "Raka and Biru watch a mysterious island shift across the sea."),
                ("Raka memasang penanda di batu, tetapi benda itu muncul kembali tepat di belakang mereka.", "PENANDA KEMBALI", "A marker stone mysteriously relocates behind Raka and Biru."),
                ("Kompas Merah menunjuk ke dasar laut, bukan ke utara. Merah menyembunyikan kompas itu dari mereka.", "KOMPAS ANEH", "Merah holds a compass pointing down toward the ocean floor."),
                ("Biru menggambar peta garis pantai. Setiap kali selesai, bentuk pulau berubah di hadapan matanya.", "PETA BERUBAH", "Biru sketches a coastline that shifts while he draws."),
                ("Tanah bergetar dan sebuah pintu muncul dari pasir. Raka menyentuh gagangnya yang terasa hangat.", "PINTU TERSEMBUNYI", "A hidden stone door rises from the beach sand under Raka's hand."),
                ("Angin bertiup dari balik pintu. Suara langkah terdengar mendekat, meski lorong di dalam tampak kosong.", "LANGKAH DI DALAM", "Raka and Biru hear footsteps from a dark empty passage."),
                ("Pulau bergerak semakin cepat. Biru menarik Raka menjauh ketika pasir mulai runtuh ke laut.", "PULAU BERGERAK", "Biru pulls Raka away as the island edge collapses into the sea."),
                ("Seseorang dari balik pintu memanggil nama mereka. Bayangan tangan muncul di celah sebelum pintu tertutup.", "ADA DI DALAM", "A strange hand shadow appears beneath the closing secret door.")
            ]
        }
        beats = openings.get(series.get("plot_key"), openings["midnight_station"])
    elif episode >= int(series.get("max_episodes", 10)):
        beats = [
            ("Raka akhirnya memahami arti simbol yang selama ini mengejarnya. Semua petunjuk ternyata mengarah pada satu tempat.", "JAWABAN TERUNGKAP", "Raka connects glowing clues on a wall and discovers the hidden answer."),
            ("Ia memeriksa kembali kenangan mereka dan menemukan bagian yang sengaja dihapus dari cerita lama.", "KENANGAN HILANG", "Raka studies old photographs as a missing memory returns."),
            ("Merah mengaku telah menjaga rahasia itu karena takut kehilangan semuanya. Ia akhirnya menyerahkan bukti.", "PENGAKUAN", "Merah confesses and hands the evidence to Raka and Biru."),
            ("Biru membantu Raka menyusun rencana terakhir. Mereka sepakat menyelesaikan masalah tanpa meninggalkan siapa pun.", "RENCANA TERAKHIR", "Biru and Raka plan their final move beside a glowing map."),
            ("Sumber misteri terbuka dan bahaya terakhir muncul. Ketiganya berdiri bersama menghadapi cahaya yang menyilaukan.", "BAHAYA TERAKHIR", "The three friends face a final glowing threat together."),
            ("Raka hampir menyerah, tetapi Biru mengingatkan perjalanan panjang yang sudah mereka lalui sejak awal.", "JANGAN MENYERAH", "Biru encourages an exhausted Raka during the final confrontation."),
            ("Merah mempertaruhkan dirinya untuk menutup sumber misteri. Raka dan Biru menariknya kembali dengan susah payah.", "PERSAHABATAN", "Raka and Biru rescue Merah as the mysterious portal closes."),
            ("Kota kembali aman. Saat matahari terbit, ketiganya tersenyum dan petualangan ini resmi berakhir.", "TAMAT", "The friends watch the sunrise over a peaceful city.")
        ]
    else:
        beats = [
            (f"Raka masih mengingat kejadian sebelumnya: {recap}. Kini sebuah petunjuk baru muncul di dekat mereka.", "PETUNJUK BARU", "Raka discovers a new glowing clue after the previous episode."),
            ("Raka mendekati tanda itu dengan hati-hati. Bentuknya sama dengan simbol yang pernah mereka lihat sebelumnya.", "SIMBOL SAMA", "Raka studies a familiar symbol glowing on a nearby wall."),
            ("Biru melihat tanda yang sama pada dinding. Mereka sadar ada seseorang yang mengikuti dari kejauhan.", "ADA YANG MENGIKUTI", "Biru spots a distant silhouette following the friends."),
            ("Merah muncul membawa rahasia yang belum pernah mereka dengar. Ia meminta mereka mendengarkan sampai selesai.", "RAHASIA TERBONGKAR", "Merah returns with a secret and asks the others to listen."),
            ("Sebuah suara memotong pembicaraan mereka. Semua lampu padam dan sebuah pintu mulai terbuka perlahan.", "PINTU TERBUKA", "A mysterious door opens as the lights suddenly go out."),
            ("Raka harus memilih menyelamatkan temannya atau mengejar jawaban. Ia segera berlari menolong sahabatnya.", "PILIHAN SULIT", "Raka runs toward a friend instead of chasing the clue."),
            ("Biru menemukan jalan keluar dan memberi isyarat agar mereka bergerak bersama sebelum tempat itu runtuh.", "JALAN KELUAR", "Biru guides the friends through a collapsing passage."),
            ("Saat mereka berhasil lolos, sebuah simbol baru menyala. Misteri ternyata jauh lebih besar dari dugaan.", "MISTERI MEMBESAR", "A new symbol lights up behind the escaping friends.")
        ]

    narration_texts = [x[0] for x in beats]
    narration = " ".join(narration_texts)
    return {
        "title": str(series.get("title", "Petualangan Stickman")) + f" — Episode {episode}",
        "description": f"Episode {episode} dari serial animasi kartun 2D MyuuAI.",
        "duration_seconds": 75,
        "beats": [
            {
                "duration_seconds": 75 / 8,
                "narration": n,
                "caption": cap,
                "image_prompt": visual + " cinematic colorful environment, expressive consistent 2D cartoon hoodie character design, large round face, clear silhouette.",
                "motion_direction": "Karakter bergerak, gestur jelas, kamera tracking mengikuti aksi."
            }
            for n, cap, visual in beats
        ],
        "narration": narration
    }


def generator_health_check() -> dict:
    """Report true local tools and the Neural TTS primary."""
    try:
        edge_tts = __import__("importlib.util").util.find_spec("edge_tts") is not None
    except (ImportError, ValueError):
        edge_tts = False
    status = {
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "ffprobe": bool(shutil.which("ffprobe")),
        "gemini_tts_key": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "edge_neural_tts": edge_tts,
        "local_cartoon_engine": True,
        "piper": bool(shutil.which("piper")),
        "espeak": bool(shutil.which("espeak-ng") or shutil.which("espeak")),
    }
    missing = [name for name in ("ffmpeg", "ffprobe") if not status[name]]
    if not status["gemini_tts_key"] and not status["edge_neural_tts"] and not status["piper"] and not status["espeak"]:
        missing.append("TTS (Gemini/Edge/Piper/eSpeak)")
    log("GENERATOR HEALTH: " + ", ".join(
        f"{name}={'OK' if value else 'MISSING'}" for name, value in status.items()
    ))
    if missing:
        raise RuntimeError("Generator tidak siap: " + ", ".join(missing))
    if not status["gemini_tts_key"] and not status["edge_neural_tts"]:
        log("HEALTH MONITOR: Gemini/Edge Neural TTS tidak siap; akan memakai fallback offline.")
    return status


def make_sound_effect_track(plan: dict, duration: float, output: Path) -> Path:
    """Create lightweight, royalty-free procedural SFX locally; no paid API."""
    sample_rate = 24000
    total = max(1, int(duration * sample_rate))
    samples = [0.0] * total
    # A very quiet original ambient bed keeps the last seconds from going silent.
    for n in range(total):
        t = n / sample_rate
        samples[n] = (math.sin(2 * math.pi * 73.4 * t) * 0.55
                      + math.sin(2 * math.pi * 110.1 * t) * 0.25) * 0.035
    rng = random.Random(9173)
    beats = plan.get("beats") or []
    weights = [max(1.0, float(b.get("duration_seconds") or 1)) for b in beats]
    weight_sum = sum(weights) or 1.0
    cursor = 0.0
    cues = 0
    for beat, weight in zip(beats, weights):
        text = " ".join(str(beat.get(k, "")) for k in ("caption", "narration", "image_prompt")).lower()
        if any(k in text for k in ("pukul", "tabrak", "pecah", "ledak", "jatuh", "terkejut", "kejutan")):
            kind, freq = "impact", 92.0
        elif any(k in text for k in ("pintu", "kereta", "toko", "gerbang", "terbuka", "terkunci")):
            kind, freq = "mechanical", 330.0
        elif any(k in text for k in ("lari", "berjalan", "langkah", "mengejar", "berlari")):
            kind, freq = "steps", 145.0
        elif any(k in text for k in ("hujan", "angin", "ombak", "laut", "badai")):
            kind, freq = "ambience", 520.0
        else:
            kind, freq = "transition", 660.0
        start = min(total - 1, int(cursor * sample_rate + max(0.12, weight * duration / weight_sum * 0.62) * sample_rate))
        length = min(int(0.32 * sample_rate), total - start)
        if length <= 0:
            cursor += duration * weight / weight_sum
            continue
        for n in range(length):
            t = n / sample_rate
            envelope = (1.0 - n / length) ** 2
            if kind == "impact":
                value = math.sin(2 * math.pi * freq * t) * envelope
                value += (rng.random() * 2 - 1) * envelope * 0.45
            elif kind == "mechanical":
                value = math.sin(2 * math.pi * freq * t) * envelope * 0.55
                value += math.sin(2 * math.pi * (freq * 1.51) * t) * envelope * 0.2
            elif kind == "steps":
                value = math.sin(2 * math.pi * freq * t) * envelope * 0.65
            elif kind == "ambience":
                value = (rng.random() * 2 - 1) * envelope * 0.35
            else:
                value = math.sin(2 * math.pi * (freq + 900 * t) * t) * envelope * 0.45
            samples[start + n] += value * 0.22
        cues += 1
        cursor += duration * weight / weight_sum
    with wave.open(output.as_posix(), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"".join(
            struct.pack("<h", max(-32767, min(32767, int(value * 32767))))
            for value in samples
        ))
    log(f"AUTO SOUND DIRECTOR: {cues} efek suara lokal dibuat tanpa API berbayar.")
    return output

def render_video(plan: dict, trend: str, image_credits: list[str], workdir: Path) -> Path:
    beats = plan.get("beats") or []
    if len(beats) != 8:
        raise RuntimeError(f"Storyboard harus memiliki 8 adegan; ditemukan {len(beats)}.")
    voice = synthesize_voice(plan["narration"], workdir)
    voice_duration = probe_duration(voice)
    if voice_duration > 60.0:
        raise RuntimeError(
            f"Narasi {voice_duration:.1f} detik melewati batas Shorts 60 detik. "
            "Storyboard ditolak agar kalimat akhir tidak terpotong."
        )
    # Eight AI clips are allocated to a strict 45–60 second episode.
    total_duration = min(60.0, max(45.0, voice_duration))
    weights = [max(1.0, float(b.get("duration_seconds") or 1)) for b in beats]
    weight_sum = sum(weights)
    durations = [total_duration * w / weight_sum for w in weights]
    durations[-1] += total_duration - sum(durations)

    captions = workdir / "captions.ass"
    metadata_path = workdir / "narration-edge.jsonl"
    make_ass(plan, durations, captions, metadata_path=metadata_path)
    sfx_track = make_sound_effect_track(plan, total_duration, workdir / "sound-effects.wav")

    # Fully local scene-by-scene 2D cut-out/vector cartoon renderer.
    # No Agnes, external video API, or paid media endpoint is called.
    from cartoon_engine import render_cartoon_video
    base_video = workdir / "myuuai-local-cartoon.mp4"
    render_cartoon_video(beats, durations, base_video, plan=plan)
    animation_provider = "MyuuAI Local 2D Cartoon Engine (Pillow + FFmpeg; no video API)"
    (workdir / "animation-provider.txt").write_text(animation_provider, encoding="utf-8")

    output = workdir / "myuuai-autopilot.mp4"
    command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", base_video.as_posix(),
               "-i", voice.as_posix(), "-i", sfx_track.as_posix()]
    filters = [
        f"[0:v]fps={FPS},ass={captions.as_posix()},scale=1080:1920:flags=lanczos,format=yuv420p[vout]",
        "[1:a]volume=1.0[voice]",
        "[2:a]volume=0.22[sfx]",
        "[voice][sfx]amix=inputs=2:duration=longest:dropout_transition=2[a0];"
        "[a0]loudnorm=I=-16:TP=-1.5:LRA=11[aout]",
    ]
    command += [
        "-filter_complex", ";".join(filters), "-map", "[vout]", "-map", "[aout]",
        "-t", f"{total_duration:.3f}", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "24", "-r", str(FPS), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
        "-movflags", "+faststart", output.as_posix(),
    ]
    log("FINAL RENDER: animasi frame bergerak + Neural TTS + subtitle word-timed + audio mix...")
    subprocess.run(command, check=True, timeout=1200)
    if output.stat().st_size > 60_000_000:
        raise RuntimeError("File hasil lebih dari 60 MB; upload dibatalkan agar tidak melewati batas Worker.")
    return output


def main() -> None:
    if not WORKER.startswith("https://"):
        raise RuntimeError("MYUUAI_WORKER_URL harus berupa URL HTTPS.")
    if not TOKEN:
        raise RuntimeError("Secret GitHub MYUUAI_ACCESS_TOKEN belum diisi.")
    log("Memeriksa generator gratis dan fallback lokal...")
    generator_health_check()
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

    # Original story selection is deliberately independent of trend feeds.
    trend = "MYUUAI ORIGINAL STORY UNIVERSE"
    source = "Cerita orisinal MyuuAI • tanpa tren"
    headlines = []
    day = datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()
    previous = next((j for j in (settings_data.get("recent_jobs") or [])
                     if j.get("status") == "complete" and j.get("result")), None)
    previous_result = previous.get("result") if previous else {}
    if isinstance(previous_result, str):
        try: previous_result = json.loads(previous_result)
        except Exception: previous_result = {}
    series = previous_result.get("series_state") if isinstance(previous_result, dict) else None
    if not isinstance(series, dict) or int(series.get("episode",0)) >= int(series.get("max_episodes",10)):
        seed = random.choice(STORY_UNIVERSE)
        series = {
            "series_id": "series-" + day + "-" + str(random.randint(1000, 9999)),
            "universe": "MyuuAI Original Story Universe",
            "plot_key": seed["key"],
            "genre": seed["genre"],
            "title": seed["title"],
            "premise": seed["premise"],
            "character_bible": "Raka: tokoh utama kartun 2D dengan kepala putih bulat sangat besar, rambut hitam pendek bergerigi dengan poni tidak rata, mata oval hitam besar dengan highlight putih, alis dan mulut kecil yang sangat ekspresif; memakai hoodie hitam dengan tali hoodie dan kantong depan, celana panjang gelap dan sepatu hitam bulat; berani tetapi ceroboh. Biru: sahabat dengan kepala putih bulat besar, rambut hitam bergerigi, mata oval besar dan hoodie biru dengan kantong depan, celana gelap dan sepatu; cerdas dan humoris. Merah: rival dengan kepala putih bulat besar, rambut hitam bergerigi, mata ekspresif dan hoodie merah marun, celana gelap dan sepatu; menyimpan alasan pribadi. Semua memiliki outline hitam tebal bersih, bentuk seperti kartun 2D cut-out yang rapi, warna flat dengan sedikit shading; ukuran kepala, bentuk rambut, mata, hoodie, pakaian, warna dan proporsi harus identik pada semua adegan dan episode.",
            "episode": 0, "max_episodes": 10, "recap": "Episode pertama; cerita baru dimulai."
        }
    # Migrate the existing series bible from line-only stick figures to the
    # illustrated cartoon proportions used by the new reference-led renderer.
    if "stickman" in str(series.get("character_bible", "")).lower():
        series["character_bible"] = (
            "Raka: tokoh utama kartun 2D dengan kepala putih bulat sangat besar, rambut hitam pendek "
            "bergerigi dengan poni tidak rata, mata oval hitam besar dengan highlight putih, alis "
            "dan mulut kecil ekspresif; memakai hoodie hitam dengan tali dan kantong depan, celana "
            "gelap dan sepatu hitam bulat; berani tetapi ceroboh. Biru: sahabat berkepala putih "
            "bulat besar, rambut hitam bergerigi, mata oval besar, hoodie biru berkantong, celana "
            "gelap dan sepatu; cerdas dan humoris. Merah: rival berkepala putih bulat besar, rambut "
            "hitam bergerigi, mata ekspresif, hoodie merah marun, celana gelap dan sepatu. Semua "
            "memiliki outline hitam tebal bersih, gaya kartun 2D cut-out yang rapi, warna flat "
            "dengan sedikit shading; ukuran kepala, rambut, mata, hoodie, pakaian dan proporsi "
            "harus identik di semua adegan dan episode."
        )
    episode = int(series.get("episode",0)) + 1
    brief = (
        "Serial cerita animasi kartun 2D vertikal. Judul: " + str(series["title"]) +
        ". Genre: " + str(series.get("genre", "Petualangan")) +
        ". Premis: " + str(series["premise"]) + ". Karakter: " + str(series["character_bible"]) +
        ". Gaya visual wajib mengikuti kartun horror-story 2D dari referensi: kepala putih berbentuk bulat besar, rambut hitam pendek bergerigi/berponi, mata oval hitam besar dengan titik highlight, alis dan mulut mungil yang ekspresif; tubuh ringkas memakai hoodie hitam dengan tali dan kantong, celana gelap, tangan pucat, sepatu hitam; outline hitam tebal dan bersih, warna flat, shading lembut dan lighting sinematik. Background kamar malam harus punya dinding ungu gelap, jendela besar dengan bingkai kayu, tirai merah marun, bulan dan gedung bercahaya, jam dinding, tempat tidur, meja samping dan lampu hangat. Pertahankan layout kamar bila adegan berlangsung di lokasi yang sama. Variasikan ukuran shot, posisi karakter, ekspresi wajah, pose dan sudut kamera. Jangan gunakan manusia fotorealistik, 3D, infografis, emoji atau stickman garis kosong. Pertahankan desain wajah, rambut, pakaian, warna dan proporsi karakter di semua adegan." +
        ". Buat episode " + str(episode) + " dari " + str(series["max_episodes"]) +
        ". Ringkasan episode lalu: " + str(series.get("recap","Awal cerita")) +
        ". Lanjutkan tepat dari kejadian sebelumnya, jangan reset cerita. Buat tepat 8 adegan yang jika digabung berdurasi 45–60 detik; narasi Bahasa Indonesia sekitar 85–110 kata. Setiap adegan wajib memiliki image_prompt yang menjelaskan lokasi, background, karakter, properti, ekspresi dan komposisi kamera secara spesifik, serta motion_direction yang menjelaskan gerak tubuh, wajah, benda dan kamera dalam bahasa Inggris yang jelas untuk model video. Variasikan wide shot, medium shot, close-up, over-the-shoulder, reveal dan camera push-in sesuai cerita. Hook muncul pada 0–3 detik, konflik berkembang, lalu cliffhanger. Episode terakhir wajib menutup semua konflik dan tamat. Tidak ada teks atau subtitle di dalam gambar karena subtitle ditambahkan terpisah."
    )
    clean_trend = str(series["title"]) + " — Episode " + str(episode)
    claim = api("POST", "/api/autopilot/claim", json_body={"day": day, "topic": clean_trend, "source": source})
    if not claim.get("claimed"):
        log("Tidak membuat video: " + str(claim.get("reason", "run hari ini sudah diproses")))
        return
    job_id = claim["id"]
    try:
        log("Memilih topik: " + clean_trend + " • sumber: " + source)
        try:
            plan_data = api("POST", "/api/vox/plan", json_body={
                "topic": brief,
                "duration_seconds": 58,
                "language": "Bahasa Indonesia",
                "visual_style": "Reference-matched 2D horror cartoon short: oversized round pale face, short messy jagged black hair, huge oval expressive black eyes, small clear mouth, black hoodie with front pouch and strings, slim dark trousers, rounded shoes, thick clean outlines, flat colors and soft shading; detailed dark purple bedroom with wood-framed night window, maroon curtains, moon, glowing city, wall clock, bed and warm bedside lamp; stable room layout, varied camera framing, emotional character acting, no photorealism, no 3D, no text in artwork",
                "model": "llama-small",
            })
            plan = plan_data.get("plan")
            if not plan or len(plan.get("beats", [])) != 8 or not plan.get("narration") or not 80 <= len(str(plan.get("narration")).split()) <= 125:
                raise RuntimeError("AI belum menghasilkan storyboard yang lengkap.")
            log("AI storyboard aktif; skill: " + ", ".join(x.get("name", "") for x in plan_data.get("selected_skills", [])))
        except Exception as exc:
            log("AI cerita gagal; memakai storyboard kartun offline: " + str(exc)[:180])
            plan = fallback_story_plan(series, episode)
        plan["character_bible"] = str(series.get("character_bible") or "")
        plan["series_title"] = str(series.get("title") or "")
        plan["episode_number"] = episode
        # Execute only MCP tools explicitly approved for Autopilot. Gemini TTS remains native in synthesize_voice().
        try:
            plugin_workflow = api("POST", "/api/plugins/workflow", json_body={
                "mode": "auto",
                "brief": brief + "\\n\\nSTORYBOARD: " + json.dumps(plan, ensure_ascii=False)[:10000],
                "selected_skill_ids": plan_data.get("selected_skill_ids", []) if "plan_data" in locals() else [],
            }, timeout=180)
            ran_tools = plugin_workflow.get("executed") or []
            skipped_tools = plugin_workflow.get("skipped") or []
            log("MCP AUTO: " + (", ".join(x.get("tool_name", "") for x in ran_tools) if ran_tools else "tidak ada tool Auto yang diizinkan/terpilih") + ".")
            if ran_tools:
                log("MCP AUTO output ringkas: " + json.dumps([{ "plugin": x.get("plugin"), "tool": x.get("tool_name"), "result": x.get("result") } for x in ran_tools], ensure_ascii=False)[:2500])
            if skipped_tools:
                log("MCP AUTO skipped: " + "; ".join(x.get("tool_name", "") + " (" + x.get("reason", "") + ")" for x in skipped_tools)[:700])
        except Exception as plugin_error:
            log("MCP AUTO tidak tersedia; lanjut dengan provider native: " + str(plugin_error)[:220])

        credits = []
        with tempfile.TemporaryDirectory(prefix="myuuai-") as temp:
            workdir = Path(temp)
            video = render_video(plan, clean_trend, credits, workdir)
            # Preserve the rendered file even when QC rejects it, so the failed result can be inspected.
            artifact_dir = ROOT / "artifacts"
            artifact_dir.mkdir(parents=True, exist_ok=True)
            artifact_path = artifact_dir / f"myuuai-short-{day}.mp4"
            shutil.copy2(video, artifact_path)
            log("Salinan video disimpan sebagai artifact: " + artifact_path.name)
            quality_report = inspect_video(video)
            if quality_report["status"] != "passed":
                raise RuntimeError("Quality Inspector menolak video: " + "; ".join(quality_report["errors"]))
            log("QUALITY INSPECTOR PASS: " + str(quality_report["duration_seconds"]) + " detik, audio/video valid, 1080x1920.")
            title = safe_text(plan.get("title") or f"Kenapa {clean_trend} menarik?", 92)
            if "#Shorts" not in title:
                title = title[:83].rstrip() + " #Shorts"
            description = safe_text(plan.get("description") or "", 800)
            description += (
                "\n\nVideo dibuat otomatis oleh MyuuAI menggunakan ilustrasi adegan AI, animasi video AI 2D, "
                "Neural TTS, subtitle sinkron, audio mix, dan FFmpeg."
            )
            description += f"\n\nCerita orisinal: {clean_trend} ({source})."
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
            # Archive a verified YouTube upload in R2 when the optional bucket is connected.
            if uploaded.get("id") and (services.get("r2_media") or False):
                try:
                    with video.open("rb") as archive_handle:
                        archived = api(
                            "POST", "/api/storage/archive",
                            data={"video_id": str(uploaded["id"]), "date": day},
                            files={"video": (video.name, archive_handle, "video/mp4")},
                            timeout=600,
                        )
                    log("R2 archive: " + str(archived.get("key") or "video tersimpan"))
                except Exception as archive_error:
                    log("PERINGATAN: upload YouTube berhasil, tetapi arsip R2 gagal: " + str(archive_error)[:180])
            else:
                log("R2 belum terhubung; video tetap aman di YouTube, arsip cloud dilewati.")

            result = {
                "video_id": uploaded.get("id"),
                "url": uploaded.get("url"),
                "title": title,
                "topic": clean_trend,
                "privacy_status": privacy,
                "duration_seconds": round(probe_duration(video), 2),
                "quality_report": quality_report,
                "workflow": "GitHub Actions + MyuuAI local 2D cartoon renderer + Indonesian Neural TTS/fallback + synchronized subtitles + sound mix + FFmpeg + Cloudflare Workers AI",
                "animation_provider": (workdir / "animation-provider.txt").read_text(encoding="utf-8"),
                "tts_provider": (workdir / "tts-provider.txt").read_text(encoding="utf-8") if (workdir / "tts-provider.txt").exists() else "unknown",
                "series_state": {
                    **series,
                    "episode": episode,
                    "recap": safe_text(plan.get("description") or plan.get("title") or "Episode " + str(episode), 650),
                    "last_episode_title": title,
                    "finished": episode >= int(series.get("max_episodes",10))
                }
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
