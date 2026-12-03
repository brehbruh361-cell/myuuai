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

## Current limits
This is the persistent account-storage foundation, not the complete autonomous content pipeline. The daily scheduler, trend research, original script/video generation, quality checks, retries, and analytics feedback loop must be implemented and tested before enabling unattended public publishing. The current manual upload endpoint retains its 64 MB request limit. Keep autopilot disabled and privacy private until those stages are complete.


## AI Content Lab
The Worker exposes `POST /api/ai/generate` through the Workers AI binding. The dashboard offers generators for ideas, short scripts, hooks, storyboards, image prompts, video prompts, and YouTube metadata. Three selectable text models are configured in the Worker: Llama 3.2 3B, Llama 3.3 70B Fast, and OpenAI GPT-OSS 20B. Model availability and usage are subject to the Cloudflare account and current model catalog. Media generation remains on the existing Magic Hour image/video/voice/music endpoints and optional ElevenLabs SFX integration; those providers may consume credits.
