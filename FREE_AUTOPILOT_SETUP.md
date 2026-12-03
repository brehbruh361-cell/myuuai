# MyuuAI Free-First Autopilot

This is a free-first motion-graphics Shorts pipeline. It deliberately does **not** call Magic Hour, ElevenLabs, or a paid video-generation API.

## What it does

1. Runs once each day at 10:00 WIB through GitHub Actions (or manually through Actions > MyuuAI Free Autopilot > Run workflow).
2. Reads Google Trends Indonesia RSS. If the feed is unavailable, it chooses from a small evergreen explainer-topic list.
3. Uses the existing MyuuAI Cloudflare Worker / Workers AI `/api/vox/plan` endpoint to write a five-scene, Bahasa Indonesia explainer plan. Approved GitHub skills are read as untrusted workflow references.
4. Searches Wikimedia Commons for still images with reusable CC0, Public Domain, CC BY or CC BY-SA licenses. If suitable images are unavailable, it draws original infographic cards.
5. Creates narration locally with Indonesian Piper TTS; eSpeak is the offline fallback.
6. Uses Pillow and FFmpeg to create a vertical MP4 with slow camera motion and timed estimated subtitles.
7. Uploads to the connected YouTube channel and records the result in D1.

**Important:** This produces animated motion-graphics/infographic videos, not diffusion-generated moving characters or cinematic text-to-video. It uses no Magic Hour credits. Free components still have external service quotas and rate limits. Workers AI's free allowance is limited; GitHub schedule runs can be delayed by GitHub.

## Required one-time setup

### 1. Deploy the updated Worker

Deploy the latest `main` branch to the existing Cloudflare Worker named `myuuai`. Confirm the deployment succeeds before continuing.

The D1 database must already have both migrations applied:
- `migrations/0001_autopilot.sql`
- `migrations/0002_skill_radar.sql`

The Worker needs the existing D1 binding `DB` and Workers AI binding `AI`.

### 2. Protect the Worker and let the workflow authenticate

Create a long random secret named `APP_ACCESS_TOKEN` in:
Cloudflare Dashboard > Workers & Pages > myuuai > Settings > Variables and Secrets.

Use exactly the same value as a GitHub Actions repository secret:
GitHub repository > Settings > Secrets and variables > Actions > New repository secret:
- Name: `MYUUAI_ACCESS_TOKEN`
- Value: the same value as Cloudflare `APP_ACCESS_TOKEN`

Never put this secret in source code, a public variable, or a chat message.

Also open MyuuAI > Settings, paste the same value into the app's **Access Token** field, and save settings. This lets the dashboard read and save protected autopilot settings.

Optional repository variable:
- `MYUUAI_WORKER_URL` = the actual Worker URL, for example `https://muhmusin13.workers.dev`.

### 3. Connect YouTube once

In MyuuAI > YouTube Studio, select Login Google / YouTube and grant the YouTube upload permission. The Worker stores the refresh token encrypted in D1.

The Cloudflare secrets `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, and `YOUTUBE_SESSION_SECRET` must be configured. Keep the session secret stable. Google's OAuth app in Testing mode can expire refresh tokens after 7 days; use an appropriate production/published OAuth configuration if Google requires it for durable access.

### 4. Enable autopilot

Open the MyuuAI YouTube Studio panel:
- Set the channel niche.
- Leave privacy as **Private** for the first test.
- Tick **Aktifkan autopilot harian**.
- Press **Simpan Pengaturan Autopilot**.

The master switch is OFF by default. It creates at most one daily video. After checking the private upload in YouTube Studio, you can explicitly switch privacy to Unlisted or Public.

### 5. Verify the workflow

Open GitHub repository > Actions > MyuuAI Free Autopilot. Use Run workflow for a first test, or wait for the daily schedule. The schedule is `0 3 * * *` UTC = 10:00 WIB.

The workflow first checks the Worker health endpoint, all required D1 tables, Workers AI, the access token, and YouTube connection. If a run fails after rendering, GitHub Actions preserves the MP4 as a downloadable artifact for 7 days, so the video is not lost. Check the workflow logs for the exact failing stage. D1 stores the last job status and upload URL, which MyuuAI reads in the Autopilot panel.

## Cost and limits

- No Magic Hour, ElevenLabs, or paid video generation is called by this workflow.
- The GitHub repo is public, so standard GitHub-hosted runner usage for this workflow is free under GitHub's public-repository policy.
- Workers AI has a limited free daily allocation; it is not unlimited.
- Wikimedia Commons may return no suitable image; the workflow then creates vector infographic cards instead.
- Piper voice model is downloaded during the run; eSpeak is an offline fallback.
- YouTube API/OAuth rules, upload limits, quota and token revocation still apply.
- This workflow makes one attempt per Jakarta calendar day. A failed job can be retried by rerunning the workflow because D1 allows a failed daily job to be claimed again.
- The first run is not considered live until Cloudflare deploy is Ready, the D1 migrations exist, the two matching access-token secrets are set, and YouTube status reports connected.
