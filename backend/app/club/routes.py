"""Session and admin endpoints; enabled only on the isolated club deployment."""
import asyncio
from collections import defaultdict, deque
import json
import secrets
import sqlite3
import time
import uuid
from urllib.parse import urlsplit

from cryptography.fernet import InvalidToken
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from . import planning_meter, store
from .secrets_file import cipher

router = APIRouter()
LIMIT_WINDOW = 300
_attempts = defaultdict(deque)
_hash_limit = asyncio.Semaphore(2)

def require_origin(request):
    if request.headers.get("origin") != store.ORIGIN:
        raise HTTPException(403, "请从站点页面发起请求。")

def get_user(request):
    return getattr(request.state, "club_user", None)

def admin(request):
    user = get_user(request)
    if not user or user["role"] != "admin":
        raise HTTPException(403, "需要管理员权限。")
    return user

def try_rate(request):
    key = request.client.host if request.client else "unknown"
    tick = time.monotonic()
    for k, q in list(_attempts.items()):
        while q and q[0] <= tick-LIMIT_WINDOW:
            q.popleft()
        if not q:
            _attempts.pop(k,None)
    q = _attempts[key]
    if len(q) >= 12 or len(_attempts) > 4000:
        raise HTTPException(429, "尝试次数过多，请稍后再试。")
    q.append(tick)

class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=r"^[a-zA-Z0-9_][a-zA-Z0-9_.-]{2,31}$")
    password: str = Field(min_length=7,max_length=128,repr=False)

class Registration(Credentials):
    password: str = Field(min_length=12,max_length=128,repr=False)
    invite: str = Field(min_length=12,max_length=80,repr=False)

class InviteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(default="",max_length=80)
    hours: int = Field(default=48,ge=1,le=720)
    max_uses: int = Field(default=1,ge=1,le=20)

class AccountPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    active: bool | None = None
    quota: int | None = Field(default=None,ge=0,le=100)

def issue(con, user_id, request):
    if previous := request.cookies.get(store.COOKIE):
        con.execute("DELETE FROM sessions WHERE digest=?", (store.digest(previous),))
    con.execute("DELETE FROM sessions WHERE expires<=?", (store.now(),))
    raw = secrets.token_urlsafe(32)
    con.execute("INSERT INTO sessions VALUES(?,?,?)", (store.digest(raw),user_id,store.now()+store.TTL))
    return raw

def cookie(response, raw):
    response.set_cookie(store.COOKIE,raw,max_age=store.TTL,httponly=True,secure=not store.LOCAL_HTTP,samesite="lax",path="/")

@router.get("/auth/session")
async def identity(request: Request):
    return {"enabled":store.ENABLED,"user":get_user(request)}

@router.post("/auth/login")
async def login(body: Credentials, request: Request, response: Response):
    if not store.ENABLED:
        raise HTTPException(404)
    try_rate(request)
    with store.connection() as con:
        account = con.execute("SELECT * FROM users WHERE username=?", (body.username.lower(),)).fetchone()
    async with _hash_limit:
        valid = await asyncio.to_thread(store.check_password,body.password,account["password_hash"] if account else None)
    local_short_allowed = bool(store.LOCAL_SHORT_ADMIN and account and account["role"]=="admin" and account["username"]=="admin")
    if not valid or not account["active"] or (len(body.password)<12 and not local_short_allowed):
        raise HTTPException(401,"账号或密码不正确，或账号已停用。")
    with store.connection(True) as con:
        current = con.execute("SELECT active,password_hash FROM users WHERE id=?", (account["id"],)).fetchone()
        if not current or not current["active"] or current["password_hash"] != account["password_hash"]:
            raise HTTPException(401,"请重新登录。")
        raw = issue(con,account["id"],request)
    cookie(response,raw)
    return {"ok":True}

