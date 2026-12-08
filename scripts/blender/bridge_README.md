# MyuuAI Blender Bridge
Local Windows worker that receives render jobs from MyuuAI and renders them with Blender in the background.

## One-time setup
1. Apply `migrations/0002_blender_jobs.sql` to the existing Cloudflare D1 database.
2. Create `bridge_config.json` beside these scripts:
```json
{
  "worker_url": "https://YOUR-MYUUAI-WORKER.workers.dev",
  "access_token": "SAME_VALUE_AS_APP_ACCESS_TOKEN",
  "blender_exe": "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe"
}
```
3. Start the bridge with `py bridge.py`. Keep the laptop on and awake.

MyuuAI API:
- POST `/api/blender/jobs` JSON: `{"prompt":"...","duration":10}`
- GET `/api/blender/status?id=JOB_ID`

The bridge currently produces an animated procedural 3D scene as an integration test. The prompt is carried with the job; prompt-to-scene generation and publishing the rendered MP4 back to MyuuAI storage are subsequent work. Never expose the bridge itself to the public internet.
