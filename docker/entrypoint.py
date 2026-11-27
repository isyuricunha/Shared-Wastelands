"""Supervise only the dedicated server, with optional local administrative IPC."""
import collections
import json
import os
from pathlib import Path
import re
import signal
import socket
import threading
import subprocess
import time
from datetime import datetime, timezone
from world_config import apply_rules, RulesEditor
from world_backup import create_backup, world_lock
from world_mods import ModsEditor, MAX_MESSAGE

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
root = Path("/data/worlds")
root.mkdir(parents=True, exist_ok=True)
try:
    guard = world_lock(root, name)
except BlockingIOError:
    raise SystemExit("World already has an active supervisor")
world = root / name
world.mkdir(exist_ok=True)
if world.is_symlink():
    raise SystemExit("World directory must not be a symbolic link")

events = collections.deque(maxlen=40)
def event(kind):
    item = {"at": datetime.now(timezone.utc).isoformat(), "event": kind}
    events.append(item)
    print(json.dumps(item), flush=True)

child = None
state = "stopped"
stop_at = None
restart = False
shutdown = False
last_exit = None
clean = False
started_at = None
last_probe = 0.0
listener = None
sockpath = Path("/control/server.sock")
ipc = os.environ.get("PANEL_CONTROL", "0") == "1"
editor = RulesEditor(world, name)
mods = ModsEditor(world)
backup_thread = None
backup_result = None
last_archive = None
socket_owned = False

def start():
    global child, state, clean, started_at, last_probe, last_exit
    apply_rules(world, name)
    child = subprocess.Popen([
        "wine", "/opt/shared-wastelands/SharedWastelandsServer.exe",
        "--dir", "Z:" + str(world).replace("/", chr(92)),
        "--port", str(port), "--max-connected", str(max_connected),
        "--keep-running", "--no-router",
    ], stdin=subprocess.DEVNULL)
    state = "starting"
    clean = False
    last_exit = None
    started_at = time.monotonic()
    last_probe = started_at
    event("server_starting")

def request_stop(will_restart=False):
    global state, stop_at, restart
    restart = will_restart
    if child is not None and state != "stopping":
        state = "stopping"
        stop_at = time.monotonic()
        event("server_stopping")

def on_signal(signum, frame):
    global shutdown
    shutdown = True

signal.signal(signal.SIGTERM, on_signal)
signal.signal(signal.SIGINT, on_signal)

def resources():
    result = {}
    try:
        result["memory_bytes"] = int(Path("/sys/fs/cgroup/memory.current").read_text())
        for line in Path("/sys/fs/cgroup/cpu.stat").read_text().splitlines():
            key, value = line.split()
            if key == "usage_usec":
                result["cpu_usage_usec"] = int(value)
    except (OSError, ValueError):
        pass
    return result

def status():
    return {"state": state, "world": name, "port": port, "max_connected": max_connected,
            "uptime_seconds": int(time.monotonic()-started_at) if child is not None else 0,
            "last_exit": last_exit, "clean_stop": clean, "resources": resources(), "events": list(events), "last_archive": last_archive}

def backup_worker():
    global backup_result
    try:
        backup_result = (True, create_backup(world, Path("/data/backups")).name)
    except (OSError, ValueError, RuntimeError):
        backup_result = (False, None)

def dispatch(data):
    global backup_thread, backup_result, state
    action = data.get("action")
    if action == "status":
        return status()
    if shutdown:
        raise ValueError("Supervisor is shutting down")
    if action == "mods_read":
        return mods.read()
    if action == "mods_write":
        if state != "stopped" or not clean:
            raise ValueError("Stop the server safely before editing mods")
        result=mods.update(data.get("revision"),data.get("changes"))
        event("world_mods_updated")
        return result
    if action == "password_read":
        return editor.read_password(data.get("changes"))
    if action == "rules_read":
        return editor.read()
    if action == "rules_write" and state in ("ready", "stopped"):
        editor.update(data.get("revision"), data.get("changes"))
        event("world_rules_updated")
        return {"saved": True}
    if action == "start" and state == "stopped":
        start()
    elif action == "stop" and state in ("starting", "ready"):
        request_stop()
    elif action == "restart" and state in ("starting", "ready"):
        request_stop(True)
    elif action == "backup" and state == "stopped" and clean:
        state = "backing_up"
        backup_result = None
        backup_thread = threading.Thread(target=backup_worker, name="world-backup")
        backup_thread.start()
        event("backup_started")
    else:
        raise ValueError("Action is not available in the current server state")
    return status()

