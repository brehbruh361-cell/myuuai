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

- APP_ACCESS_TOKEN
- MAGIC_HOUR_API_KEY (or MAGIC_HOUR_API_KEYS)
- AGNES_API_KEY (optional, enables Agnes Video 2.5 Flash)
- GEMINI_API_KEY

The Gemini API key is used for Manual Studio TTS and word-level subtitle alignment. Magic Hour credentials are used for LTX 2.5 Text-to-Video. Agnes credentials are used only when Agnes Video 2.5 Flash is selected.

## Production verification

After deployment, open https://myuuai.muhmusin13.workers.dev/api/health and confirm the service flags for Magic Hour, Gemini TTS, Workers AI, and Autopilot D1 are true as expected.

Then run one short Manual Studio test only after checking the displayed Magic Hour credit estimate. Verify that all eight clips are actual 9:16 videos, each contains measurable frame-to-frame motion, the narration plays continuously, and the highlighted word follows the spoken word. CI passing is not a substitute for this live test.
