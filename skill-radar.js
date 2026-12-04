const SEARCHES = [
  "claude skills animation video",
  "AI video generation skill shorts",
  "video explainer animation skill",
  "stickman animation video"
];
const headers = { "Accept":"application/vnd.github+json", "User-Agent":"MyuuAI-Skill-Radar", "X-GitHub-Api-Version":"2022-11-28" };

function score(repo) {
  const stars = Number(repo.stargazers_count || 0);
  const forks = Number(repo.forks_count || 0);
  const ageDays = Math.max(1, (Date.now() - Date.parse(repo.pushed_at || repo.created_at || Date.now())) / 86400000);
  const freshness = Math.max(0, 30 - ageDays) / 30;
  return Math.round((Math.log10(stars + 1) * 18) + (Math.log10(forks + 1) * 8) + freshness * 25);
}
async function github(url, token) {
  const res = await fetch(url, { headers: { ...headers, ...(token ? {Authorization:"Bearer "+token} : {}) } });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    if (res.status === 403 || res.status === 429) {
      const reset = res.headers.get("X-RateLimit-Reset");
      const resetText = reset ? " Coba lagi setelah " + new Date(Number(reset) * 1000).toLocaleTimeString("id-ID") + "." : "";
      throw new Error(token
        ? "GitHub menolak token atau kuota API habis (HTTP " + res.status + "). Periksa GITHUB_TOKEN dan izin akses public repositories." + resetText
        : "Kuota GitHub API tanpa token habis (HTTP 403). Tambahkan Secret GITHUB_TOKEN di Cloudflare Worker agar Skill Radar bisa scan." + resetText);
    }
    throw new Error("GitHub API HTTP " + res.status + ": " + detail.slice(0, 180));
  }
  return res.json();
}
function repoSlug(value) {
  const repo = String(value || "").trim().replace(/^https?:\/\/(www\.)?github\.com\//i, "").replace(/\.git$/i, "").replace(/^\/+|\/+$/g, "");
  if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(repo)) throw new Error("Masukkan URL GitHub atau owner/repo yang valid.");
  return repo;
}
async function findSkill(repo, branch, token) {
  const tree = await github("https://api.github.com/repos/"+repo+"/git/trees/"+encodeURIComponent(branch)+"?recursive=1", token);
  const candidates = (tree.tree || []).filter(x => x.type === "blob" && /(^|\/)SKILL\.md$/i.test(x.path || ""));
  candidates.sort((a,b) => a.path.split("/").length - b.path.split("/").length || a.path.localeCompare(b.path));
  return candidates[0]?.path || null;
}
async function saveSkill(env, repoData, path, source) {
  const repo = repoData.full_name;
  const id = repo.toLowerCase();
  const skill = {
    id, name: repoData.name || repo.split("/")[1], repo,
    description: String(repoData.description || "").slice(0,500),
    stars: Number(repoData.stargazers_count || 0), forks: Number(repoData.forks_count || 0),
    pushed_at: repoData.pushed_at || null, license: repoData.license?.spdx_id || "unknown",
    skill_path: path, url: repoData.html_url,
    score: score(repoData), status: "pending_review", source
  };
  const exists = await env.DB.prepare("SELECT id FROM skills_catalog WHERE id=?").bind(id).first();
  await env.DB.prepare(`INSERT INTO skills_catalog
    (id,name,repo,description,stars,forks,pushed_at,license,skill_path,url,score,status,source,updated_at)
    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    ON CONFLICT(id) DO UPDATE SET name=excluded.name,description=excluded.description,
    stars=excluded.stars,forks=excluded.forks,pushed_at=excluded.pushed_at,
    license=excluded.license,skill_path=excluded.skill_path,url=excluded.url,
    score=excluded.score,source=excluded.source,updated_at=excluded.updated_at`)
    .bind(skill.id,skill.name,skill.repo,skill.description,skill.stars,skill.forks,skill.pushed_at,
      skill.license,skill.skill_path,skill.url,skill.score,skill.status,skill.source,new Date().toISOString()).run();
  return { skill, existed: Boolean(exists) };
}
export async function scanSkills(env) {
  if (!env.DB) throw new Error("Database D1 belum tersedia.");
  const found = new Map();
  for (const q of SEARCHES) {
    const data = await github("https://api.github.com/search/repositories?q=" + encodeURIComponent(q) + "&sort=stars&order=desc&per_page=15", env.GITHUB_TOKEN);
    for (const r of data.items || []) if (r.full_name && !r.archived && !r.disabled) found.set(r.full_name, r);
  }
  let added = 0, updated = 0, skipped = 0;
  for (const r of [...found.values()].slice(0, 15)) {
    try {
      const path = await findSkill(r.full_name, r.default_branch || "main", env.GITHUB_TOKEN);
      if (!path) { skipped++; continue; }
      const saved = await saveSkill(env, r, path, "GitHub repository search");
      if (saved.existed) updated++; else added++;
    } catch { skipped++; }
  }
  return { success:true, scanned:found.size, added, updated, skipped, checked_at:new Date().toISOString(),
    note:"Skill ditemukan sampai folder bertingkat. Kandidat baru tetap pending_review; SKILL.md dibaca sebagai instruksi, tidak dieksekusi sebagai kode." };
}
export async function addSkillFromRepo(request, env) {
  if (!env.DB) throw new Error("Database D1 belum tersedia.");
  const body = await request.json().catch(() => null);
  const repo = repoSlug(body?.repo);
  const info = await github("https://api.github.com/repos/"+repo, env.GITHUB_TOKEN);
  if (info.private || info.archived || info.disabled) throw new Error("Repo skill harus publik, aktif, dan tidak diarsipkan.");
  const path = await findSkill(repo, info.default_branch || "main", env.GITHUB_TOKEN);
  if (!path) throw new Error("Repo ini tidak memiliki file SKILL.md pada folder mana pun.");
  const saved = await saveSkill(env, info, path, "Ditambahkan manual oleh pengguna");
  return { success:true, added:!saved.existed, status:"pending_review", skill:saved.skill,
    note:"Skill tersimpan sebagai kandidat. Periksa lalu aktifkan; instruksi SKILL.md tidak menjalankan kode eksternal." };
}

