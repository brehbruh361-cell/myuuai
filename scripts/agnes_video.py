"""Reference-led 2D cartoon story video pipeline for MyuuAI.

Production path: Agnes Image 2.5 Flash creates a reusable character bible image
and one illustrated scene keyframe per beat; Agnes Video 2.5 Flash animates
each scene from those references. No generic stickman fallback is used here.
"""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

API_ROOT = "https://apihub.agnes-ai.com"
IMAGE_MODEL = "agnes-image-2.5-flash"
VIDEO_MODEL = "agnes-video-2.5-flash"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "MyuuAI-Reference-Animation/2.0"})


def enabled() -> bool:
    return (
        os.getenv("AGNES_VIDEO_ENABLED", "0").strip() == "1"
        and bool(os.getenv("AGNES_API_KEY", "").strip())
    )


def _headers() -> dict:
    key = os.getenv("AGNES_API_KEY", "").strip()
    if not key:
        raise RuntimeError("AGNES_API_KEY belum diatur; produksi video AI dibatalkan.")
    return {"Authorization": "Bearer " + key, "Content-Type": "application/json"}


def _request(method: str, url: str, *, timeout: int = 120, **kwargs) -> dict:
    response = SESSION.request(method, url, headers=_headers(), timeout=timeout, **kwargs)
    try:
        payload = response.json()
    except ValueError:
        payload = {"error": response.text[:500]}
    if not response.ok:
        detail = payload.get("detail") or payload.get("error") or "request failed"
        raise RuntimeError(f"Agnes API HTTP {response.status_code}: {str(detail)[:300]}")
    if isinstance(payload, dict) and str(payload.get("status", "")).lower() in {
        "failed", "error", "cancelled"
    }:
        raise RuntimeError("Agnes mengembalikan status gagal.")
    return payload if isinstance(payload, dict) else {}


def _download(url: str, target: Path, *, minimum_bytes: int = 3000) -> Path:
    parsed = urlparse(str(url))
    if parsed.scheme != "https" or not parsed.netloc:
        raise RuntimeError("Agnes mengembalikan URL media yang tidak aman/tidak valid.")
    with SESSION.get(str(url), timeout=240, stream=True) as response:
        response.raise_for_status()
        with target.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    handle.write(chunk)
    if not target.exists() or target.stat().st_size < minimum_bytes:
        raise RuntimeError("Media hasil Agnes kosong atau terlalu kecil.")
    return target


def _image_url(payload: dict) -> str:
    items = payload.get("data") or []
    item = items[0] if items and isinstance(items[0], dict) else {}
    url = item.get("url")
    if url and urlparse(str(url)).scheme == "https":
        return str(url)
    raise RuntimeError("Agnes Image tidak mengembalikan URL gambar HTTPS.")


def _generate_image(prompt: str, output: Path, references: list[str] | None = None) -> str:
    extra = {"response_format": "url"}
    if references:
        extra["image"] = references[:3]
    payload = {
        "model": IMAGE_MODEL,
        "prompt": prompt,
        "size": "1K",
        "ratio": "9:16",
        "extra_body": extra,
    }
    result = _request(
        "POST", API_ROOT + "/v1/images/generations",
        json=payload, timeout=360,
    )
    url = _image_url(result)
    _download(url, output)
    return url


def _character_prompt(plan: dict) -> str:
    bible = str(plan.get("character_bible") or "").strip()
    if not bible:
        bible = (
            "One recurring main hero with a large round pale face, expressive dark oval eyes, "
            "a black hoodie and slim simple limbs; one recurring mysterious shadow figure."
        )
    return (
        "Create a professional CHARACTER MODEL SHEET for one consistent 2D animated web-series. "
        "Character canon to preserve exactly: " + bible[:1800] + ". "
        "Visual direction based on polished vertical 2D cartoon story shorts: oversized rounded "
        "heads, expressive large eyes and readable mouths, compact simple bodies, slender clean "
        "limbs, recognizable clothing silhouettes, thick tidy dark outlines, smooth flat colors "
        "with gentle cel shading. Each recurring character must be clearly separated and shown "
        "full-body plus three small facial-expression studies. Deep indigo/purple studio backdrop "
        "with soft rim light. Maintain the exact same hairstyle, face shape, eye style, body "
        "proportions, clothes and colors across every view. Beautiful hand-drawn 2D vector-cartoon "
        "finish, high clarity, not photorealistic, not 3D. One single model sheet, no panels with "
        "different art styles. ABSOLUTELY NO text, labels, letters, numbers, logos or watermark."
    )


