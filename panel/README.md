# Optional Astro administration panel

Astro is pinned to 6.4.8 and produces static files. The runtime is Python standard library only. The Compose panel profile is disabled by default; change the example password (rejected by the server) before enabling it. Username: admin, TCP port 27017. Use a private encrypted VPN or TLS. Login uses a form and an eight-hour server-side session with an HttpOnly, SameSite=Strict cookie. Set PANEL_SECURE_COOKIE to 1 behind HTTPS. Plain HTTP requires a trusted encrypted VPN. PANEL_ALLOW_WEAK_PASSWORD defaults to 0 and is intended solely for isolated private testing.

The read-only sidecar has no access to the world volume or Docker socket. It sends only allowlisted actions over a dedicated Unix socket. World rules are validated by the upstream parser and updated atomically with optimistic revision checks. Passwords are never returned. Lifecycle operations require confirmation. Backups are only accepted after a clean game stop; restoring a backup requires the offline helper and a new destination.

YuTheme CSS and Starfield Depth are vendored from the [canonical YuTheme repository](https://github.com/isyuricunha/yutheme), with the original AGPL-3.0 license in LICENSE-YUTHEME.txt. The panel component is distributed under AGPL-3.0, without warranty. The original game mod remains MIT. Corresponding source is in this directory and docker/panel.py, docker/entrypoint.py, docker/world_config.py, docker/rules-config.cpp and docker/world_backup.py. No additional runtime packages or external network assets are needed.

See the root README for installation, supported features, limitations, backups and reproducible measurements.
