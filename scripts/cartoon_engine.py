"""MyuuAI's local 2D cartoon story renderer.
A reference-matched illustrated bedroom/cartoon look, with pose-based acting,
stable scene layouts and frame-by-frame motion. No image/video API is used.
"""
from __future__ import annotations
import math, os, random, subprocess
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H = 720, 1280
FPS = int(os.getenv("MYUUAI_TEST_RENDER_FPS", "30"))
INK = (13, 11, 20, 255)
FACE = (249, 248, 242, 255)
PURPLE_WALL = (39, 30, 62, 255)
FLOOR = (43, 31, 49, 255)
MAROON = (96, 24, 54, 255)
GOLD = (236, 185, 111, 255)
_FONT = None

def _font(size=20):
    global _FONT
    if _FONT is None:
        try:
            _FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)
        except OSError:
            _FONT = ImageFont.load_default()
    try:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)
    except OSError:
        return ImageFont.load_default()

def _text(beat):
    return " ".join(str(beat.get(k, "")) for k in
                    ("caption", "narration", "image_prompt", "motion_direction")).lower()

def _theme(text):
    rules = [
        ("bedroom", ("kamar", "jendela", "tidur", "hp", "ponsel", "bedroom", "window", "phone", "rumah", "kasur")),
        ("station", ("stasiun", "kereta", "peron", "gerbong", "station", "train")),
        ("shop", ("toko", "kasir", "paket", "rak", "shop", "store")),
        ("island", ("pantai", "pulau", "laut", "pasir", "island", "beach", "ocean")),
        ("tower", ("menara", "jam besar", "clock tower", "tower")),
        ("street", ("jalan raya", "jalanan", "trotoar", "perempatan", "street", "road", "sidewalk")),
    ]
    for theme, words in rules:
        if any(word in text for word in words):
            return theme
    if any(word in text for word in ("malam", "gelap", "bayangan", "sosok", "hantu", "lorong")):
        return "bedroom"
    return "street"

def _scene_theme(plan, index, current_text):
    """Keep a location consistent through consecutive beats unless the story moves."""
    theme=_theme(current_text)
    if theme!="street":
        return theme
    beats=(plan or {}).get("beats") or []
    for previous in reversed(beats[:index]):
        previous_theme=_theme(_text(previous))
        if previous_theme!="street":
            return previous_theme
    return theme


def _action(text, index):
    # Specific compound actions are checked before their simpler components.
    if any(x in text for x in ("duduk sambil bermain hp", "duduk bermain hp", "duduk main hp", "sitting and using phone", "sitting while using phone")):
        return "phone_sit"
    if any(x in text for x in ("mundur ketakutan", "mundur perlahan", "steps backwards", "backs away", "backing away")):
        return "back_away"
    if any(x in text for x in ("menemukan sosok", "menemukan makhluk", "sosok tepat di belakang", "creature behind", "figure behind")):
        return "fear"
    if any(x in text for x in ("lampu berkedip", "sosok menghilang", "shadow vanishes", "figure disappears")):
        return "fear"
    if any(x in text for x in ("menunjuk ke kamera", "menunjuk kamera", "points at camera", "pointing at camera")):
        return "point_camera"
    groups = [
        ("phone_sit", ("bermain hp sendirian", "bermain hp", "main hp", "memegang hp", "melihat hp", "membaca hp", "membaca pesan di hp", "ponsel", "handphone", "phone", "smartphone", "reading phone")),
        ("fear", ("ketakutan", "ketakutan", "terkejut", "kaget", "shock", "startled", "menjerit", "scream")),
        ("look_window", ("menoleh ke jendela", "melihat ke jendela", "menatap jendela", "mengintip", "look at the window", "turns to the window")),
        ("point", ("menunjuk", "pointing", "points", "gesture toward")),
        ("reach", ("meraih", "mengambil", "membuka", "menarik", "reach", "grabs", "opens")),
        ("run", ("berlari", "lari", "mengejar", "run", "running", "chase")),
        ("walk", ("berjalan", "mendekat", "melangkah", "walk", "approach")),
        ("sit", ("duduk", "bersandar", "duduk di", "sit", "sitting", "sits on")),
        ("turn", ("berbalik", "berputar", "turns around", "turn around")),
        ("look", ("melihat", "menoleh", "memeriksa", "looks", "turns")),
    ]
    for action, words in groups:
        if any(word in text for word in words):
            return action
    return ("idle", "look_window", "walk", "fear", "reach", "point", "run", "idle")[index % 8]

def _line(draw, points, fill, width):
    draw.line([(int(x), int(y)) for x, y in points], fill=fill, width=max(1, int(width)), joint="curve")

def _outlined_line(draw, points, fill, width):
    _line(draw, points, INK, width + 7)
    _line(draw, points, fill, width)

