# MyuuAI Autopilot Cloud foundation

This setup provides the durable storage foundation for the cloud autopilot.

## D1 tables
- `youtube_tokens`: stores the YouTube refresh token encrypted with AES-GCM using `YOUTUBE_SESSION_SECRET`.
- `autopilot_settings`: master switch and publishing policy. It is OFF by default and privacy is private.
- `autopilot_jobs`: durable job queue for scheduled work.

## Apply
Create a Cloudflare D1 database named `myuuai-db`, apply `migrations/0001_autopilot.sql`, and bind it to the Worker as `DB`. The matching binding is configured in `wrangler.toml`.

## YouTube connection
After deploying the D1-backed OAuth update, connect YouTube again from the MyuuAI dashboard. The OAuth callback stores the encrypted refresh token in D1. The browser is only needed for the initial Google consent; later server-side upload requests refresh the access token from the stored encrypted token.

The Worker requires these Cloudflare secrets:
- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_SESSION_SECRET` (keep this stable; changing it makes previously stored tokens unreadable)

## Current free-first pipeline

The first free-first daily production path is now implemented in:
- `.github/workflows/autopilot.yml`: GitHub Actions schedule at 03:00 UTC / 10:00 WIB and manual dispatch.
- `scripts/autopilot.py`: Google Trends RSS topic selection with evergreen fallback, five-scene plan generation through `/api/vox/plan`, use of approved GitHub skill documents as untrusted references, Wikimedia Commons open-license stills (or original vector cards), Indonesian offline Piper TTS with eSpeak fallback, Pillow/FFmpeg motion graphics and estimated timed subtitles, YouTube upload, and D1 job status.
- `/api/autopilot/settings`, `/api/autopilot/claim`, and `/api/autopilot/finish`: authenticated settings and one-per-day idempotency.
- The YouTube upload endpoint requires `APP_ACCESS_TOKEN`.

The output is a motion-graphics/infographic Short with camera movement, not a diffusion-generated cinematic text-to-video clip. This workflow makes no Magic Hour or ElevenLabs calls. Cloudflare Workers AI still has a limited free daily allocation; free usage is not unlimited.

The autopilot master switch remains OFF until explicitly enabled in YouTube Studio. Privacy defaults to Private, and the daily target is capped at one. Detailed secret setup and activation steps are in [FREE_AUTOPILOT_SETUP.md](FREE_AUTOPILOT_SETUP.md).

## What is not yet implemented

The analytics feedback loop that learns from view duration, CTR and audience retention is not implemented. This version selects a topic from Google Trends RSS (not a full YouTube Shorts viral-ranking model), creates the video, and uploads it. It does not promise virality. The manual upload endpoint retains its 64 MB request limit; the autopilot script stops at 60 MB.


## AI Content Lab
The Worker exposes `POST /api/ai/generate` through the Workers AI binding. The dashboard offers generators for ideas, short scripts, hooks, storyboards, image prompts, video prompts, and YouTube metadata. Three selectable text models are configured in the Worker: Llama 3.2 3B, Llama 3.3 70B Fast, and OpenAI GPT-OSS 20B. Model availability and usage are subject to the Cloudflare account and current model catalog. Media generation remains on the existing Magic Hour image/video/voice/music endpoints and optional ElevenLabs SFX integration; those providers may consume credits.
