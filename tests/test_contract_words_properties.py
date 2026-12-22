"""No clause about a year's end moves a contract's last day later without a word: sentences put together from parts of
this file's own, most of them in no list of :mod:`ordnung.contract_words`, on random contracts and days."""

from __future__ import annotations

import calendar
import random
from collections.abc import Iterator
from datetime import date, timedelta
from itertools import count
from typing import Any, NamedTuple

from ordnung.models import Contract, ContractComputation, Evidence
from ordnung.rules import RuleContext, compute_contract
from ordnung.rules.explain import fmt_date
from ordnung.rules.periods import add_period, latest_receipt_for

Day = tuple[int, int]  # month, day

SILVESTER: Day = (12, 31)
QUARTERS: tuple[Day, ...] = ((3, 31), (6, 30), (9, 30), SILVESTER)
MONTHS = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
PERIODS = [
    (4, "weeks", "vier Wochen", "vier Wochen"),
    (6, "weeks", "sechs Wochen", "sechs Wochen"),
    (1, "months", "einen Monat", "einem Monat"),
    (2, "months", "zwei Monate", "zwei Monaten"),
    (3, "months", "drei Monate", "drei Monaten"),
]
#: Sentences that say it plainly, and the days the contract can end on: these decide.
PLAIN: list[tuple[str, tuple[Day, ...] | None]] = [
    ("Der Austritt ist mit einer Frist von {dative} zum Jahresende möglich.", (SILVESTER,)),
    (
        "Der Austritt ist nur zum Ende eines Kalenderjahres zulässig. Die Frist beträgt {period}.",
        (SILVESTER,),
    ),
    ("Mitglieder können mit {dative} Frist zum 31.12. kündigen.", (SILVESTER,)),
    ("Die Kündigungsfrist beträgt {period} zum Quartalsende.", QUARTERS),
    (
        "Die Mitgliedschaft ist mit {dative} Frist zum Ende des Geschäftsjahres kündbar. Das Geschäftsjahr endet am {day}.",
        None,
    ),
    (
        "Der Austritt ist zum Ende des Vereinsjahres möglich. Das Vereinsjahr endet jeweils am {day}. Frist: {period}.",
        None,
    ),
]
#: What a club's rules may say about leaving, with a place for the time …
LEAVING = [
    "Austreten können Mitglieder {when}.",
    "Der Austritt wird {when} wirksam.",
    "Eine Kündigung wirkt {when}.",
    "Der Austritt steht jedem frei. Er ist nur {when} zulässig.",
    "Der Austritt steht jedem frei. Er wird {when} wirksam, bis dahin ist der Beitrag zu zahlen.",
    "Wer den Verein verlassen möchte, kann das {when} tun.",
    "Die Mitgliedschaft endet nach einer Kündigung {when}.",
    "Die Kündigung muss {when} beim Vorstand liegen.",
    "Abmeldungen nehmen wir {when} entgegen.",
    "Der Austritt ist {when} zu erklären.",
    "Kündigungen {when} sind schriftlich einzureichen.",
    "Mit Wirkung {when} kann jedes Mitglied den Austritt erklären.",
    "Der Beitrag ist weiter zu zahlen, wenn der Austritt nicht {when} erklärt wird.",
    "Ein Ausscheiden ist, außer bei Umzug, {when} vorgesehen.",
    "Der Austritt ist mit {dative} Frist zum Quartalsende möglich. Er muss {when} vorliegen.",
    "Der Austritt ist mit {dative} Frist zum Quartalsende möglich. Das Schreiben muss {when} bei uns sein.",
    # … three that say it plainly where the time does and nothing else is said about the year
    "Der Austritt ist {when} möglich.",
    "Der Austritt ist mit {dative} Frist {when} zu erklären.",
    "Kündbar ist die Mitgliedschaft mit einer Frist von {dative} {when}.",
]
PLAIN_LEAVING = LEAVING[-3:]
PLAIN_WHEN = ("zum {day}", "jeweils zum {day}", "zum {day} oder {day}", "zum Jahresende", "zum Quartalsende")
#: … the time, with a place for a day, and the days it names itself …
GESCHAEFTSJAHR = "zum Ende des Geschäftsjahres"
WHEN: list[tuple[str, tuple[Day, ...]]] = [
    (GESCHAEFTSJAHR, ()),
    ("zum Ende des Geschäftsjahres ({day})", ()),
    ("zum Schluss des Vereinsjahres, also zum {day},", ()),
    ("zum Ende der Saison ({day})", ()),
    ("zum Ablauf des Sportjahres am {day}", ()),
    ("zum {day}", ()),
    ("jeweils zum {day}", ()),
    ("bis zum {day}", ()),
    ("spätestens am {day}", ()),
    ("vor dem {day}", ()),
    ("bis Ende {month}", ()),
    ("im {month}", ()),
    ("bis zum {day} für das Folgejahr", ()),
    ("zum {day} oder {day}", ()),
    ("zum Jahresende", (SILVESTER,)),
    ("bis zum Jahresende", (SILVESTER,)),
    ("zum Ende des Kalenderjahres (Eingang bis {day})", (SILVESTER,)),
    ("zum Quartalsende", QUARTERS),
    ("nur einmal im Jahr, und zwar zum {day},", ()),
    ("zum {day} / {day}", ()),
    ("zum Jahresultimo", (SILVESTER,)),
    ("zur Jahreswende", (SILVESTER,)),
    ("zum Ende d. Kj.", (SILVESTER,)),
    ("zum Ende jeder Jahreshälfte", ((6, 30), SILVESTER)),
]
#: … what they may say about the year, and what has nothing to do with leaving.
ITS_YEAR = "Das Geschäftsjahr endet am {day}."
YEAR = [
    "",
    "",
    ITS_YEAR,
    "Das Vereinsjahr schließt mit dem {day}.",
    "Geschäftsjahr ist nicht das Kalenderjahr; es endet am {day}.",
    "Unser Sportjahr geht bis zum {day}.",
]
ELSE = [
    "",
    "",
    "Der Beitrag ist zum 15.02. fällig.",
    "Der Jahresbeitrag beträgt 60 Euro.",
    "Im Dezember erscheint unser Jahresrückblick.",
    "Das Training entfällt vom 23. Dezember bis 6. Januar.",
]


