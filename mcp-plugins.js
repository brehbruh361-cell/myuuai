// MyuuAI MCP Plugin Manager
// Remote Streamable HTTP MCP servers. Tokens are encrypted at rest with APP_ACCESS_TOKEN.
const MCP_VERSION = "2025-03-26";
const enc = new TextEncoder();
const dec = new TextDecoder();

function pluginError(status, message) { const e = new Error(message); e.status = status; return e; }
function safePluginUrl(raw) {
  let u;
  try { u = new URL(String(raw || "")); } catch { throw pluginError(400, "URL MCP tidak valid."); }
  const host = u.hostname.toLowerCase();
  if (u.protocol !== "https:" || u.username || u.password || u.port && u.port !== "443" ||
      !host || host === "localhost" || host.endsWith(".localhost") || host.endsWith(".local") ||
      /^\d{1,3}(\.\d{1,3}){3}$/.test(host) || host.includes(":") ||
      ["metadata.google.internal","169.254.169.254"].includes(host)) {
    throw pluginError(400, "Gunakan URL HTTPS publik. IP langsung, localhost, dan URL lokal tidak diizinkan.");
  }
  return u.toString();
}
async function cryptoKey(env) {
  if (!env.APP_ACCESS_TOKEN) throw pluginError(503, "APP_ACCESS_TOKEN wajib dipasang untuk mengenkripsi kredensial plugin.");
  const digest = await crypto.subtle.digest("SHA-256", enc.encode(env.APP_ACCESS_TOKEN));
  return crypto.subtle.importKey("raw", digest, "AES-GCM", false, ["encrypt","decrypt"]);
}
function b64(bytes) { return btoa(String.fromCharCode(...new Uint8Array(bytes))); }
function unb64(s) { return Uint8Array.from(atob(s), c => c.charCodeAt(0)); }
async function sealSecret(secret, env) {
  if (!secret) return { cipher: null, iv: null };
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const encrypted = await crypto.subtle.encrypt({name:"AES-GCM",iv}, await cryptoKey(env), enc.encode(secret));
  return { cipher:b64(encrypted), iv:b64(iv) };
}
async function openSecret(row, env) {
  if (!row.auth_cipher || !row.auth_iv) return "";
  try {
    const plain = await crypto.subtle.decrypt({name:"AES-GCM",iv:unb64(row.auth_iv)}, await cryptoKey(env), unb64(row.auth_cipher));
    return dec.decode(plain);
  } catch { throw pluginError(500, "Kredensial plugin tidak bisa dibuka. APP_ACCESS_TOKEN mungkin berubah."); }
}
function parseMcpBody(text) {
  const raw = String(text || "").trim();
  if (!raw) return {};
  if (raw.startsWith("{")) { try { return JSON.parse(raw); } catch {} }
  const data = raw.split(/\r?\n/).filter(x => x.startsWith("data:")).map(x => x.slice(5).trim()).filter(Boolean);
  for (const line of data.reverse()) { try { return JSON.parse(line); } catch {} }
  throw pluginError(502, "Respons MCP bukan JSON/SSE yang dikenali.");
}
async function mcpRequest(url, token, payload, sessionId) {
  const headers = { "Content-Type":"application/json", "Accept":"application/json, text/event-stream" };
  if (token) headers.Authorization = "Bearer " + token;
  if (sessionId) headers["Mcp-Session-Id"] = sessionId;
  const response = await fetch(url, { method:"POST", headers, body:JSON.stringify(payload), signal:AbortSignal.timeout(25000), redirect:"error" });
  if (!response.ok) throw pluginError(response.status === 401 || response.status === 403 ? 401 : 502, "MCP server menolak permintaan (" + response.status + "). Periksa URL dan token.");
  const body = await response.text();
  return { data:parseMcpBody(body), sessionId:response.headers.get("Mcp-Session-Id") || sessionId };
}
async function connectMcp(url, token) {
  const init = await mcpRequest(url, token, {jsonrpc:"2.0",id:1,method:"initialize",params:{protocolVersion:MCP_VERSION,capabilities:{},clientInfo:{name:"MyuuAI",version:"1.0.0"}}});
  const sid = init.sessionId;
  await mcpRequest(url, token, {jsonrpc:"2.0",method:"notifications/initialized",params:{}}, sid).catch(()=>null);
  const listed = await mcpRequest(url, token, {jsonrpc:"2.0",id:2,method:"tools/list",params:{}}, sid);
  if (listed.data.error) throw pluginError(502, listed.data.error.message || "Gagal membaca tools MCP.");
  return { tools:Array.isArray(listed.data.result?.tools) ? listed.data.result.tools : [], serverInfo:init.data.result?.serverInfo || {}, sessionId:sid };
}
async function ensureTables(env) {
  if (!env.DB) throw pluginError(503, "Database D1 belum tersedia.");
  await env.DB.prepare("SELECT id FROM mcp_plugins LIMIT 1").first().catch(()=>{throw pluginError(503,"Tabel plugin belum tersedia. Jalankan migrasi 0002_mcp_plugins.sql di D1.");});
}
export async function listMcpPlugins(env) {
  await ensureTables(env);
  const p = await env.DB.prepare("SELECT id,name,url,status,server_name,server_version,created_at FROM mcp_plugins ORDER BY created_at DESC").all();
  const t = await env.DB.prepare("SELECT plugin_id,tool_name,description,auto_enabled,manual_enabled FROM mcp_plugin_tools ORDER BY plugin_id,tool_name").all();
  return {success:true,plugins:(p.results||[]).map(x=>({...x,tools:(t.results||[]).filter(y=>y.plugin_id===x.id)}))};
}
export async function addMcpPlugin(request, env) {
  await ensureTables(env);
  const body = await request.json().catch(()=>null);
  const name = String(body?.name||"").trim().slice(0,80);
  const url = safePluginUrl(body?.url);
  const token = String(body?.token||"").trim().slice(0,4000);
  if (!name) throw pluginError(400,"Nama plugin wajib diisi.");
  const connected = await connectMcp(url, token);
  if (!connected.tools.length) throw pluginError(400,"Server terhubung, tetapi tidak menyediakan MCP tools.");
  const id = crypto.randomUUID();
  const secret = await sealSecret(token, env);
  await env.DB.prepare("INSERT INTO mcp_plugins (id,name,url,auth_cipher,auth_iv,status,server_name,server_version,created_at) VALUES (?,?,?,?,?,'active',?,?,?)")
    .bind(id,name,url,secret.cipher,secret.iv,String(connected.serverInfo.name||"").slice(0,100),String(connected.serverInfo.version||"").slice(0,40),new Date().toISOString()).run();
  for (const tool of connected.tools.slice(0,100)) {
    if (!tool || typeof tool.name!=="string" || !/^[a-zA-Z0-9_.-]{1,100}$/.test(tool.name)) continue;
    await env.DB.prepare("INSERT OR REPLACE INTO mcp_plugin_tools (plugin_id,tool_name,description,input_schema,auto_enabled,manual_enabled) VALUES (?,?,?,?,0,1)")
      .bind(id,tool.name,String(tool.description||"").slice(0,1200),JSON.stringify(tool.inputSchema||{}).slice(0,12000)).run();
  }
  return {success:true,id,name,server_name:connected.serverInfo.name||"",tools:connected.tools.slice(0,100).map(t=>({name:t.name,description:t.description||""}))};
}
export async function refreshMcpPlugin(request, env) {
  await ensureTables(env);
  const body=await request.json().catch(()=>({}));
  const row=await env.DB.prepare("SELECT * FROM mcp_plugins WHERE id=?").bind(String(body.id||"")).first();
  if (!row) throw pluginError(404,"Plugin tidak ditemukan.");
  const token=await openSecret(row,env);
  const connected=await connectMcp(row.url,token);
  await env.DB.prepare("DELETE FROM mcp_plugin_tools WHERE plugin_id=?").bind(row.id).run();
  for (const tool of connected.tools.slice(0,100)) {
    if (!tool || typeof tool.name!=="string" || !/^[a-zA-Z0-9_.-]{1,100}$/.test(tool.name)) continue;
    await env.DB.prepare("INSERT INTO mcp_plugin_tools (plugin_id,tool_name,description,input_schema,auto_enabled,manual_enabled) VALUES (?,?,?,?,0,1)")
      .bind(row.id,tool.name,String(tool.description||"").slice(0,1200),JSON.stringify(tool.inputSchema||{}).slice(0,12000)).run();
  }
  return {success:true,tools:connected.tools.length};
}
export async function setMcpToolPolicy(request,env) {
  await ensureTables(env);
  const b=await request.json().catch(()=>({}));
  if (!["auto_enabled","manual_enabled"].includes(b.mode) || typeof b.enabled!=="boolean") throw pluginError(400,"Kebijakan tool tidak valid.");
  const result=await env.DB.prepare("UPDATE mcp_plugin_tools SET "+b.mode+"=? WHERE plugin_id=? AND tool_name=?")
    .bind(b.enabled?1:0,String(b.plugin_id||""),String(b.tool_name||"")).run();
  if (!result.meta?.changes) throw pluginError(404,"Tool plugin tidak ditemukan.");
  return {success:true};
}
export async function executeMcpTool(request,env) {
  await ensureTables(env);
  const b=await request.json().catch(()=>null);
  const mode=b?.mode==="auto"?"auto":"manual";
  const pluginId=String(b?.plugin_id||"");
  const toolName=String(b?.tool_name||"");
  if (!pluginId || !/^[a-zA-Z0-9_.-]{1,100}$/.test(toolName)) throw pluginError(400,"Plugin atau nama tool tidak valid.");
  const row=await env.DB.prepare("SELECT p.*,t.auto_enabled,t.manual_enabled FROM mcp_plugins p JOIN mcp_plugin_tools t ON p.id=t.plugin_id WHERE p.id=? AND t.tool_name=? AND p.status='active'").bind(pluginId,toolName).first();
  if (!row) throw pluginError(404,"Plugin/tool tidak ditemukan atau tidak aktif.");
  if (mode==="auto" && !row.auto_enabled) throw pluginError(403,"Tool ini belum diizinkan untuk Autopilot.");
  if (mode==="manual" && !row.manual_enabled) throw pluginError(403,"Tool ini belum diizinkan untuk mode Manual.");
  const args=b.arguments && typeof b.arguments==="object" ? b.arguments : {};
  if (JSON.stringify(args).length>20000) throw pluginError(413,"Argumen tool terlalu besar.");
  const token=await openSecret(row,env);
  const session=await connectMcp(row.url,token);
  const result=await mcpRequest(row.url,token,{jsonrpc:"2.0",id:3,method:"tools/call",params:{name:toolName,arguments:args}},session.sessionId);
  if (result.data.error) throw pluginError(502,result.data.error.message||"MCP tool gagal dijalankan.");
  return {success:true,plugin:row.name,tool:toolName,result:result.data.result||{}};
}
export async function removeMcpPlugin(request,env) {
  await ensureTables(env);
  const b=await request.json().catch(()=>({}));
  const id=String(b.id||"");
  await env.DB.prepare("DELETE FROM mcp_plugin_tools WHERE plugin_id=?").bind(id).run();
  const result=await env.DB.prepare("DELETE FROM mcp_plugins WHERE id=?").bind(id).run();
  if (!result.meta?.changes) throw pluginError(404,"Plugin tidak ditemukan.");
  return {success:true};
}
