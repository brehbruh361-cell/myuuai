# MyuuAI Media Pipeline

## Production path

The daily GitHub Actions workflow now uses this media order:

1. Story plan: Cloudflare Workers AI, with a local eight-scene Indonesian story fallback if the Worker does not return a valid plan.
2. Narration: Edge Neural TTS, default Indonesian male voice `id-ID-ArdiNeural`, rate `+5%`.
3. Speech fallback: Piper Indonesian offline voice, then eSpeak Indonesian if Piper is unavailable.
4. Animation: eight scenes rendered as individual moving frames at 12 fps, 720×1280. Character bodies, hands, legs, head movement, gestures, action poses, particles and scene layers move; this is no longer a still image with a camera zoom.
5. Optional AI video: Agnes Video 2.5 Flash, only when explicitly enabled with an API key. If disabled or the provider fails, local frame-by-frame animation is used.
6. Captions: Edge TTS word-boundary timestamps are used when available. Captions are split and measured against the 720px canvas; each cue gets a matching font-size override and stays within the horizontal safe width. Piper/eSpeak fallback uses per-scene proportional timing.
7. Quality gate: requires audio and video tracks, 720×1280, duration 55–110 seconds, and file size ≤60 MB. A failed QC prevents YouTube upload.

## Edge Neural TTS

The pipeline uses Edge Neural voice `id-ID-ArdiNeural`; the voice can be changed using the GitHub Actions repository variable `MYUUAI_TTS_VOICE`, for example `id-ID-GadisNeural`. Rate is configurable through `MYUUAI_TTS_RATE`.

This uses the community `edge-tts` client to access Microsoft Edge's online neural speech endpoint. It is not an official paid Azure Speech API integration and has no uptime guarantee; throttling or upstream changes may cause it to stop working. Piper and eSpeak remain local fallbacks. Do not publish private API credentials in the repository.

## Optional AI video generation

The selected video model is `agnes-video-2.5-flash`. Public documentation currently describes a limited-time $0/second promotion for its 720P output; this is not a permanent free-price guarantee. Confirm the current price and quota in the [Agnes Platform](https://platform.agnes-ai.com/) before enabling it.

To enable it:
1. Create an Agnes Platform account and generate an API key.
2. In GitHub repository Settings → Secrets and variables → Actions, add a repository secret named `AGNES_API_KEY`.
3. Add a repository variable named `AGNES_VIDEO_ENABLED` with value `1`.

The connector is hard-coded to `agnes-video-2.5-flash`; it does not choose the paid `agnes-video-2.5` model as a fallback. Without both the secret and explicit variable, it stays off and uses local animation. The provider is asynchronous and rate-limited; current code spaces submissions by at least 65 seconds and falls back to local animation if a scene fails. Pricing, model availability and quotas can change.

## Tests

GitHub Actions validates:
- JavaScript and Python syntax.
- Subtitle wrapping against measured font metrics.
- ASS subtitle events created from actual word-boundary timestamps.
- Eight-scene local story fallback and narration length.
- Offline frame-by-frame video rendering with QC, without using a paid media API.
- A best-effort live Edge Neural TTS probe, including word-boundary metadata.

A successful offline smoke test proves the local animation and muxing pipeline can render; it does not certify the artistic quality of every episode or prove that an optional Agnes API key is configured.