class Case(NamedTuple):
    contract: Contract
    today: date
    notice: tuple[int, Any]
    days: tuple[Day, ...]
    plain: bool

    def plan(self) -> ContractComputation:
        return compute_contract(self.contract.terms(), RuleContext(today=self.today))

    def first_end(self) -> date | None:
        """When the first term ends."""
        months, start = self.contract.initial_term_months, self.contract.start_date
        if months is None or start is None:
            return None
        return add_period(date.fromisoformat(start), months, "months", mode="day_start")[0]

    def candidates(self) -> list[date]:
        """The last day of notice still ahead by each way to read the days: as the contract's end or — where no plain
        sentence decides — as the last day to give notice by, and by the calendar year and the contract's own term."""
        first_end, found = self.first_end(), []
        earliest = max(self.today, first_end or self.today)
        for month, day in self.days if self.plain else {SILVESTER, *self.days}:
            ends = (_on(year, month, day) for year in count(self.today.year))
            found.append(self._first((end, self._by(end)) for end in ends if end >= earliest))
            if not self.plain and (month, day) in self.days:
                until = (_on(year, month, day) for year in count(self.today.year))
                found.append(self._first((by, by) for by in until if self._leaves(by) >= earliest))
        if first_end is not None and not self.plain:
            found.append(self._first((end, self._by(end)) for end in _every_year_from(first_end)))
        return found

    def _by(self, end: date) -> date:
        return latest_receipt_for(end, *self.notice)

    def _leaves(self, by: date) -> date:
        return next(end for year in count(by.year) if self._by(end := date(year, 12, 31)) >= by)

    def _first(self, ways: Iterator[tuple[date, date]]) -> date:
        return next(by for _, by in ways if by >= self.today)


