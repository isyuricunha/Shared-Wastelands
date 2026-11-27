"""Integration test with a real game server and isolated, disposable Docker data."""
import base64
import json
import re
import secrets
import subprocess
import sys
import time
import urllib.request
import urllib.error
from uuid import uuid4

image = sys.argv[1]
name = "sw-panel-test-" + uuid4().hex[:10]
game, panel, volume = name+"-game", name+"-panel", name+"-data"
password = secrets.token_urlsafe(24)
world_password = secrets.token_urlsafe(24)
def docker(*args, check=True):
    p = subprocess.run(["docker",*args], capture_output=True, text=True, timeout=115)
    if check and p.returncode: raise RuntimeError("Docker command failed: "+args[0])
    return p.stdout.strip()
def request(path, data=None, *, authenticated=True, origin=True):
    headers = {}
    if authenticated:
        headers["Authorization"] = "Basic "+base64.b64encode(("admin:"+password).encode()).decode()
    if data is not None:
        headers.update({"Content-Type":"application/json","X-SW-Panel":"1"})
        if origin: headers["Origin"] = url
        data = json.dumps(data).encode()
    req=urllib.request.Request(url+path, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as res: return res.status,res.read()
    except urllib.error.HTTPError as e: return e.code,e.read()
def wait_for(fn):
    deadline=time.monotonic()+60
    while time.monotonic()<deadline:
        try:
            if fn(): return
        except (OSError, RuntimeError): pass
        time.sleep(.5)
    raise AssertionError("Timed out waiting for readiness")
try:
    docker("volume","create",volume)
    docker("run","-d","--name",game,"--init","--cap-drop","ALL","--security-opt","no-new-privileges","-e","WORLD_RULES=damage = 1.5\nworld password = "+world_password,"-v",volume+":/data",image)
    wait_for(lambda: docker("exec",game,"/opt/shared-wastelands/enet-probe","127.0.0.1","27016") is not None)
    # Default credential must be refused even if the panel profile is enabled.
    failed=subprocess.run(["docker","run","--rm","-e","PANEL_PASSWORD=change-me-before-use","--entrypoint","python3",image,"/opt/shared-wastelands/panel.py"],capture_output=True,timeout=15)
    assert failed.returncode != 0
    docker("run","-d","--name",panel,"--init","--cap-drop","ALL","--security-opt","no-new-privileges","--no-healthcheck","-p","127.0.0.1::27017/tcp","-e","PANEL_PASSWORD="+password,"-v",volume+":/data","--entrypoint","python3",image,"/opt/shared-wastelands/panel.py")
    url="http://"+docker("port",panel,"27017/tcp")
    wait_for(lambda: request("/",authenticated=False)[0]==401)
    assert request("/api/rules",authenticated=False)[0]==401
    code,html=request("/")
    assert code==200 and b"Shared Wastelands" in html
    for asset in re.findall(rb'(?:src|href)="(/_astro/[^"]+)"',html):
        assert request(asset.decode())[0]==200
    assert request("/../docker/panel.py")[0]==404
    code,body=request("/api/rules");assert code==200
    assert world_password.encode() not in body
    rules=json.loads(body);assert len(rules["rules"])==27
    assert next(x["value"] for x in rules["rules"] if x["key"]=="gp.gdm")=="1.5"
    rev=rules["revision"]
    def change(values,revision=rev,origin=True):
        return request("/api/rules",{"revision":revision,"changes":values},origin=origin)[0]
    assert change({"gp.gdm":"2"},origin=False)==403
    assert change({"gp.gdm":"999"})==400
    assert change({"gp.gdm":"2\nowner password = injected"})==400
    assert change({"not-a-rule":"1"})==400
    assert change({"gp.gdm":"2"},revision="stale")==409
    assert change({"gp.gdm":"2"})==200
    assert change({"gp.gdm":"3"})==409
    code,body=request("/api/rules");assert code==200
    assert next(x["value"] for x in json.loads(body)["rules"] if x["key"]=="gp.gdm")=="2"
    assert world_password.encode() not in body
    # Verify the real server accepted the file update, not merely the HTTP response.
    wait_for(lambda: "rules: rules.txt edit taken" in docker("exec",game,"cat","/data/worlds/default/shared-wastelands-server.log"))
    print("Panel authentication, assets, CSRF, validation, stale revision and live rule reload: PASS")
    print("Panel memory and CPU sample:",docker("stats","--no-stream","--format","{{.MemUsage}} {{.CPUPerc}}",panel))
    docker("stop","-t","100",game)
    assert docker("inspect","-f","{{.State.ExitCode}}",game)=="0"
    assert "The world has stopped." in docker("logs",game)
finally:
    for container in [panel,game]:
        docker("rm","-f",container,check=False)
    docker("volume","rm",volume,check=False)
