function cookie(req, n) {
  const s = req.headers.get("Cookie") || "";
  const p = s.split(";").map(x => x.trim()).find(x => x.startsWith(n + "="));
  return p ? decodeURIComponent(p.slice(n.length + 1)) : "";
}
function b64(b) {
  let s = "";
  for (const x of new Uint8Array(b)) s += String.fromCharCode(x);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}
function un64(s) {
  s = s.replace(/-/g, "+").replace(/_/g, "/");
  while (s.length % 4) s += "=";
  return Uint8Array.from(atob(s), c => c.charCodeAt(0));
}
async function key(env) {
  if (!env.YOUTUBE_SESSION_SECRET) throw Error("Missing YOUTUBE_SESSION_SECRET");
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(env.YOUTUBE_SESSION_SECRET));
  return crypto.subtle.importKey("raw", d, "AES-GCM", false, ["encrypt", "decrypt"]);
}
async function seal(env, value) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const encrypted = await crypto.subtle.encrypt(
    { name: "AES-GCM", iv }, await key(env), new TextEncoder().encode(value)
  );
  return b64(iv) + "." + b64(encrypted);
}
async function unseal(env, value) {
  try {
    const parts = value.split(".");
    return new TextDecoder().decode(await crypto.subtle.decrypt(
      { name: "AES-GCM", iv: un64(parts[0]) }, await key(env), un64(parts[1])
    ));
  } catch {
    throw Error("Token YouTube tersimpan tidak dapat dibuka. Hubungkan ulang YouTube.");
  }
}
const stateCookie = (value, age) =>
  "myuu_yts=" + encodeURIComponent(value) + "; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=" + age;

async function getStoredRefreshToken(env) {
  if (!env.DB) throw Error("Binding D1 DB belum tersedia di Worker.");
  const row = await env.DB.prepare("SELECT refresh_token FROM youtube_tokens WHERE id = ?")
    .bind("main").first();
  if (!row?.refresh_token) return null;
  return unseal(env, row.refresh_token);
}
async function refreshAccessToken(env) {
  const refresh = await getStoredRefreshToken(env);
  if (!refresh) throw Error("Hubungkan YouTube terlebih dahulu melalui tombol Login Google.");
  const response = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      client_id: env.YOUTUBE_CLIENT_ID,
      client_secret: env.YOUTUBE_CLIENT_SECRET,
      refresh_token: refresh,
      grant_type: "refresh_token"
    })
  });
  const token = await response.json();
  if (!response.ok || !token.access_token) {
    throw Error("Token Google gagal diperbarui. Hubungkan ulang YouTube.");
  }
  return token.access_token;
}

