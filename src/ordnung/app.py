"""The app: one small web server on this computer. Letters are read in the background."""

import asyncio
import mimetypes
import os
import socket
import threading
import webbrowser
from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path
from typing import Annotated

import uvicorn
from fastapi import FastAPI, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel
from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .claude import ClaudeError
from .documents import DocumentError, page_image, to_pdf
from .reader import read
from .reply import write_reply
from .store import NotFound, Store
from .view import LetterRow, LetterView, calendar, letter_rows, letter_view

PORT = 8765
PAGE = Path(__file__).parent / "static"
DATA = Path(os.environ.get("ORDNUNG_DATA", Path.home() / ".ordnung")) / "letters.db"


def _not_in_the_future(day: date) -> date:
    if day > date.today():
        raise ValueError("The letter can't have arrived in the future.")
    return day


class Change(BaseModel):
    """What the reader can change about a letter. A field left out stays as it is."""

    arrived_on: Annotated[date, AfterValidator(_not_in_the_future)] | None = None
    done: list[int] = []


class Wish(BaseModel):
    text: str


class Protect:
    """Only Ordnung's own page may use the app, not another website open in the same browser."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def send_protected(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
                headers["Cache-Control"] = "no-store"  # a deleted letter must not live on in the browser
            await send(message)

        site = Headers(scope=scope).get("sec-fetch-site", "none") if scope["type"] == "http" else "none"
        if site not in ("same-origin", "none"):
            await JSONResponse({"detail": "Only Ordnung's own page can do this."}, 403)(scope, receive, send)
        else:
            await self._app(scope, receive, send_protected)


def create_app(store: Store) -> FastAPI:
    app = FastAPI(title="Ordnung", openapi_url=None)
    readings: dict[int, asyncio.Task[None]] = {}
    app.add_middleware(Protect)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    async def read_letter(id: int) -> None:
        try:
            store.finish(id, await read(store.pdf(id), store.get(id).language))
        except ClaudeError as error:
            store.fail(id, str(error))
        except Exception:
            store.fail(id, "Something went wrong while reading this letter. Please try again.")
            raise

    def start_reading(id: int) -> None:
        if id not in readings:
            store.start(id)
            readings[id] = asyncio.create_task(read_letter(id))
            readings[id].add_done_callback(lambda _: readings.pop(id))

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
    async def add_letter(files: list[UploadFile], language: Annotated[str, Form(max_length=40)] = "English") -> int:
        pdf = await asyncio.to_thread(to_pdf, [await file.read() for file in files])
        id = store.add(pdf, language)
        start_reading(id)
        return id

    @app.get("/api/letters/{id}")
    def show_letter(id: int) -> LetterView:
        return letter_view(store.get(id), store.pdf(id))

    @app.post("/api/letters/{id}/read", status_code=202)
    async def read_again(id: int) -> None:
        start_reading(id)

    @app.patch("/api/letters/{id}")
    async def change_letter(id: int, change: Change) -> LetterView:
        if "arrived_on" in change.model_fields_set:
            store.set_arrival(id, change.arrived_on)
        if "done" in change.model_fields_set:
            store.set_done(id, change.done)
        return show_letter(id)

    @app.delete("/api/letters/{id}", status_code=204)
    async def delete_letter(id: int) -> None:
        if id in readings:
            readings[id].cancel()
        store.delete(id)

    @app.get("/api/letters/{id}/pages/{number}")
    def show_page(id: int, number: int) -> Response:
        return Response(page_image(store.pdf(id), number), media_type="image/jpeg")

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

    if PAGE.is_dir():
        mimetypes.add_type("text/javascript", ".js")  # some Windows programs change this in the registry
        app.mount("/", StaticFiles(directory=PAGE, html=True))
    return app


def main() -> None:
    if not PAGE.is_dir():
        raise SystemExit("Build the page first: npm --prefix web ci, then npm --prefix web run build")
    address = f"http://127.0.0.1:{PORT}"
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", PORT)) == 0:
            print(f"Ordnung already runs at {address}, or another program uses port {PORT}.")
            webbrowser.open(address)
            return
    print(f"Ordnung runs at {address}. Press Ctrl+C to stop it. Your letters are in {DATA}.")
    threading.Timer(1, webbrowser.open, [address]).start()
    app = create_app(Store(DATA))
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning", timeout_graceful_shutdown=1)
