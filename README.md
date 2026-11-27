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

Default image: `ghcr.io/isyuricunha/shared-wastelands:0.4.5`. Registry publication must succeed before pulling this image. If unavailable, follow the local build instructions below. Connect from Kenshi using the matching mod version and your server address, port 27016 UDP. The default bind is loopback for safety; for deployment edit the host IP under ports. Router port mapping is disabled. Use a private VPN or set a strong world password before public exposure.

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

Uncomment the desired entries under WORLD_RULES. The upstream rule parser validates them before startup. Explicit entries are applied at each container start; unspecified rules are preserved, including passwords. Invalid entries stop startup without changing the existing file. Empty explicit password values clear the corresponding password. Race-specific rules use the upstream kenshi_api.cfg. Never commit real credentials; protect your local Compose file and volume. The original server stores passwords in plaintext in rules.txt. Use a strong world password when exposing the server publicly.

The container runs as UID/GID 10001, without root privileges. Set ownership for a bind mount before startup. A managed volume is initialized from the image automatically. World data is under /data/worlds. Logs: `docker compose logs -f`. Stop with `docker compose stop` to allow the server to drain writes. Back up the entire data volume while stopped.

## Development and releases

- Use Conventional Commits (feat, fix, docs, refactor, test, ci).
- Research official documentation before, during and after changes.
- Native core checks: `bash docker/tests/native.sh`.
- Container lifecycle and ENet transport: `bash docker/tests/smoke.sh shared-wastelands:local`.
- GitHub Actions runs native-core checks on AMD64 and ARM64 and tests the AMD64 container before semantic-release and registry pushes.
- Downstream releases use `docker-vX.Y.Z` tags, separate from upstream game/mod releases. Image tags: `docker-X.Y.Z` and upstream compatibility alias `0.4.5`. The alias may move between packaging releases; pin a docker-X.Y.Z tag or digest for reproducibility.
- GHCR uses the built-in GITHUB_TOKEN with packages: write; no additional GitHub token secret is required. If access is denied, check the package permissions. Docker Hub requires DOCKERHUB_USERNAME and DOCKERHUB_TOKEN repository secrets. A missing Docker Hub credential skips its publish step and reports a warning.
- Do not deploy an untested architecture or automatically replace the live server.

See [Docker runtime documentation](docker/README.md) and [native port audit](docker/NATIVE-PORT.md).

## License

Original Shared Wastelands code: MIT. The image includes the upstream standalone server and its license notices, not Kenshi game files. This fork is independent from the original developer.
