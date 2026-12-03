# MyuuAI Autopilot Cloud foundation

This migration creates the persistent database tables used by the cloud scheduler:
- `youtube_tokens`: encrypted channel refresh token (never store raw OAuth tokens).
- `autopilot_settings`: master switch and publishing policy. It is OFF by default.
- `autopilot_jobs`: durable job queue for scheduled work.

## Apply
Create a Cloudflare D1 database named `myuuai-db`, then apply:
```sh
npx wrangler d1 create myuuai-db
npx wrangler d1 migrations apply myuuai-db --remote
```
Add the returned database_id to the `[[d1_databases]]` binding in wrangler.toml with binding `DB`.
Do not enable public autopublishing until a complete content-generation pipeline, trend data source, moderation checks, and job retry handling have been tested.
