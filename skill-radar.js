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
function skillPath(items) {
  const found = (items || []).find(x => x.type === "file" && /^SKILL\.md$/i.test(x.name));
  return found?.path || null;
}
async function github(url, token) {
  const res = await fetch(url, { headers: { ...headers, ...(token ? {Authorization:"Bearer "+token} : {}) } });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    if (res.status === 403 || res.status === 429) {
      const remaining = res.headers.get("X-RateLimit-Remaining");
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
export async function scanSkills(env) {
  if (!env.DB) throw new Error("D1 binding DB belum tersedia.");
  const found = new Map();
  for (const q of SEARCHES) {
    const data = await github("https://api.github.com/search/repositories?q=" + encodeURIComponent(q) + "&sort=stars&order=desc&per_page=15", env.GITHUB_TOKEN);
    for (const r of data.items || []) {
      if (!r.full_name || r.archived || r.disabled) continue;
      found.set(r.full_name, r);
    }
  }
  let added = 0, updated = 0, skipped = 0;
  for (const r of [...found.values()].slice(0, 15)) {
    let path = null;
    try { path = skillPath(await github("https://api.github.com/repos/"+r.full_name+"/contents", env.GITHUB_TOKEN)); }
    catch { skipped++; continue; }
    if (!path) { skipped++; continue; }
    const skill = {
      id: r.full_name.toLowerCase(),
      name: r.name || r.full_name.split("/")[1],
      repo: r.full_name,
      description: String(r.description || "").slice(0,500),
      stars: Number(r.stargazers_count || 0),
      forks: Number(r.forks_count || 0),
      pushed_at: r.pushed_at || null,
      license: r.license?.spdx_id || "unknown",
      skill_path: path,
      url: r.html_url,
      score: score(r),
      status: "pending_review",
      source: "GitHub repository search"
    };
    const exists = await env.DB.prepare("SELECT id FROM skills_catalog WHERE id=?").bind(skill.id).first();
    await env.DB.prepare(`INSERT INTO skills_catalog
      (id,name,repo,description,stars,forks,pushed_at,license,skill_path,url,score,status,source,updated_at)
      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
      ON CONFLICT(id) DO UPDATE SET name=excluded.name,description=excluded.description,
      stars=excluded.stars,forks=excluded.forks,pushed_at=excluded.pushed_at,
      license=excluded.license,skill_path=excluded.skill_path,url=excluded.url,
      score=excluded.score,source=excluded.source,updated_at=excluded.updated_at`)
      .bind(skill.id,skill.name,skill.repo,skill.description,skill.stars,skill.forks,skill.pushed_at,
        skill.license,skill.skill_path,skill.url,skill.score,skill.status,skill.source,new Date().toISOString()).run();
    if (exists) updated++; else added++;
  }
  return { success:true, scanned:found.size, added, updated, skipped, checked_at:new Date().toISOString(),
    note:"Skill baru hanya masuk pending_review. Tidak ada kode pihak ketiga yang dijalankan otomatis." };
}
export async function listSkills(env) {
  const rows = await env.DB.prepare("SELECT id,name,repo,description,stars,forks,pushed_at,license,skill_path,url,score,status,source,updated_at FROM skills_catalog ORDER BY score DESC LIMIT 100").all();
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
