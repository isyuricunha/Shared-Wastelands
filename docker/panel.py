"""Optional authenticated static Astro panel. No Docker socket or shell execution."""
import base64
import hmac
import json
import mimetypes
import os
from pathlib import Path
import re
import socket
import time
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

os.umask(0o077)
name = os.environ.get("WORLD_NAME", "default")
password = os.environ.get("PANEL_PASSWORD", "")
if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
    raise SystemExit("Invalid WORLD_NAME")
if len(password) < 12 or password == "change-me-before-use":
    raise SystemExit("Set a non-default PANEL_PASSWORD of at least 12 characters")
static = Path("/opt/shared-wastelands/panel")
auth = "Basic " + base64.b64encode(("admin:" + password).encode()).decode()

def control(action, **fields):
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(8)
        conn.connect("/control/server.sock")
        conn.sendall(json.dumps({"action":action,**fields}).encode()+b"\n")
        with conn.makefile("rb") as src:
            raw=src.readline(65536)
    result=json.loads(raw)
    if not result.get("ok"):
        raise ValueError(result.get("error","Operation refused"))
    return result["data"]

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
        time.sleep(0.25)
        self.send(401,b'{"error":"Authentication required"}',extra={"WWW-Authenticate":'Basic realm="Shared Wastelands", charset="UTF-8"'})
        return False
    def do_GET(self):
        if not self.authorized():return
        path = urlsplit(self.path).path
        if path == "/api/status":
            try:self.response(200,control("status"))
            except (OSError,ValueError):self.response(503,{"error":"Supervisor unavailable"})
            return
        if path == "/api/rules":
            try:self.response(200,control("rules_read"))
            except (OSError,ValueError):self.response(409,{"error":"World rules unavailable or changing; retry"})
            return
        if path == "/":path="/index.html"
        target=(static/path.lstrip("/")).resolve()
        if not target.is_relative_to(static) or not target.is_file():
            self.response(404,{"error":"Not found"});return
        self.send(200,target.read_bytes(),mimetypes.guess_type(target)[0] or "application/octet-stream")
    def do_POST(self):
        if not self.authorized():return
        if self.path not in ("/api/rules","/api/control"):self.response(404,{"error":"Not found"});return
        host=self.headers.get("Host","")
        if self.headers.get("Origin") not in ("http://"+host,"https://"+host) or self.headers.get("X-SW-Panel")!="1" or self.headers.get_content_type()!="application/json":
            self.response(403,{"error":"Cross-origin request denied"});return
        try:
            length=int(self.headers.get("Content-Length","0"))
            if not 1<=length<=16384:raise ValueError()
            data=json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("Invalid request")
            if self.path == "/api/control":
                action=data.get("action")
                if action not in {"start","stop","restart","backup"} or data.get("confirm") is not True:
                    self.response(400,{"error":"Explicit confirmation required"});return
                try:self.response(200,control(action))
                except (OSError,ValueError):self.response(409,{"error":"Operation unavailable; refresh status"})
                return
            try:
                result=control("rules_write",revision=data.get("revision"),changes=data.get("changes"))
                self.response(200,result)
            except ValueError as e:
                message=str(e)
                self.response(409 if message.startswith("Rules changed") else 400,{"error":message})
            except OSError:
                self.response(503,{"error":"Supervisor unavailable"})
        except (ValueError,KeyError,TypeError,OSError):
            self.response(400,{"error":"Invalid request"})

class PanelServer(ThreadingHTTPServer):
    daemon_threads = True
    def handle_error(self, request, client_address):
        print("Panel request failed (details omitted).", flush=True)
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
