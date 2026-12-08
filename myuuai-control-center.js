(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const STORE_KEY = "myuuai_full_v3";
  const ACTIONS_URL = "https://github.com/brehbruh361-cell/myuuai/actions/workflows/autopilot.yml";

  function config() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORE_KEY) || "{}");
      return saved.settings || {};
    } catch (_) { return {}; }
  }

  async function request(path) {
    const settings = config();
    let base = String(settings.workerUrl || "").trim().replace(/\/+$/, "");
    if (!base || base === "https://donghua-studio-api.muhmusin13.workers.dev") base = "https://myuuai.muhmusin13.workers.dev";
    if (!base || !/^https:\/\//i.test(base)) {
      throw new Error("Worker URL belum tersimpan. Buka Settings dan simpan pengaturan Worker.");
    }
    const headers = {};
    if (settings.accessToken) headers["X-MyuuAI-Token"] = settings.accessToken;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 18000);
    try {
      const response = await fetch(base + path, { headers, signal: controller.signal });
      const data = await response.json().catch(() => ({}));
      if (!response.ok || data.success === false) throw new Error(data.error || ("HTTP " + response.status));
      return data;
    } finally { clearTimeout(timer); }
  }

  function setText(id, value) {
    const node = $(id);
    if (node) node.textContent = value == null ? "—" : String(value);
  }

  function setHealth(id, ok, yes, no) {
    const node = $(id);
    if (!node) return;
    node.textContent = ok ? (yes || "AKTIF") : (no || "BELUM");
    node.style.color = ok ? "#64e0ad" : "#ffd27a";
  }

  function parsedResult(job) {
    if (!job || !job.result) return {};
    if (typeof job.result === "object") return job.result;
    try { return JSON.parse(job.result); } catch (_) { return {}; }
  }

  function displayDate(value) {
    if (!value) return "Waktu tidak tercatat";
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? String(value) :
      date.toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" });
  }

  function renderJobs(jobs) {
    const box = $("mcJobs");
    if (!box) return;
    box.replaceChildren();
    if (!Array.isArray(jobs) || !jobs.length) {
      box.className = "empty";
      box.textContent = "Belum ada riwayat autopilot.";
      return;
    }
    box.className = "";
    jobs.forEach((job) => {
      const item = document.createElement("div");
      item.className = "item";
      const title = document.createElement("div");
      title.className = "item-title";
      title.textContent = (job.kind || "Autopilot") + " · " + (job.status || "unknown").toUpperCase();
      const details = document.createElement("p");
      details.textContent = displayDate(job.created_at) + (job.error ? " · " + job.error : "");
      item.append(title, details);
      box.append(item);
    });
  }

  function renderQuality(report) {
    if (!report) {
      setHealth("mcQualityStatus", false, "LULUS", "MENUNGGU QC");
      setText("mcQualityDetail", "Laporan tersedia setelah pipeline yang diperbarui merender episode.");
      return;
    }
    setHealth("mcQualityStatus", report.status === "passed", "LULUS", "GAGAL");
    const details = (report.duration_seconds || 0) + " detik · " +
      (report.width || 0) + "×" + (report.height || 0) + " · " +
      (report.has_audio ? "audio ada" : "audio hilang") + " · " +
      ((report.size_bytes || 0) / 1048576).toFixed(1) + " MB";
    setText("mcQualityDetail", details + (report.errors && report.errors.length ? " · " + report.errors.join("; ") : ""));
  }

  async function refresh() {
    const button = $("mcRefresh");
    if (button) { button.disabled = true; button.textContent = "Memeriksa..."; }
    setText("mcCheckedAt", "Memeriksa sistem...");
    try {
      const health = await request("/api/health");
      const services = health.services || {};
      setHealth("mcWorker", true, "ONLINE");
      setText("mcWorkerDetail", health.name || "MyuuAI Worker");
      setHealth("mcD1", !!services.autopilot_db);
      setHealth("mcAI", !!services.workers_ai_subtitle);
      setText("mcGeneratorStatus",
        "Workers AI: " + (services.workers_ai_subtitle ? "tersedia" : "belum terpasang") + "\n" +
        "D1: " + (services.autopilot_db ? "siap untuk memori serial dan antrean" : (health.autopilot_db_error || "belum siap")) + "\n" +
        "Magic Hour keys: " + (services.magic_hour_key_count || 0) + " terdeteksi (khusus generator manual)\n" +
        "ElevenLabs SFX: " + (services.elevenlabs_sfx ? "terkonfigurasi" : "opsional / tidak dipasang") + "\n" +
        "Jalur autopilot: Workers AI → Edge Neural TTS (Piper/eSpeak cadangan) → animasi 2D stickman frame-per-frame → subtitle sinkron → FFmpeg. Agnes Video 2.5 Flash opsional dan hanya saat diaktifkan.");

      const outcomes = await Promise.allSettled([
        request("/api/autopilot/settings"),
        request("/api/youtube/status")
      ]);
      const ap = outcomes[0].status === "fulfilled" ? outcomes[0].value : null;
      const yt = outcomes[1].status === "fulfilled" ? outcomes[1].value : null;

      if (yt) {
        setHealth("mcYouTube", !!yt.connected, "TERHUBUNG", "PUTUS");
        setText("mcYouTubeDetail", yt.connected ? "Akun siap untuk upload" : "Hubungkan YouTube dari panel YouTube Studio.");
      } else {
        setHealth("mcYouTube", false, "TERHUBUNG", "CEK TOKEN");
        setText("mcYouTubeDetail", outcomes[1].reason && outcomes[1].reason.message || "Status YouTube belum bisa dibaca.");
      }

      if (!ap) {
        setText("mcSeriesTitle", "Status Autopilot belum bisa dibaca.");
        setText("mcEpisodeProgress", outcomes[0].reason && outcomes[0].reason.message || "Periksa Access Token dan migrasi D1.");
        renderJobs([]);
        renderQuality(null);
      } else {
        const jobs = ap.recent_jobs || [];
        const latest = jobs[0] || null;
        const completed = jobs.find((job) => job.status === "complete" && job.result);
        const result = parsedResult(completed);
        const series = result.series_state || {};
        setText("mcSeriesTitle", series.title || "Belum ada serial selesai.");
        setText("mcEpisodeProgress", series.title ?
          ("Episode " + (series.episode || "?") + " / " + (series.max_episodes || "?") +
            (series.finished ? " · TAMAT — cerita baru akan dipilih pada run berikutnya." : " · berlanjut otomatis")) :
          "Episode pertama akan membentuk Story Universe baru.");
        setText("mcCharacterBible", series.character_bible || "Character Bible akan tersimpan setelah episode selesai.");
        setText("mcRecap", series.recap || "Belum ada ringkasan episode.");
        setText("mcLastVideo", result.url ? "Video terakhir: " + result.url : "");
        renderQuality(result.quality_report || null);
        renderJobs(jobs);
        setText("mcCheckedAt", "Diperiksa " + displayDate(new Date().toISOString()) +
          " · Autopilot " + (ap.settings && ap.settings.enabled ? "AKTIF" : "NONAKTIF"));
        if (latest) setText("mcWorkerDetail", "Job terakhir: " + latest.status.toUpperCase());
      }
    } catch (error) {
      setHealth("mcWorker", false, "ONLINE", "TIDAK TERJANGKAU");
      setText("mcWorkerDetail", error.message || "Koneksi gagal.");
      setText("mcCheckedAt", "Pemeriksaan gagal.");
      setText("mcGeneratorStatus", "Tidak dapat membaca kesehatan sistem: " + (error.message || error));
    } finally {
      if (button) { button.disabled = false; button.textContent = "↻ Periksa Semua Sistem"; }
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("mcRefresh") && $("mcRefresh").addEventListener("click", refresh);
    $("mcOpenActions") && $("mcOpenActions").addEventListener("click", () => window.open(ACTIONS_URL, "_blank", "noopener"));
    $("mcGoSettings") && $("mcGoSettings").addEventListener("click", () => {
      const nav = document.querySelector('[data-page="settings"]');
      if (nav) nav.click();
    });
    const nav = document.querySelector('[data-page="controlCenter"]');
    if (nav) nav.addEventListener("click", refresh);
    refresh();
  });
})();