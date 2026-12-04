// Shared Skill Library loader: local ZIP packages and public GitHub skills.
// All skill content is inert reference text. No imported scripts are executed.
export async function loadSkillGuide(env, skill, maxChars = 9000) {
  if (!skill || !skill.skill_path) return null;
  const repo = String(skill.repo || "");
  if (repo.startsWith("local/")) {
    if (!env.DB) return null;
    try {
      const rows = await env.DB.prepare(
        "SELECT path,content FROM skill_package_files WHERE skill_id=? ORDER BY path LIMIT 30"
      ).bind(skill.id).all();
      const files = rows.results || [];
      const main = files.find(file => file.path === skill.skill_path);
      if (!main || !String(main.content || "").trim()) return null;
      let guide = String(main.content).slice(0, Math.min(maxChars, 9000));
      const refs = files.filter(file => file.path !== skill.skill_path &&
        /\.(md|txt)$/i.test(file.path) &&
        /(^|\/)(references?|docs?|examples?)\//i.test(file.path)).slice(0, 4);
      for (const file of refs) {
        const remaining = Math.max(0, Math.min(1800, maxChars - guide.length));
        if (!remaining) break;
        guide += "\n\nSUPPORTING FILE: " + file.path + "\n" + String(file.content || "").slice(0, remaining);
      }
      return { guide, local: true };
    } catch { return null; }
  }
  if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(repo)) return null;
  try {
    const path = String(skill.skill_path).split("/").map(encodeURIComponent).join("/");
    const response = await fetch("https://raw.githubusercontent.com/" + repo + "/HEAD/" + path, {
      headers: { "Accept": "text/plain" },
      signal: AbortSignal.timeout(12000),
      redirect: "error"
    });
    if (!response.ok) return null;
    const guide = (await response.text()).slice(0, maxChars);
    return guide.trim() ? { guide, local: false } : null;
  } catch { return null; }
}
