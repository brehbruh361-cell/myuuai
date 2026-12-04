# MyuuAI Media Pipeline

## Manual Studio / Explainer: AI video production

The Manual Studio path is a true Text-to-Video pipeline, separate from the free local Autopilot renderer:

1. Story plan: Cloudflare Workers AI creates eight timed scenes and a narration script. The Worker safely parses both JSON and numbered scene text; if the model returns malformed or partial output, it repairs the response and fills the eight-scene structure instead of failing immediately.
2. Narration: Gemini 2.5 Flash Preview TTS through the Gemini Developer API generateContent endpoint. The Worker returns a WAV file.
3. Word timing: Groq Whisper (`whisper-large-v3-turbo`) transcribes the generated WAV with `verbose_json` and `timestamp_granularities[]=word`. This returns actual word start/end timestamps. The renderer checks transcript-to-script similarity and timestamp coverage before submitting any video job. A free Groq API key is required; free-tier rate limits still apply.
4. Video: Manual Studio uses Agnes Video 2.5 Flash only (720P Text-to-Video, eight separate clips, 4–12 seconds each; maximum 96 seconds across the eight-shot pipeline). The code does not fall back to Magic Hour or any paid video provider. Agnes currently documents a limited-time free Flash promotion; availability, rate limits and shared queue capacity can change. It does not generate still keyframes and does not use a slideshow fallback. Each downloaded clip is checked for 9:16 dimensions and measurable frame-to-frame pixel changes; near-static clips are rejected.
5. Assembly: the browser combines the eight actual video clips, Gemini narration, scene labels, and word-by-word karaoke subtitles into a vertical 720×1280 WebM. AI music is disabled in this free path to prevent accidental paid-provider calls.
6. Quality gates: all eight assets must decode as video, each clip must cover its planned scene duration, the total clip timeline must cover the audio, and word timing must be available and sufficiently aligned. Failed checks stop production rather than replacing video with a still image or guessed captions.

Manual Studio's free-first video path requires `AGNES_API_KEY`, `GEMINI_API_KEY` for Gemini 2.5 Flash Preview TTS, and `GROQ_API_KEY` for real per-word Whisper timestamps. Gemini and Groq publish free tiers, but their quotas and rate limits apply. Agnes Video 2.5 Flash is currently listed as a limited-time $0 promotion in public provider references; check the Agnes console before generating because that promotion can change. The app spaces video task submissions by at least 61 seconds, matching the conservative free-access request-rate reference; eight clips can take several minutes. No API provider can guarantee zero errors or unlimited free usage.

## Free Autopilot renderer

The daily GitHub Actions workflow remains a separate free-first pipeline:

1. Story plan: Cloudflare Workers AI, with a local eight-scene Indonesian story fallback if the Worker does not return a valid plan.
2. Narration: Edge Neural TTS, default Indonesian male voice id-ID-ArdiNeural, rate +5%.
3. Speech fallback: Piper Indonesian offline voice, then eSpeak Indonesian if Piper is unavailable.
4. Animation: eight scenes rendered as individual moving frames at 12 fps, 720×1280. Character bodies, hands, legs, head movement, gestures, action poses, particles and scene layers move; this is not a still image with a camera zoom.
5. Optional AI video: Agnes Video 2.5 Flash, only when explicitly enabled with an API key. If disabled or the provider fails, local frame-by-frame animation is used.
6. Captions: Edge TTS word-boundary timestamps are used when available. Captions are split and measured against the 720px canvas; each cue gets a matching font-size override and stays within the horizontal safe width. Piper/eSpeak fallback uses per-scene proportional timing.
7. Quality gate: requires audio and video tracks, 720×1280, duration 55–110 seconds, and file size ≤60 MB. A failed QC prevents YouTube upload.

## Edge Neural TTS

The free-first Autopilot pipeline uses the community edge-tts client to access Microsoft Edge's online neural speech endpoint. It is not an official paid Azure Speech API integration and has no uptime guarantee; throttling or upstream changes may cause it to stop working. Piper and eSpeak remain local fallbacks. Do not publish private API credentials in the repository.

## Optional AI video for Autopilot

The selected video model is agnes-video-2.5-flash. Public documentation may describe a limited-time promotion, but this is not a permanent free-price guarantee. Confirm the current price and quota in the provider dashboard before enabling it. The connector is disabled unless both AGNES_VIDEO_ENABLED=1 and AGNES_API_KEY are configured.

## Tests and limits

GitHub Actions validates JavaScript and Python syntax, subtitle wrapping, ASS subtitle events, local frame-by-frame rendering, video muxing and quality checks without spending paid media credits. CI does not call Gemini or Magic Hour live APIs, does not verify the user's current provider balance, and does not certify the artistic quality of each generated clip.

A successful code-validation run is not a live production test. The Cloudflare Worker must also be deployed, the Agnes/Gemini/Groq secrets must be valid, provider quotas must be available, and a real Manual Studio generation must complete before the end-to-end pipeline can be called verified.
