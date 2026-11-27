# Shared Wastelands — dedicated server

Unofficial container packaging for [Shared Wastelands](https://github.com/Melaus123/Shared-Wastelands), the Kenshi multiplayer mod. Run a persistent private world without installing the entire game on your server.

## Status

| Platform | Runtime | Status |
| --- | --- | --- |
| Linux AMD64 | Wine, upstream server 0.4.5 | Tested on cloud-lab |
| Linux ARM64 | Native port planned | Not supported yet |

The server uses the original x64 Windows executable. ARM64 images will only be advertised after real runtime, save and network tests pass. An AMD64 image is not a native ARM64 image.

## Quick start

Install Docker Engine and Docker Compose v2 (2.20+), then clone this fork:

```sh
git clone https://github.com/isyuricunha/Shared-Wastelands.git
cd Shared-Wastelands
cp .env.example .env
# Edit BIND_IP: use your Radmin VPN or public IP.
docker compose up -d
docker compose logs -f
```

Default image: `ghcr.io/isyuricunha/shared-wastelands:0.4.5`. Registry publication must succeed before pulling this image. If unavailable, follow the local build instructions below. Connect from Kenshi using the matching mod version and your server address, port 27016 UDP. The default bind is loopback for safety; for deployment explicitly set BIND_IP. Router port mapping is disabled. Use a private VPN or set a strong world password before public exposure.

## Local build

```sh
./docker/fetch-server.sh
docker build -f docker/Dockerfile -t shared-wastelands:local .
SERVER_IMAGE=shared-wastelands:local docker compose up -d
```

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| BIND_IP | 127.0.0.1 | Host IP that publishes UDP |
| HOST_PORT | 27016 | External UDP port |
| WORLD_NAME | default | Persistent world folder |
| MAX_CONNECTED | 16 | Maximum connected players (1–256) |
| DATA_DIR | kenshi-data | Named volume or absolute writable path |
| SERVER_IMAGE | GHCR 0.4.5 | Image reference |

The container runs as UID/GID 10001, without root privileges. Set ownership for a bind mount before startup. A managed volume is initialized from the image automatically. World data is under /data/worlds. The upstream rules.txt holds world/admin/owner passwords in plaintext; restrict file permissions. Logs: `docker compose logs -f`. Stop with `docker compose stop` to allow the server to drain writes. Back up the entire data volume while stopped.

## Development and releases

- Use Conventional Commits (feat, fix, docs, refactor, test, ci).
- Research official documentation before, during and after changes.
- Native core checks: `bash docker/tests/native.sh`.
- Container lifecycle and ENet transport: `bash docker/tests/smoke.sh shared-wastelands:local`.
- GitHub Actions runs native-core checks on AMD64 and ARM64 and tests the AMD64 container before semantic-release and registry pushes.
- Downstream releases use `docker-vX.Y.Z` tags, separate from upstream game/mod releases. Image tags: `docker-X.Y.Z` and upstream compatibility alias `0.4.5`. The alias may move between packaging releases; pin a docker-X.Y.Z tag or digest for reproducibility.
- GHCR uses GITHUB_TOKEN by default; if registry access is denied, grant the fork package write access or set a classic token with write:packages as GHCR_TOKEN. Docker Hub requires DOCKERHUB_USERNAME and DOCKERHUB_TOKEN repository secrets. A missing Docker Hub credential skips its publish step and reports a warning.
- Do not deploy an untested architecture or automatically replace the live server.

See [Docker runtime documentation](docker/README.md) and [native port audit](docker/NATIVE-PORT.md).

## License

Original Shared Wastelands code: MIT. The image includes the upstream standalone server and its license notices, not Kenshi game files. This fork is independent from the original developer.
