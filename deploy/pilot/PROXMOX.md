# Hestia in a Proxmox container

For a household that already runs its own Proxmox server: Hestia goes in one unprivileged Debian
container on their own tailnet, with the model on their iPhone (phone mode), the same as a pilot
Pi. It is written so the household's own agent can work through it beside them.

## For the agent working through this

Every step is marked with where it runs:

- **HOST**: a root shell on the Proxmox host. Only the steps marked HOST touch the host. Back
  up any host file before editing it (`cp file file.bak`), and show the person the change first.
- **CONTAINER**: a shell inside the Hestia container.
- **PERSON**: needs the person: a login, an admin console, a phone, or a decision. Stop, say what
  is needed, and wait.

Hold these lines the whole way. They are what keeps the house's memory private:

1. **The brain has no login.** Whoever can reach its port can read everything in it and act
   with it. The network is the lock: the brain binds only to the container's Tailscale address.
   Never bind it to `0.0.0.0` or a LAN address, and never change `setup.sh` to do so.
2. **Nothing faces the internet.** No port forward, no reverse proxy (Nginx Proxy Manager or
   any other), no Tailscale Funnel. If the server already publishes services such as Nextcloud
   or a game server, Hestia shares none of their paths, proxies or mounts.
3. **No shared storage with other guests.** The container gets its own disk and its own backup
   volume, nothing bind-mounted from another service.
4. **Device tokens are shown once.** They go into the phone app and nowhere else: not into notes,
   memory files, commit messages or chat summaries.
5. **No shell tool, no cloud model.** Don't add either to Hestia. The person's own assistant can
   read Hestia over MCP later (`brain/mcp_server.py`); Hestia never calls out to it.

`setup.sh` is safe to run again and stops where a person is needed. When it stops, do what it
says, then run it again. Run `--dry-run` first to see every step.

## What you end up with

- An unprivileged Debian 13 container named `hestia`: 4 cores, 4 GiB memory, a 32 GiB disk.
  The brain uses a few hundred MB; Ollama keeps EmbeddingGemma loaded for the library (about
  0.6 GB). No chat model runs on the server: the household's iPhone runs it.
- The brain on the container's Tailscale address, port 8730, and HTTPS through `tailscale serve`
  for the app. A network guard inside the container drops LAN traffic for that address.
- Nightly backups twice over: Hestia's own consistent snapshot of the database to a volume of its
  own (30 nights), and a Proxmox backup of the whole container to a USB drive.

## What you need first

- **PERSON:** the household's own Tailscale account, and access to its admin console.
- **PERSON:** an iPhone with the Hestia app. The app comes from the operator (TestFlight or an
  Xcode install); ask them.
- The phone model and its chat template, downloaded in step 7. They must match these:

      43a7d09a0e9cba91b63eb7052488b9564569bddfd65754d2e426465e572a7452  LFM3-1.7B-QAD-Q4_0.gguf
      f45005c50cd2a97329722bf3a2dee9f16c04cdf825a589b280fb7e99e6827818  chat_template.jinja

- **PERSON:** the household's time zone (for example `America/New_York`) and the house's
  latitude and longitude to one or two decimals (for the weather tool; only those two numbers
  ever leave the box).
- **PERSON:** which USB drive on the host holds the Proxmox backups, and a free container ID.

## 1. Create the container (HOST)

    pveam update
    pveam available --section system | grep debian-13
    pveam download local <debian-13-standard template name from the list>

    pct create <CTID> local:vztmpl/<that template> \
      --hostname hestia --unprivileged 1 --features nesting=1 \
      --cores 4 --memory 4096 --swap 1024 --rootfs local-lvm:32 \
      --net0 name=eth0,bridge=vmbr0,ip=dhcp,firewall=1 --onboot 1

`nesting=1` lets Debian 13's systemd run properly in the container. `keyctl` is not needed:
Hestia does not use Docker.

## 2. Let Tailscale in (HOST)

An unprivileged container has no `/dev/net/tun` until the host passes it in. With the container
stopped, add these two lines to `/etc/pve/lxc/<CTID>.conf` (back it up first):

    lxc.cgroup2.devices.allow: c 10:200 rwm
    lxc.mount.entry: /dev/net/tun dev/net/tun none bind,create=file

## 3. The backup volume (HOST)

Hestia's nightly snapshot needs an ext4 volume at `/mnt/hestia-backup`. In a container there is
no USB drive to label, so the host gives it one. `backup=1` puts it in the Proxmox backup too:

    pct set <CTID> --mp0 local-lvm:8,mp=/mnt/hestia-backup,backup=1

That volume is on the same disk as the container, so it guards against a bad night, not a dead
disk. For that, back up the whole container to a USB drive. **PERSON:** which drive. Then add it
as backup storage that refuses to write when the drive is missing, and schedule the job:

    pvesm add dir usb-backup --path <drive mount>/proxmox-backup --content backup \
      --is_mountpoint <drive mount> --create-subdirs 1
    pvesh create /cluster/backup --schedule 03:30 --vmid <CTID> --storage usb-backup \
      --mode snapshot --compress zstd --prune-backups keep-last=14 --enabled 1

