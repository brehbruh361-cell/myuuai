# Deploy MyuuAI to Cloudflare

The repository now includes a manual GitHub Actions workflow named "Deploy MyuuAI to Cloudflare Workers".

## One-time GitHub setup

In GitHub, open the MyuuAI repository → Settings → Secrets and variables → Actions. Add two repository secrets:

- CLOUDFLARE_API_TOKEN: a Cloudflare API token with permission to edit Workers scripts for the target account.
- CLOUDFLARE_ACCOUNT_ID: the Cloudflare account ID that owns the myuuai Worker.

Never paste either value into chat or commit it to the repository.

## Deploy

Open the repository Actions tab → "Deploy MyuuAI to Cloudflare Workers" → Run workflow → Run workflow. Wait for the job to finish successfully.

The deploy workflow publishes worker.js and the static assets described by wrangler.toml. It does not create or replace Cloudflare Worker secrets. Confirm these remain configured in Cloudflare:

- APP_ACCESS_TOKEN (application access protection)
- AGNES_API_KEY (required for the free-first Manual Studio video engine)
- GEMINI_API_KEY (required for Gemini 2.5 Flash Preview TTS narration; Google AI Studio offers a free tier)
- GROQ_API_KEY (required for true per-word Whisper timestamps; Groq offers a free tier)
- MAGIC_HOUR_API_KEY (optional; used by other legacy/manual image, video, voice, and music tools only)

The Manual Animation Studio's no-paid-provider path uses Agnes Video 2.5 Flash for actual Text-to-Video, Gemini 2.5 Flash Preview TTS for speech, and Groq Whisper for word timestamps. It does not call Magic Hour for video, voice, or music. The Agnes Flash free offer is promotion-limited and provider rate/queue limits apply; the app spaces task submissions by at least 61 seconds. Always check the current provider console.

## Production verification

After deployment, open https://myuuai.muhmusin13.workers.dev/api/health and confirm `agnes_video`, `gemini_tts`, `groq_word_timestamps`, `workers_ai_subtitle`, and `autopilot_db` are true as expected.

Then run one short Manual Studio test only after confirming the Agnes free offer and queue are available. Verify that all eight clips are actual 9:16 videos, each contains measurable frame-to-frame motion, the narration plays continuously, and the highlighted word follows the spoken word. CI passing is not a substitute for this live test.
