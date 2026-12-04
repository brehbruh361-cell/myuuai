"""Deterministic frame-by-frame 2D stickman animation renderer for MyuuAI.

This is a real animated frame sequence (moving limbs, characters, particles and
background motion), not a still-image slideshow with a zoom filter.
"""
from __future__ import annotations

import math
import re
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 720, 1280
FPS = 12
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def _theme(text: str) -> str:
    value = text.lower()
    if any(x in value for x in ("stasiun", "kereta", "train", "platform")):
        return "station"
    if any(x in value for x in ("bayangan", "shadow", "menara jam", "clock tower")):
        return "shadow"
    if any(x in value for x in ("toko", "paket", "kasir", "shop", "store")):
        return "shop"
    if any(x in value for x in ("balapan", "lomba", "kendaraan", "langit", "race", "floating island")):
        return "sky"
    if any(x in value for x in ("pulau", "pantai", "kompas", "laut", "island", "beach")):
        return "island"
    return "city"


def _scene_text(beat: dict) -> str:
    return " ".join(str(beat.get(k, "")) for k in ("caption", "narration", "image_prompt", "motion_direction"))


@lru_cache(maxsize=30)
def _background(theme: str, index: int) -> Image.Image:
    palettes = {
        "station": ((8, 17, 35), (33, 54, 77), (93, 190, 220)),
        "shadow": ((16, 14, 39), (53, 38, 76), (178, 137, 255)),
        "shop": ((27, 14, 32), (81, 40, 49), (255, 184, 112)),
        "sky": ((14, 33, 65), (54, 102, 139), (255, 212, 136)),
        "island": ((8, 42, 64), (19, 102, 126), (117, 225, 217)),
        "city": ((12, 20, 43), (37, 56, 88), (111, 184, 255)),
    }
    top, bottom, accent = palettes[theme]
    bg = Image.new("RGB", (WIDTH, HEIGHT))
    px = bg.load()
    for y in range(HEIGHT):
        t = y / max(1, HEIGHT - 1)
        color = tuple(int(top[c] * (1 - t) + bottom[c] * t) for c in range(3))
        for x in range(WIDTH):
            px[x, y] = color
    d = ImageDraw.Draw(bg, "RGBA")
    # Atmospheric glow and distant stars.
    d.ellipse((390, 180, 800, 590), fill=(*accent, 22))
    for n in range(34):
        x = (n * 137 + index * 43) % WIDTH
        y = 130 + (n * 83 + index * 29) % 580
        r = 2 + n % 3
        d.ellipse((x-r, y-r, x+r, y+r), fill=(235, 246, 255, 110))
    # Deep environment silhouettes; each story location has its own set.
    if theme in ("city", "shadow", "shop"):
        horizon = 900
        for n in range(8):
            x = n * 102 - 15
            h = 170 + (n * 71 + index * 31) % 260
            col = (13, 21, 40, 235) if n % 2 else (20, 29, 52, 235)
            d.rounded_rectangle((x, horizon-h, x+82, horizon+80), radius=8, fill=col)
            for wy in range(horizon-h+25, horizon-5, 42):
                for wx in (x+18, x+48):
                    d.rounded_rectangle((wx, wy, wx+10, wy+17), radius=3, fill=(*accent, 105))
        if theme == "shop":
            d.rounded_rectangle((125, 440, 595, 850), radius=28,
                                 fill=(33, 26, 38, 220), outline=(*accent, 180), width=7)
            d.rectangle((125, 505, 595, 580), fill=(120, 47, 48, 230))
            for x in (180, 285, 390, 495):
                d.rounded_rectangle((x, 625, x+64, 760), radius=12,
                                    fill=(97, 66, 62, 230), outline=(248, 204, 148, 180), width=3)
    elif theme == "station":
        d.rounded_rectangle((72, 460, 648, 875), radius=28,
                            fill=(17, 32, 53, 235), outline=(135, 189, 220, 190), width=6)
        for x in (125, 260, 395, 530):
            d.rounded_rectangle((x, 515, x+82, 700), radius=12,
                                fill=(67, 129, 163, 160), outline=(197, 225, 243, 180), width=4)
        d.rectangle((0, 930, WIDTH, HEIGHT), fill=(39, 47, 62, 255))
        d.line((0, 1090, WIDTH, 1090), fill=(214, 183, 120, 220), width=7)
        d.line((0, 1160, WIDTH, 1160), fill=(167, 183, 204, 190), width=5)
    elif theme == "sky":
        # Floating islands, moving clouds and a bright distant horizon.
        for x, y, w in ((90, 520, 190), (440, 445, 230), (255, 700, 150)):
            d.ellipse((x, y, x+w, y+62), fill=(233, 242, 252, 205))
            d.ellipse((x+28, y-38, x+w-22, y+46), fill=(240, 247, 255, 225))
        d.polygon([(0, 960), (145, 825), (280, 920), (430, 800), (720, 940),
                   (720, 1280), (0, 1280)], fill=(32, 81, 83, 255))
        d.polygon([(130, 920), (200, 840), (275, 920)], fill=(55, 124, 104, 255))
    elif theme == "island":
        d.rectangle((0, 970, WIDTH, HEIGHT), fill=(15, 97, 128, 255))
        for y in (1015, 1085, 1155):
            d.arc((40, y-30, 690, y+55), 0, 180, fill=(125, 226, 232, 180), width=6)
        d.polygon([(0, 920), (160, 810), (320, 900), (470, 780), (720, 900),
                   (720, 1015), (0, 1015)], fill=(162, 139, 95, 255))
        d.rectangle((290, 625, 430, 880), fill=(37, 43, 56, 255),
                    outline=(255, 215, 137, 235), width=8)
        d.arc((317, 660, 403, 840), 180, 360, fill=(255, 215, 137, 230), width=6)
    # Foreground plane gives the characters a grounded contact shadow.
    d.rectangle((0, 1110, WIDTH, HEIGHT), fill=(6, 12, 27, 70))
    return bg