Any filesystem works for this storage: the backup is one archive file written by the host.

## 4. The container firewall (HOST)

A second lock beside the guard inside the container. `/etc/pve/firewall/<CTID>.fw`:

    [OPTIONS]
    enable: 1
    policy_in: DROP
    policy_out: ACCEPT

    [RULES]
    IN ACCEPT -p udp -dport 41641 # Tailscale direct connections; without it Tailscale relays

Proxmox applies a guest's firewall only when the datacenter firewall is on
(`/etc/pve/firewall/cluster.fw`, `enable: 1`). **PERSON:** if it is off, turning it on is their
decision: it affects the host and every guest, and a wrong host rule can lock them out of the
web UI. If they leave it off, Hestia is still covered by the tailnet-only bind and the guard
inside the container; this file starts working whenever they turn it on.

## 5. A user inside the container (CONTAINER, as root)

    pct start <CTID> && pct enter <CTID>        # from the host
    apt-get update && apt-get -y full-upgrade
    apt-get install -y sudo git curl
    adduser hestia && usermod -aG sudo hestia
    timedatectl set-timezone <their zone>       # if this fails in the container:
                                                # ln -sf /usr/share/zoneinfo/<their zone> /etc/localtime

Everything from here runs as `hestia` (`su - hestia`), never as root: `setup.sh` refuses root.

## 6. Join the household's tailnet (CONTAINER, then PERSON)

    curl -fsSL https://tailscale.com/install.sh | sh
    sudo tailscale up --hostname hestia

**PERSON:** open the login link and sign in with the household's account. Then, in the admin
console's DNS page, turn on MagicDNS and HTTPS certificates. Note the tailnet's name as the admin
console shows it: `setup.sh` needs it and stops until it matches, so the box never joins anyone
else's tailnet by mistake.

## 7. The model (CONTAINER)

Both files are public on Hugging Face (Liquid AI's LFM3), so the container can fetch them itself:

    mkdir -p ~/models/lfm3 && cd ~/models/lfm3
    curl -fLO https://huggingface.co/LiquidAI/LFM3-1.7B-GGUF/resolve/main/LFM3-1.7B-QAD-Q4_0.gguf
    curl -fLO https://huggingface.co/LiquidAI/LFM3-1.7B/resolve/main/chat_template.jinja
    sha256sum LFM3-1.7B-QAD-Q4_0.gguf chat_template.jinja

Both checksums must match the ones above. If either differs, stop: don't use the file.

## 8. Run the setup (CONTAINER)

    git clone https://github.com/thefullnacho/hestia ~/hestia
    ~/hestia/deploy/pilot/setup.sh --dry-run --tz <zone> --lat <lat> --lon <lon> \
      --tailnet <their tailnet> --phone <name>-iphone
    ~/hestia/deploy/pilot/setup.sh --tz <zone> --lat <lat> --lon <lon> \
      --tailnet <their tailnet> --phone <name>-iphone

Expect it to say "not a Pi 5, carrying on" and that the root disk is not an NVMe SSD: both are
fine here. Step 8 should report the backup volume as provided by the host. The `--phone` step
prints a device token once: **PERSON** enters it in the app with the box's HTTPS address
(`https://hestia.<tailnet>.ts.net`), and nobody writes it down anywhere else.

## 9. Check the lock (CONTAINER and PERSON)

    ss -ltn | grep 8730                            # only the 100.x address, never 0.0.0.0
    curl -s http://$(tailscale ip -4):8730/health  # "backend": "phone"

Then, from another machine on the household's LAN that is **not** on Tailscale:

    curl -m 5 http://<container LAN address>:8730/health   # must fail: nothing listens there

And from the phone, the app connects and `/health` shows the phone as connected.

Anyone else on the household's tailnet can reach the brain too. If the tailnet has other people
or shared machines on it, **PERSON:** add an access rule in the admin console so only the
household's own devices can reach the `hestia` machine.

## Afterwards

- **Updating:** `cd ~/hestia && git pull`, then run `setup.sh` again with just `--tailnet`.
- **Another phone:** run `setup.sh` again with `--tailnet` and the new `--phone`.
- **Home Assistant:** in its own VM (Home Assistant OS), not in this container. Then put
  `HA_URL` and a long-lived `HA_TOKEN` in
  `~/.config/systemd/user/hestia-brain.service.d/local.conf` and restart the brain
  (`systemctl --user restart hestia-brain`). Keep the token out of chat and notes.
- **A GPU later:** Hestia can run its own model when the server gets a card with enough memory
  (about 10 GB for the house model). That is a configuration change on the same install.
- **The operator's access:** only if the household wants help. They share this one machine from
  their admin console; the steps and the quarantine check are in README.md, "Sharing the box".
  While it is shared, the operator can read the brain's data.

## When something stops

- `tailscale up` says it cannot open `/dev/net/tun`: step 2 is missing or the container was not
  restarted after it.
- The network guard step fails to load its rules: report the error to the operator rather than
  skipping it.
- Step 8 says the volume is not ext4, or asks for a USB drive: step 3's `mp0` is missing.
- Anything else: `journalctl --user -u hestia-brain -n 50`, and the output of the step that failed.
