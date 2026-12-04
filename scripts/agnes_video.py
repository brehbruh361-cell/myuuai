"""Opt-in connector for Agnes Video 2.5 Flash (limited-time free trial model only).

No paid video model is ever selected. The provider is disabled unless both
AGNES_VIDEO_ENABLED=1 and AGNES_API_KEY are explicitly configured.
"""
from __future__ import annotations

import base64
import os
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

API_ROOT = "https://apihub.agnes-ai.com"
MODEL = "agnes-video-2.5-flash"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "MyuuAI-Video-Connector/1.0"})


def enabled() -> bool:
    return os.getenv("AGNES_VIDEO_ENABLED", "0").strip() == "1" and bool(os.getenv("AGNES_API_KEY", "").strip())


def _request(method: str, url: str, **kwargs) -> dict:
    key = os.getenv("AGNES_API_KEY", "").strip()
    headers = dict(kwargs.pop("headers", {}))
    headers["Authorization"] = "Bearer " + key
    if method.upper() == "POST":
        headers["Content-Type"] = "application/json"
    response = SESSION.request(method, url, headers=headers, timeout=90, **kwargs)
    try:
        payload = response.json()
    except ValueError:
        payload = {"error": response.text[:500]}
    if not response.ok:
        # Do not include request headers/API key in any exception or log.
        raise RuntimeError(f"Agnes video API HTTP {response.status_code}: {payload.get('error', 'request failed')}")
    if isinstance(payload, dict) and str(payload.get("status", "")).lower() in {"failed", "error"}:
        raise RuntimeError("Agnes video generation returned failed status.")
    return payload if isinstance(payload, dict) else {}


def _make_prompt(beat: dict, index: int) -> str:
    visual = str(beat.get("image_prompt") or beat.get("caption") or "A stickman story scene")[:1100]
    motion = str(beat.get("motion_direction") or "The character moves naturally")[:400]
    narration = str(beat.get("narration") or "")[:500]
    return (
        "Create a polished vertical 2D animated story clip in 9:16 format. "
        "Use the supplied first frame as the exact visual and character reference. "
        "Keep the same simple hand-drawn stickman design, head size, body proportions, "
        "line weight and character colors for the entire clip. Animate visible body motion: "
        "walking/running, arm gestures, leg movement, facial expression and natural secondary motion. "
        "Move the environment and camera subtly with cinematic parallax. "
        "Keep the scene clean and colorful with dramatic lighting. No still-photo look, "
        "no slideshow, no titles, no subtitles, no letters, no watermark. "
        f"Scene {index + 1}: {visual}. Character action: {motion}. Story context: {narration}"
    )


def render_agnes_video(plan: dict, durations: list[float], workdir: Path) -> Path | None:
    """Return a normalized AI-generated vertical video; None means connector disabled."""
    if not enabled():
        print("[MyuuAI] VIDEO AI: Agnes belum diaktifkan; memakai renderer animasi lokal gratis.", flush=True)
        return None

    # Local import keeps the app usable when the provider connector is disabled.
    from animation_engine import render_keyframe

    clips: list[Path] = []
    last_submit = 0.0
    beats = plan.get("beats") or []
    if len(beats) != len(durations):
        raise RuntimeError("Agnes connector: jumlah beat dan durasi tidak cocok.")

    for index, (beat, duration) in enumerate(zip(beats, durations)):
        # Public free/default access is documented at about 1 executable request/minute.
        wait = 65.0 - (time.monotonic() - last_submit)
        if last_submit and wait > 0:
            print(f"[MyuuAI] VIDEO AI: menjaga batas free-tier ({int(wait)} detik).", flush=True)
            time.sleep(wait)

        keyframe_path = workdir / f"agnes-keyframe-{index+1}.png"
        render_keyframe(beat, index, 0.0).save(keyframe_path, format="PNG", optimize=True)
        image_b64 = base64.b64encode(keyframe_path.read_bytes()).decode("ascii")
        seconds = str(max(4, min(12, int(round(float(duration))))))
        payload = {
            "model": MODEL,
            "prompt": _make_prompt(beat, index),
            "mode": "keyframe",
            "seconds": seconds,
            "size": "720P",
            "aspect_ratio": "9:16",
            "first_frame": "data:image/png;base64," + image_b64,
            "n": 1,
        }
        print(f"[MyuuAI] VIDEO AI: mengirim adegan {index+1}/{len(beats)} ke model free Flash.", flush=True)
        created = _request("POST", API_ROOT + "/v1/videos", json=payload)
        last_submit = time.monotonic()
        video_id = created.get("video_id") or created.get("id")
        if not video_id:
            data = created.get("data") if isinstance(created.get("data"), dict) else {}
            video_id = data.get("video_id") or data.get("id")
        if not video_id:
            raise RuntimeError("Agnes tidak mengembalikan video_id.")

        result = {}
        deadline = time.monotonic() + 900
        while time.monotonic() < deadline:
            result = _request(
                "GET", API_ROOT + "/agnesapi",
                params={"video_id": str(video_id), "model_name": MODEL},
            )
            status = str(result.get("status") or "").lower()
            if status in {"completed", "succeeded", "success", "done"}:
                break
            if status in {"failed", "error", "cancelled"}:
                raise RuntimeError(f"Agnes gagal membuat adegan {index+1} (status {status}).")
            time.sleep(15)
        else:
            raise TimeoutError(f"Agnes tidak selesai membuat adegan {index+1} dalam 15 menit.")

        video_url = result.get("video_url") or result.get("url")
        if not video_url and isinstance(result.get("metadata"), dict):
            video_url = result["metadata"].get("url")
        if not video_url and isinstance(result.get("data"), dict):
            video_url = result["data"].get("video_url") or result["data"].get("url")
        if not video_url or urlparse(str(video_url)).scheme not in {"https", "http"}:
            raise RuntimeError("Agnes selesai tetapi URL video tidak valid.")
        raw_path = workdir / f"agnes-raw-{index+1}.mp4"
        with SESSION.get(str(video_url), timeout=180, stream=True) as response:
            response.raise_for_status()
            with raw_path.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=1024*1024):
                    if chunk:
                        handle.write(chunk)
        if raw_path.stat().st_size < 12000:
            raise RuntimeError(f"File video AI adegan {index+1} kosong atau terlalu kecil.")

        clip_path = workdir / f"agnes-clip-{index+1}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", raw_path.as_posix(),
            "-an", "-vf",
            "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,fps=24,setsar=1",
            "-t", seconds, "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
            "-pix_fmt", "yuv420p", "-an", clip_path.as_posix(),
        ], check=True, timeout=300)
        if not clip_path.exists() or clip_path.stat().st_size < 10000:
            raise RuntimeError(f"Normalisasi klip AI adegan {index+1} gagal.")
        clips.append(clip_path)
        print(f"[MyuuAI] VIDEO AI: adegan {index+1}/{len(beats)} selesai.", flush=True)

    concat_list = workdir / "agnes-concat.txt"
    concat_list.write_text("".join(f"file '{p.as_posix()}'\n" for p in clips), encoding="utf-8")
    output = workdir / "animated-scenes-ai.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", concat_list.as_posix(),
        "-vf", "tpad=stop_mode=clone:stop_duration=2,setsar=1",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", output.as_posix(),
    ], check=True, timeout=600)
    if not output.exists() or output.stat().st_size < 10000:
        raise RuntimeError("Gabungan video AI kosong.")
    return output
