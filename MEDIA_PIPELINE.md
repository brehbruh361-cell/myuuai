# MyuuAI Media Pipeline

## Manual Studio / Explainer: AI video production

The Manual Studio path is a true Text-to-Video pipeline, separate from the free local Autopilot renderer:

1. Story plan: Cloudflare Workers AI creates eight timed scenes and a narration script.
2. Narration: Gemini 2.5 Flash Preview TTS through the Gemini Developer API generateContent endpoint. The Worker returns a WAV file.
3. Word timing: Gemini 3.5 Transcribe processes the generated WAV through generateContent with word timestamps enabled. The renderer checks transcript-to-script similarity and timestamp coverage before it spends video credits.
4. Video: the user selects Magic Hour LTX 2.5 or Agnes Video 2.5 Flash. Both create eight separate moving video clips directly from text prompts. Magic Hour uses account credits; Agnes Flash may have a limited free promotion/quota, which is not guaranteed and must be checked in the provider account. It does not generate still keyframes and does not use a slideshow fallback. Each downloaded clip is checked for 9:16 dimensions and measurable frame-to-frame pixel changes; near-static clips are rejected.
5. Assembly: the browser combines the eight actual video clips, narration, optional music, scene labels, and word-by-word karaoke subtitles into a vertical 720×1280 WebM.
6. Quality gates: all eight assets must decode as video, each clip must cover its planned scene duration, the total clip timeline must cover the audio, and word timing must be available and sufficiently aligned. Failed checks stop production rather than replacing video with a still image or guessed captions.

Manual Studio Magic Hour Text-to-Video uses Magic Hour credits. Its estimate endpoint reports provider estimates only; it does not verify account balance, plan eligibility, or guarantee that a job will be accepted. Agnes Video 2.5 Flash uses the separate AGNES_API_KEY secret and its free promotion/quota can change; MyuuAI does not guarantee $0 cost. LTX 2.5 supports 480p, 720p, and 1080p, but the Manual Studio currently requests 480p for compatibility. Longer clips or higher-quality plans may have account-specific restrictions.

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

A successful code-validation run is not a live production test. The Cloudflare Worker must also be deployed, the Gemini API key and Magic Hour credentials must be valid, and a real Manual Studio generation must complete before the end-to-end pipeline can be called verified.
