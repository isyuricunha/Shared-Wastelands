# Shared Wastelands | Dedicated server

**Host your own persistent Kenshi multiplayer world.**

A containerized distribution of the [Shared Wastelands](https://github.com/Melaus123/Shared-Wastelands) community mod, with a lightweight optional administration panel, graceful shutdown, persistent saves and automated releases. No Kenshi game installation is required on the server.

[Quick start](#quick-start) · [Connect](#connect-to-the-world) · [Configuration](#configuration) · [Web panel](#optional-administration-panel) · [Mods](#manage-your-mods) · [Backups](#backup-and-restore) · [Benchmarks](#reproducible-benchmarks)

[GitHub Releases](https://github.com/isyuricunha/Shared-Wastelands/releases) · [GHCR](https://github.com/isyuricunha/Shared-Wastelands/pkgs/container/shared-wastelands) · [Docker Hub](https://hub.docker.com/r/isyuricunha/shared-wastelands) · [Steam Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3812821104)

## What you need

| Requirement | Supported |
| --- | --- |
| Host | Linux AMD64/x86-64, including tested non-AVX2 Ivy Bridge-class CPUs |
| Container runtime | Docker Engine and Docker Compose v2 |
| Game server | Original Shared Wastelands 0.4.6, running through Wine |
| Client | Kenshi with the matching Shared Wastelands mod and compatible game version |
| Network | Reachable UDP port 27016; optional panel TCP 27017 |
| ARM64 | Not supported for the full runtime; native core tests do not establish compatibility |

The original Windows x64 executable is packaged without proprietary Kenshi game files. The server coordinates a distributed client simulation; it is not a replacement for the game client.

## Quick start

### 1. Copy the Compose file

Create an empty directory, save the following as `compose.yaml`, and edit the bind address on the game port to your reachable VPN or authorized public interface. The default loopback address permits local testing only. No repository clone, build or separate `.env` file is required.

This example pins the previously published packaging release `docker-0.5.0` (upstream mod 0.4.5). For upstream 0.4.6 (protocol 187), use the 0.4.6 compatibility tag once publication is verified. All players must update their mod. Back up the stopped world before upgrading. The new LOADING AREAS rule defaults to Keep running; GAME SPEED CONTROL also supports Latest choice wins. Newer features described on the development branch, including the Mods workspace, may require the next published release; check [Releases](https://github.com/isyuricunha/Shared-Wastelands/releases) before upgrading.

```yaml
services:
  kenshi:
    image: &server-image ghcr.io/isyuricunha/shared-wastelands:docker-0.5.0
    platform: linux/amd64
    init: true
    restart: unless-stopped
    stop_grace_period: 100s
    ports:
      - "127.0.0.1:27016:27016/udp" # Change host IP for multiplayer.
    environment:
      SERVER_PORT: "27016"
      WORLD_NAME: &world-name "default"
      MAX_CONNECTED: "16"
      PANEL_CONTROL: "1"
      WORLD_RULES: |
        # world password =
        # damage = 1
        # different mods = Accepted
    volumes:
      - kenshi-data:/data
      - kenshi-control:/control
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    logging:
      driver: json-file
      options: {max-size: "10m", max-file: "3"}

  panel:
    image: *server-image
    platform: linux/amd64
    profiles: ["panel"]
    init: true
    read_only: true
    restart: unless-stopped
    entrypoint: ["python3", "/opt/shared-wastelands/panel.py"]
    healthcheck:
      disable: true
    environment:
      WORLD_NAME: *world-name
      PANEL_PASSWORD: "change-me-before-use"
      PANEL_ALLOW_WEAK_PASSWORD: "0"
      PANEL_SECURE_COOKIE: "0"
      PYTHONUNBUFFERED: "1"
    ports:
      - "127.0.0.1:27017:27017/tcp" # Keep private; use VPN or HTTPS.
    volumes:
      - kenshi-control:/control:ro
    depends_on:
      kenshi:
        condition: service_started
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    logging:
      driver: json-file
      options: {max-size: "5m", max-file: "2"}

volumes:
  kenshi-data:
  kenshi-control:
```

Alternatively use Docker Hub: replace the image reference with `docker.io/isyuricunha/shared-wastelands:docker-0.5.0`. The complete, configurable development template is [compose.yaml](compose.yaml).

### 2. Start the world

```sh
docker compose config --quiet
docker compose up -d
docker compose ps
docker compose logs --tail=100 -f kenshi
```

The game runs in the background and the world is stored in the named volume. Ctrl+C exits the log viewer without stopping the server. To stop the game gracefully, use `docker compose stop`.

### 3. Enable the optional panel

Change the panel password placeholder to a unique password of at least 12 characters. Set the panel bind to a private VPN address if remote administration is necessary. Run:

```sh
docker compose --profile panel up -d
```

Open `http://127.0.0.1:27017` from the host (or the chosen private address), and sign in as `admin` with the password you configured. The default placeholder is intentionally rejected. Do not expose the panel over public plain HTTP.

## Connect to the world

1. Install the [Shared Wastelands Steam Workshop mod](https://steamcommunity.com/sharedfiles/filedetails/?id=3812821104) matching the server's upstream version.
2. Launch Kenshi with that mod active.
3. Open the mod's multiplayer interface and join the server using its reachable IP address and UDP port 27016 (or the mapped host port).
4. Supply the world password if set. To configure the world's mod list, use the in-game administrator workflow in [Manage your mods](#manage-your-mods).

Check that your firewall/VPN permits UDP traffic. A healthy ENet transport check verifies network protocol reachability locally, not full game-client admission. The web panel's TCP port is separate.

## Configuration

Everything is configured directly in `compose.yaml`. No .env file is required.

| Compose setting | Default | Purpose |
| --- | --- | --- |
| ports | 127.0.0.1:27016:27016/udp | Bind IP and UDP port; replace loopback for hosting |
| SERVER_PORT | 27016 | Internal UDP port; match the container port mapping |
| WORLD_NAME | default | Persistent world folder |
| MAX_CONNECTED | 16 | Maximum connected players (1–256) |
| WORLD_RULES | Comments only | Optional gameplay rules and world/admin/owner passwords |
| volumes | kenshi-data:/data | Persistent named volume or an absolute host path |
| image | GHCR packaging tag | Versioned image reference (recommended) |

Uncomment the desired entries under WORLD_RULES. The upstream rule parser validates them before startup. Explicit entries are applied at each game server start; unspecified rules are preserved, including passwords. Invalid entries stop startup without changing the existing file. Empty explicit password values clear the corresponding password. Race-specific rules use the upstream kenshi_api.cfg. Never commit real credentials; protect your local Compose file and volume. The original server stores passwords in plaintext in rules.txt. Use a strong world password when exposing the server publicly.

The container runs as UID/GID 10001, without root privileges. Set ownership for a bind mount before startup. A managed volume is initialized from the image automatically. World data is under /data/worlds. Logs: `docker compose logs -f`. Stop with `docker compose stop` to allow the server to drain writes. Back up the entire data volume while stopped. Keep a separate copy on another device; never delete the only good backup.

## Optional administration panel

The Astro 6.4.8 panel is not started by default. It is built as static assets and served by Python, without a Node.js runtime, remote fonts or CDNs. It uses YuTheme and its optional Starfield Depth background. The default panel credential in Compose is deliberately rejected at startup.

1. Edit `PANEL_PASSWORD` in the panel service (at least 12 characters, different from the example). Change the panel's host bind only if remote access is required.
2. Run `docker compose --profile panel up -d`.
3. Open `http://127.0.0.1:27017` for local access, or use your own VPN/TLS endpoint. Username: `admin`.
4. Use the status, world rule and lifecycle controls. Save explicit changes; rules configured in Compose take precedence when the game restarts.

The panel exposes only the private Unix control socket, mounted read-only. No Docker socket, host shell, direct save mount or arbitrary command execution is provided. Sign in using the form; sessions use an expiring HttpOnly, SameSite=Strict cookie and are invalidated on logout or panel restart. Use TLS or a trusted encrypted VPN, never the public Internet over plain HTTP. Set PANEL_SECURE_COOKIE to 1 when serving over HTTPS. PANEL_ALLOW_WEAK_PASSWORD defaults to 0; enable only for isolated private testing. The game uses UDP 27016, the panel TCP 27017.

In **Access**, reveal a stored game password on demand or set a new one. New password fields left blank preserve current values. The world password gates ordinary joins; the administrator password requires membership in `admins.txt` and grants world-rule administration; the owner password grants the highest authority and only the owner chooses administrators. Use `/login` in game chat. Owner authentication at admission bypasses world-password and access/ban checks. Changes to administrator or owner passwords invalidate corresponding game logins. The reveal endpoint is authenticated, same-origin, non-cacheable and separate from general status/rules; the browser masks or clears values when hidden. Old stored password proofs without plaintext cannot be revealed. Keep elevated credentials private.

Status shows lifecycle state, uptime, container memory, configured slots and recent sanitized supervisor events. `ready` means UDP is listening; Docker health independently checks an actual ENet transport handshake. Intentional panel stop leaves the supervisor alive and game health becomes unhealthy until started again. Unexpected game exit causes a container restart. A transport handshake is not full game login, authentication or gameplay.

The panel can start, stop, restart, edit gameplay rules and passwords, and request a backup after a clean stop. The development branch also adds a Mods workspace for editing the compatibility list and an in-panel documentation guide. No raw player list, actual mod installation, bans, whitelist, in-game permissions, map editor, or remote restore is exposed: those functions require a separately validated upstream administrative interface. Use the game client for supported native administration. The panel does not claim to implement these functions.

The panel supports English and Brazilian Portuguese, including rule labels and messages. Its typed rule editor distinguishes saved values, upstream defaults and host-inherited settings. Missing rules are not written simply by viewing the page. Suggested host values are not live game measurements.

## Manage your mods

Shared Wastelands compares client-side mods against a persistent world list. **It does not install the actual mods on the server.** Each player must have the actual game files and matching client version.

### First-time setup — no import required

1. On your PC, enable Shared Wastelands and your desired gameplay mods in the Kenshi launcher. Set the load order and launch.
2. Keep the dedicated server running and join the multiplayer world.
3. In the web panel, open **Access** and set or reveal the owner password. In the game chat type `/login YOUR_OWNER_PASSWORD`, replacing the placeholder with your actual owner password. A player already listed and logged in as an administrator can also register the list.
4. Inside the running world, open the pause menu, then **MULTIPLAYER → GAME OPTIONS → MODS**.
5. Click **USE MY MODS FOR THIS WORLD**, then confirm **YES**.
6. Back in the web panel, open **Mods → Reload mod list**. The server writes the list automatically. Do not stop the game or import a file for this workflow.
7. Choose **Different Mods** in World rules to configure the mismatch policy.

If the button is disabled, verify your in-game administrator/owner login and that you are in a running multiplayer world. A registration refusal may indicate that the game could not read its own mod list or files.

The server writes exact names, versions, checksums and order to `/data/worlds/<world>/mods.txt` inside the game container. The first player does not register the list automatically. No registered list means no compatibility checks; a registered empty list expects zero mods/plugins.

| Policy | New connections |
| --- | --- |
| Accepted (default) | Differences are allowed with a warning. |
| Rejected | Incompatible clients are refused, with upstream exceptions for authenticated administrators/owner and unreadable-file-only differences. |

Changing the list or policy never kicks already connected clients. The upstream server reads a changed list at the next greeting. Use the same mod version and files on every client for reliable multiplayer.

### Where do I get mods.txt? Import and export

There is no verified standalone client-side export of this format. First register your client list using the steps above, then use **Mods → Export saved list** in the web panel. The exported file is a portable compatibility list, not a modpack. You can reuse it in another server with **Import existing mods.txt**.

| File | Origin | Can the panel import it? |
| --- | --- | --- |
| `mods.txt` | Shared Wastelands server, after in-game registration | Yes |
| `data/mods.cfg` | Kenshi launcher: active mod filenames and order | No; missing version and checksum data |
| `data/__mods.list` | Kenshi launcher list | No |
| Workshop collection or item IDs | Steam | No |

### Edit or import an existing list (development branch)

Export the saved list first if one exists. Stop the game cleanly from Overview, create a backup, import the existing `mods.txt` or manually edit genuine rows, then confirm **Save mod list** and start the game again. Manual editing is an advanced option; do not invent checksums. Compatibility policy remains in World rules, linked from Mods.

Imports modify a draft, not the game files. The panel accepts the upstream format (up to 1024 active mods and 1024 plugin DLLs, each row at most 512 UTF-8 bytes). Active mods are kept in load order; plugin filenames are lowercase and sorted. The web panel does not compute fingerprints from arbitrary downloads, invent checksums or install Workshop items. Its editing validation is intentionally stricter than the upstream text parser; malformed existing files require offline review.

```text
# Illustrative format only — do not copy fictional checksums as a real mod list.
known=1
hash=
a=Example.mod|1|12345678
p=example.dll|abcdef01
```

A real mod row is `name|version|crc`; a plugin row is `dll|crc`. The upstream CRC32 includes the file size before the file contents, so a generic CRC32 of the file alone is not equivalent. The whole-list fingerprint is informational, not used for exact comparisons. Do not replace these records with Steam Workshop IDs. Source: [upstream mod list implementation](https://github.com/Melaus123/Shared-Wastelands/blob/main/src/common/modlist.h).

The **Documentation** page explains installation, connection, configuration, mods, security, backup, recovery and troubleshooting in English and Brazilian Portuguese, with contextual links from the forms.

## Backup and restore

Use the panel to stop the game, wait for the clean stop indication, then request a backup. Start the game again once the archive is complete. Backups live in `/data/backups` inside the persistent data volume and contain sensitive world information. Backups are not automatically pruned; keep one verified recent archive plus an independent copy where possible. Remove older archives manually only after verifying the new copy.

Alternatively stop both services and use the offline helper:

```sh
docker compose --profile panel stop
docker compose run --rm --no-deps --entrypoint python3 kenshi /opt/shared-wastelands/world_backup.py backup
```

The command prints the archive filename. Restore into a new world name, never an existing world. Substitute the archive filename from the backup command:

```sh
docker compose run --rm --no-deps --entrypoint python3 kenshi /opt/shared-wastelands/world_backup.py restore --world recovered --archive ARCHIVE.tar.gz
```

Set WORLD_NAME in Compose to the restored world before starting the game. Keep the original offline while testing the restored identity. The helper rejects existing destinations, symbolic links, unsafe archive paths and concurrent world use. The panel backup is allowed only after a clean shutdown; the offline CLI requires an exclusive world lock and the operator must first ensure the previous stop was clean. Restore a trusted archive only.

## Updates and rollback

Stop gracefully, take a verified backup, record the current image digest and copy the local Compose configuration to a private location. Select the desired versioned image in Compose, pull it, start and verify health and client compatibility. If a regression occurs, stop the new instance and restore the recorded image and, if required, the pre-upgrade backup into a new world directory. Do not use `docker compose down -v` on data you want to keep.

## Logs and troubleshooting

Use `docker compose logs --tail=100 -f kenshi`. The supervisor emits bounded structured lifecycle events without credentials, and the upstream server writes its own world log. Docker log rotation is configured in Compose; upstream on-disk logs may have independent retention. Treat those logs as private and review them before sharing. If the server is unhealthy, check the UDP port, matching client version, world rules and logs. If the panel refuses to start, replace the default password. If status is unavailable, check that the game supervisor is running and PANEL_CONTROL is enabled.

## Reproducible benchmarks

One local run on an AMD64 Ivy Bridge-class CPU without AVX2, upstream 0.4.5, no actual players:

| Metric | Observed |
| --- | ---: |
| New container to ENet handshake | 5.90 s |
| Game idle RAM / CPU sample | 129.4 MiB / 1.25% |
| Panel RAM / CPU sample | 11.26 MiB / 0.02% |
| ENet probe plus Docker exec wall time, median / max (10 probes) | 74.74 / 76.25 ms |
| Image size (Docker inspect) | 2,186,829,370 bytes |
| Game writable layer | 1,271,087,104 bytes |

The wall time includes Docker CLI and process startup; it is **not network RTT**. Memory/CPU are single samples, not load averages. The Wine installation and prefix dominate disk usage. The Astro build is pinned to 6.4.8: 7.4.13 failed with SIGILL on this CPU. A full Linux-native server, ARM64 runtime, actual Kenshi multiplayer sessions, prolonged load, browser layout/accessibility audit and player capacity benchmarks are not yet validated.

Reproduce using an already-built development image:

```sh
python3 docker/tests/panel.py shared-wastelands:dev --benchmark
```

The test creates and removes only its own disposable containers and volumes. Reuse one development tag, check free disk before builds, and do not run global Docker cleanup on shared hosts.

## Development and releases

### Build locally

```sh
git clone https://github.com/isyuricunha/Shared-Wastelands.git
cd Shared-Wastelands
./docker/fetch-server.sh
docker build -f docker/Dockerfile -t shared-wastelands:local .
# Change the image reference in compose.yaml to shared-wastelands:local.
docker compose up -d
```

Use the full [compose.yaml](compose.yaml) for local builds. A single reusable development tag avoids accumulating large Wine images.


- Use Conventional Commits (feat, fix, docs, refactor, test, ci).
- Research official documentation before, during and after changes.
- Native core checks: `bash docker/tests/native.sh`.
- Container lifecycle and ENet transport: `bash docker/tests/smoke.sh shared-wastelands:local`.
- Panel security, lifecycle and backup recovery: `python3 docker/tests/panel.py shared-wastelands:local`.
- GitHub Actions runs native-core checks on AMD64 and ARM64 and tests the AMD64 container, panel and backup recovery before semantic-release and registry pushes.
- Downstream releases use `docker-vX.Y.Z` tags, separate from upstream game/mod releases. Image tags: `docker-X.Y.Z` and upstream compatibility alias `0.4.6`. The alias may move between packaging releases; pin a docker-X.Y.Z tag or digest for reproducibility.
- GHCR uses the built-in GITHUB_TOKEN with packages: write; no additional GitHub token secret is required. If access is denied, check the package permissions. Docker Hub requires DOCKERHUB_USERNAME and DOCKERHUB_TOKEN repository secrets. A missing Docker Hub credential skips its publish step and reports a warning.
- Do not deploy an untested architecture or automatically replace the live server.

See [Docker runtime documentation](docker/README.md) and [native port audit](docker/NATIVE-PORT.md).

## License

Original Shared Wastelands code: MIT. The image includes the upstream standalone server and its license notices, not Kenshi game files. This fork is independent from the original developer. The panel and vendored YuTheme use AGPL-3.0; corresponding source and license notices are available in [panel/](panel/). ENet retains its original license.