def _gradient(top, bottom):
    im = Image.new("RGB", (W, H))
    pix = im.load()
    for y in range(H):
        q = y / (H - 1)
        col = tuple(int(top[c] * (1-q) + bottom[c] * q) for c in range(3))
        for x in range(W):
            pix[x, y] = col
    return im

def _draw_clock(d, cx, cy, r=34):
    d.ellipse((cx-r, cy-r, cx+r, cy+r), fill=(220, 218, 205, 255), outline=(22, 18, 32, 255), width=7)
    d.ellipse((cx-r+7, cy-r+7, cx+r-7, cy+r-7), outline=(119, 107, 112, 255), width=2)
    for n in range(12):
        ang = n * math.pi / 6
        x1, y1 = cx + math.sin(ang)*r*.72, cy - math.cos(ang)*r*.72
        x2, y2 = cx + math.sin(ang)*r*.84, cy - math.cos(ang)*r*.84
        _line(d, [(x1,y1),(x2,y2)], (56, 48, 57, 255), 3)
    _line(d, [(cx,cy),(cx-5,cy-15)], (28,24,37,255), 4)
    _line(d, [(cx,cy),(cx+15,cy+5)], (28,24,37,255), 3)

def _draw_bedroom(seed=0):
    # Reusable, stable room layout: same window, red curtains, clock, bed and lamp.
    im = _gradient((30, 24, 54), (60, 39, 60))
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle((0, 0, W, 955), fill=(42, 32, 64, 255))
    # Purple wall panels and baseboards.
    for x in range(18, W, 118):
        d.line((x, 0, x, 950), fill=(93, 68, 101, 65), width=3)
        d.line((x+5, 0, x+5, 950), fill=(17, 15, 35, 38), width=2)
    d.rectangle((0, 936, W, 966), fill=(26, 20, 39, 255))
    d.line((0, 940, W, 940), fill=(130, 87, 103, 190), width=5)
    # Night sky in the window.
    d.rounded_rectangle((332, 255, 666, 790), radius=8, fill=(8, 13, 34, 255), outline=(18, 14, 27, 255), width=19)
    d.rectangle((350, 275, 648, 771), fill=(7, 14, 37, 255))
    # Distant illuminated city skyline.
    rng = random.Random(2026 + seed)
    for n in range(19):
        x = 351 + n*16
        bh = rng.randint(55, 215)
        d.rectangle((x, 758-bh, x+13, 758), fill=(19, 27, 53, 255))
        for yy in range(758-bh+16, 750, 28):
            if rng.random() > .32:
                d.rectangle((x+4, yy, x+7, yy+8), fill=(255, 203, 125, rng.randint(80,190)))
    # Moon and sparse stars.
    d.ellipse((516, 335, 594, 413), fill=(232, 228, 205, 235))
    d.ellipse((540, 321, 613, 402), fill=(7, 14, 37, 255))
    for n in range(29):
        x = 365 + (n*47) % 265
        y = 295 + (n*83) % 380
        rr = 1 + n % 2
        d.ellipse((x-rr,y-rr,x+rr,y+rr), fill=(236, 232, 219, 185))
    # Window frame and central bars.
    d.rectangle((324, 244, 674, 262), fill=(95, 56, 48, 255), outline=(20, 15, 29, 255), width=5)
    d.rectangle((324, 780, 674, 799), fill=(91, 53, 47, 255), outline=(20, 15, 29, 255), width=5)
    d.rectangle((329, 255, 344, 789), fill=(100, 61, 50, 255))
    d.rectangle((654, 255, 670, 789), fill=(100, 61, 50, 255))
    d.rectangle((488, 263, 495, 778), fill=(94, 59, 51, 255))
    d.rectangle((345, 515, 653, 522), fill=(94, 59, 51, 255))
    # Heavy maroon curtains with folds.
    d.polygon([(300,220),(382,238),(369,765),(277,829),(286,465)], fill=(99, 25, 57, 255), outline=(29, 17, 35, 255))
    d.polygon([(618,235),(700,218),(712,807),(640,775)], fill=(100, 25, 57, 255), outline=(29, 17, 35, 255))
    for x in (310,330,350,670,688):
        d.line((x,245,x-10,735), fill=(155, 53, 84, 105), width=5)
    d.rectangle((288, 210, 698, 239), fill=(91, 47, 48, 255), outline=(25, 16, 29, 255), width=5)
    # Clock on the left wall.
    _draw_clock(d, 112, 260, 32)
    # Small framed night picture.
    d.rectangle((37, 390, 171, 545), fill=(18, 16, 35, 255), outline=(117, 75, 83, 255), width=8)
    d.ellipse((83, 415, 128, 460), fill=(223, 220, 201, 210))
    d.polygon([(40,520),(91,465),(167,530)], fill=(52, 51, 76, 255))
    # Bed and headboard to lower left.
    d.rectangle((0, 700, 300, 865), fill=(35, 27, 46, 255), outline=(15, 13, 27, 255), width=11)
    d.rounded_rectangle((0, 778, 322, 1015), radius=34, fill=(26, 28, 50, 255), outline=(13, 12, 25, 255), width=10)
    d.rounded_rectangle((19, 753, 165, 874), radius=28, fill=(105, 79, 111, 255), outline=(24, 21, 37, 255), width=8)
    d.polygon([(156, 835),(311,810),(355,1005),(135,1005)], fill=(49, 43, 71, 255), outline=(17,15,29,255))
    # Nightstand and warm table lamp under the window.
    d.rectangle((431, 811, 665, 1015), fill=(72, 43, 39, 255), outline=(23,16,27,255), width=10)
    d.ellipse((446, 787, 653, 835), fill=(121, 76, 56, 255), outline=(23,16,27,255), width=7)
    d.rectangle((544, 620, 555, 790), fill=(43, 30, 34, 255))
    d.polygon([(486, 622),(612,622),(640,759),(456,759)], fill=(238, 177, 100, 52), outline=(167, 112, 76, 255))
    d.ellipse((500, 608, 599, 633), fill=(255, 216, 153, 200))
    d.ellipse((477, 720, 628, 878), fill=(255, 168, 89, 25))
    # Floor, rug and lower shadows.
    d.rectangle((0, 966, W, H), fill=(38, 26, 44, 255))
    d.line((0, 968, W, 968), fill=(17, 14, 27, 255), width=10)
    d.ellipse((80, 1064, 590, 1192), fill=(24, 18, 36, 255), outline=(107, 66, 88, 230), width=7)
    d.ellipse((109,1081,562,1176), outline=(171,109,112,110), width=3)
    return im

