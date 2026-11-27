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
