MYUUAI - AI ANIMATION STORY STUDIO

CORE FILES
- index.html: responsive MyuuAI dashboard
- myuuai-control-center.js: health, story-memory and quality-status panel
- code-agent.js: read-only GitHub repository reader, AI code analysis and approved skill context
- worker.js: Cloudflare Worker backend
- scripts/autopilot.py: episodic story planner, narration, subtitles and upload orchestration
- scripts/cartoon_engine.py: local layered 2D cartoon character, environment and frame animation renderer
- index.html: Manual Animation Studio (custom brief, character bible, 8-scene story plan, keyframes, optional AI motion)
- .github/workflows/autopilot.yml: daily/manual YouTube autopilot
- .github/workflows/validate.yml: syntax and offline render validation

CODE AGENT & SKILLS
- AI Code Agent reads safe source files from the public GitHub repository and analyzes them with Workers AI.
- It can draft patch suggestions but is read-only; it does not commit or execute third-party code.
- Add skill repositories using a GitHub URL or owner/repo. Each must contain SKILL.md and enters pending_review before activation.
- Active SKILL.md files are used as untrusted text references by Code Agent, AI Content Lab, and Manual Animation Studio; no skill scripts are executed.
- Optional Cloudflare Worker secret GITHUB_TOKEN improves GitHub API rate limits for repository/skill discovery. Limit its scope to public repository read access.

FREE-FIRST AUTOPILOT
- Original Story Universe selection; the story plot is not selected from Google Trends.
- Ten-episode story arcs with persistent Raka/Biru/Merah Character Bible and recap.
- Workers AI story planning with an offline local-story fallback.
- Local layered 2D cartoon rigs with large expressive heads, hoodie bodies, pose-based movement and scene-specific backgrounds/props.
- No Agnes, no video API, and no video-generation credits required by daily Autopilot.
- Indonesian TTS, timed subtitles, sound mix, 45–60 second vertical delivery and ffprobe Quality Inspector.
- No Magic Hour or ElevenLabs calls in the daily autopilot workflow. Agnes trial pricing/availability is account-specific and can change.

MANUAL ANIMATION STUDIO
- Create a one-off animation from a custom topic, character bible, visual style and 30–120 second duration.
- The storyboard is 8 scenes. Keyframe/camera-motion mode is the lower-credit path; AI image-to-video mode uses additional provider credits.
- Image and voice generation still depend on configured Magic Hour services and may consume credits. Music generation is off by default.

IMPORTANT LIMITS
The result is procedural 2D cut-out/cartoon animation with a controlled character rig, not generative AI video or unrestricted full-body animation. Workers AI, GitHub Actions and YouTube still have their own availability and usage limits. "Free-first" does not mean unlimited.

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


MCP PLUGIN MANAGER
- Remote Streamable HTTP MCP servers can be added from the dashboard under AI Code Agent > Plugin Manager.
- The Worker performs MCP initialize + tools/list + tools/call. HTTPS public server URLs only; static Bearer token is supported.
- Plugin credentials are encrypted with AES-GCM using a key derived from APP_ACCESS_TOKEN before storage in D1. Keep APP_ACCESS_TOKEN stable or saved plugin credentials cannot be decrypted.
- The Worker creates the MCP tables on first use. migrations/0002_mcp_plugins.sql is kept for deployments that prefer applying schema migrations explicitly.
- Every discovered tool starts with Manual enabled and Auto disabled. Enable Auto only for tools you trust; permissions are stored per tool.
- Manual tools can be executed from the dashboard with JSON arguments. Auto permission is stored for future Autopilot orchestration; it does not itself mean every tool is automatically invoked by the current Autopilot renderer.
- OAuth flows, stdio MCP servers, local MCP servers, and arbitrary shell/code execution are not supported. Use a public HTTPS Streamable HTTP MCP endpoint.
- MCP servers are third-party code/services. Only connect servers you trust and review their tool descriptions before enabling them.


GEMINI TTS FOR MANUAL STUDIO
- Autopilot already uses the GitHub Actions secret GEMINI_API_KEY as its first TTS provider, then Edge Neural and offline fallbacks.
- Manual Animation Studio calls Worker route POST /api/voice/gemini. Add the same API key separately as a Cloudflare Worker secret named GEMINI_API_KEY to enable it there.
- Manual Studio falls back to the configured Magic Hour voice when Gemini TTS is unavailable and a Voice ID is selected.


LOCAL SKILL ZIP IMPORT
- In AI Code Agent > Skill Library, choose a .zip directly from device storage. No GitHub URL is required.
- The browser parses standard ZIP central directories and supports stored (0) and DEFLATE (8) entries using DecompressionStream("deflate-raw").
- Limits: 5 MB archive, 80 ZIP entries, 30 supported text files, 98,304 bytes per file, 512 KB extracted text total.
- SKILL.md is required. Markdown, text, JSON, YAML, TOML, XML, CSV, JS/TS/Python/Shell files can be stored as inert text; code is never executed.
- Encrypted ZIP, ZIP64, symlinks, path traversal, non-UTF-8 filenames/text, and unsupported binary files are rejected or skipped.
- Imported skills enter pending_review. Inspect SKILL.md then explicitly activate. Local packages and supporting references are loaded by Code Agent, AI Content Lab, MCP planner, and animation planning.
- Local package file rows are stored in D1 table skill_package_files, created automatically at first import. migrations/0003_skill_zip_import.sql is available for manual schema setup.
