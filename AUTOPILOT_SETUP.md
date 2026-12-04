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

The production media path and setup details are maintained in [MEDIA_PIPELINE.md](MEDIA_PIPELINE.md). In summary:
- `.github/workflows/autopilot.yml`: GitHub Actions daily schedule at 10:17 WIB, backup slots at 10:47 and 11:17 WIB, plus manual dispatch.
- `scripts/autopilot.py`: original serial stickman story selection, 8-scene storyboard, Edge Neural Indonesian TTS (`id-ID-ArdiNeural`) with Piper/eSpeak fallback, word-timed safe subtitles, QC, YouTube upload, and episode continuity.
- `scripts/animation_engine.py`: actual frame-by-frame 2D stickman animation at 12 fps and 720×1280, including moving limbs, gestures, expressions, character bob, particles and moving foreground effects. It is no longer a still-scene slideshow with only camera zoom.
- `scripts/agnes_video.py`: optional Agnes Video 2.5 Flash AI video model connector. It is disabled by default and only activates when `AGNES_VIDEO_ENABLED=1` plus the `AGNES_API_KEY` secret are configured. The model currently has a limited-time $0 promotional price; it is not guaranteed to stay free. The paid Agnes Video 2.5 model is never selected.
- `worker.js`: eight-scene Workers AI planning endpoint with local eight-scene fallback when planning fails.
- `index.html` + `myuuai-control-center.js`: updated dashboard and health labels for the current pipeline.

The default path does not call Magic Hour or ElevenLabs. Edge Neural TTS uses a community client and can be throttled or changed upstream; Piper and eSpeak remain offline fallback voices. The optional Agnes API is not called unless explicitly enabled.

## Safety and current limitations

- Autopilot defaults to OFF, one video per Jakarta day, and Private upload privacy. Enable it deliberately in YouTube Studio.
- The analytics feedback loop (CTR, audience retention, and average view duration) is not implemented because the current YouTube OAuth scope is upload-only.
- The autopilot currently uses one offline narrator voice per episode. Separate role-based dialogue tracks and automatic sound-effects scoring are future enhancements.
- Quality Inspector checks file presence, video/audio streams, output dimensions, duration, and file size. It does not judge story quality, character identity in every frame, or subtitle correctness.
- The workflow's backup schedule can retry a job that failed and was recorded as failed. The D1 daily claim prevents two successful uploads for the same Jakarta date.
- A passing code-validation workflow includes Python/JavaScript syntax checks and a no-credit offline render smoke test. It does not prove that Workers AI or YouTube credentials are currently available.

The autopilot master switch remains OFF until explicitly enabled. Privacy defaults to Private, and the daily target is capped at one. Detailed activation steps are in [FREE_AUTOPILOT_SETUP.md](FREE_AUTOPILOT_SETUP.md).
