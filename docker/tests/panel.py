"""Integration test with a real game server and isolated, disposable Docker data."""
import http.cookiejar
import json
import re
import secrets
import statistics
import subprocess
import sys
import time
import urllib.request
import urllib.error
from uuid import uuid4

image = sys.argv[1]
name = "sw-panel-test-" + uuid4().hex[:10]
game, panel, volume = name+"-game", name+"-panel", name+"-data"
control_volume, restored, recovered = name+"-control", name+"-restored", name+"-recovered"
password = secrets.token_urlsafe(24)
world_password = secrets.token_urlsafe(24)
def docker(*args, check=True):
    p = subprocess.run(["docker",*args], capture_output=True, text=True, timeout=115)
    if check and p.returncode: raise RuntimeError("Docker command failed: "+args[0])
    return p.stdout.strip()
jar=http.cookiejar.CookieJar()
opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
def request(path, data=None, *, authenticated=True, origin=True):
    headers = {}
    if data is not None:
        headers.update({"Content-Type":"application/json","X-SW-Panel":"1"})
        if origin: headers["Origin"] = url
        data = json.dumps(data).encode()
    req=urllib.request.Request(url+path, data=data, headers=headers)
    try:
        with (opener.open(req, timeout=10) if authenticated else urllib.request.urlopen(req,timeout=10)) as res: return res.status,res.read()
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
    for v in (volume,control_volume,restored):docker("volume","create",v)
    boot_started=time.monotonic()
    docker("run","-d","--name",game,"--init","--cap-drop","ALL","--security-opt","no-new-privileges","-e","PANEL_CONTROL=1","-v",control_volume+":/control","-e","WORLD_RULES=damage = 1.5\nworld password = "+world_password,"-v",volume+":/data",image)
    wait_for(lambda: docker("exec",game,"/opt/shared-wastelands/enet-probe","127.0.0.1","27016") is not None)
    boot_seconds=time.monotonic()-boot_started
    if "--benchmark" in sys.argv:
        samples=[]
        for _ in range(10):
            t=time.monotonic()
            docker("exec",game,"/opt/shared-wastelands/enet-probe","127.0.0.1","27016")
            samples.append((time.monotonic()-t)*1000)
        print("Cold container startup to ENet readiness (s):", round(boot_seconds,2))
        print("ENet probe + Docker exec wall time (ms), median / max:",round(statistics.median(samples),2),round(max(samples),2))
        print("Game idle memory and CPU sample:",docker("stats","--no-stream","--format","{{.MemUsage}} {{.CPUPerc}}",game))
        print("Game writable layer:",docker("inspect","--size","-f","{{.SizeRw}}",game))
        print("Image bytes:",docker("image","inspect","-f","{{.Size}}",image))
    # Default credential must be refused even if the panel profile is enabled.
    failed=subprocess.run(["docker","run","--rm","-e","PANEL_PASSWORD=change-me-before-use","--entrypoint","python3",image,"/opt/shared-wastelands/panel.py"],capture_output=True,timeout=15)
    assert failed.returncode != 0
    docker("run","-d","--name",panel,"--init","--cap-drop","ALL","--security-opt","no-new-privileges","--no-healthcheck","-p","127.0.0.1::27017/tcp","-e","PANEL_PASSWORD="+password,"--read-only","-v",control_volume+":/control:ro","--entrypoint","python3",image,"/opt/shared-wastelands/panel.py")
    url="http://"+docker("port",panel,"27017/tcp")
    wait_for(lambda: request("/api/status",authenticated=False)[0]==401)
    code,html=request("/",authenticated=False)
    assert code==200 and b"Welcome back." in html and b'id="login"' in html
    assert request("/api/login",{"username":"admin","password":"wrong"})[0]==401
    assert request("/api/login",{"username":"admin","password":password},origin=False)[0]==403
    assert request("/api/login",{"username":"admin","password":password})[0]==200
    assert len(list(jar))==1 and "HttpOnly" in list(jar)[0]._rest and list(jar)[0]._rest.get("SameSite")=="Strict"
    assert request("/api/rules",authenticated=False)[0]==401
    code,html=request("/")
    assert code==200 and b"Shared Wastelands" in html
    assert all(k in html for k in [b'id="mods-view"',b'id="docs-view"',b'id="docs-mods"',b'id="mod-confirm"'])
    for asset in re.findall(rb'(?:src|href)="(/_astro/[^"]+)"',html):
        assert request(asset.decode())[0]==200
    assert request("/../docker/panel.py")[0]==404
    code,body=request("/api/rules");assert code==200
    assert world_password.encode() not in body
    endpoint="/api/password/reveal"
    def reveal(key,**kwargs):
        return request(endpoint,{"key":key},**kwargs)
    assert reveal("world password",authenticated=False)[0]==401
    assert reveal("world password",origin=False)[0]==403
    assert reveal("invalid")[0]==400
    assert request(endpoint)[0]==404
    assert json.loads(reveal("world password")[1])=={"present":True,"value":world_password}
    for key in ("admin password","owner password"):
        code,raw=reveal(key);assert code==200 and json.loads(raw)["value"]==""
    req=urllib.request.Request(url+endpoint,data=json.dumps({"key":"world password"}).encode(),headers={"Content-Type":"application/json","X-SW-Panel":"1","Origin":url})
    with opener.open(req,timeout=10) as response:
        assert response.headers["Cache-Control"]=="no-store"
        assert json.load(response)["value"]==world_password
    assert world_password.encode() not in request("/api/status")[1]
    print("Password reveal: authenticated, same-origin, allowlisted, non-cacheable, separate from general APIs: PASS")
    rules=json.loads(body);assert len(rules["rules"])==28
    lookup={row["key"]:row for row in rules["rules"]}
    assert lookup["gp.gdm"]["source"]=="file" and lookup["gp.gdm"]["effective"]=="1.5"
    assert lookup["profilecap"]["source"]=="server-default" and lookup["profilecap"]["effective"]=="3"
    assert lookup["resurrectfee"]["effective"]=="1000"
    assert lookup["gp.bl"]["source"]=="client" and lookup["gp.bl"]["effective"] is None and lookup["gp.bl"]["suggested"]=="on"
    assert lookup["gt.attacks"]["source"]=="client" and lookup["gt.attacks"]["effective"] is None and lookup["gt.attacks"]["suggested"] is None
    assert lookup["gt.attacks"]["kind"]=="choice" and len(lookup["gt.attacks"]["choices"])==6
    assert lookup["loadpause"]["effective"]=="Keep running"
    assert {c["wire"] for c in lookup["timemode"]["choices"]}=={"fixed","consensus","vote","latest","locked"}
    assert lookup["gp.gdm"]["min"]==0.01 and lookup["gp.gdm"]["max"]==100
    before=docker("exec",game,"sha256sum","/data/worlds/default/rules.txt")
    assert request("/api/rules")[0]==200
    assert docker("exec",game,"sha256sum","/data/worlds/default/rules.txt")==before
    print("World rule metadata, explicit/default/inherited values and read-only GET: PASS")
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
    updated=json.loads(body)
    role_values={k:secrets.token_urlsafe(20) for k in ("admin password","owner password")}
    assert change(role_values,revision=updated["revision"])==200
    for key,value in role_values.items():
        assert json.loads(reveal(key)[1])=={"present":True,"value":value}
        assert value.encode() not in request("/api/rules")[1]
    code,body=request("/api/rules");assert code==200
    updated=json.loads(body)
    assert change({"gp.bl":"off","gt.attacks":"Rare","profilecap":"5","timemode":"Latest choice wins","loadpause":"Pause everyone"},revision=updated["revision"])==200
    code,body=request("/api/rules");assert code==200
    lookup={row["key"]:row for row in json.loads(body)["rules"]}
    assert all(lookup[k]["source"]=="file" and lookup[k]["effective"]==v for k,v in {"gp.bl":"off","gt.attacks":"Rare","profilecap":"5","timemode":"Latest choice wins","loadpause":"Pause everyone"}.items())
    # Verify the real server accepted the file update, not merely the HTTP response.
    wait_for(lambda: "rules: rules.txt edit taken" in docker("exec",game,"cat","/data/worlds/default/shared-wastelands-server.log"))
    print("Panel authentication, assets, CSRF, validation, stale revision and live rule reload: PASS")
    print("Panel memory and CPU sample:",docker("stats","--no-stream","--format","{{.MemUsage}} {{.CPUPerc}}",panel))
    def state():
        code,body=request("/api/status"); assert code==200
        return json.loads(body)
    def action(act,confirmed=True):
        return request("/api/control",{"action":act,"confirm":confirmed})[0]
    wait_for(lambda:state()["state"]=="ready")
    assert request("/api/mods",authenticated=False)[0]==401
    code,body=request("/api/mods");assert code==200
    initial=json.loads(body)
    assert initial["known"] is False and initial["exists"] is False and initial["active"]==[]
    # Synthetic fingerprints test the exact file format; they are not real game mods.
    sample={"known":True,"active":["ExampleA.mod|1|12345678","ExampleB.mod|2|abcdef01"],"plugins":["z.dll|abcdef02","a.dll|12345679"]}
    def modchange(changes,rev,confirm=True,origin=True):
        return request("/api/mods",{"revision":rev,"changes":changes,"confirm":confirm},origin=origin)
    assert modchange(sample,initial["revision"],confirm=False)[0]==400
    assert modchange(sample,initial["revision"],origin=False)[0]==403
    assert modchange(sample,initial["revision"])[0]==409
    assert action("stop",False)==400
    assert action("arbitrary")==400
    assert action("backup")==409
    assert action("restart")==200
    wait_for(lambda:state()["state"]=="ready" and sum(e["event"]=="server_starting" for e in state()["events"])>=2)
    assert action("stop")==200
    wait_for(lambda:state()["state"]=="stopped" and state()["clean_stop"])
    assert modchange({"known":True,"active":["bad|1|NOTACRC"],"plugins":[]},initial["revision"])[0]==400
    assert modchange({"known":True,"active":["a|1|00000000","a|2|00000001"],"plugins":[]},initial["revision"])[0]==400
    assert modchange({"known":False,"active":sample["active"],"plugins":[]},initial["revision"])[0]==400
    assert modchange({"known":True,"active":[],"plugins":["../bad.dll|00000000"]},initial["revision"])[0]==400
    assert modchange(sample,"invalid")[0]==409
    code,body=modchange({"known":True,"active":[],"plugins":[]},initial["revision"]);assert code==200
    empty=json.loads(body);assert empty["known"] is True and not empty["active"]
    code,body=modchange({"known":False,"active":[],"plugins":[]},empty["revision"]);assert code==200
    unset=json.loads(body);assert unset["known"] is False
    code,body=modchange(sample,unset["revision"]);assert code==200
    registered=json.loads(body)
    assert registered["active"]==sample["active"] and registered["plugins"]==sorted(sample["plugins"])
    assert modchange(sample,unset["revision"])[0]==409
    sample["active"].reverse()
    code,body=modchange(sample,registered["revision"]);assert code==200
    reordered=json.loads(body);assert reordered["active"]==sample["active"]
    stored=docker("exec",game,"cat","/data/worlds/default/mods.txt")
    assert stored.index("a=ExampleB.mod")<stored.index("a=ExampleA.mod")
    assert stored.index("p=a.dll")<stored.index("p=z.dll")
    assert "hash=" in stored
    print("Mod list: authorization, safe stop, validation, empty/unset distinction, stale revision and ordered persistence: PASS")
    assert action("backup")==200
    wait_for(lambda:state()["state"]=="stopped" and state()["last_archive"])
    archive=state()["last_archive"]
    identity=docker("exec",game,"sha256sum","/data/worlds/default/world.txt").split()[0]
    # Restore into a new isolated volume; never overwrite a live world.
    docker("run","--rm","--entrypoint","sh","-v",volume+":/source:ro","-v",restored+":/data",image,"-c","mkdir -p /data/backups && cp /source/backups/"+archive+" /data/backups/")
    docker("run","--rm","--entrypoint","python3","-v",restored+":/data",image,"/opt/shared-wastelands/world_backup.py","restore","--world","default","--archive",archive)
    duplicate=subprocess.run(["docker","run","--rm","--entrypoint","python3","-v",restored+":/data",image,"/opt/shared-wastelands/world_backup.py","restore","--world","default","--archive",archive],capture_output=True,timeout=15)
    assert duplicate.returncode != 0
    docker("run","-d","--name",recovered,"--init","-v",restored+":/data",image)
    wait_for(lambda:docker("exec",recovered,"/opt/shared-wastelands/enet-probe","127.0.0.1","27016") is not None)
    assert docker("exec",recovered,"sha256sum","/data/worlds/default/world.txt").split()[0]==identity
    assert docker("exec",recovered,"cat","/data/worlds/default/mods.txt")==stored
    docker("stop","-t","100",recovered)
    assert docker("inspect","-f","{{.State.ExitCode}}",recovered)=="0"
    assert action("start")==200
    wait_for(lambda:state()["state"]=="ready")
    docker("stop","-t","100",game)
    assert docker("inspect","-f","{{.State.ExitCode}}",game)=="0"
    assert "The world has stopped." in docker("logs",game)
    assert request("/api/status")[0]==503
    assert request("/api/logout",{})[0]==200
    assert request("/api/status")[0]==401
    assert reveal("world password")[0]==401
    print("Login form, cookie session and logout: PASS")
    print("Restricted supervisor: restart, stop, offline backup, restore, start and unavailable status: PASS")
finally:
    for container in [panel,game,recovered]:
        docker("rm","-f",container,check=False)
    for v in (volume,control_volume,restored):docker("volume","rm",v,check=False)
