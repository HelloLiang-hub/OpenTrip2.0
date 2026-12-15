"""按行程保存出发清单勾选状态，不改动原始路书。"""
from contextlib import contextmanager
import os
import re
import sqlite3

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, StrictBool

from ...club import store as club
from ...services.departure_checklist import build_departure_checklist
from . import trip

router = APIRouter(prefix="/trip", tags=["出发待办"])


class DeparturePatch(BaseModel):
    checked: StrictBool


def checklist_for(task_id, request):
    """先检查行程编号和归属，再读取已完成路书中的清单。"""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", task_id):
        raise HTTPException(404,"找不到这份行程。")
    trip.enforce_owner(request,task_id)
    task=trip._get_task(task_id)
    if not task or task.get("status")!="completed":
        raise HTTPException(404,"找不到已完成的行程。")
    plan=(trip._serialize_result(task.get("result")) or {}).get("data")
    if not isinstance(plan,dict):
        raise HTTPException(404,"找不到这份路书。")
    return build_departure_checklist(plan)


def ensure_check_schema(con):
    """线上外键跟随行程删除；本地无需初始化账号库。"""
    ref="REFERENCES trips(id) ON DELETE CASCADE" if club.ENABLED else ""
    con.execute(f"""CREATE TABLE IF NOT EXISTS trip_departure_checks(
        trip_id TEXT NOT NULL {ref}, item_id TEXT NOT NULL, PRIMARY KEY(trip_id,item_id))""")


@contextmanager
def departure_connection(write=False):
    """不同部署共用持久化逻辑；查询不新建本地数据。"""
    if club.ENABLED:
        with club.connection(write) as con:
            if write:
                ensure_check_schema(con)
            yield con
        return
    db=trip._TASKS_DATA_DIR/"departure_checks.sqlite3"
    if write:
        db.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        try:
            os.close(os.open(db,os.O_CREAT | os.O_EXCL | os.O_WRONLY,0o600))
        except FileExistsError:
            pass
    if not db.is_file():
        yield None
        return
    con=sqlite3.connect(db,timeout=4)
    try:
        with con:
            if write:
                con.execute("BEGIN IMMEDIATE")
                ensure_check_schema(con)
            yield con
    finally:
        con.close()

def summary(con,task_id,items,source):
    checked=set()
    if con is not None and con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='trip_departure_checks'"
    ).fetchone():
        checked={r[0] for r in con.execute("SELECT item_id FROM trip_departure_checks WHERE trip_id=?",(task_id,))}
    return {"source":source,"items":[{**item,"checked":item["id"] in checked} for item in items]}


@router.get("/status/{task_id}/departure-checklist")
def departure_checklist(task_id: str, request: Request):
    items,source=checklist_for(task_id,request)
    with departure_connection() as con:
        return summary(con,task_id,items,source)


@router.patch("/status/{task_id}/departure-checklist/{item_id}")
def set_departure_check(task_id: str,item_id: str,change: DeparturePatch,request: Request):
    items,source=checklist_for(task_id,request)
    if not any(item["id"]==item_id for item in items):
        raise HTTPException(404,"找不到这一项待办。")
    try:
        with departure_connection(True) as con:
            if change.checked:
                con.execute("INSERT OR IGNORE INTO trip_departure_checks VALUES(?,?)",(task_id,item_id))
            else:
                con.execute("DELETE FROM trip_departure_checks WHERE trip_id=? AND item_id=?",(task_id,item_id))
            return summary(con,task_id,items,source)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(404,"找不到这份行程。") from exc
