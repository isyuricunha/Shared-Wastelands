"""Consistent, opt-in world archives. Never replace an existing world or archive."""
import argparse
import fcntl
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import tarfile
import tempfile
from uuid import uuid4

def world_lock(root, name):
    locks = root / ".locks"
    locks.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(locks / (name + ".lock"), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    guard = os.fdopen(fd, "a")
    try:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        guard.close()
        raise
    return guard

def regular_tree(item):
    if item.is_symlink() or not (item.is_file() or item.is_dir()):
        raise ValueError("World contains an unsupported file type")
    if item.is_dir():
        for child in item.iterdir():
            regular_tree(child)

def create_backup(world, dest):
    if not world.is_dir() or not (world/"world.txt").is_file():
        raise ValueError("World is not initialized")
    regular_tree(world)
    dest.mkdir(parents=True, exist_ok=True, mode=0o700)
    if dest.is_symlink():
        raise ValueError("Backup directory must not be a symbolic link")
    name = world.name+"-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid4().hex[:8]+".tar.gz"
    final=dest/name
    fd, tmp=tempfile.mkstemp(dir=dest, prefix=".backup-")
    try:
        with os.fdopen(fd,"wb") as stream:
            with tarfile.open(fileobj=stream,mode="w:gz") as tar:
                def keep(info):
                    if info.name.rsplit("/",1)[-1] in {".supervisor.lock","server.lock","stop.request","stop.request.taken"}:
                        return None
                    if not (info.isfile() or info.isdir()):
                        raise ValueError("Unsupported archive member")
                    return info
                tar.add(world,arcname=world.name,filter=keep)
            stream.flush()
            os.fsync(stream.fileno())
        # link fails if destination already exists; no overwrite.
        os.link(tmp,final)
        dfd=os.open(dest,os.O_DIRECTORY)
        try:os.fsync(dfd)
        finally:os.close(dfd)
        return final
    finally:
        Path(tmp).unlink(missing_ok=True)

def restore_backup(archive, dest):
    if archive.is_symlink() or not archive.is_file():
        raise ValueError("Archive must be a regular file")
    if dest.exists() or dest.is_symlink():
        raise ValueError("Restore destination must not exist")
    with tarfile.open(archive,"r:gz") as tar:
        members=tar.getmembers()
        roots=set()
        for member in members:
            path=Path(member.name)
            if path.is_absolute() or ".." in path.parts or not path.parts or not (member.isfile() or member.isdir()):
                raise ValueError("Invalid archive member")
            roots.add(path.parts[0])
        if len(roots)!=1:
            raise ValueError("Expected one world in archive")
        root=next(iter(roots))
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            tar.extractall(tmp,filter="data")
            candidate=Path(tmp)/root
            if not (candidate/"world.txt").is_file():
                raise ValueError("Archive is missing world identity")
            # Caller holds the world namespace lock. Publish the complete directory atomically.
            if dest.exists() or dest.is_symlink():
                raise ValueError("Restore destination already exists")
            candidate.chmod(0o700)
            os.rename(candidate, dest)
            fd=os.open(dest.parent,os.O_DIRECTORY)
            try:os.fsync(fd)
            finally:os.close(fd)
    return dest

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["backup","restore"])
    parser.add_argument("--world",default=os.environ.get("WORLD_NAME","default"))
    parser.add_argument("--archive")
    args=parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}",args.world):
        parser.error("Invalid world name")
    root=Path("/data/worlds");root.mkdir(parents=True,exist_ok=True)
    world=root/args.world
    try:
        guard=world_lock(root,args.world)
    except BlockingIOError:
        parser.error("Stop the server container first")
    with guard:
        if args.action=="backup":
            if not world.is_dir() or world.is_symlink():parser.error("World unavailable")
            print(create_backup(world,Path("/data/backups")).name)
        else:
            if not args.archive or Path(args.archive).name!=args.archive:parser.error("Archive filename required")
            print(restore_backup(Path("/data/backups")/args.archive,world).name)

if __name__=="__main__":main()
