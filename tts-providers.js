/* MyuuAI TTS provider adapters. Browser-side Puter + optional self-hosted Speechma bridge. */
(function(){
 "use strict";
 async function puterTts(text,voice){
  if(!window.puter?.ai?.txt2speech)throw new Error("Puter.js belum termuat. Muat ulang halaman dan periksa koneksi.");
  const audio=await window.puter.ai.txt2speech(text,{provider:"gemini",model:"gemini-2.5-flash-preview-tts",voice:voice||"Kore"});
  if(!audio?.src)throw new Error("Puter tidak mengembalikan sumber audio.");
  const response=await fetch(audio.src);
  if(!response.ok)throw new Error("Gagal mengambil audio Puter: HTTP "+response.status);
  const blob=await response.blob();
  if(!blob.size)throw new Error("Audio Puter kosong.");
  return {blob,provider:"Puter.js / Gemini TTS"};
 }
 async function speechmaTts(text,url,token){
  if(!url)throw new Error("Isi Speechma bridge URL terlebih dahulu.");
  const endpoint=url.replace(/\/+$/,"")+"/tts";
  const headers={"Content-Type":"application/json"};
  if(token)headers.Authorization="Bearer "+token;
  const response=await fetch(endpoint,{method:"POST",headers,body:JSON.stringify({text,voice:"voice-118"})});
  if(!response.ok)throw new Error("Speechma bridge HTTP "+response.status+": "+(await response.text()).slice(0,250));
  const blob=await response.blob();
  if(!blob.size)throw new Error("Speechma mengembalikan audio kosong.");
  return {blob,provider:"Speechma self-hosted bridge"};
 }
 async function generate({provider="gemini",text,voice,language,speechmaUrl,speechmaToken}){
  if(!String(text||"").trim())throw new Error("Naskah narasi kosong.");
  if(provider==="puter")return puterTts(text,voice);
  if(provider==="speechma")return speechmaTts(text,speechmaUrl,speechmaToken);
  const result=await window.backend("/api/voice/gemini",{text,voice:"Fenrir",language});
  if(!result?.blob)throw new Error("Gemini TTS tidak mengirim audio.");
  return {blob:result.blob,provider:"Gemini TTS"};
 }
 window.MyuuTTS={generate};
})();