def _scene_image_prompt(plan: dict, beat: dict, index: int) -> str:
    visual = str(beat.get("image_prompt") or beat.get("caption") or "")[:1400]
    narration = str(beat.get("narration") or "")[:500]
    motion = str(beat.get("motion_direction") or "")[:500]
    title = str(plan.get("title") or "MyuuAI animated story")[:120]
    return (
        "Create one finished frame from the same polished 2D cartoon animated series. "
        "The supplied reference image is the official character model sheet: reproduce those "
        "characters faithfully, including face shape, eyes, hair, clothing, body proportions, "
        "outline thickness and exact colors. Episode: " + title + ". Scene " + str(index + 1) + ". "
        "Visual action and environment: " + visual + ". Story context: " + narration + ". "
        "Character pose/action to depict: " + motion + ". "
        "Use a detailed, coherent environment with foreground, middle-ground and background; "
        "dramatic cinematic lighting; readable facial emotion; carefully staged 2D composition; "
        "smooth flat-color illustration with subtle cel shading and clean outlines. Use a different "
        "camera composition when the beat calls for close-up, medium shot or wide shot. Vertical "
        "9:16 composition. The result must look like a frame from a high-quality animated cartoon "
        "episode, NOT a minimal line-only stick figure, NOT a collage, NOT a slideshow layout, "
        "NOT photorealistic and NOT 3D. Leave clean areas for later subtitles. Do not draw any text, "
        "captions, speech bubbles, interface, letters, numbers, logos or watermarks."
    )


def _video_prompt(plan: dict, beat: dict, index: int) -> str:
    motion = str(beat.get("motion_direction") or "The character moves naturally")[:600]
    narration = str(beat.get("narration") or "")[:500]
    visual = str(beat.get("image_prompt") or beat.get("caption") or "")[:900]
    return (
        "Create a continuous, genuinely animated 2D cartoon story shot. <Picture 1> is the "
        "scene's visual and composition reference; <Picture 2> is the official character design "
        "sheet. Preserve the character identity, face, eyes, clothing, colors, proportions and "
        "2D illustration style exactly. Animate the scene rather than holding a still image: "
        "clear body acting, head turns, eye direction, blinking, arm and leg gestures, emotional "
        "facial changes, secondary motion in hair/clothes/props, and natural environmental motion. "
        "Use purposeful cinematic camera movement (push-in, pull-back, pan, tracking or a cut-like "
        "reframe) appropriate to the action. Scene description: " + visual + ". "
        "Exact action direction: " + motion + ". Context: " + narration + ". "
        "Keep the scene readable and coherent, with no character morphing, no duplicate limbs, "
        "no sudden costume changes, no text, no subtitles, no logos, no watermark, no slideshow "
        "or still-frame effect. Polished hand-drawn 2D vector-cartoon animation."
    )


def _allocate_scene_seconds(durations: list[float]) -> list[int]:
    if not durations:
        raise RuntimeError("Storyboard kosong; tidak ada adegan untuk dianimasikan.")
    count = len(durations)
    if count * 4 > 60 or count * 12 < 45:
        raise RuntimeError("Jumlah adegan tidak cocok untuk video vertikal berdurasi 45–60 detik.")
    target = max(count * 4, min(count * 12, int(round(sum(float(x) for x in durations)))))
    target = max(45, min(60, target))
    weights = [max(0.1, float(x)) for x in durations]
    total = sum(weights)
    raw = [target * value / total for value in weights]
    seconds = [max(4, min(12, int(value))) for value in raw]
    while sum(seconds) < target:
        candidates = [i for i, value in enumerate(seconds) if value < 12]
        if not candidates:
            break
        chosen = max(candidates, key=lambda i: raw[i] - seconds[i])
        seconds[chosen] += 1
    while sum(seconds) > target:
        candidates = [i for i, value in enumerate(seconds) if value > 4]
        if not candidates:
            break
        chosen = max(candidates, key=lambda i: seconds[i] - raw[i])
        seconds[chosen] -= 1
    if sum(seconds) != target:
        raise RuntimeError("Tidak dapat membagi durasi 45–60 detik ke adegan video.")
    return seconds