def _draw_simple_environment(theme, seed):
    if theme == "bedroom":
        return _draw_bedroom(seed)
    palettes = {
        "station": ((8,17,34),(37,49,68),(117,187,220)),
        "shop": ((28,18,35),(74,46,48),(246,181,112)),
        "island": ((8,36,57),(25,94,112),(145,220,221)),
        "tower": ((15,13,38),(57,42,75),(186,146,255)),
        "street": ((12,18,37),(42,50,71),(134,171,228)),
    }
    top,bottom,accent = palettes.get(theme,palettes["street"])
    im = _gradient(top,bottom); d=ImageDraw.Draw(im,"RGBA")
    if theme=="station":
        d.rectangle((0,880,W,H),fill=(31,39,54,255))
        d.rounded_rectangle((36,250,684,900),radius=22,fill=(12,25,43,255),outline=(132,158,181,220),width=8)
        for x in (68,222,376,530):
            d.rectangle((x,315,x+108,755),fill=(20,54,80,255),outline=(173,195,214,230),width=7)
        d.line((0,1060,W,1060),fill=(226,182,112,220),width=9)
        d.line((0,1130,W,1130),fill=(178,191,202,170),width=5)
        _draw_clock(d, 355, 160, 48)
    elif theme=="shop":
        d.rectangle((0,920,W,H),fill=(65,44,49,255))
        d.rounded_rectangle((50,260,670,890),radius=20,fill=(39,29,43,255),outline=(174,122,78,255),width=9)
        for y in (430,605,780):
            d.line((80,y,640,y),fill=(188,143,98,255),width=11)
            for x in (112,220,328,436,544):
                d.rounded_rectangle((x,y-112,x+66,y-15),radius=9,fill=(118,75,60,255),outline=(220,177,130,200),width=4)
    elif theme=="island":
        d.rectangle((0,900,W,H),fill=(11,91,119,255))
        for y in (950,1040,1130):
            d.arc((15,y-50,705,y+65),0,180,fill=(145,224,227,200),width=7)
        d.polygon([(0,890),(145,780),(310,895),(478,780),(720,896),(720,1030),(0,1030)],fill=(158,137,99,255))
    elif theme=="tower":
        d.rectangle((0,900,W,H),fill=(25,24,47,255))
        d.polygon([(180,900),(275,270),(445,270),(550,900)],fill=(38,32,61,255),outline=(*accent,220))
        _draw_clock(d,360,450,76)
    else:
        d.rectangle((0,930,W,H),fill=(30,36,52,255))
        for n in range(10):
            x=n*80; bh=180+(n*71)%270
            d.rectangle((x,920-bh,x+62,920),fill=(17,24,43,255))
            for yy in range(920-bh+24,910,38):
                d.rectangle((x+16,yy,x+25,yy+12),fill=(*accent,145))
    return im

@lru_cache(maxsize=18)
def _background(theme, seed):
    return _draw_simple_environment(theme, seed)

