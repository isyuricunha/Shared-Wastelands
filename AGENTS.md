# Engineering standards

Dedicated servers target Cloud ARM (ARM64) and Cloud LAB (AMD64).
Research official docs, versions, APIs and runtime behavior before, during and after implementation. Inspect, diagnose, implement, test, review, document and verify. Do not claim untested results.

Prefer minimal Docker Compose and lightweight stable runtimes. Preserve upstream protocol and world format; avoid shortcuts that risk saves. Target native multi-architecture images, but release only validated architectures. Maintain readable logs, environment variable docs, clear failures and graceful saves. Never commit tokens or password files.

Use Conventional Commits and semantic-release via GitHub Actions. Build/test before releasing, publish to GHCR and Docker Hub, use pinned dependencies, distinguish upstream mod version from downstream container version. Keep README and examples user-friendly. For production expose only the approved global IP or Radmin VPN IP; disable automatic router mapping. Do not overwrite live data or deploy unapproved changes. Keep work artifacts in their project directory.
