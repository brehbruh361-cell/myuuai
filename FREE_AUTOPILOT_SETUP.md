# MyuuAI Local 2D Cartoon Story Autopilot

MyuuAI's daily story Autopilot uses a fully local procedural 2D cut-out/cartoon renderer on GitHub Actions. It draws expressive hoodie characters, detailed illustrated environments and story props, animates different character poses per scene, adds camera movement, then mixes Indonesian narration, subtitles and sound with FFmpeg. The daily video pipeline does not call Agnes or any external video-generation API.

## What it does

1. Runs the main daily production attempt at **10:17 WIB** through GitHub Actions, with automatic backup attempts at **10:47 WIB** and **11:17 WIB**. You can also start a run manually from Actions > MyuuAI Free Autopilot > Run workflow. The D1 daily job lock allows at most one completed upload per Jakarta date; a later slot only retries when an earlier job was recorded as failed.
2. Starts an original story from the built-in Story Universe library. It does **not** select the story plot from Google Trends or current news.
3. Uses the MyuuAI Cloudflare Worker / Workers AI `/api/vox/plan` endpoint to plan eight scenes in Bahasa Indonesia (target 58 seconds), with a local eight-scene fallback. The recurring cast is Raka (black hoodie, pale expressive face), Biru (blue hoodie, pale expressive face), and Merah (maroon hoodie, pale expressive face).
4. Continues the previous episode using the saved series state, character bible, and recap. A story is planned as a ten-episode arc; after its finale, the next run chooses a new story universe.
5. If Workers AI planning fails, a local fallback storyboard is available, with a different opening for each built-in story universe.
6. Creates Indonesian narration with Edge Neural TTS (`id-ID-ArdiNeural`, rate +5%) and captures word-boundary timestamps. Piper Indonesian is the offline fallback; eSpeak is the emergency fallback. Edge Neural uses a community client and is not a guaranteed service.
7. Renders actual frame-by-frame 2D cartoon animation at 12 fps with Pillow + FFmpeg: oversized expressive heads, hoodie bodies, articulated arms/legs, pose changes, facial expressions, room/station/shop backgrounds, props, lighting and camera movement. It is not a still-image slideshow and does not depend on Agnes.
8. Retries a scene if its rendered image is invalid. Before upload, the local Quality Inspector checks that the MP4 has video and audio tracks, is 720×1280, is between 55 and 110 seconds, and is no larger than 60 MB.
9. Uploads to the connected YouTube channel and records the episode state, recap, character bible, video link, and QC report in D1.

## Important output limits

The default is **local procedural 2D cartoon animation**: characters are drawn in layers and animated frame by frame with scene-specific actions and camera movement. It creates real moving video without a video API or per-generation credits. It is not an AI diffusion video model, so it cannot invent arbitrary complex acting like a cloud video model; instead, MyuuAI controls a defined set of character rigs, expressions, props and environments. See [MEDIA_PIPELINE.md](MEDIA_PIPELINE.md).

The pipeline makes no Magic Hour or ElevenLabs calls. It still depends on external service availability: Cloudflare Workers AI has account-specific usage limits, GitHub Actions can be delayed, and YouTube API/OAuth quotas and token rules still apply. "Free-first" does not mean unlimited or guaranteed uptime.

## Required one-time setup

### 1. Deploy the current app and Worker

Deploy the latest `main` branch to the existing Cloudflare Worker named `myuuai`. The static assets include `index.html` and `myuuai-control-center.js`. Confirm the deployment succeeds before enabling automatic production.

The D1 database must have both migrations applied:
- `migrations/0001_autopilot.sql`
- `migrations/0002_skill_radar.sql`

The Worker needs the existing D1 binding `DB` and Workers AI binding `AI`.

### 2. Protect the Worker and let the workflow authenticate

Create a long random secret named `APP_ACCESS_TOKEN` in Cloudflare Dashboard > Workers & Pages > myuuai > Settings > Variables and Secrets.

Use the exact same value as a GitHub Actions repository secret:
- Name: `MYUUAI_ACCESS_TOKEN`
- Value: the same value as Cloudflare `APP_ACCESS_TOKEN`

Never put this secret in source code, a public variable, or a chat message.

Open MyuuAI > Settings, paste the same value into the app's **Access Token** field, and save settings. The Control Center uses the stored token to read protected autopilot status. It never displays provider secrets.

Optional repository variable:
- `MYUUAI_WORKER_URL` = the actual Worker URL, for example `https://myuuai.example.workers.dev`.

### 3. AI animation setup

No Agnes key, video API key, or Agnes billing variable is required by daily Autopilot. The animation is rendered locally in GitHub Actions using Pillow and FFmpeg. Do not add or enable Agnes variables for this pipeline.

### 4. Connect YouTube once

In MyuuAI > YouTube Studio, select Login Google / YouTube and grant the YouTube upload permission. The Worker stores the refresh token encrypted in D1.

Cloudflare secrets `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, and `YOUTUBE_SESSION_SECRET` must be configured. Keep the session secret stable. Google's OAuth app in Testing mode can expire refresh tokens after 7 days; use an appropriate production/published OAuth configuration if Google requires it for durable access.

### 5. Enable autopilot deliberately

Open the MyuuAI YouTube Studio panel:
- Set the channel niche.
- Leave privacy as **Private** for the first test.
- Tick **Aktifkan autopilot harian**.
- Press **Simpan Pengaturan Autopilot**.

The master switch is OFF by default. The workflow produces at most one video per Jakarta day. After checking the private upload in YouTube Studio, you can explicitly switch privacy to Unlisted or Public.

### 6. Monitor and test

Open **Autopilot Control Center** in MyuuAI to inspect Worker, D1, Workers AI binding, YouTube connection, latest story memory, QC report, and recent job history. The **Buka GitHub Actions** button opens the workflow page.

The code-validation workflow runs on pushes and pull requests. It checks Worker and dashboard JavaScript, Python syntax and the no-paid-provider boundary, and performs a no-credit offline render smoke test. The production schedule is **10:17 WIB** with retry slots at **10:47 WIB** and **11:17 WIB**. The corresponding UTC cron expressions are `17 3 * * *`, `47 3 * * *`, and `17 4 * * *`. The Cloudflare cron in `wrangler.toml` is separate: it runs Skill Radar/storage maintenance, not YouTube video production.

If a run fails after rendering, GitHub Actions preserves the MP4 as a failure artifact for **1 day**. D1 stores the latest job status and, when complete, the video URL and series continuity data.

## Cost and limits

- The daily Autopilot workflow does not call Agnes, Magic Hour, or ElevenLabs. It uses the local cartoon renderer, so animation generation does not require provider credits. Story planning and voice services can still have their own usage limits; Edge TTS/Piper/eSpeak are available as speech fallbacks.
- Workers AI has a limited account-specific allowance; it is not unlimited.
- Piper model downloads can take time on a cold run; eSpeak is the offline fallback.
- GitHub Actions scheduling is not guaranteed to start at the exact minute.
- YouTube API/OAuth rules, upload limits, quota and token revocation still apply.
- One daily job is allowed. A failed daily job can be retried through the backup schedule because D1 permits a failed job to be claimed again.
- The first run is not live until Cloudflare deploy is Ready, D1 migrations exist, the matching access-token secrets are set, YouTube status reports connected, and the MyuuAI autopilot switch is ON.
