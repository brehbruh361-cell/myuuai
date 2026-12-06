"""Local, no-API 2D cartoon story animator for MyuuAI.
Draws layered cartoon characters, scene props and atmospheric backgrounds for
story beats, then renders real frame-by-frame motion with FFmpeg.
"""
from __future__ import annotations
import math, re, subprocess, os
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw
W, H = 720, 1280
FPS = int(os.getenv("MYUUAI_TEST_RENDER_FPS", "12"))
INK=(13,13,24,255); WHITE=(246,245,242,255)

def txt(beat):
    return " ".join(str(beat.get(k,"")) for k in ("caption","narration","image_prompt","motion_direction")).lower()

def theme_for(t):
    tests=[("bedroom",("kamar","jendela","tidur","hp","ponsel","bedroom","window","phone","rumah")),
    ("station",("stasiun","kereta","peron","gerbong","station","train")),
    ("shop",("toko","kasir","paket","rak","shop","store")),
    ("island",("pantai","pulau","laut","pasir","island","beach","ocean")),
    ("tower",("menara","jam","clock tower","tower"))]
    for name,words in tests:
        if any(x in t for x in words): return name
    return "bedroom" if any(x in t for x in ("malam","gelap","bayangan","sosok","hantu")) else "street"

def action_for(t,i):
    phone_words=("bermain hp","main hp","memegang hp","ponsel","handphone","phone","mengetik","smartphone")
    sit_words=("duduk","duduk di","bersandar","sit","sits","sitting","on the bed")
    if any(x in t for x in phone_words) and any(x in t for x in sit_words):
        return "phone_sit"
    groups=[("phone",phone_words),
    ("look",("melihat","menoleh","mengintip","look","turns","looks","memeriksa")),
    ("fear",("takut","ketakutan","terkejut","kaget","shock","startled","scream","menjerit")),
    ("run",("berlari","lari","mengejar","run","running","chase")),
    ("point",("menunjuk","point","gesture toward")),("reach",("meraih","mengambil","membuka","menarik","reach","grabs","opens")),
    ("sit",("duduk","bersandar","sit","sitting")),("walk",("berjalan","mendekat","melangkah","walk","approach"))]
    for name,words in groups:
        if any(x in t for x in words): return name
    return ["idle","look","walk","fear","reach","point","run","idle"][i%8]

def _gradient(top,bottom):
    im=Image.new("RGB",(W,H)); p=im.load()
    for y in range(H):
        q=y/(H-1); col=tuple(int(top[i]*(1-q)+bottom[i]*q) for i in range(3))
        for x in range(W): p[x,y]=col
    return im

