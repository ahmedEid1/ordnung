"""The app: one small web server on this computer. Reading a letter runs in the background; the page can watch it."""

import asyncio
import os
import threading
import webbrowser
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import date
from importlib.resources import files
from pathlib import Path
from typing import Annotated

import uvicorn
from fastapi import FastAPI, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .claude import ClaudeError
from .documents import DocumentError, page_image, to_pdf
from .law import Receipt
from .reader import read
from .reply import write_reply
from .store import NotFound, Store
from .view import LetterRow, LetterView, calendar, letter_rows, letter_view

PORT = 8765
DATA = Path(os.environ.get("ORDNUNG_DATA", Path.home() / ".ordnung")) / "letters.db"


def _not_in_the_future(day: date) -> date:
    if day > date.today():
        raise ValueError("The letter can't have arrived in the future.")
    return day


Arrival = Annotated[date, AfterValidator(_not_in_the_future)]


class Change(BaseModel):
    """What the reader can change about a letter. A field left out stays as it is."""

    arrived_on: Arrival | None = None
    done: list[int] = []


class Wish(BaseModel):
    text: str


class Readings:
    """The letters being read right now, and the deadlines found so far, for every page that watches."""

    def __init__(self, store: Store) -> None:
        self._store = store
        self._tasks: dict[int, asyncio.Task[None]] = {}
        self._found: dict[int, list[Receipt]] = {}
        self._news = asyncio.Condition()

    def start(self, id: int) -> None:
        if id not in self._tasks:
            self._store.start(id)
            self._found[id] = []
            self._tasks[id] = asyncio.create_task(self._read(id))

    def stop(self, id: int) -> None:
        if task := self._tasks.get(id):
            task.cancel()

    async def _read(self, id: int) -> None:
        async def found(receipt: Receipt) -> None:
            async with self._news:
                self._found[id].append(receipt)
                self._news.notify_all()

        try:
            letter = self._store.get(id)
            pdf = self._store.pdf(id)
            result = await read(pdf, language=letter.language, arrived_on=letter.arrived_on, on_deadline=found)
            self._store.finish(id, result)
        except ClaudeError as error:
            self._store.fail(id, str(error))
        except Exception:
            self._store.fail(id, "Something went wrong while reading this letter. Please try again.")
            raise
        finally:
            async with self._news:
                del self._tasks[id], self._found[id]
                self._news.notify_all()

    async def follow(self, id: int) -> AsyncIterator[Receipt]:
        """Each deadline as it is found, until the letter is read."""
        sent = 0
        while True:
            async with self._news:
                while id in self._tasks and len(self._found[id]) == sent:
                    await self._news.wait()
                new = self._found.get(id, [])[sent:]
            if not new:
                return
            for receipt in new:
                yield receipt
            sent += len(new)


def create_app(store: Store) -> FastAPI:
    app = FastAPI(title="Ordnung", openapi_url=None)
    readings = Readings(store)

    # Only this computer's own page may talk to the app, not another website open in the same browser.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def protect(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if request.headers.get("sec-fetch-site", "none") not in ("same-origin", "none"):
            return JSONResponse({"detail": "Only Ordnung's own page can do this."}, 403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        return response

    @app.exception_handler(NotFound)
    async def not_found(_: Request, __: Exception) -> Response:
        return JSONResponse({"detail": "This letter isn't here any more."}, 404)

    @app.exception_handler(DocumentError)
    async def bad_document(_: Request, error: Exception) -> Response:
        return JSONResponse({"detail": str(error)}, 422)

    @app.get("/api/letters")
    def list_letters() -> list[LetterRow]:
        return letter_rows(store.all())

    @app.post("/api/letters", status_code=201)
    async def add_letter(
        files: list[UploadFile],
        language: Annotated[str, Form(max_length=40)] = "English",
        arrived_on: Annotated[Arrival | None, Form()] = None,
    ) -> int:
        pdf = await asyncio.to_thread(to_pdf, [await file.read() for file in files])
        id = store.add(pdf, language, arrived_on)
        readings.start(id)
        return id

    @app.get("/api/letters/{id}")
    def show_letter(id: int) -> LetterView:
        return letter_view(store.get(id), store.pdf(id))

    @app.get("/api/letters/{id}/progress")
    async def follow_reading(id: int) -> StreamingResponse:
        async def events() -> AsyncIterator[str]:
            async for receipt in readings.follow(id):
                yield f"event: deadline\ndata: {receipt.model_dump_json()}\n\n"
            yield "event: done\ndata:\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    @app.post("/api/letters/{id}/read", status_code=202)
    async def read_again(id: int) -> None:
        readings.start(id)

    @app.patch("/api/letters/{id}")
    def change_letter(id: int, change: Change) -> LetterView:
        if "arrived_on" in change.model_fields_set:
            store.set_arrival(id, change.arrived_on)
        if "done" in change.model_fields_set:
            store.set_done(id, change.done)
        return show_letter(id)

    @app.delete("/api/letters/{id}", status_code=204)
    async def delete_letter(id: int) -> None:
        readings.stop(id)
        store.delete(id)

    @app.get("/api/letters/{id}/pages/{number}")
    def show_page(id: int, number: int) -> Response:
        page = page_image(store.pdf(id), number)
        return Response(page, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})

    @app.post("/api/letters/{id}/reply")
    async def reply(id: int, wish: Wish) -> StreamingResponse:
        letter = store.get(id)
        if letter.result is None:
            raise HTTPException(409, "Read the letter first.")
        text = write_reply(store.pdf(id), letter.result.reading, wish.text, letter.language)
        try:
            start = await anext(text)  # waits for the first words, so that an error still gets its own status
        except ClaudeError as error:
            raise HTTPException(502, str(error)) from error

        async def words() -> AsyncIterator[str]:
            yield start
            async for more in text:
                yield more

        return StreamingResponse(words(), media_type="text/plain")

    @app.get("/api/calendar.ics")
    def download_calendar() -> Response:
        return Response(calendar(store.all()), media_type="text/calendar")

    page = Path(str(files("ordnung"))) / "static"
    if page.is_dir():
        app.mount("/", StaticFiles(directory=page, html=True))
    return app


def main() -> None:
    address = f"http://127.0.0.1:{PORT}"
    print(f"Ordnung runs at {address}. Press Ctrl+C to stop it. Your letters are in {DATA}.")
    threading.Timer(1, webbrowser.open, [address]).start()
    uvicorn.run(create_app(Store(DATA)), host="127.0.0.1", port=PORT, log_level="warning")
