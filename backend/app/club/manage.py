"""Offline administrator bootstrap and consistent SQLite backups."""
import argparse
import getpass
import os
from pathlib import Path
import re
import sqlite3
import uuid
from . import store

def main():
    parser = argparse.ArgumentParser()
    subs = parser.add_subparsers(dest="command",required=True)
    add = subs.add_parser("create-admin"); add.add_argument("username")
    backup = subs.add_parser("backup"); backup.add_argument("destination")
    args = parser.parse_args()
    if not store.ENABLED:
        parser.error("This command requires the separate authenticated OpenTrip deployment.")
    store.initialize()
    if args.command=="create-admin":
        username = args.username.lower()
        if not re.fullmatch(r"[a-z0-9_][a-z0-9_.-]{2,31}",username):
            parser.error("Username must be 3–32 characters (letters, digits, underscore, dot or hyphen).")
        raw = getpass.getpass("New admin password: ")
        minimum = 7 if username=="admin" and store.LOCAL_SHORT_ADMIN else 12
        if not minimum<=len(raw)<=128 or raw != getpass.getpass("Repeat password: "):
            parser.error(f"Passwords must match and contain {minimum}–128 characters.")
        with store.connection(True) as con:
            con.execute("INSERT INTO users(id,username,password_hash,role,created) VALUES(?,?,?,'admin',?)",
                        (uuid.uuid4().hex,username,store.password_hash(raw),store.now()))
        print("Administrator created.")
    else:
        path = Path(args.destination)
        fd = os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        os.close(fd)
        try:
            with store.connection() as source, sqlite3.connect(path) as target:
                source.backup(target)
                assert target.execute("PRAGMA quick_check").fetchone()[0]=="ok"
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        print("Verified database backup created.")

if __name__ == "__main__":
    main()
