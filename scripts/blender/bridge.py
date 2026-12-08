import json, os, shutil, subprocess, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "bridge_config.json"
WORK = ROOT / "work"

def load_config():
    if CONFIG.exists():
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    print("=== Setup MyuuAI Blender Bridge ===")
    worker_url = input("Worker URL [https://myuuai.muhmusin13.workers.dev]: ").strip()
    if not worker_url:
        worker_url = "https://myuuai.muhmusin13.workers.dev"
    token = input("APP_ACCESS_TOKEN (lihat Settings MyuuAI; kosong jika tidak dipakai): ").strip()
    blender = input("Lokasi blender.exe (kosongkan untuk deteksi otomatis): ").strip()
    cfg = {"worker_url": worker_url, "access_token": token, "blender_exe": blender}
    CONFIG.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    print("Konfigurasi disimpan:", CONFIG)
    return cfg

def api(path, payload=None):
    cfg=load_config()
    data=json.dumps(payload or {}).encode()
    headers={"Content-Type":"application/json"}
    if cfg.get("access_token"):
        headers["X-MyuuAI-Token"]=cfg["access_token"]
    req=urllib.request.Request(cfg["worker_url"].rstrip("/") + path, data=data if payload is not None else None,
        headers=headers)
    with urllib.request.urlopen(req, timeout=60) as res: return json.loads(res.read())

def find_blender():
    cfg=load_config()
    p=cfg.get("blender_exe")
    if p and Path(p).exists(): return p
    found=shutil.which("blender")
    if found: return found
    roots=[Path(os.environ.get("ProgramFiles","C:/Program Files"))/"Blender Foundation"]
    for root in roots:
        if root.exists():
            candidates=sorted(root.glob("Blender*/blender.exe"), reverse=True)
            if candidates: return str(candidates[0])
    raise RuntimeError("Blender.exe tidak ditemukan. Isi blender_exe di bridge_config.json")
def main():
    WORK.mkdir(exist_ok=True)
    cfg=load_config()
    print("MyuuAI Blender Bridge aktif. Menunggu job...", flush=True)
    while True:
        jid=None
        try:
            data=api("/api/blender/claim",{})
            job=data.get("job")
            if not job:
                time.sleep(4); continue
            jid=job["id"]; print("Render:",jid,flush=True)
            jobfile=WORK/(jid+".json"); out=WORK/(jid+".mp4")
            jobfile.write_text(json.dumps({**job,"output":str(out)}),encoding="utf-8")
            script=ROOT/"render_job.py"
            subprocess.run([find_blender(),"-b","--python",str(script),"--",str(jobfile)],check=True)
            if not out.exists(): raise RuntimeError("Blender selesai tetapi MP4 tidak ditemukan")
            api("/api/blender/finish",{"id":jid,"status":"complete","video_url":""})
            print("Selesai:",out,flush=True)
        except Exception as e:
            print("Bridge error:",e,flush=True)
            if jid:
                try: api("/api/blender/finish",{"id":jid,"status":"failed","error":str(e)})
                except Exception as finish_error: print("Cannot report failure:",finish_error,flush=True)
            time.sleep(5)
if __name__=="__main__": main()
