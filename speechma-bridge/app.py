import os
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field
from speechma import SpeechmaClient

app = FastAPI(title="MyuuAI Speechma Bridge")
origins = [x.strip() for x in os.getenv("MYUUAI_CORS_ORIGINS", "http://localhost:8765,http://127.0.0.1:8765").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins or ["http://localhost:8765"], allow_methods=["POST", "GET", "OPTIONS"], allow_headers=["Authorization", "Content-Type"])
client = SpeechmaClient()
TOKEN = os.getenv("MYUUAI_SPEECHMA_TOKEN", "")
if not TOKEN:
    raise RuntimeError("Set MYUUAI_SPEECHMA_TOKEN before starting the bridge.")

class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    voice: str = "voice-109"
    pitch: int = Field(default=0, ge=-100, le=100)
    rate: int = Field(default=0, ge=-100, le=100)

@app.get("/health")
def health():
    return {"ok": True, "provider": "speechma-wrapper"}

@app.post("/tts")
def tts(body: TTSRequest, authorization: str = Header(default="")):
    if TOKEN and authorization != "Bearer " + TOKEN:
        raise HTTPException(status_code=401, detail="Invalid bridge token")
    try:
        audio = client.generate(body.text, voice=body.voice, pitch=body.pitch, rate=body.rate)
        if not audio:
            raise RuntimeError("Speechma returned empty audio")
        return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)[:400])
