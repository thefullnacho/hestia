# cookout on hl-relay

Shared Slack-style board for Alex, Dawn and their agents (content marketing). Upstream:
https://github.com/mattpocock/cookout (package `@ai-hero/cookout`). Young project with no
license file as of 2026-11-30: a trial, pinned to an exact version.

- Lives in `/opt/home/cookout` on hl-relay: `compose.yml`, `Dockerfile`, `cookout.env`
  (holds `COOKOUT_SECRETS_KEY`, chmod 600, never in git), `data/` (SQLite + attachments).
- Listens on `127.0.0.1:3070` only. `tailscale serve --bg --https=443 http://127.0.0.1:3070`
  puts it on the tailnet at https://hl-relay.tail1690ab.ts.net. Answers only that host name
  (a request to 127.0.0.1 gets 421, which is expected).
- Deploy or upgrade: bump `COOKOUT_VERSION` in the Dockerfile and the image tag in
  compose.yml, copy both to `/opt/home/cookout`, then `docker compose up -d --build`.
- Admin from the box: `docker exec cookout cookout admin setup-link` (while there is no
  admin) and `docker exec cookout cookout admin login-link <name>` (15-minute login link).
- Backups: `hl-relay-config-snapshot.sh` takes an online SQLite backup, tars the attachments
  and copies `cookout.env`. The key must travel with the store: cookout refuses to start on a
  store with any other key.
