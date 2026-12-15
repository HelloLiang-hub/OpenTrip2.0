"""行程账单：只保存行程所有者手工录入的消费。"""
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import date as calendar_date
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ...club import store as club
from . import trip

router = APIRouter(prefix="/trip", tags=["旅行账单"])
Category = Literal["transport", "lodging", "food", "tickets", "shopping", "other"]
_TABLE = "trip_expenses"
_MAX_CENTS = 99_999_999
_MAX_ITEMS = 1_000
_OK_TASK_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
_OK_EXPENSE_ID = re.compile(r"[a-f0-9]{32}")


class ExpenseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    category: Category
    amount_cents: int = Field(strict=True, ge=1, le=_MAX_CENTS)
    note: str = Field(default="", max_length=120)

    @field_validator("date")
    @classmethod
    def valid_date(cls, value: str) -> str:
        calendar_date.fromisoformat(value)
        return value

    @field_validator("note")
    @classmethod
    def trim_note(cls, value: str) -> str:
        return value.strip()


class ExpenseItem(ExpenseInput):
    id: str


class ExpenseSummary(BaseModel):
    items: list[ExpenseItem]
    total_cents: int


def _authorize(request: Request, task_id: str) -> None:
    """即使是管理员也只能读写自己已完成的行程。"""
    if not _OK_TASK_ID.fullmatch(task_id):
        raise HTTPException(404, "找不到这份行程。")
    trip.enforce_owner(request, task_id)
    task = trip._get_task(task_id)
    if not task or task.get("status") != "completed":
        raise HTTPException(404, "找不到已完成的行程。")


def _validate_id(expense_id: str) -> None:
    if not _OK_EXPENSE_ID.fullmatch(expense_id):
        raise HTTPException(404, "找不到这笔消费。")


def _local_db():
    return trip._TASKS_DATA_DIR / "expenses.sqlite3"


@contextmanager
def _connection(*, write: bool = False):
    """线上使用行程库，单机模式把消费隔离在任务目录中。"""
    if club.ENABLED:
        with club.connection(write=write) as con:
            yield con
        return

    path = _local_db()
    if write:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            # 首次创建时就设置为仅本机文件所有者可读写。
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        except FileExistsError:
            pass
    if not path.is_file():
        yield None
        return
    con = sqlite3.connect(path, timeout=4)
    con.row_factory = sqlite3.Row
    try:
        if write:
            con.execute("BEGIN IMMEDIATE")
        with con:
            yield con
    finally:
        con.close()


def _ensure_schema(con) -> None:
    # 已登录模式的外键会随原行程删除自动清理账单。
    ref = "REFERENCES trips(id) ON DELETE CASCADE" if club.ENABLED else ""
    con.execute(f"""CREATE TABLE IF NOT EXISTS {_TABLE}(
        id TEXT PRIMARY KEY,
        trip_id TEXT NOT NULL {ref},
        spent_on TEXT NOT NULL,
        category TEXT NOT NULL CHECK(category IN ('transport','lodging','food','tickets','shopping','other')),
        amount_cents INTEGER NOT NULL CHECK(amount_cents BETWEEN 1 AND {_MAX_CENTS}),
        note TEXT NOT NULL CHECK(length(note) <= 120)
    )""")
    con.execute(f"CREATE INDEX IF NOT EXISTS trip_expense_date ON {_TABLE}(trip_id, spent_on)")


def _summary(con, task_id: str) -> ExpenseSummary:
    if con is None or not con.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (_TABLE,)
    ).fetchone():
        return ExpenseSummary(items=[], total_cents=0)
    rows = con.execute(
        f"""SELECT id, spent_on AS date, category, amount_cents, note
            FROM {_TABLE} WHERE trip_id = ? ORDER BY spent_on DESC, rowid DESC""",
        (task_id,),
    ).fetchall()
    return ExpenseSummary(items=[ExpenseItem(**dict(row)) for row in rows],
                          total_cents=sum(row["amount_cents"] for row in rows))


@router.get("/status/{task_id}/expenses", response_model=ExpenseSummary)
def expenses(task_id: str, request: Request) -> ExpenseSummary:
    _authorize(request, task_id)
    with _connection() as con:
        return _summary(con, task_id)


@router.post("/status/{task_id}/expenses", response_model=ExpenseSummary)
def add_expense(task_id: str, data: ExpenseInput, request: Request) -> ExpenseSummary:
    _authorize(request, task_id)
    with _connection(write=True) as con:
        _ensure_schema(con)
        count = con.execute(f"SELECT count(*) FROM {_TABLE} WHERE trip_id = ?", (task_id,)).fetchone()[0]
        if count >= _MAX_ITEMS:
            raise HTTPException(409, "这份行程的消费记录已达上限。")
        try:
            con.execute(f"INSERT INTO {_TABLE} VALUES (?, ?, ?, ?, ?, ?)",
                        (uuid4().hex, task_id, data.date, data.category, data.amount_cents, data.note))
        except sqlite3.IntegrityError as exc:
            # 授权后若另一个请求删掉行程，由外键拒绝孤立记录。
            if exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:
                raise HTTPException(404, "找不到这份行程。") from None
            raise
        return _summary(con, task_id)


@router.put("/status/{task_id}/expenses/{expense_id}", response_model=ExpenseSummary)
def update_expense(task_id: str, expense_id: str, data: ExpenseInput, request: Request) -> ExpenseSummary:
    _authorize(request, task_id)
    _validate_id(expense_id)
    with _connection(write=True) as con:
        _ensure_schema(con)
        row = con.execute(
            f"UPDATE {_TABLE} SET spent_on=?, category=?, amount_cents=?, note=? WHERE id=? AND trip_id=?",
            (data.date, data.category, data.amount_cents, data.note, expense_id, task_id),
        )
        if not row.rowcount:
            raise HTTPException(404, "找不到这笔消费。")
        return _summary(con, task_id)


@router.delete("/status/{task_id}/expenses/{expense_id}", response_model=ExpenseSummary)
def delete_expense(task_id: str, expense_id: str, request: Request) -> ExpenseSummary:
    _authorize(request, task_id)
    _validate_id(expense_id)
    with _connection(write=True) as con:
        _ensure_schema(con)
        row = con.execute(f"DELETE FROM {_TABLE} WHERE id = ? AND trip_id = ?", (expense_id, task_id))
        if not row.rowcount:
            raise HTTPException(404, "找不到这笔消费。")
        return _summary(con, task_id)
