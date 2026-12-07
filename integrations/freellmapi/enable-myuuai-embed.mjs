#!/usr/bin/env node
/**
 * Allow the FreeLLMAPI dashboard to be embedded in MyuuAI.
 *
 * Run from the FreeLLMAPI repository root:
 *   node enable-myuuai-embed.mjs server/src/app.ts https://YOUR-MYUUAI-ORIGIN
 *
 * This is intentionally limited to the supplied origin. It does not disable
 * the Content-Security-Policy frame restriction globally.
 */
import { existsSync, readFileSync, writeFileSync, copyFileSync } from "node:fs";
import path from "node:path";

const appPath = path.resolve(process.argv[2] || "server/src/app.ts");
const myuuOriginArg = process.argv[3] || "";
if (!existsSync(appPath)) {
  console.error("Tidak menemukan", appPath);
  console.error("Jalankan script dari folder utama repo FreeLLMAPI.");
  process.exit(1);
}

let source = readFileSync(appPath, "utf8");
let changed = false;

const frameAncestors = '        frameAncestors: ["\'self\'", ...cfg.dashboardOrigins],';
if (!source.includes("frameAncestors:")) {
  const anchor = '        formAction: ["\'self\'"],';
  if (!source.includes(anchor)) {
    console.error("Versi app.ts tidak cocok: baris formAction tidak ditemukan. Tidak ada file yang diubah.");
    process.exit(1);
  }
  source = source.replace(anchor, anchor + "\n" + frameAncestors);
  changed = true;
}

if (!source.includes("frameguard: false")) {
  const anchor = "    hsts: false,";
  if (!source.includes(anchor)) {
    console.error("Versi app.ts tidak cocok: opsi hsts tidak ditemukan. Tidak ada file yang diubah.");
    process.exit(1);
  }
  source = source.replace(anchor, "    frameguard: false,\n" + anchor);
  changed = true;
}

if (changed) {
  const backup = appPath + ".before-myuuai-embed.bak";
  if (!existsSync(backup)) copyFileSync(appPath, backup);
  writeFileSync(appPath, source, "utf8");
  console.log("Patch iframe MyuuAI diterapkan:", appPath);
} else {
  console.log("Patch iframe MyuuAI sudah diterapkan; source tidak perlu diubah.");
}

if (myuuOriginArg) {
  let origin;
  try {
    const parsed = new URL(myuuOriginArg);
    if (!["https:", "http:"].includes(parsed.protocol) || parsed.origin !== myuuOriginArg.replace(/\/$/, "")) {
      throw new Error("Masukkan origin saja, tanpa path.");
    }
    origin = parsed.origin;
  } catch {
    console.error("Origin MyuuAI tidak valid. Contoh: https://myuuai.pages.dev");
    process.exit(1);
  }

  const root = path.resolve(path.dirname(appPath), "../..");
  const envPath = path.join(root, ".env");
  let envText = existsSync(envPath) ? readFileSync(envPath, "utf8") : "";
  const lines = envText.split(/\r?\n/);
  const index = lines.findIndex(line => /^\s*DASHBOARD_ORIGINS\s*=/.test(line));
  let origins = [];
  if (index >= 0) {
    const raw = lines[index].slice(lines[index].indexOf("=") + 1).trim().replace(/^["']|["']$/g, "");
    origins = raw.split(",").map(value => value.trim()).filter(Boolean);
  }
  if (!origins.includes(origin)) origins.push(origin);
  const replacement = "DASHBOARD_ORIGINS=" + origins.join(",");
  if (index >= 0) lines[index] = replacement;
  else lines.push(replacement);
  const nextEnv = lines.filter((line, i) => i < lines.length - 1 || line !== "").join("\n").replace(/\n*$/, "\n");
  if (!existsSync(envPath + ".before-myuuai-embed.bak") && existsSync(envPath)) {
    copyFileSync(envPath, envPath + ".before-myuuai-embed.bak");
  }
  writeFileSync(envPath, nextEnv, "utf8");
  console.log("DASHBOARD_ORIGINS diperbarui di", envPath, ":", origins.join(", "));
} else {
  console.log("Tambahkan origin MyuuAI ke DASHBOARD_ORIGINS di .env FreeLLMAPI.");
}
console.log("Restart FreeLLMAPI setelah patch ini. Jangan expose port dashboard ke internet tanpa HTTPS dan autentikasi.");