def render_agnes_video(plan: dict, durations: list[float], workdir: Path) -> Path | None:
    """Generate illustrated keyframes, then animate every scene with Agnes Video Flash."""
    if not enabled():
        return None
    beats = plan.get("beats") or []
    if len(beats) != len(durations):
        raise RuntimeError("Jumlah storyboard dan durasi animasi tidak cocok.")
    if len(beats) != 8:
        raise RuntimeError("Autopilot AI membutuhkan tepat 8 adegan untuk episode 45–60 detik.")

    # Step 1: create a reusable visual identity reference.
    character_path = workdir / "character-model-sheet.png"
    character_url = _generate_image(_character_prompt(plan), character_path)
    (workdir / "character-model-sheet.url").write_text(character_url, encoding="utf-8")
    print("[MyuuAI] ART DIRECTOR: character model sheet berhasil dibuat.", flush=True)

    # Step 2: generate a scene-specific illustrated keyframe for every beat.
    scene_urls: list[str] = []
    for index, beat in enumerate(beats):
        image_path = workdir / f"scene-keyframe-{index + 1:02d}.png"
        image_url = _generate_image(
            _scene_image_prompt(plan, beat, index),
            image_path,
            references=[character_url],
        )
        scene_urls.append(image_url)
        print(f"[MyuuAI] ART DIRECTOR: ilustrasi adegan {index + 1}/8 selesai.", flush=True)

    # Step 3: animate the scene references; keep free-tier submissions paced.
    scene_seconds = _allocate_scene_seconds(durations)
    clips: list[Path] = []
    last_submit = 0.0
    for index, (beat, seconds, scene_url) in enumerate(zip(beats, scene_seconds, scene_urls)):
        wait = 65.0 - (time.monotonic() - last_submit)
        if last_submit and wait > 0:
            print(f"[MyuuAI] VIDEO AI: jeda batas free-tier {int(wait)} detik.", flush=True)
            time.sleep(wait)

        payload = {
            "model": VIDEO_MODEL,
            "prompt": _video_prompt(plan, beat, index),
            "mode": "reference",
            "seconds": str(seconds),
            "size": "720P",
            "aspect_ratio": "9:16",
            "images": [scene_url, character_url],
            "n": 1,
        }
        print(f"[MyuuAI] VIDEO AI: menganimasikan adegan {index + 1}/8 ({seconds} detik).", flush=True)
        created = _request("POST", API_ROOT + "/v1/videos", json=payload, timeout=120)
        last_submit = time.monotonic()
        video_id = created.get("video_id")
        if not video_id and isinstance(created.get("data"), dict):
            video_id = created["data"].get("video_id")
        if not video_id:
            video_id = created.get("id")
        if not video_id:
            raise RuntimeError("Agnes Video tidak mengembalikan video_id.")

        result: dict = {}
        deadline = time.monotonic() + 900
        while time.monotonic() < deadline:
            result = _request(
                "GET", API_ROOT + "/agnesapi",
                params={"video_id": str(video_id), "model_name": VIDEO_MODEL},
                timeout=90,
            )
            status = str(result.get("status") or "").lower()
            if status in {"completed", "succeeded", "success", "done"}:
                break
            if status in {"failed", "error", "cancelled"}:
                raise RuntimeError(
                    f"Agnes Video gagal pada adegan {index + 1}: "
                    + str(result.get("error") or status)[:220]
                )
            time.sleep(15)
        else:
            raise TimeoutError(f"Agnes Video melewati batas 15 menit pada adegan {index + 1}.")

        video_url = result.get("url") or result.get("video_url")
        if not video_url:
            raise RuntimeError(f"Agnes Video selesai tetapi URL adegan {index + 1} kosong.")
        raw_path = workdir / f"scene-ai-raw-{index + 1:02d}.mp4"
        _download(str(video_url), raw_path, minimum_bytes=12000)

        clip_path = workdir / f"scene-ai-{index + 1:02d}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", raw_path.as_posix(),
            "-vf", "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,fps=24,setsar=1",
            "-t", str(seconds), "-an", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "23", "-pix_fmt", "yuv420p", clip_path.as_posix(),
        ], check=True, timeout=360)
        if not clip_path.exists() or clip_path.stat().st_size < 10000:
            raise RuntimeError(f"Normalisasi video AI adegan {index + 1} gagal.")
        clips.append(clip_path)
        print(f"[MyuuAI] VIDEO AI: adegan {index + 1}/8 lolos normalisasi.", flush=True)

    concat_list = workdir / "scene-ai-concat.txt"
    concat_list.write_text(
        "".join("file '" + p.as_posix().replace("'", "'\\''") + "'\n" for p in clips),
        encoding="utf-8",
    )
    output = workdir / "myuuai-illustrated-ai-story.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", concat_list.as_posix(),
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", output.as_posix(),
    ], check=True, timeout=900)
    if not output.exists() or output.stat().st_size < 10000:
        raise RuntimeError("Gabungan adegan AI kosong.")
    actual = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", output.as_posix()],
        capture_output=True, text=True, check=True, timeout=30,
    )
    actual_duration = float(actual.stdout.strip() or 0)
    if not 45 <= actual_duration <= 60:
        raise RuntimeError(f"Durasi video AI {actual_duration:.1f}s di luar batas 45–60 detik.")
    return output