def handle_ipc():
    try:
        conn, _ = listener.accept()
    except BlockingIOError:
        return
    with conn:
        conn.settimeout(1)
        try:
            with conn.makefile("rb") as src:
                raw = src.readline(MAX_MESSAGE+1)
            if len(raw) > MAX_MESSAGE or not raw.endswith(b"\n"):
                raise ValueError("Invalid request")
            data = json.loads(raw)
            if not isinstance(data, dict) or set(data)-{"action","revision","changes"} or not isinstance(data.get("action"), str):
                raise ValueError("Invalid request")
            reply = {"ok": True, "data": dispatch(data)}
        except (ValueError, TypeError) as e:
            reply = {"ok": False, "error": str(e) if isinstance(e, ValueError) else "Invalid request"}
        except (OSError, RuntimeError, subprocess.SubprocessError):
            reply = {"ok": False, "error": "Server operation failed"}
            event("operation_failed")
        try:
            conn.sendall(json.dumps(reply,ensure_ascii=False).encode()+b"\n")
        except OSError:
            pass

def cleanup_wine():
    subprocess.run(["/usr/lib/x86_64-linux-gnu/wine/wineserver", "-k"], check=False, timeout=10)

try:
    if ipc:
        # Dedicated volume accessible only to the two unprivileged services.
        if sockpath.exists() or sockpath.is_symlink():
            # World lock excludes another supervisor of this world; probe first.
            with socket.socket(socket.AF_UNIX) as probe:
                probe.settimeout(1)
                try:
                    probe.connect(str(sockpath))
                except ConnectionRefusedError:
                    sockpath.unlink()
                else:
                    raise RuntimeError("Control socket already in use")
        listener = socket.socket(socket.AF_UNIX)
        listener.bind(str(sockpath))
        socket_owned = True
        os.chmod(sockpath, 0o600)
        listener.listen(4)
        listener.setblocking(False)
    start()
    while True:
        if backup_thread is not None and not backup_thread.is_alive():
            backup_thread.join()
            backup_thread = None
            state = "stopped"
            if backup_result and backup_result[0]:
                last_archive = backup_result[1]
                event("backup_created")
            else:
                event("backup_failed")
        if shutdown:
            if child is None and backup_thread is None:
                break
            if child is not None and state != "failed":
                request_stop(False)
        if child is not None:
            result = child.poll()
            if result is not None:
                last_exit = result
                clean = result == 0 and state == "stopping"
                child = None
                state = "stopped"
                cleanup_wine()
                event("server_stopped_cleanly" if clean else "server_exited")
                if shutdown or not ipc:
                    raise SystemExit(result)
                if not clean:
                    # Unexpected exit: let Docker restart the container.
                    raise SystemExit(result or 1)
                if restart and clean:
                    restart = False
                    start()
                else:
                    restart = False
            elif state == "stopping":
                elapsed = time.monotonic()-stop_at
                request = world / "stop.request"
                if not request.exists() and elapsed < 15:
                    request.touch(mode=0o600)
                if elapsed > 85:
                    event("graceful_shutdown_timeout")
                    child.terminate()
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        child.kill()
                    # Never mark a forced termination as a clean backup point.
                    state = "failed"
            elif state == "starting" and time.monotonic()-last_probe >= 1:
                last_probe = time.monotonic()
                # A bound socket is a cheap readiness precondition; the image
                # healthcheck performs the actual ENet handshake.
                with open("/proc/net/udp") as udp:
                    if any(int(line.split()[1].rsplit(":",1)[1],16)==port for line in udp.read().splitlines()[1:]):
                        state = "ready"
                        event("server_udp_listening")
        if listener is not None:
            handle_ipc()
        time.sleep(0.25)
finally:
    if listener is not None:
        listener.close()
        if socket_owned:
            sockpath.unlink(missing_ok=True)
    if child is not None:
        cleanup_wine()
