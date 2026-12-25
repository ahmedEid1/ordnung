"""What the page shows. Deadlines are worked out here, every time, from the stored facts and the day of arrival."""

from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel

from .documents import Mark, find, page_count
from .law import Receipt, compute
from .reader import Action, Payment
from .store import Letter


class Todo(BaseModel):
    """An action of the reading, with its deadline worked out."""

    action: Action
    receipt: Receipt | None
    done: bool
    marks: list[Mark] = []  #: where the quote stands in the letter; empty if its text couldn't be found


class PaymentView(Payment):
    iban_ok: bool  #: the check digits fit; if not, a digit was misread or misprinted


class LetterView(BaseModel):
    id: int
    status: str
    error: str | None
    arrived_on: date | None
    pages: int
    sender: str = ""
    title: str = ""
    letter_date: date | None = None
    summary: str = ""
    todos: list[Todo] = []
    payment: PaymentView | None = None
    warnings: list[str] = []
    reply_ideas: list[str] = []
    cost: float = 0


class LetterRow(BaseModel):
    """A letter in the list, with what is to do next."""

    id: int
    status: str
    sender: str
    title: str
    next_step: str | None
    due: date | None


def _todos(letter: Letter) -> list[Todo]:
    if letter.result is None:
        return []
    claims = letter.result.claims
    return [
        Todo(
            action=action,
            receipt=compute(claims[action.deadline], letter.arrived_on) if action.deadline else None,
            done=index in letter.done,
        )
        for index, action in enumerate(letter.result.reading.actions)
    ]


def _due(todo: Todo) -> date | None:
    return todo.receipt.due if todo.receipt else None


def letter_view(letter: Letter, pdf: bytes) -> LetterView:
    view = LetterView(pages=page_count(pdf), **letter.model_dump(exclude={"added_on", "result", "done"}))
    if letter.result is None:
        return view
    todos = [todo.model_copy(update={"marks": find(pdf, todo.action.quote)}) for todo in _todos(letter)]
    reading, payment = letter.result.reading, letter.result.reading.payment
    checked = payment and PaymentView(**dict(payment), iban_ok=_iban_ok(payment.iban or ""))
    return view.model_copy(update={**dict(reading), "todos": todos, "payment": checked, "cost": letter.result.cost})


def _iban_ok(iban: str) -> bool:
    """The check of ISO 13616: the first four characters go last, letters become numbers, and 1 is left over."""
    code = "".join(iban.split()).upper()
    return code.isalnum() and code.isascii() and int("".join(str(int(c, 36)) for c in code[4:] + code[:4])) % 97 == 1


def letter_rows(letters: list[Letter]) -> list[LetterRow]:
    """The letters in the order of their next deadline; those without one come last, the newest first."""
    rows = []
    for letter in letters:
        reading = letter.result.reading if letter.result else None
        open_todos = [todo for todo in _todos(letter) if not todo.done]
        following = min(open_todos, key=lambda todo: _due(todo) or date.max, default=None)
        rows.append(
            LetterRow(
                id=letter.id,
                status=letter.status,
                sender=reading.sender if reading else "",
                title=reading.title if reading else "",
                next_step=following.action.title if following else None,
                due=_due(following) if following else None,
            )
        )
    return sorted(rows, key=lambda row: (row.due or date.max, -row.id))


def calendar(letters: list[Letter]) -> str:
    """Every open deadline as an iCalendar file (RFC 5545), with a reminder a week and a day before."""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Ordnung//EN"]
    for letter in letters:
        for number, todo in enumerate(_todos(letter)):
            due = _due(todo)
            if letter.result is None or due is None or todo.done:
                continue
            title = _escaped(f"{todo.action.title} ({letter.result.reading.sender})")
            lines += [
                "BEGIN:VEVENT",
                f"UID:{letter.added_on}-{letter.id}-{number}@ordnung",
                f"DTSTAMP:{datetime.now(UTC):%Y%m%dT%H%M%SZ}",
                f"DTSTART;VALUE=DATE:{due:%Y%m%d}",
                f"DTEND;VALUE=DATE:{due + timedelta(days=1):%Y%m%d}",
                f"SUMMARY:{title}",
                f"DESCRIPTION:{_escaped(todo.action.detail)}",
            ]
            for days in (7, 1):
                lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{title}", f"TRIGGER:-P{days}D", "END:VALARM"]
            lines.append("END:VEVENT")
    return "\r\n".join([*map(_folded, lines), "END:VCALENDAR", ""])


def _escaped(text: str) -> str:
    for char in "\\;,":
        text = text.replace(char, "\\" + char)
    return " ".join(text.split())


def _folded(line: str) -> str:
    """A line has at most 75 bytes, a character up to four. It goes on after a line break and a space."""
    width = 74 if line.isascii() else 18
    return "\r\n ".join(line[start : start + width] for start in range(0, len(line), width))