@lru_cache(maxsize=16)
def make_background(theme,seed):
    palettes={"bedroom":((20,18,39),(69,42,53),(255,190,115)),"station":((9,19,39),(39,54,75),(115,190,225)),
    "shop":((26,18,34),(81,48,49),(255,183,108)),"island":((11,34,59),(31,91,112),(132,218,226)),
    "street":((12,19,39),(35,45,70),(134,172,232)),"tower":((15,14,37),(54,40,75),(186,148,255))}
    top,bottom,accent=palettes[theme]; im=_gradient(top,bottom); d=ImageDraw.Draw(im,"RGBA")
    d.ellipse((420,110,820,510),fill=(*accent,28)); d.ellipse((500,170,625,295),fill=(255,239,204,190))
    for n in range(12):
        x=(n*83+seed*19)%W; bw=45+(n*17)%45; bh=130+(n*71)%310
        d.rectangle((x,850-bh,x+bw,850),fill=(10,14,29,225))
        for yy in range(850-bh+22,830,48):
            for xx in (x+12,x+30): d.rectangle((xx,yy,xx+7,yy+14),fill=(*accent,100))
    if theme=="bedroom":
        d.rectangle((0,0,W,1015),fill=(47,36,53,115)); d.polygon([(0,1015),(W,1015),(W,H),(0,H)],fill=(37,25,37,255)); d.line((0,1014,W,1014),fill=(12,11,25,255),width=16)
        d.rounded_rectangle((300,220,655,735),radius=13,fill=(10,13,34,255),outline=(100,71,57,255),width=20); d.rectangle((322,244,633,710),fill=(8,15,37,255))
        for n in range(20):
            x=335+(n*59)%285; y=270+(n*83)%390; d.ellipse((x,y,x+4,y+4),fill=(255,239,190,210))
        d.ellipse((500,310,580,390),fill=(224,221,198,180)); d.rectangle((280,205,675,235),fill=(83,51,45,255))
        d.polygon([(280,220),(365,220),(355,785),(255,810)],fill=(74,25,48,255)); d.polygon([(590,220),(675,220),(700,810),(610,785)],fill=(74,25,48,255))
        d.rectangle((0,900,W,1010),fill=(63,39,50,255)); d.rounded_rectangle((35,820,355,1030),radius=35,fill=(26,28,48,255),outline=(10,10,22,255),width=14)
        d.rounded_rectangle((55,800,215,900),radius=25,fill=(111,70,88,255)); d.rectangle((440,800,650,1020),fill=(81,47,43,255),outline=(28,20,30,255),width=10)
        d.ellipse((475,775,615,820),fill=(116,76,57,255)); d.rectangle((530,605,545,780),fill=(42,31,35,255))
        d.polygon([(470,610),(600,610),(630,760),(445,760)],fill=(255,194,112,45),outline=(164,117,79,255))
    elif theme=="station":
        d.rectangle((0,890,W,H),fill=(33,39,52,255)); d.rounded_rectangle((50,320,670,880),radius=20,fill=(12,25,43,220),outline=(139,166,189,180),width=7)
        for x in (95,245,395,545): d.rectangle((x,380,x+105,760),fill=(23,60,85,210),outline=(177,203,220,200),width=7)
        d.line((0,1050,W,1050),fill=(237,190,118,210),width=9); d.line((0,1120,W,1120),fill=(190,198,210,160),width=5)
    elif theme=="shop":
        d.rectangle((0,850,W,H),fill=(58,39,42,255)); d.rounded_rectangle((80,250,640,850),radius=20,fill=(38,29,42,255),outline=(175,116,75,255),width=10)
        for y in (420,590,760):
            d.line((100,y,620,y),fill=(186,139,94,255),width=10)
            for x in (135,235,335,435,535): d.rounded_rectangle((x,y-95,x+52,y-12),radius=8,fill=(112,74,61,255),outline=(217,175,126,180),width=4)
    elif theme=="island":
        d.rectangle((0,850,W,H),fill=(12,87,115,255))
        for y in (920,1010,1100): d.arc((20,y-55,700,y+70),0,180,fill=(142,225,229,190),width=7)
        d.polygon([(0,890),(150,780),(310,900),(470,760),(720,900),(720,1010),(0,1010)],fill=(142,123,92,255))
    elif theme=="tower":
        d.rectangle((0,880,W,H),fill=(24,25,45,255)); d.polygon([(180,880),(280,350),(440,350),(550,880)],fill=(34,30,57,255),outline=(*accent,200))
        d.ellipse((285,390,435,540),fill=(15,17,33,255),outline=(*accent,230),width=9); d.line((360,465,360,410),fill=(255,239,199,255),width=8); d.line((360,465,405,485),fill=(255,239,199,255),width=8)
    else:
        d.rectangle((0,930,W,H),fill=(27,31,48,255)); d.polygon([(0,930),(W,930),(W,1060),(0,1060)],fill=(52,53,63,255)); d.line((0,1090,W,1090),fill=(216,195,143,150),width=6)
    return im

