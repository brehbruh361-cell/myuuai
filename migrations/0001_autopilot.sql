CREATE TABLE IF NOT EXISTS youtube_tokens (
  id TEXT PRIMARY KEY,
  refresh_token TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS autopilot_settings (
  id TEXT PRIMARY KEY,
  enabled INTEGER NOT NULL DEFAULT 0,
  daily_target INTEGER NOT NULL DEFAULT 1,
  privacy_status TEXT NOT NULL DEFAULT 'private',
  niche TEXT NOT NULL DEFAULT 'original short-form entertainment',
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS autopilot_jobs (
  id TEXT PRIMARY KEY,
  status TEXT NOT NULL DEFAULT 'queued',
  kind TEXT NOT NULL,
  payload TEXT NOT NULL,
  result TEXT,
  error TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  run_after TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_autopilot_jobs_due ON autopilot_jobs(status, run_after);
INSERT OR IGNORE INTO autopilot_settings (id, enabled, daily_target, privacy_status, niche, updated_at)
VALUES ('main', 0, 1, 'private', 'original short-form entertainment', datetime('now'));