def _on(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _every_year_from(end: date) -> Iterator[date]:
    while True:
        yield end
        end = add_period(end + timedelta(days=1), 12, "months", mode="day_start")[0]


def _a_day(pick: random.Random) -> tuple[Day, str]:
    month = pick.randint(1, 12)
    day = pick.choice([calendar.monthrange(2027, month)[1]] * 3 + [15, 1])
    name = MONTHS[month - 1]
    short = name if len(name) < 5 else f"{name[:3]}."
    return (month, day), pick.choice(
        [f"{day}.{month:02d}.", f"{day}.{month}.", f"{day}. {name}", f"{day}. {short}", f"{day}/{month:02d}"]
    )


def _filled(pick: random.Random, text: str, **words: str) -> tuple[str, list[Day]]:
    """``text`` with a day of its own in each place for one, and those days."""
    named = []
    while "{day}" in text:
        day, written = _a_day(pick)
        text = text.replace("{day}", written, 1)
        named.append(day)
    if "{month}" in text:
        month = pick.randint(1, 12)
        text = text.replace("{month}", MONTHS[month - 1])
        named.append((month, calendar.monthrange(2028, month)[1]))  # 29 February in a leap year
    return text.format(**words), named


def cases(seed: int, number: int) -> Iterator[Case]:
    pick = random.Random(seed)
    for n in range(number):
        amount, unit, period, dative = pick.choice(PERIODS)
        plain = pick.random() < 0.25
        days: list[Day] = []
        if plain:
            text, said = pick.choice(PLAIN)
            text, own = _filled(pick, text, period=period, dative=dative)
            days += said if said is not None else own
            if said is None and own[0][1] in (1, 15):
                continue  # no year of whole months: not plain
            quotes = [text]
        else:
            when, said = pick.choice(WHEN)
            leaving, year = pick.choice(LEAVING), pick.choice(YEAR)
            text, own = _filled(pick, leaving.replace("{when}", when), dative=dative)
            dated = year == ITS_YEAR
            year, its = _filled(pick, year)
            plain = leaving in PLAIN_LEAVING and (
                (when in PLAIN_WHEN and (not year or (dated and its == [SILVESTER])))
                or (when == GESCHAEFTSJAHR and dated)
            )
            days += [*said, *own, *its, *(QUARTERS if "Quartalsende" in leaving else ())]
            quotes = [text, year, f"Die Kündigungsfrist beträgt {period}."]
            pick.shuffle(quotes)
        quotes = [quote for quote in (*quotes, pick.choice(ELSE)) if quote]
        if pick.random() < 0.5:
            quotes = [" ".join(quotes)]
        kind = pick.choice(
            [
                {"name": "Mitgliedschaft Turnverein Musterstadt e. V.", "category": "membership"},
                {"name": "Mitgliedschaft Turnverein Musterstadt e. V.", "category": "membership"},
                {"name": "Wartungsvertrag", "category": "other", "is_consumer": False},
                {"name": "Fitnessvertrag", "category": "gym", "concluded_date": "2019-01-02"},
                {"name": "Kfz-Versicherung", "category": "insurance"},
            ]
        )
        start = date(pick.randint(2019, 2021), pick.randint(1, 12), pick.choice([1, 1, 1, 15]))
        term = pick.choice([12, 12, 24, None])
        contract = {
            "id": f"con_{n}",
            "evidence": [Evidence(doc_id="doc_x", quote=quote, grounding="verified") for quote in quotes],
            "start_date": start.isoformat(),
            "initial_term_months": term,
            "renewal_term_months": term and 12,
            "notice_value": amount,
            "notice_unit": unit,
            "notice_basis": pick.choice([None, None, "end_of_term", "any_time"]),
            "created_at": "2026-09-01T00:00:00Z",
            "updated_at": "2026-09-01T00:00:00Z",
            **kind,
        }
        today = date(2026, 1, 1) + timedelta(days=pick.randrange(730))
        yield Case(Contract.model_validate(contract), today, (amount, unit), tuple(days), plain)


def silently_late(case: Case) -> str | None:
    """What a person would miss: a last day after the earliest one the words may mean, or none at all, where the plan
    isn't unsure or doesn't name that day."""
    plan, earliest = case.plan(), min(case.candidates())
    if plan.cancel_by is not None and date.fromisoformat(plan.cancel_by) <= earliest:
        return None
    if plan.confidence == "low" and any(fmt_date(earliest) in warning for warning in plan.warnings):
        return None
    said = " | ".join(evidence.quote for evidence in case.contract.evidence)
    return f"{case.today}: {plan.cancel_by} ({plan.confidence}) instead of {earliest}: {said}"


def test_no_clause_moves_the_last_day_later_without_a_word() -> None:
    late = [said for case in cases(20261222, 1500) if (said := silently_late(case))]
    assert not late, f"{len(late)} late, first ones:\n" + "\n".join(late[:10])


def test_a_day_the_words_leave_open_is_never_shown_as_sure() -> None:
    """Medium or high only where a plain sentence decides — or where every reading gives the same day."""
    for case in cases(7, 400):
        plan = case.plan()
        if not case.plain and len(set(case.candidates())) > 1:
            assert plan.confidence == "low", [evidence.quote for evidence in case.contract.evidence]