export async function handleYouTube(request, env, path) {
  const url = new URL(request.url);

  if (path === "/api/youtube/login" && request.method === "GET") {
    if (!env.YOUTUBE_CLIENT_ID || !env.YOUTUBE_CLIENT_SECRET || !env.YOUTUBE_SESSION_SECRET) {
      throw Error("Set YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, dan YOUTUBE_SESSION_SECRET di Cloudflare Worker.");
    }
    const state = b64(crypto.getRandomValues(new Uint8Array(24)));
    const auth = new URL("https://accounts.google.com/o/oauth2/v2/auth");
    auth.search = new URLSearchParams({
      client_id: env.YOUTUBE_CLIENT_ID,
      redirect_uri: url.origin + "/api/youtube/callback",
      response_type: "code",
      scope: "https://www.googleapis.com/auth/youtube.upload",
      access_type: "offline",
      prompt: "consent",
      state
    }).toString();
    return new Response(null, {
      status: 302,
      headers: { Location: auth.toString(), "Set-Cookie": stateCookie(state, 600), "Cache-Control": "no-store" }
    });
  }

  if (path === "/api/youtube/callback" && request.method === "GET") {
    if (!env.DB) throw Error("D1 DB belum terhubung. Periksa binding bernama DB.");
    if (!url.searchParams.get("state") || url.searchParams.get("state") !== cookie(request, "myuu_yts")) {
      throw Error("OAuth state tidak cocok. Ulangi login.");
    }
    if (url.searchParams.get("error")) throw Error("Login Google dibatalkan.");

    const response = await fetch("https://oauth2.googleapis.com/token", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        code: url.searchParams.get("code") || "",
        client_id: env.YOUTUBE_CLIENT_ID,
        client_secret: env.YOUTUBE_CLIENT_SECRET,
        redirect_uri: url.origin + "/api/youtube/callback",
        grant_type: "authorization_code"
      })
    });
    const token = await response.json();
    if (!response.ok || !token.refresh_token) {
      throw Error(token.error_description || "Google tidak memberikan refresh token. Coba hubungkan ulang.");
    }

    const encrypted = await seal(env, token.refresh_token);
    await env.DB.prepare(
      "INSERT INTO youtube_tokens (id, refresh_token, updated_at) VALUES (?, ?, ?) " +
      "ON CONFLICT(id) DO UPDATE SET refresh_token = excluded.refresh_token, updated_at = excluded.updated_at"
    ).bind("main", encrypted, new Date().toISOString()).run();

    const headers = new Headers({
      Location: url.origin + "/?youtube=connected",
      "Cache-Control": "no-store"
    });
    headers.append("Set-Cookie", stateCookie("", 0));
    return new Response(null, { status: 302, headers });
  }

  if (path === "/api/youtube/status" && request.method === "GET") {
    if (!env.DB) return Response.json({
      success: false, connected: false, configured: false, error: "D1 DB belum terhubung."
    }, { headers: { "Cache-Control": "no-store" } });
    const row = await env.DB.prepare("SELECT updated_at FROM youtube_tokens WHERE id = ?")
      .bind("main").first();
    return Response.json({
      success: true,
      connected: Boolean(row),
      configured: Boolean(env.YOUTUBE_CLIENT_ID && env.YOUTUBE_CLIENT_SECRET && env.YOUTUBE_SESSION_SECRET),
      storage: "cloud_database",
      connected_at: row?.updated_at || null
    }, { headers: { "Cache-Control": "no-store" } });
  }

  if (path === "/api/youtube/logout" && request.method === "POST") {
    if (!env.DB) throw Error("D1 DB belum terhubung.");
    await env.DB.prepare("DELETE FROM youtube_tokens WHERE id = ?").bind("main").run();
    const headers = new Headers({ "Content-Type": "application/json", "Cache-Control": "no-store" });
    headers.append("Set-Cookie", stateCookie("", 0));
    return new Response(JSON.stringify({ success: true }), { headers });
  }

  if (path === "/api/youtube/upload" && request.method === "POST") {
    const accessToken = await refreshAccessToken(env);
    const form = await request.formData();
    const file = form.get("video");
    if (!(file instanceof File) || !file.size) throw Error("Pilih file video.");
    if (file.size > 64000000) throw Error("Batas upload dashboard 64 MB.");

    const title = String(form.get("title") || "Video MyuuAI").slice(0, 100);
    const description = String(form.get("description") || "").slice(0, 5000);
    const privacy = ["private", "unlisted", "public"].includes(form.get("privacyStatus"))
      ? form.get("privacyStatus") : "private";
    const metadata = {
      snippet: { title, description, categoryId: "22" },
      status: { privacyStatus: privacy }
    };
    const init = await fetch(
      "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
      {
        method: "POST",
        headers: {
          Authorization: "Bearer " + accessToken,
          "Content-Type": "application/json; charset=UTF-8",
          "X-Upload-Content-Type": file.type || "video/mp4",
          "X-Upload-Content-Length": String(file.size)
        },
        body: JSON.stringify(metadata)
      }
    );
    if (!init.ok) throw Error("YouTube upload init gagal: " + (await init.text()).slice(0, 300));
    const location = init.headers.get("Location");
    if (!location) throw Error("URL upload YouTube tidak ditemukan.");
    const upload = await fetch(location, {
      method: "PUT",
      headers: { "Content-Type": file.type || "video/mp4" },
      body: file
    });
    const output = await upload.json();
    if (!upload.ok) throw Error(output.error?.message || "Upload gagal.");
    return Response.json({
      success: true,
      id: output.id,
      url: "https://youtu.be/" + output.id,
      title: output.snippet?.title || title
    });
  }

  return null;
}
