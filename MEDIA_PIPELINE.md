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

## AI-cartoon Autopilot renderer

The daily GitHub Actions workflow uses a reference-led AI image-to-video pipeline in production. It does not use the local looping stickman renderer as a production fallback:

1. Story plan: Cloudflare Workers AI plans eight Indonesian scenes. A local story outline is available if planning fails, but the video still must pass through the AI visual pipeline.
2. Character lock: Agnes Image 2.5 Flash creates one character model sheet from the saved series Character Bible. The model sheet is reused as a visual reference for all scene illustrations.
3. Scene art: Agnes Image 2.5 Flash generates a distinct vertical 9:16 illustrated keyframe for each of the eight scenes, using the model sheet as a reference. The prompt calls for large expressive cartoon faces, consistent clothing and proportions, detailed environments, readable poses and cinematic lighting.
4. Real motion: Agnes Video 2.5 Flash animates each illustrated scene in reference mode. Each clip receives the scene illustration and character sheet; prompts require continuous body acting, facial changes, prop/environment movement and purposeful camera motion. A still image or generic stickman fallback is never silently uploaded.
5. Narration: Gemini TTS is preferred when configured; Edge Neural TTS follows, with Piper Indonesian and eSpeak as offline speech fallbacks. Audio longer than 60 seconds is rejected rather than cut off.
6. Captions and sound: Edge TTS word boundaries or available speech timestamps drive subtitles; local generated sound effects are mixed with narration. Offline speech fallbacks use per-scene proportional subtitle timing.
7. Output and QC: the episode is 45–60 seconds, vertical 9:16, upscaled from Agnes Flash 720P to 1080×1920 for delivery, with audio/video tracks and file size ≤60 MB. Upscaling changes the output dimensions but does not create native 1080P source detail. Failed QC prevents YouTube upload.

## Edge Neural TTS

The free-first Autopilot pipeline uses the community edge-tts client to access Microsoft Edge's online neural speech endpoint. It is not an official paid Azure Speech API integration and has no uptime guarantee; throttling or upstream changes may cause it to stop working. Piper and eSpeak remain local fallbacks. Do not publish private API credentials in the repository.

## Optional AI video for Autopilot

The selected video model is agnes-video-2.5-flash. Public documentation lists the Flash trial price as $0 for eligible default trial users, but this is not a permanent or universal free-price guarantee. Agent Plan use is billed at list price and excluded from model-level trial offers. Production also requires AGNES_FREE_TRIAL_CONFIRMED=1, which should only be set after checking that the user's own billing dashboard shows $0 for both Agnes Image 2.5 Flash and Agnes Video 2.5 Flash. All provider switches default OFF; no task is submitted without the explicit confirmation. Flash video is 720P and the assembled final file is upscaled to 1080×1920.

## Tests and limits

GitHub Actions validates JavaScript and Python syntax, subtitle wrapping, ASS subtitle events, local frame-by-frame rendering, video muxing and quality checks without spending paid media credits. CI does not call Gemini or Magic Hour live APIs, does not verify the user's current provider balance, and does not certify the artistic quality of each generated clip.

A successful code-validation run is not a live production test. The Cloudflare Worker must also be deployed, the Agnes/Gemini/Groq secrets must be valid, provider quotas must be available, and a real Manual Studio generation must complete before the end-to-end pipeline can be called verified.