@router.post("/auth/register")
async def register(body: Registration, request: Request, response: Response):
    if not store.ENABLED:
        raise HTTPException(404)
    try_rate(request)
    async with _hash_limit:
        hashed = await asyncio.to_thread(store.password_hash,body.password)
    user_id = uuid.uuid4().hex
    with store.connection(True) as con:
        invite = con.execute("SELECT * FROM invites WHERE digest=?", (store.digest(body.invite.strip()),)).fetchone()
        if not invite or invite["revoked"] or invite["expires"] <= store.now() or invite["uses"] >= invite["max_uses"]:
            raise HTTPException(400,"邀请码无效、过期或已用完。")
        try:
            con.execute("INSERT INTO users(id,username,password_hash,role,created) VALUES(?,?,?,'user',?)",
                        (user_id,body.username.lower(),hashed,store.now()))
        except sqlite3.IntegrityError:
            raise HTTPException(409,"这个用户名已被使用。")
        con.execute("UPDATE invites SET uses=uses+1 WHERE id=?", (invite["id"],))
        con.execute("INSERT INTO invite_uses VALUES(?,?,?)", (invite["id"],user_id,store.now()))
        raw = issue(con,user_id,request)
    cookie(response,raw)
    return {"ok":True}

@router.post("/auth/logout")
async def logout(request: Request,response: Response):
    if not store.ENABLED:
        raise HTTPException(404)
    if raw := request.cookies.get(store.COOKIE):
        with store.connection(True) as con:
            con.execute("DELETE FROM sessions WHERE digest=?", (store.digest(raw),))
    response.delete_cookie(store.COOKIE,path="/",secure=not store.LOCAL_HTTP,httponly=True,samesite="lax")
    return {"ok":True}

@router.get("/admin/invites")
async def invites(request: Request):
    admin(request)
    with store.connection() as con:
        rows = con.execute("""SELECT id,label,expires,max_uses,uses,revoked,created,digest,code_ciphertext
            FROM invites ORDER BY created DESC, rowid DESC LIMIT 100""").fetchall()
        uses = con.execute("""SELECT iu.invite_id,u.username,iu.created FROM invite_uses iu
            JOIN users u ON u.id=iu.user_id ORDER BY iu.created DESC""").fetchall()
    indexed = defaultdict(list)
    for use in uses:
        indexed[use["invite_id"]].append({"username":use["username"],"at":use["created"]})
    records = []
    key = None
    for row in rows:
        record = dict(row)
        encrypted, digest = record.pop("code_ciphertext"), record.pop("digest")
        code = None
        if encrypted is not None:
            try:
                if key is None:
                    key = cipher()
                code = key.decrypt(encrypted).decode("ascii")
                if not secrets.compare_digest(store.digest(code), digest):
                    raise InvalidToken()
            except (OSError, KeyError, ValueError, InvalidToken):
                raise HTTPException(503,"暂时无法解密邀请码，请检查服务密钥。")
        records.append({**record,"code":code,"used_by":indexed[row["id"]]})
    return records

@router.post("/admin/invites")
async def make_invite(payload: InviteInput, request: Request):
    actor = admin(request)
    code = secrets.token_urlsafe(18)
    ident = uuid.uuid4().hex
    created = store.now()
    label = payload.label.strip()
    expires = created + payload.hours * 3600
    try:
        encrypted = cipher().encrypt(code.encode("ascii"))
    except (OSError, KeyError, ValueError):
        raise HTTPException(503,"暂时无法安全保存邀请码，请检查服务密钥。")
    with store.connection(True) as con:
        con.execute("INSERT INTO invites(id,digest,label,expires,max_uses,created,code_ciphertext) VALUES(?,?,?,?,?,?,?)",
                    (ident,store.digest(code),label,expires,payload.max_uses,created,encrypted))
        store.audit(con,actor["id"],"invite.create",ident)
    return {"id":ident,"code":code,"record":{
        "id":ident,"label":label,"created":created,"expires":expires,"max_uses":payload.max_uses,
        "uses":0,"revoked":0,"used_by":[],"code":code
    }}

@router.delete("/admin/invites/{ident}")
async def revoke(ident: str,request: Request):
    actor = admin(request)
    with store.connection(True) as con:
        if not con.execute("UPDATE invites SET revoked=1 WHERE id=?", (ident,)).rowcount:
            raise HTTPException(404,"找不到邀请码。")
        store.audit(con,actor["id"],"invite.revoke",ident)
    return {"ok":True}

