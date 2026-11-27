# Shared Wastelands — dedicated server

Unofficial container packaging for [Shared Wastelands](https://github.com/Melaus123/Shared-Wastelands), the Kenshi multiplayer mod. Run a persistent private world without installing the entire game on your server.

## Status

| Platform | Runtime | Status |
| --- | --- | --- |
| Linux AMD64 | Wine, upstream server 0.4.5 | Runtime and persistence tested |
| Linux ARM64 | Native port planned | Not supported yet |

The server uses the original x64 Windows executable. ARM64 images will only be advertised after real runtime, save and network tests pass. An AMD64 image is not a native ARM64 image.

## Quick start

Install Docker Engine and Docker Compose v2 or newer, then clone this fork:

```sh
git clone https://github.com/isyuricunha/Shared-Wastelands.git
cd Shared-Wastelands
# Edit compose.yaml: use your Radmin VPN or public IP.
docker compose up -d
docker compose logs -f
```

Default image: `ghcr.io/isyuricunha/shared-wastelands:0.4.5`. The image is also published to Docker Hub as `isyuricunha/shared-wastelands:0.4.5`. Choose a versioned packaging tag from [Releases](https://github.com/isyuricunha/Shared-Wastelands/releases) to pin a release. Features described on the development branch may not yet be available in the current published image. Connect from Kenshi using the matching mod version and your server address, port 27016 UDP. The default bind is loopback for safety; for deployment edit the host IP under ports. Router port mapping is disabled. Use a private VPN or set a strong world password before public exposure.

## Local build

```sh
./docker/fetch-server.sh
docker build -f docker/Dockerfile -t shared-wastelands:local .
# Set image: shared-wastelands:local in compose.yaml
docker compose up -d
```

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
| image | GHCR 0.4.5 | Compatible image reference |

Uncomment the desired entries under WORLD_RULES. The upstream rule parser validates them before startup. Explicit entries are applied at each game server start; unspecified rules are preserved, including passwords. Invalid entries stop startup without changing the existing file. Empty explicit password values clear the corresponding password. Race-specific rules use the upstream kenshi_api.cfg. Never commit real credentials; protect your local Compose file and volume. The original server stores passwords in plaintext in rules.txt. Use a strong world password when exposing the server publicly.

The container runs as UID/GID 10001, without root privileges. Set ownership for a bind mount before startup. A managed volume is initialized from the image automatically. World data is under /data/worlds. Logs: `docker compose logs -f`. Stop with `docker compose stop` to allow the server to drain writes. Back up the entire data volume while stopped. Keep a separate copy on another device; never delete the only good backup.

## Optional administration panel

The Astro 6.4.8 panel is not started by default. It is built as static assets and served by Python, without a Node.js runtime, remote fonts or CDNs. It uses YuTheme and its optional Starfield Depth background. The default panel credential in Compose is deliberately rejected at startup.

1. Edit `PANEL_PASSWORD` in the panel service (at least 12 characters, different from the example). Change the panel's host bind only if remote access is required.
2. Run `docker compose --profile panel up -d`.
3. Open `http://127.0.0.1:27017` for local access, or use your own VPN/TLS endpoint. Username: `admin`.
4. Use the status, world rule and lifecycle controls. Save explicit changes; rules configured in Compose take precedence when the game restarts.

The panel exposes only the private Unix control socket, mounted read-only. No Docker socket, host shell, direct save mount or arbitrary command execution is provided. Sign in using the form; sessions use an expiring HttpOnly, SameSite=Strict cookie and are invalidated on logout or panel restart. Use TLS or a trusted encrypted VPN, never the public Internet over plain HTTP. Set PANEL_SECURE_COOKIE to 1 when serving over HTTPS. PANEL_ALLOW_WEAK_PASSWORD defaults to 0; enable only for isolated private testing. The game uses UDP 27016, the panel TCP 27017.

Status shows lifecycle state, uptime, container memory, configured slots and recent sanitized supervisor events. `ready` means UDP is listening; Docker health independently checks an actual ENet transport handshake. Intentional panel stop leaves the supervisor alive and game health becomes unhealthy until started again. Unexpected game exit causes a container restart. A transport handshake is not full game login, authentication or gameplay.

The panel can start, stop, restart, edit gameplay rules and passwords, and request a backup after a clean stop. No raw player list, mod installation, bans, whitelist, in-game permissions, map editor, or remote restore is exposed: those functions require a separately validated upstream administrative interface. Use the game client for supported native administration. The panel does not claim to implement these functions.

The panel supports English and Brazilian Portuguese, including rule labels and messages. Its typed rule editor distinguishes saved values, upstream defaults and host-inherited settings. Missing rules are not written simply by viewing the page. Suggested host values are not live game measurements.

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

- Use Conventional Commits (feat, fix, docs, refactor, test, ci).
- Research official documentation before, during and after changes.
- Native core checks: `bash docker/tests/native.sh`.
- Container lifecycle and ENet transport: `bash docker/tests/smoke.sh shared-wastelands:local`.
- Panel security, lifecycle and backup recovery: `python3 docker/tests/panel.py shared-wastelands:local`.
- GitHub Actions runs native-core checks on AMD64 and ARM64 and tests the AMD64 container, panel and backup recovery before semantic-release and registry pushes.
- Downstream releases use `docker-vX.Y.Z` tags, separate from upstream game/mod releases. Image tags: `docker-X.Y.Z` and upstream compatibility alias `0.4.5`. The alias may move between packaging releases; pin a docker-X.Y.Z tag or digest for reproducibility.
- GHCR uses the built-in GITHUB_TOKEN with packages: write; no additional GitHub token secret is required. If access is denied, check the package permissions. Docker Hub requires DOCKERHUB_USERNAME and DOCKERHUB_TOKEN repository secrets. A missing Docker Hub credential skips its publish step and reports a warning.
- Do not deploy an untested architecture or automatically replace the live server.

See [Docker runtime documentation](docker/README.md) and [native port audit](docker/NATIVE-PORT.md).

## License

Original Shared Wastelands code: MIT. The image includes the upstream standalone server and its license notices, not Kenshi game files. This fork is independent from the original developer. The panel and vendored YuTheme use AGPL-3.0; corresponding source and license notices are available in [panel/](panel/). ENet retains its original license.
