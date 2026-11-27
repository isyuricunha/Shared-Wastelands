"""Manage upstream mods.txt fingerprints, never install or execute mods."""
import os
from pathlib import Path
import re
import secrets
import stat
import tempfile

# Upstream modlist.h: 1024 rows per list, 512 bytes per row.
MAX_ROWS = 1024
MAX_ROW_BYTES = 512
MAX_FILE = 2 * 1024 * 1024
# Enough for JSON escaping of both lists, with a hard upper bound.
MAX_MESSAGE = 4 * 1024 * 1024

def validate_rows(rows, plugin=False):
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ValueError("Invalid mod list")
    seen = set()
    for row in rows:
        if not isinstance(row,str) or len(row.encode("utf-8")) > MAX_ROW_BYTES or any(ord(c)<32 or ord(c)==127 for c in row):
            raise ValueError("Invalid mod row")
        fields = row.split("|")
        if len(fields) != (2 if plugin else 3) or not fields[0] or fields[0].strip()!=fields[0]:
            raise ValueError("Invalid mod row")
        if not plugin and not re.fullmatch(r"-?[0-9]+|[?]", fields[1]):
            raise ValueError("Invalid mod version")
        if not re.fullmatch(r"[0-9a-f]{8}|-1|[?]", fields[-1]):
            raise ValueError("Invalid mod checksum")
        if plugin and (fields[0]!=fields[0].lower() or "/" in fields[0] or chr(92) in fields[0]):
            raise ValueError("Plugin names must be lowercase file names")
        if fields[0] in seen:
            raise ValueError("Duplicate mod or plugin name")
        seen.add(fields[0])
    return list(rows)

def parse(text):
    result = {"known":False,"hash":"","active":[],"plugins":[]}
    if text is None:
        return result
    seen=set()
    for line in text.splitlines():
        if not line or line.startswith("#"):continue
        key,sep,value=line.partition("=")
        if not sep:raise ValueError("Invalid mods.txt format")
        if key in ("a","p"):
            result["active" if key=="a" else "plugins"].append(value)
        elif key in ("known","hash","by","at"):
            if key in seen:raise ValueError("Duplicate mods.txt field")
            seen.add(key)
            if key=="known":
                if value not in ("0","1"):raise ValueError("Invalid mods.txt format")
                result["known"]=value=="1"
            elif key=="hash":result["hash"]=value
        else:raise ValueError("Invalid mods.txt format")
    if "known" not in seen:raise ValueError("Invalid mods.txt format")
    if not result["known"] and (result["active"] or result["plugins"]):
        raise ValueError("Invalid mods.txt format")
    validate_rows(result["active"]);validate_rows(result["plugins"],True)
    if result["hash"] and not re.fullmatch(r"[0-9a-f]{16}|unreadable",result["hash"]):
        raise ValueError("Invalid mods.txt fingerprint")
    return result

class ModsEditor:
    def __init__(self, world):
        self.path=world/"mods.txt"
        self.key=secrets.token_bytes(32)
    def raw(self):
        try:
            fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        except FileNotFoundError:return None
        with os.fdopen(fd,"rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):raise ValueError("Invalid mod list file")
            data=f.read(MAX_FILE+1)
        if len(data)>MAX_FILE:raise ValueError("Mod list is too large")
        return data
    def revision(self,raw):
        import hmac
        return hmac.digest(self.key,b"missing" if raw is None else b"present"+raw,"sha256").hex()
    def read(self):
        raw=self.raw()
        rev=self.revision(raw)
        try:
            result=parse(raw.decode("utf-8-sig") if raw is not None else None)
        except (UnicodeError,ValueError):
            # Do not present a damaged file as an empty mod list or overwrite it.
            raise ValueError("Existing mods.txt is invalid; inspect it offline") from None
        # Upstream fingerprint is informational; comparison uses exact rows.
        return {**result,"revision":rev,"exists":raw is not None}
    def update(self,revision,changes):
        old=self.raw()
        if revision!=self.revision(old):raise ValueError("Mod list changed; reload before saving")
        # Refuse automatic replacement of malformed existing state.
        current=parse(old.decode("utf-8-sig") if old is not None else None)
        if not isinstance(changes,dict) or set(changes)!={"known","active","plugins"} or type(changes["known"]) is not bool:
            raise ValueError("Invalid mod list")
        active=validate_rows(changes["active"]);plugins=sorted(validate_rows(changes["plugins"],True))
        known=changes["known"]
        if not known and (active or plugins):raise ValueError("Invalid mod list")
        # Never fabricate a fingerprint. It is only retained for unchanged rows.
        fingerprint=current["hash"] if current["known"]==known and current["active"]==active and current["plugins"]==plugins else ""
        text="# Shared Wastelands world mod list\nknown="+str(int(known))+"\nhash="+fingerprint+"\nby=web-panel\n"
        text+="".join("a="+row+"\n" for row in active)+"".join("p="+row+"\n" for row in plugins)
        fd,tmp=tempfile.mkstemp(prefix=".mods-",dir=self.path.parent)
        try:
            with os.fdopen(fd,"wb") as f:
                f.write(text.encode("utf-8"));f.flush();os.fsync(f.fileno())
            if self.raw()!=old:raise ValueError("Mod list changed; reload before saving")
            os.replace(tmp,self.path)
            directory=os.open(self.path.parent,os.O_DIRECTORY)
            try:os.fsync(directory)
            finally:os.close(directory)
        finally:
            Path(tmp).unlink(missing_ok=True)
        return self.read()
