// MyuuAI Storage Manager for Cloudflare R2.
// Only objects explicitly marked with upload status are eligible for retention cleanup.
// Unmarked objects are never deleted automatically.
const DAY = 24 * 60 * 60 * 1000;
const SUCCESS_RETENTION_DAYS = 30;
const FAILED_RETENTION_DAYS = 7;

function isoDate(value) {
  const time = Date.parse(String(value || ""));
  return Number.isFinite(time) ? time : null;
}

export async function getStorageStatus(env) {
  const bucket = env.MYUUAI_MEDIA;
  if (!bucket) {
    return {
      success: true,
      configured: false,
      message: "R2 belum terhubung. Tambahkan binding MYUUAI_MEDIA ke bucket MyuuAI.",
      objects: 0,
      bytes: 0,
      eligible_for_cleanup: 0,
    };
  }

  let cursor;
  let objects = 0;
  let bytes = 0;
  let eligible = 0;
  let uploaded = 0;
  let failed = 0;
  do {
    const page = await bucket.list({ limit: 1000, ...(cursor ? { cursor } : {}) });
    for (const item of page.objects || []) {
      objects += 1;
      bytes += Number(item.size || 0);
      const meta = item.customMetadata || {};
      const timestamp = isoDate(meta.uploaded_at || meta.created_at);
      const age = timestamp === null ? 0 : Date.now() - timestamp;
      if (meta.youtube_verified === "true" && age >= SUCCESS_RETENTION_DAYS * DAY) {
        eligible += 1;
        uploaded += 1;
      } else if (meta.upload_status === "failed" && age >= FAILED_RETENTION_DAYS * DAY) {
        eligible += 1;
        failed += 1;
      }
    }
    cursor = page.truncated ? page.cursor : undefined;
  } while (cursor);

  return {
    success: true,
    configured: true,
    objects,
    bytes,
    megabytes: Number((bytes / 1024 / 1024).toFixed(2)),
    eligible_for_cleanup: eligible,
    eligible_uploaded: uploaded,
    eligible_failed: failed,
    retention_days: { uploaded: SUCCESS_RETENTION_DAYS, failed: FAILED_RETENTION_DAYS },
    policy: "Only verified YouTube uploads older than 30 days and explicitly failed uploads older than 7 days are eligible. Unmarked and unverified files are preserved.",
  };
}

export async function cleanupStorage(env) {
  const bucket = env.MYUUAI_MEDIA;
  if (!bucket) {
    return { success: false, configured: false, deleted: 0, message: "R2 binding MYUUAI_MEDIA belum tersedia." };
  }

  const now = Date.now();
  let cursor;
  let deleted = 0;
  let preserved = 0;
  const failures = [];
  do {
    const page = await bucket.list({ limit: 1000, ...(cursor ? { cursor } : {}) });
    const keys = [];
    for (const item of page.objects || []) {
      const meta = item.customMetadata || {};
      const timestamp = isoDate(meta.uploaded_at || meta.created_at);
      if (timestamp === null) { preserved += 1; continue; }
      const age = now - timestamp;
      const verifiedOldUpload = meta.youtube_verified === "true" && age >= SUCCESS_RETENTION_DAYS * DAY;
      const expiredFailedUpload = meta.upload_status === "failed" && age >= FAILED_RETENTION_DAYS * DAY;
      if (verifiedOldUpload || expiredFailedUpload) keys.push(item.key);
      else preserved += 1;
    }
    if (keys.length) {
      try {
        await bucket.delete(keys);
        deleted += keys.length;
      } catch (error) {
        failures.push(String(error?.message || error).slice(0, 240));
      }
    }
    cursor = page.truncated ? page.cursor : undefined;
  } while (cursor);

  return {
    success: failures.length === 0,
    configured: true,
    deleted,
    preserved,
    failures,
    checked_at: new Date().toISOString(),
  };
}

export async function archiveVerifiedVideo(request, env) {
  const bucket = env.MYUUAI_MEDIA;
  if (!bucket) {
    return { success: false, configured: false, archived: false, message: "R2 belum terhubung." };
  }
  const form = await request.formData();
  const video = form.get("video");
  const videoId = String(form.get("video_id") || "").trim();
  const date = String(form.get("date") || new Date().toISOString().slice(0, 10));
  if (!(video instanceof File) || !videoId || !/^[A-Za-z0-9_-]{6,80}$/.test(videoId)) {
    throw new Error("File video atau ID YouTube tidak valid.");
  }
  if (video.size < 1 || video.size > 60 * 1024 * 1024) {
    throw new Error("Ukuran video harus di antara 1 byte dan 60 MB.");
  }
  if (!/^\\d{4}-\\d{2}-\\d{2}$/.test(date)) {
    throw new Error("Tanggal arsip tidak valid.");
  }
  const key = `videos/${date}/${videoId}.mp4`;
  await bucket.put(key, video.stream(), {
    httpMetadata: { contentType: "video/mp4", cacheControl: "private, max-age=0" },
    customMetadata: {
      upload_status: "uploaded",
      youtube_verified: "true",
      youtube_video_id: videoId,
      youtube_url: "https://youtu.be/" + videoId,
      uploaded_at: new Date().toISOString(),
    },
  });
  return { success: true, configured: true, archived: true, key, size: video.size, youtube_url: "https://youtu.be/" + videoId };
}
