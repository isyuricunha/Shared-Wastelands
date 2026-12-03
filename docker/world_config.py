"""Apply only explicitly configured upstream rules before starting the server."""
import os
from pathlib import Path
import subprocess
import tempfile

def apply_rules(world: Path, name: str) -> None:
    apply_overlay(world, name, os.environ.get("WORLD_RULES", ""))

def apply_overlay(world: Path, name: str, overlay: str, expected: bytes | None = None) -> None:
    if not any(line.strip() and not line.lstrip().startswith("#") for line in overlay.splitlines()):
        return
    target = world / "rules.txt"
    if target.is_symlink():
        raise RuntimeError("Refusing symbolic link for rules.txt")
    if target.exists():
        old = target.read_bytes()
    else:
        old = b""
    if expected is not None and old != expected:
        raise ValueError("Rules changed; reload before saving")
    # The upstream helper reads the original through an isolated temporary file.
    with tempfile.TemporaryDirectory(dir=world) as tmp:
        source = Path(tmp) / "original"
        source.write_bytes(old)
        proc = subprocess.run(
            ["/opt/shared-wastelands/rules-config", str(source), name],
            input=overlay.encode("utf-8"), capture_output=True, timeout=10,
        )
        if proc.returncode:
            # The helper reports line numbers, never values or passwords.
            raise RuntimeError("WORLD_RULES rejected: " + proc.stderr.decode("utf-8", "replace").strip())
        if proc.stdout == old and target.exists():
            return
        updated = Path(tmp) / "updated"
        with updated.open("wb") as out:
            os.fchmod(out.fileno(), 0o600)
            out.write(proc.stdout)
            out.flush()
            os.fsync(out.fileno())
        if (target.read_bytes() if target.exists() else b"") != old:
            raise ValueError("Rules changed; reload before saving")
        os.replace(updated, target)
        fd = os.open(world, os.O_DIRECTORY | os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    print("Applied configured world rules; existing unspecified settings preserved.", flush=True)


class RulesEditor:
    """Expose validated, password-free snapshots and optimistic updates."""
    def __init__(self, world, name):
        import secrets
        self.world = world
        self.name = name
        self.key = secrets.token_bytes(32)

    def revision(self, raw):
        import hmac
        return hmac.digest(self.key, raw, "sha256").hex()

    def snapshot(self):
        target = self.world / "rules.txt"
        if target.is_symlink() or not target.is_file():
            raise ValueError("World rules unavailable")
        old = target.read_bytes()
        proc = subprocess.run(
            ["/opt/shared-wastelands/rules-config", str(target), "--read"],
            capture_output=True, timeout=5, check=True)
        if target.read_bytes() != old:
            raise ValueError("Rules changed; reload before saving")
        rows = []
        for line in proc.stdout.decode().splitlines():
            key, label, value, note = line.split("\t", 3)
            rows.append(dict(key=key, label=label, value=value, note=note))
        return old, rows

    def read(self):
        old, rows = self.snapshot()
        return dict(world=self.name, revision=self.revision(old), rules=rows)

    def read_password(self, key):
        keys = ("world password", "admin password", "owner password")
        if not isinstance(key, str) or key not in keys:
            raise ValueError("Invalid password type")
        target = self.world / "rules.txt"
        if target.is_symlink() or not target.is_file():
            raise ValueError("World rules unavailable")
        old = target.read_bytes()
        # Use the same parser as the original game; no plaintext in argv or logs.
        proc = subprocess.run(
            ["/opt/shared-wastelands/rules-config", str(target),
             "--read-password-" + str(keys.index(key))],
            capture_output=True, timeout=5, check=True)
        if target.read_bytes() != old:
            raise ValueError("Rules changed; reload before saving")
        if proc.stdout[:1] not in (b"0", b"1"):
            raise ValueError("World rules unavailable")
        return {"present": proc.stdout[:1] == b"1",
                "value": proc.stdout[1:].decode("utf-8", errors="strict")}

    def update(self, revision, changes):
        old, rows = self.snapshot()
        if revision != self.revision(old):
            raise ValueError("Rules changed; reload before saving")
        allowed = {row["key"] for row in rows} | {"world password", "admin password", "owner password"}
        if not isinstance(changes, dict) or not 1 <= len(changes) <= len(allowed):
            raise ValueError("Invalid configuration")
        for k, v in changes.items():
            if k not in allowed or not isinstance(v, str) or not v.strip() or len(v)>128 or any(c in v for c in "\r\n\x00"):
                raise ValueError("Invalid configuration")
        overlay = "\n".join(k+" = "+v for k,v in changes.items())+"\n"
        try:
            apply_overlay(self.world, self.name, overlay, expected=old)
        except RuntimeError:
            raise ValueError("One or more rules were rejected by the game validator") from None
