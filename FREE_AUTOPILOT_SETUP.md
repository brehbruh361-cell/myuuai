# MyuuAI AI-Cartoon Story Autopilot

MyuuAI's daily story Autopilot now targets polished vertical 2D cartoon episodes rather than the old looping procedural stickman renderer. GitHub Actions runs the production workflow; Cloudflare Workers AI plans the story, Agnes Image 2.5 Flash creates a character model sheet and scene illustrations, Agnes Video 2.5 Flash animates the scene references, and FFmpeg adds Indonesian narration, synchronized subtitles and sound. The production path never silently falls back to generic stickman loops.

## What it does

1. Runs the main daily production attempt at **10:17 WIB** through GitHub Actions, with automatic backup attempts at **10:47 WIB** and **11:17 WIB**. You can also start a run manually from Actions > MyuuAI Free Autopilot > Run workflow. The D1 daily job lock allows at most one completed upload per Jakarta date; a later slot only retries when an earlier job was recorded as failed.
2. Starts an original story from the built-in Story Universe library. It does **not** select the story plot from Google Trends or current news.
3. Uses the MyuuAI Cloudflare Worker / Workers AI `/api/vox/plan` endpoint to plan eight scenes in Bahasa Indonesia (target 75 seconds), with a local eight-scene fallback. The recurring cast is Raka (black-and-white stickman), Biru (blue stickman), and Merah (red stickman).
4. Continues the previous episode using the saved series state, character bible, and recap. A story is planned as a ten-episode arc; after its finale, the next run chooses a new story universe.
5. If Workers AI planning fails, a local fallback storyboard is available, with a different opening for each built-in story universe.
6. Creates Indonesian narration with Edge Neural TTS (`id-ID-ArdiNeural`, rate +5%) and captures word-boundary timestamps. Piper Indonesian is the offline fallback; eSpeak is the emergency fallback. Edge Neural uses a community client and is not a guaranteed service.
7. Renders actual frame-by-frame 2D stickman animation at 12 fps with Pillow + FFmpeg: moving arms, legs, body, gestures, expressions, particles, and background layers. This is not a still-image slideshow with pan/zoom. Optional Agnes Video 2.5 Flash AI generation can be enabled separately; it is disabled until an API key and explicit repository variable are configured.
8. Retries a scene if its rendered image is invalid. Before upload, the local Quality Inspector checks that the MP4 has video and audio tracks, is 720×1280, is between 55 and 110 seconds, and is no larger than 60 MB.
9. Uploads to the connected YouTube channel and records the episode state, recap, character bible, video link, and QC report in D1.

## Important output limits

The default is **procedural 2D stickman frame animation**: character poses and limbs visibly change across frames, with animated background elements. It is a real moving video, but it is not a high-end rigged animation studio or AI diffusion model. For AI-generated video clips, MyuuAI has an optional Agnes Video 2.5 Flash connector. Public documentation currently shows a limited-time $0/second promotion for 720P output; this may change and requires an API key. See [MEDIA_PIPELINE.md](MEDIA_PIPELINE.md) for safe setup.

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

### 3. Set up AI cartoon generation safely

The current production renderer creates one character model sheet and eight illustrated scene references using Agnes Image 2.5 Flash, then animates eight video clips using Agnes Video 2.5 Flash.

Add the provider key only as a GitHub Actions repository secret:
- Secret name: `AGNES_API_KEY`
- Never paste this key into the repository, a public variable, or chat.

The workflow defaults both provider switches to OFF. Before enabling them, open the Agnes pricing/billing dashboard and confirm that your own account is charged **$0** for both Flash models. The published trial price is not a permanent unlimited-free promise; Agent Plan usage is billed at list price and is not eligible for model-level limited-time trial offers.

Only when the account page confirms the $0 trial price, add these GitHub Actions repository variables:
- `AGNES_VIDEO_ENABLED` = `1`
- `AGNES_FREE_TRIAL_CONFIRMED` = `1`

If the pricing screen shows a non-zero rate, do not set these variables. Autopilot will stop before submitting a video task, rather than risk an unexpected charge. Image/video service availability and trial eligibility can change.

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

- The default workflow does not call Magic Hour or ElevenLabs. Agnes AI video is OFF by default and locked to Agnes Image 2.5 Flash + Agnes Video 2.5 Flash. It only runs after the API key, provider-enable variable, and explicit $0 trial-price confirmation are configured. The official trial price may be $0 for eligible default trial users; Agent Plan use is billed at list price.
- Workers AI has a limited account-specific allowance; it is not unlimited.
- Piper model downloads can take time on a cold run; eSpeak is the offline fallback.
- GitHub Actions scheduling is not guaranteed to start at the exact minute.
- YouTube API/OAuth rules, upload limits, quota and token revocation still apply.
- One daily job is allowed. A failed daily job can be retried through the backup schedule because D1 permits a failed job to be claimed again.
- The first run is not live until Cloudflare deploy is Ready, D1 migrations exist, the matching access-token secrets are set, YouTube status reports connected, and the MyuuAI autopilot switch is ON.
