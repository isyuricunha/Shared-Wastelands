"""Optional authenticated static Astro panel. No Docker socket or shell execution."""
import collections
import hmac
import json
import mimetypes
import os
from pathlib import Path
import re
import socket
import secrets
import time
import threading
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from world_mods import MAX_MESSAGE

os.umask(0o077)
name = os.environ.get("WORLD_NAME", "default")
password = os.environ.get("PANEL_PASSWORD", "")
if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
    raise SystemExit("Invalid WORLD_NAME")
if not password or password == "change-me-before-use" or (len(password) < 12 and os.environ.get("PANEL_ALLOW_WEAK_PASSWORD") != "1"):
    raise SystemExit("Set a non-default PANEL_PASSWORD of at least 12 characters")
static = Path("/opt/shared-wastelands/panel")
secure_cookie = os.environ.get("PANEL_SECURE_COOKIE", "0") == "1"
rules_schema = json.loads(Path("/opt/shared-wastelands/rules-schema.json").read_text())
def rules_snapshot():
    data = control("rules_read")
    for row in data["rules"]:
        spec = rules_schema[row["key"]]
        raw = row["value"]
        row.update(spec)
        row["source"] = "file" if raw else "server-default" if spec["default"] is not None else "client"
        row["effective"] = raw or spec["default"]
    return data

cookie_name = "sw_session"
session_ttl = 8 * 60 * 60
sessions = {}
attempts = collections.deque(maxlen=10)
session_lock = threading.Lock()

def cookie_header(token, age):
    return f"{cookie_name}={token}; Path=/; Max-Age={age}; HttpOnly; SameSite=Strict" + ("; Secure" if secure_cookie else "")

def purge(now):
    for key, expiry in list(sessions.items()):
        if expiry <= now:
            del sessions[key]
    while attempts and attempts[0] <= now - 60:
        attempts.popleft()


def control(action, **fields):
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(8)
        conn.connect("/control/server.sock")
        conn.sendall(json.dumps({"action":action,**fields}).encode()+b"\n")
        with conn.makefile("rb") as src:
            raw=src.readline(MAX_MESSAGE+1)
    if len(raw)>MAX_MESSAGE:raise ValueError("Mod list is too large")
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
    def token(self):
        try:
            jar=SimpleCookie(self.headers.get("Cookie",""))
            return jar[cookie_name].value if cookie_name in jar else ""
        except CookieError:
            return ""
    def authorized(self):
        with session_lock:
            purge(time.monotonic())
            return self.token() in sessions
    def redirect(self,path):
        self.send(303,b"",extra={"Location":path})
    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ("/login","/login/"):
            if self.authorized():
                self.redirect("/")
                return
            path="/login/index.html"
        elif not path.startswith("/_astro/") and path != "/license-yutheme.txt" and not self.authorized():
            if path.startswith("/api/"):
                self.response(401,{"error":"Authentication required"})
            else:
                self.redirect("/login")
            return
        if path == "/api/status":
            try:self.response(200,control("status"))
            except (OSError,ValueError):self.response(503,{"error":"Supervisor unavailable"})
            return
        if path == "/api/mods":
            try:self.response(200,control("mods_read"))
            except ValueError as e:self.response(409,{"error":str(e)})
            except OSError:self.response(503,{"error":"Supervisor unavailable"})
            return
        if path == "/api/rules":
            try:self.response(200,rules_snapshot())
            except (OSError,ValueError):self.response(409,{"error":"World rules unavailable or changing; retry"})
            return
        if path == "/":path="/index.html"
        target=(static/path.lstrip("/")).resolve()
        if not target.is_relative_to(static) or not target.is_file():
            self.response(404,{"error":"Not found"});return
        self.send(200,target.read_bytes(),mimetypes.guess_type(target)[0] or "application/octet-stream")
    def do_POST(self):
        if self.path not in ("/api/login","/api/logout","/api/rules","/api/control","/api/mods","/api/password/reveal"):
            self.response(404,{"error":"Not found"});return
        host=self.headers.get("Host","")
        if self.headers.get("Origin") not in ("http://"+host,"https://"+host) or self.headers.get("X-SW-Panel")!="1" or self.headers.get_content_type()!="application/json":
            self.response(403,{"error":"Cross-origin request denied"});return
        try:
            length=int(self.headers.get("Content-Length","0"))
            if not 1<=length<=(MAX_MESSAGE if self.path=="/api/mods" else 16384):raise ValueError()
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict):raise ValueError("Invalid request")
            if self.path == "/api/login":
                username=data.get("username")
                supplied=data.get("password")
                if not isinstance(username,str) or not isinstance(supplied,str) or len(username)>128 or len(supplied)>512:
                    raise ValueError("Invalid credentials")
                valid=hmac.compare_digest(username.encode(),b"admin") & hmac.compare_digest(supplied.encode(),password.encode())
                with session_lock:
                    now=time.monotonic()
                    purge(now)
                    if len(attempts)>=10:
                        self.send(429,b'{"error":"Too many attempts. Try again in one minute."}',extra={"Retry-After":"60"});return
                    if valid:
                        sessions.pop(self.token(),None)
                        if len(sessions)>=64:
                            sessions.pop(next(iter(sessions)))
                        token=secrets.token_urlsafe(32)
                        sessions[token]=now+session_ttl
                    else:
                        attempts.append(now)
                if not valid:
                    time.sleep(0.5)
                    self.response(401,{"error":"Invalid username or password"});return
                self.send(200,b'{"ok":true}',extra={"Set-Cookie":cookie_header(token,session_ttl)})
                return
            if not self.authorized():
                self.response(401,{"error":"Authentication required"});return
            if self.path == "/api/logout":
                with session_lock:
                    sessions.pop(self.token(),None)
                self.send(200,b'{"ok":true}',extra={"Set-Cookie":cookie_header("",0)})
                return
            if self.path == "/api/password/reveal":
                # POST + authenticated session + existing same-origin checks.
                # Read one explicitly requested credential; never include it in rules/status.
                try:self.response(200,control("password_read",changes=data.get("key")))
                except ValueError as e:self.response(400,{"error":str(e)})
                except OSError:self.response(503,{"error":"Supervisor unavailable"})
                return
            if self.path == "/api/mods":
                if data.get("confirm") is not True:
                    self.response(400,{"error":"Explicit confirmation required"});return
                try:self.response(200,control("mods_write",revision=data.get("revision"),changes=data.get("changes")))
                except ValueError as e:
                    msg=str(e)
                    self.response(409 if msg.startswith(("Mod list changed","Stop the server","Existing mods.txt")) else 400,{"error":msg})
                except OSError:self.response(503,{"error":"Supervisor unavailable"})
                return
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
