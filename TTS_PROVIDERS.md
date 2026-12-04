# MyuuAI TTS providers

## Puter.js
The dashboard loads the official Puter.js v2 client and can select Puter Gemini TTS in the Vox production pipeline. Puter uses a **User-Pays** model: it is not guaranteed unlimited or free for every end user. The browser may prompt the user to sign in/authorize.

## Speechma (optional self-hosted bridge)
The GitHub Speechma project is an unofficial Python wrapper, not a Cloudflare Worker-compatible REST API. It uses local Tesseract OCR to solve the provider's CAPTCHA. Run this bridge on a machine you control; do not expose it publicly without HTTPS and a strong token.

```bash
cd speechma-bridge
python -m venv .venv
# activate the venv, then:
pip install -r requirements.txt
# Install Tesseract OCR separately for your operating system.
export MYUUAI_SPEECHMA_TOKEN="replace-with-a-long-random-secret"
export MYUUAI_CORS_ORIGINS="https://YOUR-MYUUAI-DOMAIN"
uvicorn app:app --host 127.0.0.1 --port 8765
```

In MyuuAI Vox, select Speechma and enter the bridge URL and the same token. If MyuuAI is hosted on HTTPS, a plain HTTP bridge may be blocked as mixed content; use an HTTPS tunnel or same-origin reverse proxy. Do not put tokens in GitHub.

The wrapper has a 2,000-character upstream request limit; the project may split long text internally. This adapter currently submits one request per generated narration, so keep narration within the wrapper's supported limits or extend the bridge with chunking.

# TTS provider integration

- Gemini TTS: existing Cloudflare Worker endpoint, retained as default.
- Puter.js: browser-side optional provider; requires user authorization and follows Puter's User-Pays model.
- Speechma: optional self-hosted Python bridge in `speechma-bridge/`; requires Python and Tesseract OCR and is not deployed by Cloudflare.

Do not describe any provider as guaranteed unlimited or universally free. All generated audio still passes through MyuuAI's existing audio decode, duration validation, and Groq word-level subtitle alignment checks.