def _limb(d,pts,color,width):
    d.line([(int(x),int(y)) for x,y in pts],fill=(7,7,15,255),width=width+7,joint="curve")
    d.line([(int(x),int(y)) for x,y in pts],fill=color,width=width,joint="curve")
    for x,y in pts[1:-1]: d.ellipse((x-width//2,y-width//2,x+width//2,y+width//2),fill=color,outline=INK,width=3)

def draw_character(d,x,ground,s,phase,action,emotion="normal",color=(20,19,31,255),monster=False):
    bob=math.sin(phase*2)*4*s; cy=ground-385*s+bob
    if action=="run":
        step=math.sin(phase*2.1); arm=math.sin(phase*2.1+math.pi)
        legs=[(x-12*s,ground-112*s),(x-48*s+step*28*s,ground-52*s),(x-68*s+step*65*s,ground-5*s),(x+12*s,ground-112*s),(x+48*s-step*28*s,ground-65*s),(x+66*s-step*65*s,ground-5*s)]
        arms=[(x-22*s,cy+155*s),(x-68*s,cy+185*s+arm*30*s),(x-90*s,cy+205*s+arm*46*s),(x+22*s,cy+155*s),(x+68*s,cy+125*s-arm*30*s),(x+90*s,cy+105*s-arm*46*s)]
    elif action=="fear":
        raisev=(math.sin(phase*2)+1)*.5
        legs=[(x-12*s,ground-112*s),(x-38*s,ground-55*s),(x-48*s,ground-5*s),(x+12*s,ground-112*s),(x+42*s,ground-58*s),(x+55*s,ground-5*s)]
        arms=[(x-22*s,cy+155*s),(x-70*s,cy+120*s),(x-88*s,cy+85*s-raisev*20*s),(x+22*s,cy+155*s),(x+70*s,cy+120*s),(x+88*s,cy+85*s-raisev*20*s)]
    elif action in ("phone","phone_sit"):
        if action=="phone_sit":
            legs=[(x-12*s,ground-90*s),(x-48*s,ground-62*s),(x-83*s,ground-62*s),(x+12*s,ground-90*s),(x+48*s,ground-62*s),(x+83*s,ground-62*s)]
        else:
            legs=[(x-12*s,ground-112*s),(x-32*s,ground-58*s),(x-42*s,ground-5*s),(x+12*s,ground-112*s),(x+32*s,ground-58*s),(x+42*s,ground-5*s)]
        arms=[(x-22*s,cy+155*s),(x-58*s,cy+190*s),(x-15*s,cy+200*s),(x+22*s,cy+155*s),(x+58*s,cy+190*s),(x+20*s,cy+200*s)]
    elif action=="point":
        legs=[(x-12*s,ground-112*s),(x-32*s,ground-58*s),(x-42*s,ground-5*s),(x+12*s,ground-112*s),(x+32*s,ground-58*s),(x+42*s,ground-5*s)]
        arms=[(x-22*s,cy+155*s),(x-65*s,cy+190*s),(x-78*s,cy+205*s),(x+22*s,cy+155*s),(x+70*s,cy+125*s),(x+130*s,cy+58*s)]
    elif action=="reach":
        legs=[(x-12*s,ground-112*s),(x-32*s,ground-58*s),(x-42*s,ground-5*s),(x+12*s,ground-112*s),(x+32*s,ground-58*s),(x+42*s,ground-5*s)]
        arms=[(x-22*s,cy+155*s),(x-63*s,cy+185*s),(x-86*s,cy+205*s),(x+22*s,cy+155*s),(x+72*s,cy+95*s),(x+120*s,cy+30*s)]
    elif action=="sit":
        legs=[(x-12*s,ground-90*s),(x-48*s,ground-62*s),(x-83*s,ground-62*s),(x+12*s,ground-90*s),(x+48*s,ground-62*s),(x+83*s,ground-62*s)]
        arms=[(x-22*s,cy+155*s),(x-60*s,cy+195*s),(x-75*s,cy+220*s),(x+22*s,cy+155*s),(x+60*s,cy+195*s),(x+75*s,cy+220*s)]
    else:
        sway=math.sin(phase)*5*s
        legs=[(x-12*s,ground-112*s),(x-32*s,ground-58*s),(x-42*s,ground-5*s),(x+12*s,ground-112*s),(x+32*s,ground-58*s),(x+42*s,ground-5*s)]
        arms=[(x-22*s,cy+155*s),(x-62*s,cy+177*s-sway),(x-74*s,cy+215*s-sway),(x+22*s,cy+155*s),(x+62*s,cy+177*s+sway),(x+74*s,cy+215*s+sway)]
    hood=(5,5,11,255) if monster else (10,10,20,255); cloth=(8,7,14,255) if monster else color
    face=(7,7,13,255) if monster else WHITE
    d.ellipse((x-78*s,cy-93*s,x+78*s,cy+70*s),fill=hood,outline=(3,3,10,255),width=max(3,int(9*s)))
    d.rounded_rectangle((x-62*s,cy+25*s,x+62*s,ground-105*s),radius=int(34*s),fill=cloth,outline=INK,width=max(4,int(8*s)))
    if not monster:
        d.rounded_rectangle((x-34*s,cy+118*s,x+34*s,cy+157*s),radius=int(12*s),fill=(28,28,43,255),outline=(5,5,12,255),width=3)
        d.line((x-15*s,cy+28*s,x-8*s,cy+82*s),fill=(170,165,170,180),width=max(2,int(3*s)))
        d.line((x+15*s,cy+28*s,x+8*s,cy+82*s),fill=(170,165,170,180),width=max(2,int(3*s)))
    _limb(d,legs[:3],(20,20,31,255),max(5,int(12*s))); _limb(d,legs[3:],(20,20,31,255),max(5,int(12*s)))
    for fx,fy in (legs[2],legs[5]): d.ellipse((fx-20*s,fy-12*s,fx+22*s,fy+8*s),fill=(8,8,16,255),outline=(180,177,181,190),width=3)
    _limb(d,arms[:3],cloth,max(6,int(16*s))); _limb(d,arms[3:],cloth,max(6,int(16*s)))
    for hx,hy in (arms[2],arms[5]): d.ellipse((hx-13*s,hy-13*s,hx+13*s,hy+13*s),fill=face,outline=INK,width=max(3,int(5*s)))
    head=116*s
    d.ellipse((x-head,cy-190*s,x+head,cy+42*s),fill=face,outline=(5,5,13,255),width=max(5,int(10*s)))
    if monster:
        for ex in (x-31*s,x+31*s):
            d.ellipse((ex-14*s,cy-105*s,ex+14*s,cy-68*s),fill=(245,245,240,255))
            d.ellipse((ex-7*s,cy-98*s,ex+7*s,cy-75*s),fill=(6,6,12,255))
        d.arc((x-63*s,cy-64*s,x+63*s,cy+17*s),0,180,fill=(245,245,240,255),width=max(5,int(10*s)))
        for tx in (-38,-13,13,38): d.line((x+tx*s,cy-26*s,x+tx*s,cy-8*s),fill=(245,245,240,255),width=max(3,int(5*s)))
    else:
        ew=(22 if emotion=="fear" else 15)*s; eh=(34 if emotion=="fear" else 24)*s; look=math.sin(phase*.8)*5*s
        for side in (-1,1):
            ex=x+side*43*s+look
            d.ellipse((ex-ew,cy-74*s-eh,ex+ew,cy-74*s+eh),fill=(13,13,22,255))
            d.ellipse((ex-6*s,cy-87*s,ex+3*s,cy-78*s),fill=(255,255,255,235))
        if emotion=="fear": d.ellipse((x-23*s,cy-8*s,x+23*s,cy+42*s),fill=(8,8,17,255))
        else: d.arc((x-27*s,cy-5*s,x+27*s,cy+38*s),10,170,fill=(8,8,17,255),width=max(4,int(7*s)))
    if action in ("phone","phone_sit") and not monster:
        d.rounded_rectangle((x-27*s,cy+70*s,x+27*s,cy+145*s),radius=int(9*s),fill=(6,8,18,255),outline=(155,165,190,255),width=4)
        d.rounded_rectangle((x-19*s,cy+80*s,x+19*s,cy+132*s),radius=4,fill=(130,190,255,255))

def render_frame(beat,index,progress,plan):
    t=txt(beat); theme=theme_for(t); action=action_for(t,index)
    bg=make_background(theme,index).copy(); d=ImageDraw.Draw(bg,"RGBA")
    if theme=="bedroom" and any(k in t for k in ("hantu","sosok","bayangan","takut","gelap","muncul")):
        a=int(24+18*math.sin(progress*math.pi*10)); d.ellipse((365,570,700,1000),fill=(255,166,83,max(0,a)))
    if theme=="bedroom" and any(k in t for k in ("pesan","layar","notifikasi","message")):
        d.rounded_rectangle((385,420,650,550),radius=18,fill=(9,13,28,235),outline=(195,65,88,255),width=5)
        d.text((405,455),"PESAN MASUK",fill=(255,92,111,255))
    for n in range(20):
        x=(n*97+int(progress*45)+index*31)%W; y=(n*157+index*53)%H
        d.ellipse((x,y,x+3,y+3),fill=(220,225,244,65))
    if theme=="bedroom":
        x=210 if index%3 else 180; ground=1080 if action!="sit" else 1000
        shot=index%4
        shot_scale=(.80,.91,1.04,.88)[shot]
        shot_x=(175,225,270,195)[shot]
        shot_ground=(1080,1080,1045,1080)[shot]
        draw_character(d,shot_x,shot_ground,shot_scale,progress*math.pi*2,action,"fear" if action=="fear" else "normal")
        if any(k in t for k in ("sosok","bayangan","hantu","makhluk","monster","stranger","figure")):
            reveal=max(0,min(1,(progress-.24)/.42))
            if reveal: draw_character(d,500,740,.40+.22*reveal,progress*3,"idle",monster=True)
    elif theme=="station":
        draw_character(d,240,1090,.82,progress*math.pi*2,action,"fear" if action=="fear" else "normal")
        if any(k in t for k in ("bayangan","sosok","hantu","muncul","monster")):
            draw_character(d,520,1020,.76,progress*2,"idle",monster=True)
    else:
        draw_character(d,245,1090,.86,progress*math.pi*2,action,"fear" if action=="fear" else "normal")
        if any(k in t for k in ("biru","merah","teman","sahabat","rival","bersama")):
            draw_character(d,515,1090,.70,progress*math.pi*2,"idle",color=(47,81,130,255))
    if action=="fear" and progress>.72:
        import random
        r=random.Random(index*1000+int(progress*100)); shifted=Image.new("RGB",(W,H),(0,0,0)); shifted.paste(bg,(r.randint(-8,8),r.randint(-6,6))); bg=shifted
    zoom=1+((.075*progress) if index%4==2 else (.035*progress if index%3==1 else .018*math.sin(progress*math.pi)))
    if zoom>1.005:
        nw,nh=int(W*zoom),int(H*zoom); bg=bg.resize((nw,nh),Image.Resampling.BICUBIC)
        drift=int(math.sin(progress*math.pi*2+index)*10)
        ox=max(0,min(nw-W,(nw-W)//2+drift)); oy=max(0,min(nh-H,(nh-H)//2))
        bg=bg.crop((ox,oy,ox+W,oy+H))
    return bg

def render_cartoon_video(beats,durations,output,plan=None):
    if not beats or len(beats)!=len(durations): raise ValueError("Beat/duration tidak cocok untuk renderer kartun.")
    plan=plan or {}
    cmd=["ffmpeg","-y","-hide_banner","-loglevel","error","-f","rawvideo","-pixel_format","rgb24","-video_size",f"{W}x{H}","-framerate",str(FPS),"-i","pipe:0","-an","-c:v","libx264","-preset","veryfast","-crf","22","-pix_fmt","yuv420p","-movflags","+faststart",output.as_posix()]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    try:
        assert proc.stdin; total=0
        for i,(beat,duration) in enumerate(zip(beats,durations)):
            count=max(12,int(round(float(duration)*FPS)))
            for frame in range(count):
                img=render_frame(beat,i,frame/max(1,count-1),plan); proc.stdin.write(img.tobytes()); total+=1
            print(f"[MyuuAI] LOCAL CARTOON: scene {i+1}/{len(beats)} rendered ({count} frames)",flush=True)
        proc.stdin.close(); err=proc.stderr.read().decode("utf-8","replace") if proc.stderr else ""; code=proc.wait(timeout=900)
        if code: raise RuntimeError("FFmpeg cartoon render failed: "+err[-1000:])
        if total<len(beats)*12 or not output.exists() or output.stat().st_size<10000: raise RuntimeError("Cartoon video output incomplete")
        return output
    except Exception:
        try:
            if proc.stdin and not proc.stdin.closed: proc.stdin.close()
        except Exception: pass
        proc.kill(); proc.wait(); raise
