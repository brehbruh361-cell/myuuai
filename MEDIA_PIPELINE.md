# MyuuAI Media Pipeline

## Video Studio and Manual Animation Studio / Agnes Video 2.5 Flash

Both video-generation interfaces use the genuine Agnes Video 2.5 Flash Text-to-Video model. The free cloud cartoon renderer is not used as a fallback for these interfaces.

1. Model: the Worker submits prompts to Agnes model agnes-video-2.5-flash through the official model endpoint. Each generated clip is 720P, vertical 9:16, and 4–12 seconds. The main Video Studio produces one short clip; Manual Animation Studio produces eight independent generative shots.
2. Free-only gate: POST /api/render/jobs refuses to queue work unless the Cloudflare Worker has AGNES_API_KEY. The UI does not silently switch to Magic Hour, another paid API, still images, or procedural cartoons.
3. Manual Animation Studio queue: Cloudflare D1 stores a fr- job. The scheduled GitHub Actions runner checks every five minutes, claims one job, asks Workers AI for an eight-scene storyboard, then submits each scene to Agnes with at least a 65-second gap between submissions.
4. Narration: the runner uses Microsoft Edge Neural TTS, then Piper Indonesian and eSpeak offline fallbacks. It does not require Gemini, Magic Hour Voice, or ElevenLabs.
5. Assembly: FFmpeg normalizes and joins the eight returned Agnes video clips, mixes narration and original procedural sound effects, and burns subtitles into a 1080×1920 H.264/AAC MP4. The source footage is 720P; 1080×1920 is an upscale for the final Shorts layout.
6. Quality gates: all eight scene files must be valid video with 9:16 dimensions and enough motion duration. The final MP4 must contain video and audio tracks, match the expected duration, and stay below the upload size limit. Failed model requests stop the job; no fake video fallback is substituted.
7. Gallery delivery: the runner uploads the MP4 to a unique prerelease on the public MyuuAI GitHub repository. The Worker stores the HTTPS URL in D1. The browser polls the job, downloads the MP4 through /api/download, and stores it in Project Gallery. Pending jobs resume after a page refresh.

Free-access caveat: the Agnes Video 2.5 Flash model is currently documented as a limited-time $0-per-output-second promotion, with a rate limit around one video submission per minute. This is not a permanent unlimited-free entitlement. The promotion, shared queue, rate limits, and availability can change; confirm the current billing terms in the Agnes console before production. The code is configured to call only the Flash model and has no paid-video fallback, but an external provider can change its promotion terms independently. A free-generation failure is reported instead of switching providers.

A one-time AGNES_API_KEY secret is required in the Cloudflare Worker. Video files are stored as assets on public GitHub Releases, so anyone with a release URL can access the generated result. Do not submit confidential source material.

## Local 2D cartoon Autopilot renderer (no Agnes dependency)

The daily GitHub Actions workflow uses a local frame-by-frame 2D cut-out/cartoon renderer. It does not call a video-generation API.

1. Story plan: Cloudflare Workers AI creates eight Indonesian story beats. A local fallback story remains available if planning fails.
2. Character drawing: Pillow draws consistent large round expressive faces, hood/hoodie bodies, hands, joints, shoes and facial expressions using the series character bible and character color.
3. Environment drawing: the renderer selects scene-specific background layouts (bedroom/window/curtains/bed/lamp, station/platform/train windows, shop shelves, island or street) and adds story props and atmospheric particles.
4. Animation: each beat is classified into an action such as phone use, sitting, looking, fear, reaching, pointing, walking or running. Limbs are posed from separate key poses and animated over frames. Suspense scenes can reveal a shadow figure in the window; camera push-in and short shake effects are layered on selected beats. It is real frame-by-frame motion, not still images with pan/zoom.
5. Narration and sound: Gemini TTS is preferred when configured; Edge Neural TTS, Piper Indonesian and eSpeak are fallbacks. Locally generated sound effects are mixed with narration.
6. Captions: Edge TTS word boundaries are used when available. Other speech engines use proportional scene timing as a fallback.
7. Output: 45–60 seconds, vertical 9:16. The 720×1280 local render is scaled to 1080×1920 in final assembly; this is upscaling, not native 1080P detail. ffprobe checks audio/video tracks, duration, resolution and upload size before YouTube upload.

This avoids Agnes, Magic Hour and paid video-generation APIs in the daily Autopilot. The tradeoff is that the local engine uses designed character rigs and known actions/backgrounds rather than a generative video model. It is predictable and has no video credits, but cannot produce arbitrary complex motion beyond its rig and scene library.

## Edge Neural TTS

The free-first Autopilot pipeline uses the community edge-tts client to access Microsoft Edge's online neural speech endpoint. It is not an official paid Azure Speech API integration and has no uptime guarantee; throttling or upstream changes may cause it to stop working. Piper and eSpeak remain local fallbacks. Do not publish private API credentials in the repository.

## Autopilot video API independence

Daily Autopilot no longer imports or calls the Agnes connector. The file `scripts/agnes_video.py` is not part of the daily production path; all video frames are generated by `scripts/cartoon_engine.py` locally with Pillow and FFmpeg.

## Tests and limits

GitHub Actions validates JavaScript and Python syntax, subtitle wrapping, ASS subtitle events, local frame-by-frame rendering, video muxing and quality checks without spending paid media credits. CI does not call Gemini or Magic Hour live APIs, does not verify the user's current provider balance, and does not certify the artistic quality of each generated clip.

A successful code-validation run is not a live production test. The Cloudflare Worker must also be deployed, the Agnes/Gemini/Groq secrets must be valid, provider quotas must be available, and a real Manual Studio generation must complete before the end-to-end pipeline can be called verified.
