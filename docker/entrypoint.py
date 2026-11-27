"""Run the unmodified server and request an orderly save on container shutdown."""
import os
from pathlib import Path
import re
import signal
import subprocess
import time
from world_config import apply_rules

os.umask(0o077)
runtime = Path("/home/sw/.runtime")
runtime.mkdir(mode=0o700, exist_ok=True)
os.environ["XDG_RUNTIME_DIR"] = str(runtime)
port = int(os.environ.get("SERVER_PORT", "27016"))
max_connected = int(os.environ.get("MAX_CONNECTED", "16"))
name = os.environ.get("WORLD_NAME", "default")
if not 1 <= port <= 65535 or not 1 <= max_connected <= 256:
    raise SystemExit("Invalid SERVER_PORT or MAX_CONNECTED")
if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
    raise SystemExit("Invalid WORLD_NAME")
world = Path("/data/worlds") / name
world.mkdir(parents=True, exist_ok=True)
apply_rules(world, name)
stopping = False

def stop(signum, frame):
    global stopping
    stopping = True

signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)
child = subprocess.Popen([
    "wine", "/opt/shared-wastelands/SharedWastelandsServer.exe",
    "--dir", "Z:" + str(world).replace("/", chr(92)),
    "--port", str(port), "--max-connected", str(max_connected),
    "--keep-running", "--no-router",
], stdin=subprocess.DEVNULL)
stop_at = None
try:
    while child.poll() is None:
        if stopping:
            if stop_at is None:
                stop_at = time.monotonic()
            # Startup sets a pre-existing request aside. Reissue once consumed
            # until the process exits; no hard kill before the server's 60s drain.
            request = world / "stop.request"
            if not request.exists() and time.monotonic() - stop_at < 15:
                request.touch(mode=0o600)
            if time.monotonic() - stop_at > 85:
                print("Graceful shutdown timed out", flush=True)
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                break
        time.sleep(0.25)
    raise SystemExit(child.wait())
finally:
    subprocess.run(["/usr/lib/x86_64-linux-gnu/wine/wineserver", "-k"], check=False, timeout=10)
