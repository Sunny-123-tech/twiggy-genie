"""SQLite storage and authentication. Session secrets are stored as digests."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import sqlite3
import time
from contextlib import contextmanager
from .models import Profile

ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.getenv("TWIGGY_DB", ROOT / "var" / "twiggy.sqlite3"))

class Problem(Exception):
    def __init__(self, code, message, status=409, **extra):
        self.status = status
        self.body = {"code":code,"message":message,**extra}
        super().__init__(message)

def now():
    return time.time()

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def secret():
    return secrets.token_urlsafe(32)

@contextmanager
def connect(write=False, *, transaction=True):
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        with c:
            if transaction:
                c.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield c
    finally:
        c.close()

def init():
    DB.parent.mkdir(exist_ok=True, parents=True)
    with connect(transaction=False) as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript((ROOT/"twiggy/schema.sql").read_text())
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]:
            return
        for table in ("restaurants","dishes"):
            rows = json.loads((ROOT/"data"/(table+".json")).read_text(encoding="utf8"))
            for row in rows:
                if table=="restaurants":
                    row.pop("description",None)  # Untrusted, never indexed or passed to the model.
                else:
                    row["allergens"] = json.dumps(row["allergens"])
                keys = list(row)
                c.execute(f"INSERT INTO {table} ({','.join(keys)}) VALUES ({','.join('?' for _ in keys)})", list(row.values()))

def password_hash(password,salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=2**15,r=8,p=3,maxmem=64*1024*1024).hex()

def account(profile=None, login=None):
    """A profile creates a new account. Only email accounts support subsequent login."""
    email = login.email.lower() if login else None
    salt = secrets.token_bytes(16)
    if profile is None:
        with connect() as c:
            row = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        candidate = password_hash(login.password, row["salt"] if row else salt)
        if not row or not hmac.compare_digest(row["password"],candidate):
            raise Problem("LOGIN","Email or password incorrect.",401)
        uid = row["id"]
    else:
        uid = secret()
        password = password_hash(login.password,salt) if login else None
    token = secret()
    with connect(True) as c:
        if profile is not None:
            try:
                c.execute("INSERT INTO users(id,email,salt,password,profile) VALUES(?,?,?,?,?)",
                          (uid,email,salt,password,profile.model_dump_json()))
            except sqlite3.IntegrityError:
                raise Problem("EMAIL_USED","Email already registered.")
        c.execute("DELETE FROM sessions WHERE expires<=?",(now(),))
        c.execute("DELETE FROM previews WHERE expires<=?",(now(),))
        c.execute("DELETE FROM pending WHERE uid NOT IN (SELECT uid FROM previews)")
        c.execute("DELETE FROM invites WHERE expires<=?",(now(),))
        c.execute("INSERT INTO sessions VALUES(?,?,?)",(digest(token),uid,now()+86400))
    return {"token":token}

def identify(token):
    with connect() as c:
        row = c.execute("SELECT uid FROM sessions WHERE hash=? AND expires>?",(digest(token),now())).fetchone()
        if row:
            return row[0]
    raise Problem("UNAUTHORIZED","Use a valid bearer token.",401)

def profile_of(c,uid):
    return Profile.model_validate_json(c.execute("SELECT profile FROM users WHERE id=?",(uid,)).fetchone()[0])

def invalidate(c,uid):
    c.execute("UPDATE users SET revision=revision+1,memory='{}' WHERE id=?",(uid,))
    c.execute("DELETE FROM previews WHERE uid=?",(uid,))
    c.execute("DELETE FROM pending WHERE uid=?",(uid,))

def reset(c,uid):
    invalidate(c,uid)
    c.execute("DELETE FROM cart WHERE uid=?",(uid,))
    c.execute("DELETE FROM invites WHERE uid=?",(uid,))
    c.execute("UPDATE users SET limits='{}' WHERE id=?",(uid,))

def update_profile(uid,profile):
    with connect(True) as c:
        reset(c,uid)
        c.execute("UPDATE users SET profile=?,memory='{}' WHERE id=?",(profile.model_dump_json(),uid))
    return profile