const LOCAL_SKILL_EXTENSIONS = /\.(md|txt|json|ya?ml|toml|xml|csv|py|js|mjs|cjs|ts|sh)$/i;
function validateLocalSkillPath(value) {
  const path = String(value || "").replace(/\\/g, "/");
  if (!path || path.length > 220 || path.startsWith("/") || /^[A-Za-z]:/.test(path) ||
      path.split("/").some(part => !part || part === "." || part === "..") ||
      path.includes("\0") || !LOCAL_SKILL_EXTENSIONS.test(path)) {
    throw new Error("Path file skill tidak aman atau jenis filenya tidak didukung: " + path.slice(0,80));
  }
  return path;
}
async function ensureLocalSkillTable(env) {
  await env.DB.prepare("CREATE TABLE IF NOT EXISTS skill_package_files (skill_id TEXT NOT NULL,path TEXT NOT NULL,content TEXT NOT NULL,byte_size INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(skill_id,path),FOREIGN KEY(skill_id) REFERENCES skills_catalog(id) ON DELETE CASCADE)").run();
}
export async function importZipSkill(request, env) {
  if (!env.DB) throw new Error("Database D1 belum tersedia.");
  await ensureLocalSkillTable(env);
  const body = await request.json().catch(() => null);
  if (!body || !Array.isArray(body.files)) throw new HttpError(400,"Isi ZIP skill tidak valid.");
  if (body.files.length < 1 || body.files.length > 30) throw new HttpError(400,"Paket skill harus berisi 1–30 file teks yang didukung.");
  const files = [];
  const seen = new Set();
  let totalBytes = 0;
  for (const item of body.files) {
    const path = validateLocalSkillPath(item?.path);
    if (seen.has(path.toLowerCase())) throw new HttpError(400,"ZIP berisi path file duplikat: " + path);
    seen.add(path.toLowerCase());
    const content = String(item?.content || "");
    const bytes = new TextEncoder().encode(content).byteLength;
    if (!content.trim() || content.includes("\0") || bytes > 98304) throw new HttpError(400,"File kosong, terlalu besar, atau bukan teks yang aman: " + path);
    totalBytes += bytes;
    if (totalBytes > 512 * 1024) throw new HttpError(413,"Total konten skill lebih besar dari 512 KB.");
    files.push({path,content,bytes});
  }
  let requestedPath = "";
  if (typeof body.skill_path === "string") requestedPath = validateLocalSkillPath(body.skill_path);
  const skillFile = files.find(file => file.path.toLowerCase() === requestedPath.toLowerCase()) ||
    files.filter(file => /(^|\/)skill\.md$/i.test(file.path)).sort((a,b)=>a.path.split("/").length-b.path.split("/").length)[0];
  if (!skillFile) throw new HttpError(400,"File SKILL.md tidak ditemukan di dalam ZIP.");
  const skillText = skillFile.content.slice(0, 12000);
  const frontName = skillText.match(/^---\s*\n[\s\S]*?^name:\s*["']?([^\n"'#]+)["']?/m)?.[1]?.trim();
  const frontDescription = skillText.match(/^---\s*\n[\s\S]*?^description:\s*["']?([^\n"'#]+)["']?/m)?.[1]?.trim();
  const name = String(body.name || frontName || skillFile.path.split("/").slice(-2,-1)[0] || "Imported Skill").trim().slice(0,80);
  const description = String(body.description || frontDescription || "Skill diimpor dari ZIP penyimpanan lokal.").trim().slice(0,500);
  if (!name) throw new HttpError(400,"Nama skill tidak valid.");
  const id = "local-" + crypto.randomUUID();
  await env.DB.prepare(
    "INSERT INTO skills_catalog (id,name,repo,description,stars,forks,pushed_at,license,skill_path,url,score,status,source,updated_at) VALUES (?,?,?,?,0,0,NULL,'user-supplied',?,?,0,'pending_review','Local ZIP import',?)"
  ).bind(id,name,"local/"+id,description,skillFile.path,"local://"+id,new Date().toISOString()).run();
  const statements = files.map(file => env.DB.prepare(
    "INSERT INTO skill_package_files (skill_id,path,content,byte_size) VALUES (?,?,?,?)"
  ).bind(id,file.path,file.content,file.bytes));
  if (typeof env.DB.batch === "function") await env.DB.batch(statements);
  else for (const statement of statements) await statement.run();
  return {
    success:true,added:true,status:"pending_review",
    skill:{id,name,repo:"local/"+id,description,skill_path:skillFile.path,url:"local://"+id,source:"Local ZIP import"},
    files_saved:files.length,total_bytes:totalBytes,
    note:"Skill diimpor sebagai teks. Periksa SKILL.md sebelum mengaktifkan. File script tidak pernah dieksekusi."
  };
}