@router.get("/admin/users")
async def users(request: Request):
    admin(request)
    with store.connection() as con:
        rows = con.execute("""SELECT u.id,u.username,u.role,u.active,u.quota,u.created,COALESCE(s.count,0) AS used
            FROM users u LEFT JOIN usage s ON s.owner=u.id AND s.day=? AND s.kind='plan' ORDER BY u.created DESC LIMIT 200""",(store.day(),)).fetchall()
    return [dict(row) for row in rows]

@router.patch("/admin/users/{ident}")
async def update_user(ident: str, payload: AccountPatch,request: Request):
    actor = admin(request)
    if payload.active is None and payload.quota is None:
        raise HTTPException(400,"没有要修改的项目。")
    with store.connection(True) as con:
        row = con.execute("SELECT role FROM users WHERE id=?", (ident,)).fetchone()
        if not row:
            raise HTTPException(404,"找不到账号。")
        if payload.active is not None and row["role"] == "admin":
            raise HTTPException(400,"管理员不能在这里停用。")
        if payload.active is not None:
            con.execute("UPDATE users SET active=? WHERE id=?",(int(payload.active),ident))
            if not payload.active:
                con.execute("DELETE FROM sessions WHERE user_id=?", (ident,))
            store.audit(con,actor["id"],"user.enable" if payload.active else "user.disable",ident)
        if payload.quota is not None:
            con.execute("UPDATE users SET quota=? WHERE id=?",(payload.quota,ident))
            store.audit(con,actor["id"],"user.quota",ident)
    return {"ok":True}

@router.get("/admin/trips")
async def trips(request: Request, user: str="", status: str="", date: str="", page: int=1):
    admin(request)
    with store.connection() as con:
        rows = con.execute("""SELECT t.id,t.city,t.start_date,t.end_date,t.status,t.updated,u.username
            FROM trips t JOIN users u ON u.id=t.owner WHERE (?='' OR u.username=?) AND (?='' OR t.status=?)
            AND (?='' OR (t.start_date<=? AND t.end_date>=?)) ORDER BY t.updated DESC LIMIT 51 OFFSET ?""",
            (user[:32],user[:32].lower(),status,status,date,date,date,max(0,min(page-1,10000))*50)).fetchall()
    return {"items":[dict(row) for row in rows[:50]],"more":len(rows)>50}

@router.get("/admin/usage/statistics")
async def usage_statistics(request: Request, period: str="day", date: str="", provider: str="", service: str=""):
    admin(request)
    try:
        return await asyncio.to_thread(planning_meter.usage_statistics,period,date,provider,service)
    except (ValueError,OverflowError) as exc:
        raise HTTPException(422,str(exc)) from exc


@router.get("/admin/trips/{ident}/usage")
async def trip_usage(ident: str, request: Request):
    admin(request)
    usage = planning_meter.read(ident)
    if usage is None:
        raise HTTPException(404, "找不到该行程。")
    return usage


@router.get("/admin/trips/{ident}")
async def admin_trip(ident: str, request: Request):
    actor = admin(request)
    with store.connection(True) as con:
        row = con.execute("SELECT payload FROM trips WHERE id=? AND status='completed'", (ident,)).fetchone()
        if not row:
            raise HTTPException(404,"找不到已完成的行程。")
        store.audit(con,actor["id"],"trip.view",ident)
        plan = (json.loads(row["payload"]).get("result") or {}).get("data")
    if not plan:
        raise HTTPException(404,"无行程正文。")
    return {"plan":plan}

@router.get("/admin/audit")
async def audit_recent(request: Request):
    admin(request)
    with store.connection() as con:
        rows = con.execute("""SELECT a.action,a.target,a.recorded,u.username FROM audit a
            JOIN users u ON u.id=a.actor ORDER BY a.id DESC LIMIT 100""").fetchall()
    return [dict(row) for row in rows]

def validate_deployment():
    u = urlsplit(store.ORIGIN)
    is_local = u.hostname in {"127.0.0.1","localhost","::1"}
    if not u.hostname or u.path or u.query or u.fragment or u.username or (
        (u.scheme != "http" or not is_local) if store.LOCAL_HTTP else u.scheme != "https"
    ):
        raise RuntimeError("Set OPENTRIP_ORIGIN to the exact HTTPS origin, or explicitly use loopback HTTP for testing.")
