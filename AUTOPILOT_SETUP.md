# MyuuAI Autopilot Cloud foundation

This setup provides the durable storage foundation for the free-first stickman story autopilot.

## D1 tables
- `youtube_tokens`: stores the YouTube refresh token encrypted with AES-GCM using `YOUTUBE_SESSION_SECRET`.
- `autopilot_settings`: master switch and publishing policy. It is OFF by default and privacy is private.
- `autopilot_jobs`: durable job queue for scheduled work and episode continuity.

## Apply
Create a Cloudflare D1 database named `myuuai-db`, apply `migrations/0001_autopilot.sql`, and bind it to the Worker as `DB`. The matching binding is configured in `wrangler.toml`.

Apply `migrations/0002_skill_radar.sql` to enable the optional GitHub Skill Radar catalog. External skills are treated as untrusted reference text; the autopilot does not execute downloaded skill code.

## YouTube connection
After deploying the D1-backed OAuth update, connect YouTube again from the MyuuAI dashboard. The OAuth callback stores the encrypted refresh token in D1. The browser is only needed for the initial Google consent; later server-side upload requests refresh the access token from the stored encrypted token.

The Worker requires these Cloudflare secrets:
- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_SESSION_SECRET` (keep this stable; changing it makes previously stored tokens unreadable)
- `APP_ACCESS_TOKEN` (protects autopilot settings, job routes, and upload)

The GitHub Actions secret `MYUUAI_ACCESS_TOKEN` must match `APP_ACCESS_TOKEN`. The app's Access Token setting must also contain the same value so the dashboard can check the protected endpoints.

## Current free-first pipeline

The daily production path is implemented in:
- `.github/workflows/autopilot.yml`: GitHub Actions primary schedule at 03:17 UTC / 10:17 WIB, with retries at 03:47 UTC / 10:47 WIB and 04:17 UTC / 11:17 WIB, plus manual dispatch.
- `scripts/autopilot.py`: selects one of five original story universes (not Google Trends), continues a ten-episode arc with a stable Raka/Biru/Merah character bible, uses an offline fallback story plan when AI planning fails, creates Indonesian offline TTS with Piper/eSpeak fallback, draws stickman scene keyframes with Pillow, adds camera pan/zoom based on the storyboard, burns in approximate word-group captions, runs a local Quality Inspector, uploads to YouTube, and records the result plus episode state in D1.
- `worker.js`: exposes the protected autopilot settings, claim/finish job routes, Workers AI content planning, and health status.
- `index.html` + `myuuai-control-center.js`: dashboard and Autopilot Control Center with health, history, story memory, and QC status.

The workflow does **not** call Magic Hour, ElevenLabs, or paid video-generation endpoints. Cloudflare Workers AI still has limited usage allowances. The output is a 2D stickman motion-graphics story with camera movement, not fully rigged character animation or a diffusion-generated cinematic text-to-video render.

## Safety and current limitations

- Autopilot defaults to OFF, one video per Jakarta day, and Private upload privacy. Enable it deliberately in YouTube Studio.
- The analytics feedback loop (CTR, audience retention, and average view duration) is not implemented because the current YouTube OAuth scope is upload-only.
- The autopilot currently uses one offline narrator voice per episode. Separate role-based dialogue tracks and automatic sound-effects scoring are future enhancements.
- Quality Inspector checks file presence, video/audio streams, output dimensions, duration, and file size. It does not judge story quality, character identity in every frame, or subtitle correctness.
- The workflow's backup schedule can retry a job that failed and was recorded as failed. The D1 daily claim prevents two successful uploads for the same Jakarta date.
- A passing code-validation workflow includes Python/JavaScript syntax checks and a no-credit offline render smoke test. It does not prove that Workers AI or YouTube credentials are currently available.

The autopilot master switch remains OFF until explicitly enabled. Privacy defaults to Private, and the daily target is capped at one. Detailed activation steps are in [FREE_AUTOPILOT_SETUP.md](FREE_AUTOPILOT_SETUP.md).
