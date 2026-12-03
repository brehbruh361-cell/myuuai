MYUUAI - AI ANIMATION STORY STUDIO

CORE FILES
- index.html: responsive MyuuAI dashboard
- myuuai-control-center.js: health, story-memory and quality-status panel
- worker.js: Cloudflare Worker backend
- scripts/autopilot.py: free-first 2D stickman episodic story renderer
- .github/workflows/autopilot.yml: daily/manual YouTube autopilot
- .github/workflows/validate.yml: syntax and offline render validation

FREE-FIRST AUTOPILOT
- Original Story Universe selection; the story plot is not selected from Google Trends.
- Ten-episode story arcs with persistent Raka/Biru/Merah Character Bible and recap.
- Workers AI story planning with an offline local-story fallback.
- Piper Indonesian TTS with eSpeak fallback, local stickman keyframes, FFmpeg camera movement and subtitles.
- Scene retry and local ffprobe Quality Inspector before upload.
- No Magic Hour or ElevenLabs calls in the daily autopilot workflow.

IMPORTANT LIMITS
The result is 2D stickman motion-graphics with camera movement, not yet fully rigged character animation or text-to-video diffusion. Workers AI, GitHub Actions and YouTube still have their own availability and usage limits. "Free-first" does not mean unlimited.

SECURITY
Never put provider API keys in index.html, GitHub Pages source, or browser settings.
Store API keys and tokens as Cloudflare Worker secrets.
APP_ACCESS_TOKEN in Cloudflare must match the GitHub Actions secret MYUUAI_ACCESS_TOKEN and the app's Access Token setting.
The browser UI never displays provider secrets.

MEDIA PROVIDERS
MAGIC_HOUR_API_KEYS supports multiple Magic Hour keys for manual Image/Video/Voice/Music Studio calls. It does not turn their credits into free credits.
MAGIC_HOUR_API_KEY remains supported as a legacy single key.
ELEVENLABS_API_KEY is optional for manual Sound Effects.
Workers AI binding AI is required for story planning and automatic subtitles.

DEPLOY
Deploy the latest main branch to the existing Cloudflare Worker with the DB D1 and AI bindings.
Apply migrations 0001_autopilot.sql and 0002_skill_radar.sql.
Set the secrets described in FREE_AUTOPILOT_SETUP.md.
Open MyuuAI > Settings > Periksa Koneksi, then use Autopilot Control Center to monitor system health.
Do not enable autopilot until YouTube is connected and you have selected the desired upload privacy.