export async function readLocalSkillPackage(request, env) {
  if (!env.DB) throw new HttpError(503,"Database D1 belum tersedia.");
  const url = new URL(request.url);
  const id = String(url.searchParams.get("id") || "");
  if (!/^local-[a-f0-9-]{20,50}$/i.test(id)) throw new HttpError(400,"ID skill lokal tidak valid.");
  const skill = await env.DB.prepare("SELECT id,name,repo,skill_path FROM skills_catalog WHERE id=? AND repo LIKE 'local/%'").bind(id).first();
  if (!skill) throw new HttpError(404,"Skill lokal tidak ditemukan.");
  await ensureLocalSkillTable(env);
  const rows = await env.DB.prepare("SELECT path,content,byte_size FROM skill_package_files WHERE skill_id=? ORDER BY path LIMIT 30").bind(id).all();
  return {success:true,skill:{id:skill.id,name:skill.name,skill_path:skill.skill_path},files:rows.results||[]};
}

export async function listSkills(env) {
  if (!env.DB) throw new Error("Database D1 belum tersedia.");
  const rows = await env.DB.prepare("SELECT id,name,repo,description,stars,forks,pushed_at,license,skill_path,url,score,status,source,updated_at FROM skills_catalog ORDER BY CASE WHEN source='Local ZIP import' THEN 1 ELSE 0 END DESC, updated_at DESC, score DESC LIMIT 100").all();
  return { success:true, skills:rows.results || [] };
}
export async function setSkillStatus(request, env) {
  const body = await request.json().catch(()=>null);
  const id = typeof body?.id === "string" ? body.id.toLowerCase() : "";
  const status = body?.status;
  if (!id || !["active","rejected","pending_review"].includes(status)) throw new HttpError(400,"ID skill atau status tidak valid.");
  const r = await env.DB.prepare("UPDATE skills_catalog SET status=?,updated_at=? WHERE id=?")
    .bind(status,new Date().toISOString(),id).run();
  if (!r.meta?.changes) throw new HttpError(404,"Skill tidak ditemukan.");
  return { success:true,id,status };
}
export async function chooseSkills(request, env) {
  const body = await request.json().catch(()=>({}));
  const topic = String(body.topic || "").slice(0,1000).toLowerCase();
  if (!env.DB) return { success:true,topic:String(body.topic||""),selected:[],fallback:"Database skill belum terpasang." };
  const rows = await env.DB.prepare("SELECT id,name,repo,description,stars,score,url FROM skills_catalog WHERE status='active' ORDER BY score DESC LIMIT 50").all();
  const words = topic.split(/[^a-z0-9]+/).filter(w=>w.length>3);
  const ranked = (rows.results || []).map(s=>{
    const text=(s.name+" "+s.description+" "+s.repo).toLowerCase();
    const fit=words.reduce((n,w)=>n+(text.includes(w)?1:0),0);
    return {...s,fit,selection_score:Number(s.score||0)+fit*12};
  }).sort((a,b)=>b.selection_score-a.selection_score).slice(0,5);
  return {success:true,topic:String(body.topic||""),selected:ranked,
    fallback:ranked.length===0?"Gunakan pipeline bawaan MyuuAI; belum ada skill eksternal yang disetujui.":null};
}
class HttpError extends Error { constructor(status,message){super(message);this.status=status;} }
export { HttpError };
