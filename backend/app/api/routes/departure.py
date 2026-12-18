"""按行程保存出发清单勾选与自定义项目，不改动原始路书。"""
from contextlib import contextmanager
import os
import re
import sqlite3
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, StrictBool, field_validator

from ...club import store as club
from ...services.departure_checklist import build_departure_checklist
from . import trip

router = APIRouter(prefix="/trip", tags=["出发待办"])


class DeparturePatch(BaseModel, extra="forbid"):
    checked: StrictBool


class DepartureItem(BaseModel, extra="forbid"):
    group: Literal["essentials", "documents", "on_the_road"]
    title: str = Field(min_length=1, max_length=60)
    detail: str = Field(default="", max_length=180)

    @field_validator("title", "detail", mode="before")
    @classmethod
    def trim_text(cls, value):
        return value.strip() if isinstance(value, str) else value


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
    # 稳定 ID 继续关联勾选记录，删除原始项时保留标记而不是修改路书。
    con.execute(f"""CREATE TABLE IF NOT EXISTS trip_departure_items(
        trip_id TEXT NOT NULL {ref}, item_id TEXT NOT NULL, group_key TEXT NOT NULL,
        title TEXT NOT NULL, detail TEXT NOT NULL, removed INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(trip_id,item_id))""")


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

def effective_items(con, task_id, generated):
    """把编辑和新增叠加到生成清单；删除标记避免旧项重新出现。"""
    items = {item["id"]: item for item in generated}
    if con is not None and con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='trip_departure_items'"
    ).fetchone():
        for item_id, group, title, detail, removed in con.execute(
            "SELECT item_id,group_key,title,detail,removed FROM trip_departure_items WHERE trip_id=? ORDER BY rowid",
            (task_id,),
        ):
            if removed:
                items.pop(item_id, None)
            else:
                items[item_id] = {"id": item_id, "group": group, "title": title, "detail": detail}
    return list(items.values())


def summary(con,task_id,items,source):
    items = effective_items(con, task_id, items)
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
    try:
        with departure_connection(True) as con:
            require_item(con, task_id, items, item_id)
            if change.checked:
                con.execute("INSERT OR IGNORE INTO trip_departure_checks VALUES(?,?)",(task_id,item_id))
            else:
                con.execute("DELETE FROM trip_departure_checks WHERE trip_id=? AND item_id=?",(task_id,item_id))
            return summary(con,task_id,items,source)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(404,"找不到这份行程。") from exc

def require_item(con, task_id, generated, item_id):
    """在写事务内检查项目仍然存在，防止和删除交叉写入。"""
    matched = next((item for item in effective_items(con, task_id, generated) if item["id"] == item_id), None)
    if matched is None:
        raise HTTPException(404, "找不到这一项待办。")
    return matched


def save_item(con, task_id, item_id, group, title, detail, removed=False):
    con.execute(
        """INSERT INTO trip_departure_items(trip_id,item_id,group_key,title,detail,removed)
        VALUES(?,?,?,?,?,?) ON CONFLICT(trip_id,item_id) DO UPDATE SET
        group_key=excluded.group_key,title=excluded.title,detail=excluded.detail,removed=excluded.removed""",
        (task_id, item_id, group, title, detail, int(removed)),
    )


@router.post("/status/{task_id}/departure-checklist")
def add_departure_item(task_id: str, item: DepartureItem, request: Request):
    generated, source = checklist_for(task_id, request)
    try:
        with departure_connection(True) as con:
            if len(effective_items(con, task_id, generated)) >= 60:
                raise HTTPException(422, "最多保留 60 项待办。")
            save_item(con, task_id, uuid4().hex, item.group, item.title, item.detail)
            return summary(con, task_id, generated, source)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(404, "找不到这份行程。") from exc


@router.put("/status/{task_id}/departure-checklist/{item_id}")
def update_departure_item(task_id: str, item_id: str, item: DepartureItem, request: Request):
    generated, source = checklist_for(task_id, request)
    try:
        with departure_connection(True) as con:
            require_item(con, task_id, generated, item_id)
            save_item(con, task_id, item_id, item.group, item.title, item.detail)
            return summary(con, task_id, generated, source)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(404, "找不到这份行程。") from exc


@router.delete("/status/{task_id}/departure-checklist/{item_id}")
def remove_departure_item(task_id: str, item_id: str, request: Request):
    generated, source = checklist_for(task_id, request)
    try:
        with departure_connection(True) as con:
            item = require_item(con, task_id, generated, item_id)
            if any(row["id"] == item_id for row in generated):
                save_item(con, task_id, item_id, item["group"], "", "", removed=True)
            else:
                # 自定义项不需要删除标记，避免重复新增后留下无用记录。
                con.execute("DELETE FROM trip_departure_items WHERE trip_id=? AND item_id=?", (task_id, item_id))
            con.execute("DELETE FROM trip_departure_checks WHERE trip_id=? AND item_id=?", (task_id, item_id))
            return summary(con, task_id, generated, source)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(404, "找不到这份行程。") from exc