def _jointed(d, pts, color, width, outlined=True):
    if outlined:
        _line(d, pts, INK, width+7)
    _line(d, pts, color, width)
    radius=max(4,width//2)
    for x,y in pts[1:-1]:
        d.ellipse((x-radius,y-radius,x+radius,y+radius),fill=color,outline=INK,width=2)

def _draw_hoodie_character(d, x, ground, scale, phase, action="idle",
                           emotion="normal", hoodie=(12,12,21,255), monster=False,
                           closeup=False):
    s=scale
    bounce=math.sin(phase*2)*3*s
    head_y=ground-395*s+bounce
    # Character body proportions: oversized round head and compact hoodie body.
    # Special seated pose puts the hips on the bed and feet forward.
    seated=action in ("phone_sit","sit")
    if seated:
        head_y=ground-330*s+bounce
        hip_y=head_y+230*s
        shoulders_y=head_y+105*s
        legs_left=[(x-18*s,hip_y),(x-68*s,hip_y+44*s),(x-126*s,hip_y+48*s)]
        legs_right=[(x+18*s,hip_y),(x+76*s,hip_y+48*s),(x+132*s,hip_y+48*s)]
    elif action=="run":
        hip_y=head_y+250*s
        step=math.sin(phase*2.6)
        legs_left=[(x-16*s,hip_y),(x-50*s+step*38*s,hip_y+60*s),(x-82*s+step*82*s,ground-5*s)]
        legs_right=[(x+16*s,hip_y),(x+53*s-step*36*s,hip_y+90*s),(x+74*s-step*75*s,ground-5*s)]
    elif action=="back_away":
        hip_y=head_y+250*s
        legs_left=[(x-16*s,hip_y),(x-46*s,hip_y+76*s),(x-85*s,ground-5*s)]
        legs_right=[(x+16*s,hip_y),(x+54*s,hip_y+63*s),(x+75*s,ground-5*s)]
    else:
        hip_y=head_y+250*s
        legs_left=[(x-16*s,hip_y),(x-42*s,hip_y+85*s),(x-49*s,ground-5*s)]
        legs_right=[(x+16*s,hip_y),(x+43*s,hip_y+85*s),(x+50*s,ground-5*s)]
    # Feet and lower legs first, behind the hoodie.
    trouser=(22,21,34,255) if not monster else (4,4,10,255)
    _jointed(d,legs_left,trouser,max(7,int(19*s)))
    _jointed(d,legs_right,trouser,max(7,int(19*s)))
    for fx,fy in (legs_left[-1],legs_right[-1]):
        d.ellipse((fx-24*s,fy-13*s,fx+23*s,fy+12*s),fill=(7,7,14,255),outline=(3,3,9,255),width=4)
        d.line((fx-12*s,fy-6*s,fx+11*s,fy-6*s),fill=(150,145,155,150),width=2)
    # Hoodie body silhouette, hood behind shoulders, pouch and drawstrings.
    body_top=shoulders_y-6*s if seated else head_y+95*s
    hood_color=(5,5,12,255) if monster else (7,7,14,255)
    d.ellipse((x-81*s,body_top-25*s,x+81*s,body_top+130*s),fill=hood_color,outline=INK,width=max(3,int(8*s)))
    body=[(x-55*s,body_top+17*s),(x-80*s,body_top+42*s),(x-72*s,hip_y+12*s),
          (x-48*s,hip_y+30*s),(x+48*s,hip_y+30*s),(x+72*s,hip_y+12*s),
          (x+80*s,body_top+42*s),(x+55*s,body_top+17*s)]
    d.polygon(body,fill=hoodie,outline=INK)
    d.rounded_rectangle((x-35*s,body_top+123*s,x+35*s,body_top+176*s),radius=int(13*s),
                        fill=(24,23,36,255),outline=(3,3,10,255),width=max(2,int(4*s)))
    d.line((x-17*s,body_top+18*s,x-8*s,body_top+78*s),fill=(182,174,180,190),width=max(2,int(3*s)))
    d.line((x+17*s,body_top+18*s,x+8*s,body_top+78*s),fill=(182,174,180,190),width=max(2,int(3*s)))
    # Arms and hand poses.
    if action in ("phone_sit","phone"):
        phone_motion=math.sin(phase*3.0)*4*s
        left=[(x-59*s,body_top+46*s),(x-75*s,body_top+103*s+phone_motion),(x-23*s,body_top+124*s+phone_motion)]
        right=[(x+59*s,body_top+46*s),(x+76*s,body_top+99*s-phone_motion),(x+24*s,body_top+124*s-phone_motion)]
    elif action in ("fear",):
        lift=(math.sin(phase*2)+1)*.5
        left=[(x-60*s,body_top+48*s),(x-105*s,body_top+5*s),(x-91*s,body_top-45*s-lift*13*s)]
        right=[(x+60*s,body_top+48*s),(x+105*s,body_top+5*s),(x+91*s,body_top-45*s-lift*13*s)]
    elif action in ("point","point_camera"):
        left=[(x-59*s,body_top+48*s),(x-92*s,body_top+112*s),(x-106*s,body_top+160*s)]
        right=[(x+59*s,body_top+48*s),(x+108*s,body_top-2*s),(x+155*s,body_top-52*s)]
    elif action in ("reach","look_window"):
        left=[(x-59*s,body_top+48*s),(x-90*s,body_top+101*s),(x-99*s,body_top+146*s)]
        right=[(x+59*s,body_top+48*s),(x+105*s,body_top+14*s),(x+121*s,body_top-36*s)]
    elif action=="back_away":
        left=[(x-59*s,body_top+48*s),(x-104*s,body_top+18*s),(x-124*s,body_top-13*s)]
        right=[(x+59*s,body_top+48*s),(x+104*s,body_top+18*s),(x+124*s,body_top-13*s)]
    elif action=="run":
        swing=math.sin(phase*2.6)
        left=[(x-59*s,body_top+48*s),(x-104*s,body_top+12*s+swing*32*s),(x-120*s,body_top-14*s+swing*52*s)]
        right=[(x+59*s,body_top+48*s),(x+104*s,body_top+88*s-swing*32*s),(x+120*s,body_top+116*s-swing*52*s)]
    else:
        sway=math.sin(phase)*9*s
        left=[(x-59*s,body_top+48*s),(x-93*s,body_top+102*s-sway),(x-103*s,body_top+153*s-sway)]
        right=[(x+59*s,body_top+48*s),(x+93*s,body_top+102*s+sway),(x+103*s,body_top+153*s+sway)]
    arm_color=hoodie if not monster else (3,3,8,255)
    _jointed(d,left,arm_color,max(8,int(19*s)))
    _jointed(d,right,arm_color,max(8,int(19*s)))
    # Hands: pale dots, except monster's shadow-black hands.
    hand_color=(6,6,12,255) if monster else FACE
    for hx,hy in (left[-1],right[-1]):
        d.ellipse((hx-12*s,hy-12*s,hx+12*s,hy+12*s),fill=hand_color,outline=INK,width=max(2,int(4*s)))
    # Hoodie hood/head silhouette and pale face.
    head_rx,head_ry=99*s,105*s
    if monster:
        face_color=(4,4,9,255)
    else:
        face_color=FACE
    d.ellipse((x-head_rx-13*s,head_y-head_ry-13*s,x+head_rx+13*s,head_y+head_ry+9*s),
              fill=hood_color,outline=(2,2,8,255),width=max(4,int(9*s)))
    d.ellipse((x-head_rx,head_y-head_ry,x+head_rx,head_y+head_ry),
              fill=face_color,outline=(5,5,12,255),width=max(4,int(8*s)))
    if monster:
        # Black apparition with pale eyes and a long toothy grin.
        for ex in (x-36*s,x+36*s):
            d.ellipse((ex-19*s,head_y-33*s,ex+19*s,head_y+9*s),fill=(247,247,242,255))
            d.ellipse((ex-8*s,head_y-24*s,ex+8*s,head_y+4*s),fill=(4,4,10,255))
        d.rounded_rectangle((x-58*s,head_y+25*s,x+58*s,head_y+71*s),radius=int(16*s),
                            fill=(245,244,235,255),outline=(2,2,8,255),width=3)
        for tx in range(-42,43,14):
            d.line((x+tx*s,head_y+26*s,x+tx*s,head_y+49*s),fill=(10,9,17,255),width=max(2,int(3*s)))
    else:
        # Messy black hair cap with irregular fringe, matching the supplied cartoon.
        hair=[(x-head_rx-5*s,head_y-20*s),(x-head_rx-3*s,head_y-70*s),
              (x-73*s,head_y-106*s),(x-49*s,head_y-95*s),(x-32*s,head_y-119*s),
              (x-8*s,head_y-105*s),(x+18*s,head_y-126*s),(x+39*s,head_y-98*s),
              (x+67*s,head_y-113*s),(x+91*s,head_y-81*s),(x+head_rx+5*s,head_y-48*s),
              (x+head_rx,head_y-7*s),(x+70*s,head_y-34*s),(x+53*s,head_y-17*s),
              (x+28*s,head_y-36*s),(x+8*s,head_y-17*s),(x-12*s,head_y-37*s),
              (x-31*s,head_y-19*s),(x-54*s,head_y-40*s),(x-75*s,head_y-20*s)]
        d.polygon(hair,fill=(8,8,14,255),outline=(3,3,8,255))
        brow_y=head_y-39*s
        # Fear and shock widen eyes and raise eyebrows; idle and speaking vary mouth.
        eye_w=(18 if emotion in ("fear","shock") else 14)*s
        eye_h=(26 if emotion in ("fear","shock") else 20)*s
        look_shift=(17*s if action=="look_window" else math.sin(phase*.72)*5*s)
        blink_phase=phase%(math.tau)
        blink_scale=0.10 if 5.25 < blink_phase < 5.48 else 1.0
        for side in (-1,1):
            ex=x+side*39*s+look_shift
            brow_lift=13*s if emotion in ("fear","shock") else 0
            d.line((ex-17*s,brow_y-brow_lift,ex+15*s,brow_y-6*s-brow_lift),
                   fill=(8,8,14,255),width=max(3,int(7*s)))
            d.ellipse((ex-eye_w,head_y-2*s-eye_h*blink_scale,ex+eye_w,head_y-2*s+eye_h*blink_scale),
                      fill=(9,9,17,255))
            d.ellipse((ex-5*s,head_y-14*s,ex+3*s,head_y-6*s),fill=(255,255,255,235))
        if emotion in ("fear","shock"):
            d.ellipse((x-18*s,head_y+48*s,x+18*s,head_y+82*s),fill=(7,7,14,255))
        elif emotion=="worried":
            _line(d,[(x-22*s,head_y+68*s),(x-9*s,head_y+61*s),(x+4*s,head_y+70*s),(x+22*s,head_y+62*s)],(8,8,15,255),max(3,int(6*s)))
        elif emotion=="sad":
            d.arc((x-25*s,head_y+43*s,x+25*s,head_y+80*s),200,340,fill=(8,8,15,255),width=max(3,int(6*s)))
        else:
            # A calm, nearly straight mouth is the default expression in the reference.
            _line(d,[(x-13*s,head_y+66*s),(x,head_y+69*s),(x+13*s,head_y+66*s)],
                  (8,8,15,255),max(3,int(5*s)))
    # Mobile phone held close to the chest.
    if action in ("phone","phone_sit") and not monster:
        px=x
        py=body_top+147*s
        d.rounded_rectangle((px-24*s,py-56*s,px+24*s,py+28*s),radius=int(8*s),
                            fill=(7,9,18,255),outline=(173,177,191,255),width=max(2,int(4*s)))
        pulse=int(145+45*(0.5+0.5*math.sin(phase*3)))
        d.rounded_rectangle((px-17*s,py-45*s,px+17*s,py+14*s),radius=4,
                            fill=(73,153,pulse,255))
        d.ellipse((px-3*s,py+18*s,px+3*s,py+24*s),fill=(200,200,205,255))

def _draw_phone_message(d, text):
    msg = "JANGAN LIHAT KE JENDELA" if ("jangan lihat" in text or "don't look" in text) else "PESAN MASUK"
    d.rounded_rectangle((355,530,665,690),radius=22,fill=(13,14,29,245),outline=(196,55,88,255),width=6)
    d.text((380,555),"NOMOR TIDAK DIKENAL",font=_font(16),fill=(200,195,209,255))
    words=msg.split()
    if len(words)>3:
        d.text((380,598)," ".join(words[:3]),font=_font(20),fill=(255,77,103,255))
        d.text((380,630)," ".join(words[3:]),font=_font(20),fill=(255,77,103,255))
    else:
        d.text((380,610),msg,font=_font(20),fill=(255,77,103,255))

def _draw_window_ghost(d, progress, scale=0.70, x=500, ground=795):
    # Reveal progresses over the shot instead of being visible at full opacity immediately.
    reveal=max(0.0,min(1.0,(progress-.12)/.43))
    if reveal<=0: return
    y=ground-310*scale
    # Slightly transparent figure behind the glass.
    col=(4,4,10,int(255*reveal))
    d.ellipse((x-45*scale,y-70*scale,x+45*scale,y+25*scale),fill=col)
    d.rounded_rectangle((x-39*scale,y+7*scale,x+39*scale,ground-70*scale),radius=int(24*scale),fill=col)
    for ex in (x-17*scale,x+17*scale):
        d.ellipse((ex-6*scale,y-30*scale,ex+6*scale,y-9*scale),fill=(246,245,238,int(255*reveal)))
    d.arc((x-25*scale,y-4*scale,x+25*scale,y+31*scale),0,180,fill=(246,245,238,int(255*reveal)),width=4)

def _draw_window_ghost(d, progress, scale=0.80, x=505, ground=800):
    reveal = max(0.0, min(1.0, (progress - 0.12) / 0.43))
    if reveal <= 0:
        return
    head_y = ground - 300*scale
    alpha = int(255*reveal)
    dark = (3, 3, 9, alpha)
    d.ellipse((x-58*scale, head_y-90*scale, x+58*scale, head_y+25*scale), fill=dark)
    d.rounded_rectangle((x-48*scale, head_y+5*scale, x+48*scale, ground-45*scale),
                        radius=int(27*scale), fill=dark)
    for ex in (x-22*scale, x+22*scale):
        d.ellipse((ex-10*scale, head_y-45*scale, ex+10*scale, head_y-12*scale),
                  fill=(248,247,239,alpha))
        d.ellipse((ex-4*scale, head_y-38*scale, ex+4*scale, head_y-17*scale),
                  fill=(5,5,12,alpha))
    d.rounded_rectangle((x-34*scale, head_y+14*scale, x+34*scale, head_y+51*scale),
                        radius=int(12*scale), fill=(246,245,238,alpha))
    for tooth in (-23,-8,8,23):
        d.line((x+tooth*scale,head_y+15*scale,x+tooth*scale,head_y+42*scale),
               fill=(5,5,12,alpha),width=max(2,int(3*scale)))


def _draw_cracks(d, progress):
    alpha=int(140+90*progress)
    cx,cy=500,510
    rays=[(-110,-90),(-75,-20),(-35,-112),(5,-120),(50,-93),(99,-38),(120,28),(55,65),(16,118),(-48,95),(-112,42)]
    for dx,dy in rays:
        mx,my=cx+dx*.55,cy+dy*.55
        ex,ey=cx+dx,cy+dy
        _line(d,[(cx,cy),(mx-7,my+7),(ex,ey)],(225,233,247,alpha),3)
    d.ellipse((cx-8,cy-8,cx+8,cy+8),outline=(240,245,250,alpha),width=3)

def _ghost_state(plan, index):
    """Carry the apparition's location through adjacent beats for continuity."""
    beats=(plan or {}).get("beats") or []
    active=False
    placement="window"
    for scene in beats[:index+1]:
        t=_text(scene)
        gone=any(x in t for x in ("menghilang","sudah hilang","lenyap","vanishes","disappears","gone"))
        present=any(x in t for x in ("sosok","bayangan hitam","hantu","makhluk","monster","stranger","figure","creature","shadow"))
        if gone:
            active=False
        elif present:
            active=True
            if any(x in t for x in ("belakangnya","di belakang","behind him","behind her","behind alex","behind the character")):
                placement="behind"
            elif any(x in t for x in ("jendela","di balik kaca","window","outside the window")):
                placement="window"
    return active, placement


def render_frame(beat,index,progress,plan=None):
    text=_text(beat); theme=_scene_theme(plan,index,text); action=_action(text,index)
    bg=_background(theme,0).copy()
    # Main room shot remains spatially consistent while props and actors change.
    d=ImageDraw.Draw(bg,"RGBA")
    if theme=="bedroom":
        # Lamp glow and subtle light flicker.
        flicker=0.76+0.24*math.sin(progress*math.pi*8+index)
        glow=int(24*flicker)
        d.ellipse((414,570,680,940),fill=(255,176,100,glow))
        if any(x in text for x in ("pesan","message","notifikasi","jangan lihat")):
            _draw_phone_message(d,text)
        show_ghost, ghost_placement = _ghost_state(plan,index)
        if show_ghost:
            if ghost_placement=="behind":
                # Keep the apparition behind the hero in follow-up beats until it disappears.
                monster_action="point_camera" if action=="point_camera" else "idle"
                monster_scale=1.08 if action=="point_camera" else .88
                _draw_hoodie_character(d,510,1100,monster_scale,progress*2,
                                       monster_action,"normal",monster=True)
            else:
                _draw_window_ghost(d,progress,scale=.93,x=500,ground=795)
        # Character staging varies per beat like the source: wide, medium and close-up.
        if action in ("phone_sit","sit"):
            x,ground,scale=205,1005,.78
        elif action in ("fear","look_window","back_away"):
            x,ground,scale=225,1080,.83
        elif action in ("point","point_camera"):
            x,ground,scale=230,1080,.89
        elif any(x in text for x in ("close up","close-up","wajah","face")):
            x,ground,scale=355,1195,1.38
        else:
            x,ground,scale=205,1080,.83
        # Bed supports the seated actor; the animation isn't just a standing sprite.
        if action in ("fear","back_away") or (show_ghost and ghost_placement=="behind"):
            emotion="fear"
        elif action=="look_window":
            emotion="worried"
        elif any(k in text for k in ("kaget","terkejut","shock")):
            emotion="shock"
        else:
            emotion="normal"
        _draw_hoodie_character(d,x,ground,scale,progress*math.pi*2.2,action,
                               emotion, hoodie=(9,9,18,255))
        if any(x in text for x in ("kaca retak","jendela retak","glass cracks","window cracks")):
            _draw_cracks(d,progress)
        # A short flicker/shake only near the end of a scare shot.
        if action=="fear" and progress>.68:
            rng=random.Random(index*1000+int(progress*200))
            shifted=Image.new("RGB",(W,H),(0,0,0))
            shifted.paste(bg,(rng.randint(-5,5),rng.randint(-4,4)))
            bg=shifted
    elif theme=="station":
        _draw_hoodie_character(d,238,1090,.86,progress*math.pi*2,action,
                               "fear" if action=="fear" else "normal")
        if any(k in text for k in ("sosok","bayangan","hantu","muncul","monster")):
            _draw_window_ghost(d,progress,.85,530,900)
    else:
        _draw_hoodie_character(d,238,1090,.86,progress*math.pi*2,action,
                               "fear" if action=="fear" else "normal")
        if any(k in text for k in ("biru","merah","teman","sahabat","rival","bersama")):
            d2=ImageDraw.Draw(bg,"RGBA")
            _draw_hoodie_character(d2,520,1090,.69,progress*math.pi*2,"idle",
                                   "normal",hoodie=(48,80,132,255))
    # Camera grammar follows the scene action like the reference short:
    # wide bedroom establishers, medium reactions, phone inserts and reveal close-ups.
    target_x,target_y=360,735
    zoom=1.025
    if theme=="bedroom":
        if action=="phone_sit":
            if any(k in text for k in ("jangan lihat","membaca pesan","pesan masuk","message")):
                target_x,target_y,zoom=315,770,1.34
            elif index==0:
                target_x,target_y,zoom=280,800,1.04
            else:
                target_x,target_y,zoom=260,770,1.20
        elif action=="look_window":
            target_x,target_y,zoom=330,735,1.18
        elif action in ("fear","back_away"):
            if show_ghost and ghost_placement=="behind":
                target_x,target_y,zoom=360,760,1.25
            elif show_ghost:
                target_x,target_y,zoom=365,730,1.08
            else:
                target_x,target_y,zoom=220,760,1.17
        elif action=="point_camera" and show_ghost:
            target_x,target_y,zoom=505,745,1.50
        elif show_ghost and ghost_placement=="window":
            target_x,target_y,zoom=375,735,1.08
        elif any(k in text for k in ("menghilang","lenyap","lampu berkedip")):
            target_x,target_y,zoom=500,590,1.20
        else:
            target_x,target_y,zoom=300,760,1.04
    else:
        # Other locations use alternating establishing, medium and close compositions.
        shots=[(360,720,1.02),(255,760,1.18),(420,730,1.10),(360,760,1.32)]
        target_x,target_y,zoom=shots[index%len(shots)]
    zoom += 0.035*progress
    nw,nh=int(W*zoom),int(H*zoom)
    if zoom>1.005:
        bg=bg.resize((nw,nh),Image.Resampling.BICUBIC)
        drift=int(math.sin(progress*math.pi*2+index)*18)
        ox=max(0,min(nw-W,int(target_x*zoom-W/2)+drift))
        oy=max(0,min(nh-H,int(target_y*zoom-H/2)))
        bg=bg.crop((ox,oy,ox+W,oy+H))
    return bg

def render_cartoon_video(beats,durations,output,plan=None):
    if not beats or len(beats)!=len(durations):
        raise ValueError("Beat/duration tidak cocok untuk renderer kartun.")
    command=[
        "ffmpeg","-y","-hide_banner","-loglevel","error",
        "-f","rawvideo","-pixel_format","rgb24","-video_size",f"{W}x{H}",
        "-framerate",str(FPS),"-i","pipe:0","-an",
        "-c:v","libx264","-preset","veryfast","-crf","21",
        "-pix_fmt","yuv420p","-movflags","+faststart",output.as_posix()
    ]
    proc=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    try:
        assert proc.stdin is not None
        total=0
        for index,(beat,duration) in enumerate(zip(beats,durations)):
            frame_count=max(12,int(round(float(duration)*FPS)))
            for frame in range(frame_count):
                progress=frame/max(1,frame_count-1)
                image=render_frame(beat,index,progress,plan)
                proc.stdin.write(image.tobytes()); total+=1
            print(f"[MyuuAI] CARTOON ACTING: scene {index+1}/{len(beats)} rendered ({frame_count} frames; action={_action(_text(beat),index)})",flush=True)
        proc.stdin.close()
        error=proc.stderr.read().decode("utf-8","replace") if proc.stderr else ""
        code=proc.wait(timeout=900)
        if code:
            raise RuntimeError("FFmpeg cartoon render failed: "+error[-1200:])
        if total<len(beats)*12 or not output.exists() or output.stat().st_size<10000:
            raise RuntimeError("Cartoon video output incomplete")
        return output
    except Exception:
        try:
            if proc.stdin and not proc.stdin.closed: proc.stdin.close()
        except Exception:
            pass
        proc.kill(); proc.wait()
        raise
