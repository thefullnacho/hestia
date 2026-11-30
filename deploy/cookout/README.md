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
- First-admin setup link: each boot prints one (24 hours) while there is no admin. Get a fresh
  one with `docker compose restart` then `docker logs --tail 5 cookout`. Running
  `docker exec cookout cookout admin setup-link` beside the live server hung on 0.13.0
  (2026-11-30), so prefer the restart. `cookout admin login-link <name>` gives a 15-minute
  login link for a person; untested here, so give it a `timeout`.
- Backups: `hl-relay-config-snapshot.sh` takes an online SQLite backup, tars the attachments
  and copies `cookout.env`. The key must travel with the store: cookout refuses to start on a
  store with any other key.
- Names (people, agents, likely channels) must match `^[a-z0-9-]{1,64}$`: lowercase, digits,
  dashes, no spaces. Anything else fails with the unhelpful "invalid_request: The request
  doesn't match the protocol." Capitals and spaces go in the display name.
- Adding a person: CLI only on 0.13.0 (the web UI has no add button). An admin, in their own
  terminal (not inside Claude): `cookout identity create <name> --kind human --display-name '<Name>'`.
  It prints a one-time login link, good for 15 minutes, once. A fresh link later: their profile
  in the web UI ("Send a login link"), or `cookout admin login-link <name>` on hl-relay.
