"""Optional authenticated static Astro panel. No Docker socket or shell execution."""
import base64
import hashlib
import hmac
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from world_config import apply_overlay

os.umask(0o077)
name = os.environ.get("WORLD_NAME", "default")
password = os.environ.get("PANEL_PASSWORD", "")
if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
    raise SystemExit("Invalid WORLD_NAME")
if len(password) < 12 or password == "change-me-before-use":
    raise SystemExit("Set a non-default PANEL_PASSWORD of at least 12 characters")
world = Path("/data/worlds") / name
static = Path("/opt/shared-wastelands/panel")
helper = "/opt/shared-wastelands/rules-config"
auth = "Basic " + base64.b64encode(("admin:" + password).encode()).decode()
lock = threading.Lock()
revision_key = secrets.token_bytes(32)

def revision(raw):
    return hmac.new(revision_key, raw, hashlib.sha256).hexdigest()
password_keys = {"world password", "admin password", "owner password"}

def read_rules():
    p = world / "rules.txt"
    if p.is_symlink() or not p.is_file():
        raise ValueError("World rules unavailable; start the game server first")
    old = p.read_bytes()
    proc = subprocess.run([helper, str(p), "--read"], capture_output=True, timeout=5, check=True)
    if p.read_bytes() != old:
        raise ValueError("Rules changed; reload before saving")
    rows = []
    for line in proc.stdout.decode().splitlines():
        key, label, value, note = line.split("\t", 3)
        rows.append(dict(key=key, label=label, value=value, note=note))
    return old, rows

class Handler(BaseHTTPRequestHandler):
    server_version = "SharedWastelandsPanel"
    sys_version = ""
    def setup(self):
        super().setup()
        self.connection.settimeout(10)
    def log_message(self, format, *args):
        # Never log credentials, request bodies or private network addresses.
        pass
    def send(self, code, body, kind="application/json", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for k,v in (extra or {}).items():self.send_header(k,v)
        self.end_headers()
        self.wfile.write(body)
    def response(self, code, obj):
        self.send(code,json.dumps(obj).encode())
    def authorized(self):
        value = self.headers.get("Authorization", "")
        if hmac.compare_digest(value.encode(),auth.encode()):return True
        __import__("time").sleep(0.25)
        self.send(401,b'{"error":"Authentication required"}',extra={"WWW-Authenticate":'Basic realm="Shared Wastelands", charset="UTF-8"'})
        return False
    def do_GET(self):
        if not self.authorized():return
        path = urlsplit(self.path).path
        if path == "/api/rules":
            try:
                with lock:old,rows = read_rules()
                self.response(200,dict(world=name,revision=revision(old),rules=rows))
            except (OSError,ValueError,subprocess.SubprocessError):
                self.response(409,{"error":"World rules unavailable or changing; retry"})
            return
        if path == "/":path="/index.html"
        target=(static/path.lstrip("/")).resolve()
        if not target.is_relative_to(static) or not target.is_file():
            self.response(404,{"error":"Not found"});return
        self.send(200,target.read_bytes(),mimetypes.guess_type(target)[0] or "application/octet-stream")
    def do_POST(self):
        if not self.authorized():return
        if self.path != "/api/rules":self.response(404,{"error":"Not found"});return
        host=self.headers.get("Host","")
        if self.headers.get("Origin") not in ("http://"+host,"https://"+host) or self.headers.get("X-SW-Panel")!="1" or self.headers.get_content_type()!="application/json":
            self.response(403,{"error":"Cross-origin request denied"});return
        try:
            length=int(self.headers.get("Content-Length","0"))
            if not 1<=length<=16384:raise ValueError()
            data=json.loads(self.rfile.read(length))
            changes=data["changes"]
            if not isinstance(changes,dict) or not 1<=len(changes)<=30:raise ValueError()
            with lock:
                old,rows=read_rules()
                if data["revision"]!=revision(old):
                    self.response(409,{"error":"Rules changed; reload before saving"});return
                allowed={row["key"] for row in rows}|password_keys
                for k,v in changes.items():
                    if k not in allowed or not isinstance(v,str) or not v.strip() or len(v)>128 or any(c in v for c in "\r\n\x00"):
                        raise ValueError()
                overlay="\n".join(k+" = "+v for k,v in changes.items())+"\n"
                apply_overlay(world,name,overlay,expected=old)
            print("Panel updated world rules (values omitted).",flush=True)
            self.response(200,{"saved":True})
        except RuntimeError:
            self.response(400,{"error":"One or more rules were rejected by the game validator"})
        except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError):
            self.response(400,{"error":"Invalid or stale configuration; reload and check inputs"})

class PanelServer(ThreadingHTTPServer):
    daemon_threads = True
    slots = threading.BoundedSemaphore(8)
    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise
    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

print("Optional panel ready on TCP 27017; use a private VPN or TLS proxy.",flush=True)
PanelServer(("0.0.0.0",27017),Handler).serve_forever()
