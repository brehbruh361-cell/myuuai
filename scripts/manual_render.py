#!/usr/bin/env python3
"""On-demand, free-first MyuuAI 2D cartoon renderer.

Jobs come from the Cloudflare D1 queue. Story planning uses the existing
Workers AI endpoint; video frames are rendered locally on a free GitHub
Actions runner with Pillow + FFmpeg. No paid video-generation API is called.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import autopilot as engine  # Reuse MyuuAI's tested TTS, subtitles and sound pipeline.
from cartoon_engine import render_cartoon_video

WORKER = os.getenv("MYUUAI_WORKER_URL", "https://myuuai.muhmusin13.workers.dev").rstrip("/")
TOKEN = os.getenv("MYUUAI_ACCESS_TOKEN", "").strip()


def log(message: str) -> None:
    print("[MyuuAI Free Render] " + str(message), flush=True)


def fallback_plan(job: dict) -> dict:
    topic = re.sub(r"\s+", " ", str(job.get("prompt") or "topik pilihanmu")).strip()[:260]
    style = str(job.get("visual_style") or "2D cartoon animation")
    duration = int(job.get("duration_seconds") or 60)
    topic_short = topic[:110]
    base_scripts = [
        f"Kita akan melihat {topic_short}. Perhatikan setiap tahap.",
        "Pertama, kenali bagian utama dan fungsi dasarnya.",
        "Kamera mendekat untuk memperlihatkan detail yang penting.",
        "Setiap bagian bergerak mengikuti urutan yang jelas.",
        "Di tahap ini, seluruh bagian mulai bekerja bersama.",
        "Bandingkan keadaan awal dengan perubahan yang terjadi.",
        "Kini hasilnya terlihat sebagai satu rangkaian yang utuh.",
        "Itulah ringkasan topik ini. Sampai jumpa lagi."
    ]
    medium_details = [
        "Kita mulai dari gambaran umum sebelum melihat bagian yang lebih kecil.",
        "Bentuk dan susunannya membantu menjelaskan fungsi setiap komponen.",
        "Perhatikan hubungan antara gerakan, bentuk, dan hasil yang muncul.",
        "Urutan ini penting supaya setiap tahap mudah diikuti.",
        "Gerakan yang saling terhubung membuat proses berlangsung dengan teratur.",
        "Perubahan kecil dapat memberi dampak pada hasil akhirnya.",
        "Semua tahap tadi saling melengkapi dan membentuk satu proses.",
        "Sekarang kamu sudah melihat alurnya dari awal hingga akhir."
    ]
    long_details = [
        "Contoh visual ini membuat topik yang rumit menjadi lebih mudah dipahami.",
        "Setiap komponen memiliki tugas yang berbeda tetapi saling berkaitan.",
        "Kamera mengikuti perubahan supaya detailnya tetap terlihat jelas.",
        "Kita bisa melihat penyebab dan akibat dalam satu urutan.",
        "Bagian yang bergerak menunjukkan bagaimana proses utama berlangsung.",
        "Hasil akhir memperlihatkan pengaruh dari semua langkah sebelumnya.",
        "Inilah alasan setiap tahapan perlu terjadi secara berurutan.",
        "Coba ingat kembali perubahan yang paling penting dalam penjelasan ini."
    ]
    extra_details = [
        "Perhatikan kembali peran setiap bagian dalam keseluruhan sistem.",
        "Urutan yang konsisten membantu menjelaskan mengapa hasilnya bisa berbeda.",
        "Gerakan dan perubahan tersebut memperlihatkan hubungan sebab dan akibat.",
        "Setelah memahami bagian ini, tahap berikutnya akan terasa lebih mudah.",
        "Seluruh elemen bekerja bersama untuk menghasilkan perubahan yang terlihat.",
        "Perbandingan ini menegaskan apa yang terjadi pada setiap tahap.",
        "Gambaran besarnya kini terlihat lebih sederhana dan lebih jelas.",
        "Kamu bisa menggunakan pemahaman ini saat melihat contoh di dunia nyata."
    ]
    scripts = list(base_scripts)
    if duration >= 45:
        scripts = [base_scripts[i] + " " + medium_details[i] for i in range(8)]
    if duration >= 75:
        scripts = [scripts[i] + " " + long_details[i] for i in range(8)]
    if duration >= 105:
        scripts = [scripts[i] + " " + extra_details[i] for i in range(8)]
    captions = [
        "Gambaran awal", "Kenali bagian utama", "Lihat detailnya", "Ikuti prosesnya",
        "Semua mulai bergerak", "Perhatikan hasilnya", "Satu kesatuan proses", "Sampai jumpa"
    ]
    visuals = [
        "Opening wide shot introducing the topic: " + topic,
        "A close-up view of the key parts related to: " + topic,
        "Camera moves closer to reveal important details about: " + topic,
        "A clear step-by-step visual process illustrating: " + topic,
        "The main components move together to demonstrate: " + topic,
        "Before-and-after comparison illustrating the result of: " + topic,
        "Pull back to show the complete process of: " + topic,
        "A clear final composition about: " + topic
    ]
    motions = [
        "Slow camera push-in; presenter gestures toward the main subject.",
        "Camera pans across the main parts; each part receives a small highlight.",
        "Smooth close-up; the key object rotates slightly as the camera tracks it.",
        "Parts move in sequence with visible cause and effect; camera follows the motion.",
        "The main mechanism moves continuously; presenter points to the moving parts.",
        "The final result appears; camera arcs gently to reveal the whole scene.",
        "Camera pulls back while the scene elements settle into one complete composition.",
        "Presenter turns toward the viewer, gestures once, then holds a clean final pose."
    ]
    return {
        "title": "MyuuAI — " + topic[:70],
        "description": "Animasi 2D original tentang " + topic,
        "duration_seconds": duration,
        "music_prompt": "",
        "character_bible": str(job.get("character_bible") or ""),
        "beats": [
            {
                "duration_seconds": max(3, duration / 8),
                "narration": scripts[i],
                "caption": captions[i],
                "image_prompt": visuals[i] + ". Art direction: " + style,
                "motion_direction": motions[i]
            }
            for i in range(8)
        ],
        "narration": " ".join(scripts)
    }


def get_plan(job: dict) -> dict:
    duration = min(120, max(30, int(job.get("duration_seconds") or 60)))
    body = {
        "topic": str(job.get("prompt") or "")[:4000],
        "duration_seconds": duration,
        "language": str(job.get("language") or "Bahasa Indonesia"),
        "visual_style": str(job.get("visual_style") or "2D cinematic cartoon animation, expressive characters, colorful detailed backgrounds"),
        "character_bible": str(job.get("character_bible") or "")[:1800],
        "model": "llama-small"
    }
    try:
        response = engine.api("POST", "/api/vox/plan", json_body=body, timeout=240)
        plan = response.get("plan") if isinstance(response, dict) else None
        if isinstance(plan, dict) and isinstance(plan.get("beats"), list) and len(plan["beats"]) == 8:
            plan["character_bible"] = body["character_bible"]
            plan["narration"] = " ".join(
                str(beat.get("narration") or "") for beat in plan["beats"]
            ).strip() or str(plan.get("narration") or "")
            if plan["narration"].strip():
                log("AI storyboard aktif melalui Workers AI.")
                return plan
        log("Storyboard AI tidak lengkap; memakai storyboard cadangan lokal.")
    except Exception as exc:
        log("Workers AI tidak tersedia; memakai storyboard cadangan lokal: " + str(exc)[:240])
    return fallback_plan(job)


def probe_media(path: Path) -> tuple[float, int, int, bool, bool]:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration:stream=codec_type,width,height",
            "-of", "json", path.as_posix()
        ],
        check=True, capture_output=True, text=True, timeout=60
    )
    data = json.loads(result.stdout or "{}")
    streams = data.get("streams") or []
    video = next((item for item in streams if item.get("codec_type") == "video"), {})
    has_audio = any(item.get("codec_type") == "audio" for item in streams)
    duration = float((data.get("format") or {}).get("duration") or 0)
    return duration, int(video.get("width") or 0), int(video.get("height") or 0), bool(video), has_audio


def render_job(job: dict) -> tuple[Path, dict]:
    plan = get_plan(job)
    beats = plan["beats"]
    narration = str(plan.get("narration") or "").strip()
    if len(beats) != 8 or len(narration.split()) < 25:
        raise RuntimeError("Naskah produksi tidak cukup untuk membuat video.")
    requested = min(120, max(30, int(job.get("duration_seconds") or 60)))

    workdir_obj = tempfile.TemporaryDirectory(prefix="myuuai-free-render-")
    workdir = Path(workdir_obj.name)
    try:
        log("Membuat narasi dengan TTS gratis dan fallback offline...")
        voice = engine.synthesize_voice(narration, workdir)
        voice_duration = engine.probe_duration(voice)
        if voice_duration < 8:
            raise RuntimeError("Audio narasi terlalu pendek atau kosong.")
        total_duration = min(120.0, max(8.0, voice_duration))
        if total_duration > requested * 1.35:
            raise RuntimeError(
                f"Narasi {total_duration:.1f} detik terlalu panjang untuk target {requested} detik."
            )
        log(f"Audio narasi siap: {voice_duration:.1f} detik.")

        weights = [max(1.0, float(beat.get("duration_seconds") or 1)) for beat in beats]
        weight_sum = sum(weights)
        durations = [total_duration * weight / weight_sum for weight in weights]
        durations[-1] += total_duration - sum(durations)

        captions = workdir / "captions.ass"
        metadata_path = workdir / "narration-edge.jsonl"
        engine.make_ass(plan, durations, captions, metadata_path=metadata_path)
        sfx = engine.make_sound_effect_track(plan, total_duration, workdir / "sound-effects.wav")

        base_video = workdir / "cartoon-scenes.mp4"
        log("Menggambar dan menganimasikan 8 adegan 2D frame demi frame...")
        render_cartoon_video(beats, durations, base_video, plan=plan)
        if not base_video.exists() or base_video.stat().st_size < 10000:
            raise RuntimeError("Renderer kartun tidak menghasilkan video adegan yang valid.")

        output = workdir / "myuuai-free-render.mp4"
        filter_graph = [
            f"[0:v]fps=30,ass={captions.as_posix()},scale=1080:1920:flags=lanczos,format=yuv420p[vout]",
            "[1:a]volume=1.0[voice]",
            "[2:a]volume=0.22[sfx]",
            "[voice][sfx]amix=inputs=2:duration=first:dropout_transition=2[a0];"
            "[a0]loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
        ]
        command = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", base_video.as_posix(), "-i", voice.as_posix(), "-i", sfx.as_posix(),
            "-filter_complex", ";".join(filter_graph),
            "-map", "[vout]", "-map", "[aout]", "-t", f"{total_duration:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
            "-maxrate", "1800k", "-bufsize", "3600k",
            "-r", "30", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-ar", "44100",
            "-movflags", "+faststart", output.as_posix()
        ]
        log("Merakit MP4 vertikal, subtitle dan efek suara...")
        subprocess.run(command, check=True, timeout=1800)
        duration, width, height, has_video, has_audio = probe_media(output)
        if not has_video or not has_audio or width < 720 or height < 1280 or duration < 8:
            raise RuntimeError(
                f"Quality check gagal: video={has_video}, audio={has_audio}, "
                f"resolusi={width}x{height}, durasi={duration:.1f}s."
            )

        if output.stat().st_size > 58_000_000:
            compressed = workdir / "myuuai-free-render-compressed.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", output.as_posix(), "-c:v", "libx264", "-preset", "veryfast",
                    "-b:v", "1050k", "-maxrate", "1200k", "-bufsize", "2400k",
                    "-c:a", "aac", "-b:a", "80k", "-movflags", "+faststart",
                    compressed.as_posix()
                ],
                check=True, timeout=900
            )
            output = compressed
        if output.stat().st_size > 60_000_000:
            raise RuntimeError("MP4 lebih dari 60 MB setelah kompresi; upload dibatalkan.")
        final_duration, final_width, final_height, _, _ = probe_media(output)
        artifact_dir = ROOT / "artifacts"
        artifact_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = artifact_dir / ("myuuai-" + str(job["id"]) + ".mp4")
        shutil.copy2(output, artifact_path)
        return artifact_path, {
            "title": str(plan.get("title") or "MyuuAI Video")[:100],
            "duration_seconds": round(final_duration, 2),
            "width": final_width,
            "height": final_height,
            "size_bytes": artifact_path.stat().st_size
        }
    finally:
        workdir_obj.cleanup()


def publish_release(video_path: Path, job_id: str, title: str) -> str:
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    token = os.getenv("GH_TOKEN", "").strip() or os.getenv("GITHUB_TOKEN", "").strip()
    if not repo or not token:
        raise RuntimeError("GitHub Actions belum memberi izin rilis (GITHUB_REPOSITORY/GH_TOKEN).")
    tag = "myuuai-render-" + re.sub(r"[^A-Za-z0-9-]", "-", job_id)
    subprocess.run(
        [
            "gh", "release", "create", tag, video_path.as_posix(),
            "--title", ("MyuuAI: " + title)[:120],
            "--notes", "Video dibuat oleh renderer animasi 2D gratis MyuuAI. Tidak memakai kredit video berbayar.",
            "--prerelease",
            "--target", os.getenv("GITHUB_SHA", "main")
        ],
        cwd=ROOT, check=True, timeout=300
    )
    return f"https://github.com/{repo}/releases/download/{tag}/{video_path.name}"


def main() -> None:
    if not WORKER.startswith("https://"):
        raise RuntimeError("MYUUAI_WORKER_URL harus berupa URL HTTPS.")
    if not TOKEN:
        raise RuntimeError("Secret MYUUAI_ACCESS_TOKEN di GitHub belum tersedia.")
    log("Memeriksa antrean video gratis...")
    claimed = engine.api("POST", "/api/render/claim", json_body={}, timeout=45)
    job = claimed.get("job") if isinstance(claimed, dict) else None
    if not job:
        log("Tidak ada permintaan render. Selesai tanpa memakai API video.")
        return
    job_id = str(job.get("id") or "")
    log("Job diterima: " + job_id + " • " + str(job.get("prompt") or "")[:140])
    try:
        video_path, metadata = render_job(job)
        video_url = publish_release(video_path, job_id, metadata["title"])
        engine.api(
            "POST", "/api/render/finish",
            json_body={
                "id": job_id,
                "status": "complete",
                "video_url": video_url,
                "title": metadata["title"],
                "duration_seconds": metadata["duration_seconds"],
                "size_bytes": metadata["size_bytes"]
            },
            timeout=90
        )
        log("SELESAI: " + video_url)
    except Exception as exc:
        error = str(exc)[:1400]
        log("RENDER GAGAL: " + error)
        try:
            engine.api(
                "POST", "/api/render/finish",
                json_body={"id": job_id, "status": "failed", "error": error},
                timeout=60
            )
        except Exception as finish_error:
            log("Gagal menyimpan status error: " + str(finish_error)[:250])
        raise


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        log("FATAL: " + str(exc))
        sys.exit(1)
