# MyuuAI Blender 3D bridge - first demo

This is a local Blender render test, not yet a cloud-connected MyuuAI renderer.

## Requirements
- Blender installed on Windows.
- Run while plugged into power; close heavy apps first.
- The demo uses Eevee, 720x1280 at 65%, 24 fps, 5 seconds.
- Output: %USERPROFILE%\MYUU_RENDER\myuuai_3d_demo.mp4

## Run
Double-click `run_myuuai_3d_demo.bat`.

Or open Command Prompt in this folder and run:
```bat
blender -b --python myuuai_3d_demo.py
```

## Next integration step
MyuuAI's hosted Cloudflare Worker cannot directly execute Blender installed on this laptop. A local authenticated bridge/agent must run on the laptop and accept render jobs from MyuuAI. Keep this demo separate until that bridge is implemented and tested; do not remove the current 2D pipeline yet.