def _action(text: str) -> str:
    value = text.lower()
    if any(x in value for x in ("melompat", "terbang", "loncat", "jump", "jatuh")):
        return "jump"
    if any(x in value for x in ("berlari", "lari", "mengejar", "balapan", "run", "kejar")):
        return "run"
    if any(x in value for x in ("terkejut", "kaget", "shock", "muncul tiba-tiba", "misterius")):
        return "shock"
    if any(x in value for x in ("menunjuk", "menunjuk", "point", "isyarat")):
        return "point"
    if any(x in value for x in ("melambaikan", "melambai", "wave")):
        return "wave"
    if any(x in value for x in ("membuka", "meraih", "mengambil", "menarik", "reach")):
        return "reach"
    if any(x in value for x in ("berbicara", "berkata", "menjawab", "dialog", "bicara")):
        return "talk"
    return "walk"


def _line(d: ImageDraw.ImageDraw, pts: list[tuple[float, float]], fill, width: int):
    d.line([(int(x), int(y)) for x, y in pts], fill=fill, width=width, joint="curve")


def _draw_stickman(d: ImageDraw.ImageDraw, x: float, floor: float, scale: float,
                   accent: tuple[int, int, int], phase: float, progress: float,
                   action: str, facing: int = 1, emotion: str = "normal"):
    s = scale
    running = action in ("run", "walk")
    stride = math.sin(phase) if running else math.sin(progress * math.pi * 2) * 0.15
    jump = math.sin(progress * math.pi) * (92 if action == "jump" else 0)
    bob = math.sin(phase * 2) * (9 if running else 3)
    cx = x + (progress - .5) * 120 * facing if action in ("run", "reach") else x
    cy = floor - 335 * s + bob - jump
    ink = (13, 17, 28, 255)
    line = (*accent, 255)
    sw = max(5, int(10 * s))
    head = 42 * s
    # Soft shadow and faint color aura.
    d.ellipse((cx-70*s, floor-13*s, cx+70*s, floor+8*s), fill=(0, 0, 0, 85))
    d.ellipse((cx-62*s, cy-head-15*s, cx+62*s, cy+head+15*s), fill=(*accent, 26))
    # Head, face and neck.
    d.ellipse((cx-head, cy-head, cx+head, cy+head), fill=(247, 247, 242, 255), outline=ink, width=sw)
    eye_y = cy - 5*s
    d.ellipse((cx-16*s, eye_y-4*s, cx-8*s, eye_y+5*s), fill=ink)
    d.ellipse((cx+8*s, eye_y-4*s, cx+16*s, eye_y+5*s), fill=ink)
    if emotion == "shock" or action == "shock":
        d.ellipse((cx-7*s, cy+12*s, cx+7*s, cy+29*s), outline=ink, width=max(2, sw//2))
    elif emotion == "sad":
        d.arc((cx-16*s, cy+7*s, cx+16*s, cy+30*s), 200, 340, fill=ink, width=max(2, sw//2))
    else:
        d.arc((cx-16*s, cy+1*s, cx+16*s, cy+26*s), 15, 165, fill=ink, width=max(2, sw//2))
    shoulder = (cx, cy + 55*s)
    hip = (cx, cy + 215*s)
    _line(d, [(cx, cy+head), shoulder, hip], ink, sw+3)
    _line(d, [(cx, cy+head), shoulder, hip], line, max(3, sw-2))
    # Accent chest band keeps Raka/Biru/Merah visually identifiable.
    d.line((cx-20*s, cy+120*s, cx+20*s, cy+120*s), fill=line, width=max(4, int(7*s)))
    # Arms change pose continuously instead of staying in one still pose.
    swing = stride * 58*s
    if action == "run":
        elbows = [(cx-58*s, cy+100*s+swing), (cx+58*s, cy+100*s-swing)]
        hands = [(cx-95*s, cy+75*s+swing*1.25), (cx+95*s, cy+75*s-swing*1.25)]
    elif action == "jump":
        elbows = [(cx-74*s, cy+18*s), (cx+74*s, cy+18*s)]
        hands = [(cx-112*s, cy-45*s), (cx+112*s, cy-45*s)]
    elif action == "shock":
        elbows = [(cx-84*s, cy+35*s), (cx+84*s, cy+35*s)]
        hands = [(cx-120*s, cy-5*s), (cx+120*s, cy-5*s)]
    elif action == "point":
        elbows = [(cx-54*s, cy+130*s), (cx+80*s, cy+24*s)]
        hands = [(cx-73*s, cy+155*s), (cx+128*s, cy-36*s)]
    elif action == "wave":
        elbows = [(cx-63*s, cy+112*s), (cx+58*s, cy+14*s)]
        hands = [(cx-79*s, cy+145*s), (cx+67*s+math.sin(phase*2)*18*s, cy-65*s)]
    elif action == "reach":
        elbows = [(cx-78*s, cy+78*s), (cx+78*s, cy+78*s)]
        hands = [(cx-122*s, cy+62*s), (cx+122*s, cy+62*s)]
    else:
        gesture = math.sin(phase*1.7) * 24*s
        elbows = [(cx-70*s, cy+112*s-gesture), (cx+70*s, cy+112*s+gesture)]
        hands = [(cx-88*s, cy+142*s-gesture), (cx+88*s, cy+142*s+gesture)]
    for side in range(2):
        start = (cx + (-1 if side == 0 else 1)*6*s, cy+74*s)
        _line(d, [start, elbows[side], hands[side]], ink, sw+3)
        _line(d, [start, elbows[side], hands[side]], line, max(3, sw-2))
        hx, hy = hands[side]
        d.ellipse((hx-7*s, hy-7*s, hx+7*s, hy+7*s), fill=line, outline=ink, width=max(2, sw//3))
    # Bent legs and foot movement. The feet visibly cycle with the action.
    if action == "jump":
        knees = [(cx-40*s, hip[1]+40*s), (cx+40*s, hip[1]+40*s)]
        feet = [(cx-72*s, floor-38*s), (cx+75*s, floor-38*s)]
    elif running:
        knees = [(cx-42*s+stride*42*s, hip[1]+72*s),
                 (cx+42*s-stride*42*s, hip[1]+72*s)]
        feet = [(cx-70*s+stride*90*s, floor-7*s),
                (cx+70*s-stride*90*s, floor-7*s)]
    else:
        knees = [(cx-38*s, hip[1]+75*s), (cx+38*s, hip[1]+75*s)]
        feet = [(cx-48*s+math.sin(phase)*8*s, floor-7*s),
                (cx+48*s-math.sin(phase)*8*s, floor-7*s)]
    for side in range(2):
        hip_pt = (cx + (-1 if side == 0 else 1)*13*s, hip[1])
        _line(d, [hip_pt, knees[side], feet[side]], ink, sw+3)
        _line(d, [hip_pt, knees[side], feet[side]], line, max(3, sw-2))
        fx, fy = feet[side]
        d.line((fx-14*s, fy, fx+21*s, fy), fill=ink, width=max(5, int(12*s)))


def render_keyframe(beat: dict, index: int, progress: float = 0.0) -> Image.Image:
    """Create a clean 9:16 visual frame for the AI video provider or QC."""
    text = _scene_text(beat)
    theme = _theme(text)
    bg = _background(theme, index).copy()  # Cache expensive gradients; draw fresh moving layers per frame.
    d = ImageDraw.Draw(bg, "RGBA")
    action = _action(text)
    # Background clouds/particles shift with time, giving visible independent motion.
    for n in range(6):
        x = (n * 153 + int(progress * 160) + index * 37) % (WIDTH + 150) - 75
        y = 340 + (n % 3) * 105
        d.ellipse((x, y, x+95, y+27), fill=(235, 245, 255, 30))
    phase = progress * math.pi * 4
    _draw_stickman(d, 245, 1085, 1.06, (246, 247, 250), phase, progress,
                   action, 1, "shock" if action == "shock" else "normal")
    _draw_stickman(d, 500, 1085, .82, (91, 178, 255), phase + math.pi/2, progress,
                   "talk" if action in ("walk", "talk") else "walk", -1)
    if re.search(r"merah|rival", text, re.I):
        _draw_stickman(d, 600, 1085, .72, (255, 104, 128), phase + 1.3, progress,
                       "point" if action == "shock" else "walk", -1)
    # Motion streaks on fast action beats.
    if action in ("run", "jump"):
        for n in range(7):
            x = (n*103 + int(progress*300) + 30) % WIDTH
            y = 700 + (n*61 % 300)
            d.line((x, y, x-58, y+8), fill=(220, 240, 255, 95), width=4)
    # No embedded captions/titles: subtitle renderer owns all text and safe areas.
    return bg


def render_animation_video(beats: list[dict], durations: list[float], output: Path) -> Path:
    """Render animated frames through FFmpeg using raw RGB frames on stdin."""
    if not beats or len(beats) != len(durations):
        raise ValueError("Daftar beat dan durasi animasi tidak cocok.")
    command = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size",
        f"{WIDTH}x{HEIGHT}", "-framerate", str(FPS), "-i", "pipe:0",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", output.as_posix(),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                               stderr=subprocess.PIPE)
    try:
        assert process.stdin is not None
        total_frames = 0
        for index, (beat, duration) in enumerate(zip(beats, durations)):
            frame_count = max(12, int(round(float(duration) * FPS)))
            for frame in range(frame_count):
                progress = frame / max(1, frame_count - 1)
                image = render_keyframe(beat, index, progress)
                process.stdin.write(image.tobytes())
                total_frames += 1
            print(f"[MyuuAI] ANIMASI: adegan {index+1}/{len(beats)} selesai ({frame_count} frame).", flush=True)
        process.stdin.close()
        error = process.stderr.read().decode("utf-8", "replace") if process.stderr else ""
        code = process.wait(timeout=900)
        if code != 0:
            raise RuntimeError("FFmpeg animasi gagal: " + error[-1200:])
        if total_frames < len(beats) * 12 or not output.exists() or output.stat().st_size < 10000:
            raise RuntimeError("Frame animasi tidak lengkap atau video terlalu kecil.")
        return output
    except Exception:
        try:
            if process.stdin and not process.stdin.closed:
                process.stdin.close()
        except Exception:
            pass
        process.kill()
        process.wait()
        raise
