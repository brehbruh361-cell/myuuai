CREATE TABLE IF NOT EXISTS skill_package_files (
  skill_id TEXT NOT NULL,
  path TEXT NOT NULL,
  content TEXT NOT NULL,
  byte_size INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (skill_id, path),
  FOREIGN KEY (skill_id) REFERENCES skills_catalog(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_skill_package_files_skill ON skill_package_files(skill_id);
