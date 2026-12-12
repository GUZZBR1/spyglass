-- Apply once to databases that were created before multipart cleanup tracking.
CREATE TABLE IF NOT EXISTS multipart_uploads (
  upload_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, object_key TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS multipart_uploads_job ON multipart_uploads(job_id);
