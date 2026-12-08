# MyuuAI Media Pipeline

## Manual Animation Studio / Free Cloud 2D Renderer

The main Manual Animation Studio Generate button uses MyuuAI's free cloud renderer. It does not invoke Blender, Agnes, Magic Hour, ElevenLabs, or paid video-generation APIs.

1. Queue: the browser sends the prompt, duration, visual style and character bible to POST /api/render/jobs. Cloudflare D1 stores the job using the existing blender_jobs table with a separate fr- ID prefix.
2. Cloud runner: .github/workflows/free-render-queue.yml checks the queue every five minutes and can also be started manually from GitHub Actions. It claims one job at a time. GitHub-hosted Actions runners are used only when a job is waiting.
3. Storyboard: the runner asks the existing /api/vox/plan endpoint for eight Indonesian scenes using Cloudflare Workers AI. If AI planning is unavailable or returns an unusable plan, a local eight-scene fallback keeps rendering possible.
4. Animation: scripts/cartoon_engine.py draws and animates each scene frame by frame with Pillow. Characters, backgrounds, props, expressions and camera motion are procedural 2D cartoon artwork. This produces real moving animation, not a slideshow of still images, but it is not photorealistic text-to-video and cannot invent arbitrary motion outside the renderer's scene/action library.
5. Voice and sound: the workflow forces the no-key path. It tries Microsoft Edge Neural TTS, then Piper Indonesian, then offline eSpeak. Original procedural sound effects are mixed locally; no AI music service is called.
6. Subtitles and assembly: the existing subtitle builder writes timed captions, then FFmpeg combines all animated scenes, voice and sound into a vertical H.264/AAC MP4.
7. Quality checks: ffprobe verifies the video and audio streams, resolution, duration and file size. The workflow compresses an oversized file once, then rejects it if it still exceeds the upload limit.
8. Gallery delivery: the MP4 is attached to a unique prerelease in the public MyuuAI GitHub repository. The Worker records the HTTPS result URL in D1. The browser polls the job, retrieves the MP4 through /api/download, and stores it in Project Gallery. Pending jobs are resumed after a browser refresh.

The render itself does not spend video-generation credits. Cloudflare Workers AI, GitHub Actions scheduling, and the Edge Neural speech endpoint still have usage limits and availability constraints; no free service is unlimited or guaranteed to respond immediately. Because this version stores MP4 files as assets on a public GitHub Release, generated videos are publicly accessible to anyone with their release URL. Do not submit private or sensitive footage or content.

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
