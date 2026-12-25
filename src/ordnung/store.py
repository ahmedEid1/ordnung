"""The letters, in one SQLite file: one table, one row for each letter."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from .reader import Result

_SCHEMA = """
CREATE TABLE IF NOT EXISTS letters (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    added_on   TEXT NOT NULL DEFAULT CURRENT_DATE,
    pdf        BLOB NOT NULL,
    language   TEXT NOT NULL,
    arrived_on TEXT,
    status     TEXT NOT NULL DEFAULT 'reading',
    error      TEXT,
    result     TEXT,
    done       TEXT NOT NULL DEFAULT '[]'
) STRICT
"""


class Letter(BaseModel):
    id: int
    added_on: date
    language: str
    arrived_on: date | None
    status: Literal["reading", "read", "failed"]
    error: str | None
    result: Result | None
    done: list[int]  #: the actions ticked off, by their place in the reading


class NotFound(LookupError):
    pass


class Store:
    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)  # for this account only
        with self._open() as db:
            db.execute(_SCHEMA)
            # A letter that was being read when the app stopped can be read again.
            db.execute(
                "UPDATE letters SET status = 'failed', error = 'Reading was interrupted.' WHERE status = 'reading'"
            )

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self._path)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA secure_delete = ON")  # a deleted letter is overwritten, not only forgotten
            with db:  # commits, or rolls back on an error
                yield db
        finally:
            db.close()

    def add(self, pdf: bytes, language: str) -> int:
        with self._open() as db:
            sql = "INSERT INTO letters (pdf, language) VALUES (?, ?) RETURNING id"
            return int(db.execute(sql, (pdf, language)).fetchone()["id"])

    def all(self) -> list[Letter]:
        with self._open() as db:
            return [_letter(row) for row in db.execute(_SELECT)]

    def get(self, id: int) -> Letter:
        return _letter(self._row(_SELECT + " WHERE id = ?", id))

    def pdf(self, id: int) -> bytes:
        return bytes(self._row("SELECT pdf FROM letters WHERE id = ?", id)["pdf"])

    def start(self, id: int) -> None:
        self._change("UPDATE letters SET status = 'reading', error = NULL WHERE id = ?", id)

    def finish(self, id: int, result: Result) -> None:
        self._change(
            "UPDATE letters SET status = 'read', result = ?, done = '[]' WHERE id = ?", result.model_dump_json(), id
        )

    def fail(self, id: int, error: str) -> None:
        self._change("UPDATE letters SET status = 'failed', error = ? WHERE id = ?", error, id)

    def set_arrival(self, id: int, arrived_on: date | None) -> None:
        self._change("UPDATE letters SET arrived_on = ? WHERE id = ?", arrived_on and arrived_on.isoformat(), id)

    def set_done(self, id: int, done: list[int]) -> None:
        self._change("UPDATE letters SET done = ? WHERE id = ?", json.dumps(done), id)

    def delete(self, id: int) -> None:
        self._change("DELETE FROM letters WHERE id = ?", id)

    def _row(self, sql: str, id: int) -> sqlite3.Row:
        with self._open() as db:
            row: sqlite3.Row | None = db.execute(sql, (id,)).fetchone()
        if row is None:
            raise NotFound(id)
        return row

    def _change(self, sql: str, *values: object) -> None:
        with self._open() as db:
            if not db.execute(sql, values).rowcount:
                raise NotFound(values[-1])


_SELECT = "SELECT id, added_on, language, arrived_on, status, error, result, done FROM letters"


def _letter(row: sqlite3.Row) -> Letter:
    values = dict(row)
    for column in ("result", "done"):
        values[column] = values[column] and json.loads(values[column])
    try:
        return Letter.model_validate(values, extra="ignore")
    except ValidationError:  # read by an older version, which stored other facts
        values["result"] = None
        if values["status"] == "read":
            error = "Ordnung has changed since this letter was read. Please read it again."
            values |= {"status": "failed", "error": error}
        return Letter.model_validate(values)
