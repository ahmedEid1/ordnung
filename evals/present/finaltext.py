"""The final run's parts of docs/evals.md and the report page (standard library only), from ``presentation.json``'s
``final`` alone.

Each part is either a registered sentence (``final.sentences``, coded by :mod:`evals.present.final`'s rules), a view
template (``final.views``, :mod:`evals.present.views`) filled with values, a condition's name, an id or a code, or a
number; nothing here is worded in code. With a final run:

* the report's header names the final analysis, and the evaluation card says how the final run was pre-registered, read
  and analysed;
* section 1 is the pre-registration's README paragraph with the final run's chart, a table of each condition over the reads,
  and the verdict table: each pre-registered comparison with its numbers, its role and the code of the registered
  sentence that says it (a decision is said by its registered sentence alone, never by the analysis's own code);
* section 6.1 is every registered page sentence, in its order, between :data:`evals.present.final.PAGE_BEGIN` and
  :data:`~evals.present.final.PAGE_END`, then each read's numbers, how steady the dates are (two reads or more), the
  reads not recorded with the deviations that say why, the sensitivity analyses beside the primary (the scored answers
  each changes and the deadlines it applies to, each under its own words), and the new kinds;
* section 7 is the final run's statistics: the forest of the comparisons with its table, the non-inferiority bound and
  the stability test; the earlier held-out splits' statistics follow under their own heading, not pre-registered;
* section 3 says which of its rows are the final run's and which the earlier held-out splits'; section 11 opens with the
  final run's failures by id, every late or missed date first; section 14 says the limitations a final run leaves (the
  run-to-run noise only when two reads or more measured it); sections 16 and 17 list every deviation as recorded and
  where every number comes from;
* the sections that show only the earlier held-out splits carry a note that they are as recorded, not pre-registered;
* the words on how the final run was read (the card, the timeline, the page's lede) carry the count of deviations
  recorded at the time;
* the report page's tiles are the final run's mean accuracy for Ordnung and for the model alone and their late or
  missed dates over the reads, its lede, description and timeline caption are the final run's, and its footer names
  the hash of ``presentation.json`` (:func:`presentation_sha256`), the one section 17 lists.

:mod:`evals.present.text` and :mod:`evals.present.site` call these only when ``doc["final"]`` is set.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any

from evals.present import PAGES_URL, charts, final, finalcharts, fmt, palette, views
from evals.present.final import PAGE_BEGIN, PAGE_END
from evals.present.finalcharts import NONE, WHERE, code, p_said, pair_key, points, shown
from evals.present.text import Block, Chart, Marker, Paragraph, Section, Subheading, Table, slug

#: The evaluation card's rows with a final run, in order: the ones every card has (``text``'s) and the final run's.
CARD = (
    "task",
    "model",
    "data",
    "primary",
    "safety",
    "protocol",
    "prereg",
    "reads",
    "intervals",
    "replay",
    "sources",
    "newest",
)
#: A condition's latency per letter as section 12 shows it, the analysis's ``latency_ms`` keys
#: (``finalrun.LATENCY_FIELDS``; the page imports nothing of the analysis side, so they are named here too).
LATENCY_FIELDS = ("p50", "p95", "mean")
#: The anchors the final run's parts link to (the report's sections 3, 6, 7 and 16) and the final run's subsection.
DATA_ANCHOR, RESULTS_ANCHOR, STATISTICS_ANCHOR = "#3-data-and-labels", "#6-results", "#7-statistics"
DEVIATIONS_ANCHOR = "#16-deviations"
FINAL_SUBSECTION = "6.1"
#: The sections a final run adds after section 15, by number.
DEVIATIONS_SECTION, PROVENANCE_SECTION = 16, 17
#: The comparisons the verdict table shows, by the registered slot that says each: its family (or the agent's
#: non-inferiority bound) and its baseline, in the registered order of the slots.
VERDICTS = {
    "head": ("F1_accuracy", "llm_only"),
    "rules_text": ("F1_accuracy", "llm_rules_text"),
    "agent": ("noninferiority", final.AGENT),
    "f2.llm_only": ("F2_harm", "llm_only"),
    "f2.llm_rules_text": ("F2_harm", "llm_rules_text"),
    "f2.llm_rules_tool": ("F2_harm", final.AGENT),
    "stability": ("F3_stability", "llm_only"),
}
#: The analysis's decision on stability (against the model alone).
STABILITY = "more_stable_than_llm_only"
#: The codes of a slot's sentences that say no decision (the head's opening and its count of deviations).
_NOT_DECISIONS = ("intro", "deviations")
#: Where the report's provenance shows ``presentation.json``.
PRESENTATION = "evals/present/presentation.json"
#: The final analysis's inputs that are the final run's reads (the earlier splits pooled with them are not).
FINAL_INPUTS = ("primary", "secondary", "left_out")


def _final(doc: Mapping[str, Any]) -> Mapping[str, Any]:
    shown: Mapping[str, Any] = doc["final"]
    return shown


def view(doc: Mapping[str, Any], key: str, **values: object) -> views.Filled:
    """The view template ``key`` of ``doc``'s final run, filled."""
    return views.fill(_final(doc)["views"], key, **values)


def lede(doc: Mapping[str, Any]) -> str:
    """The report's header with a final run: it names the final analysis as the headline."""
    return view(doc, "report.lede", source=_final(doc)["source"]["file"], pages=PAGES_URL)


def card_rows(doc: Mapping[str, Any], common: Mapping[str, Sequence[str]]) -> list[list[str]]:
    """The evaluation card of the final run: ``common`` (the rows every card has) and the final run's own."""
    shown = _final(doc)
    reads = [row for row in shown["inputs"] if row["role"] in FINAL_INPUTS]
    registered = shown["prereg"]["registered"]
    if reads:
        # the newest by its day, then by when its file was written (reads of one day), then the later input
        newest = max(
            enumerate(reads),
            key=lambda pair: (str(pair[1]["date"]), str(pair[1].get("generated_at") or ""), pair[0]),
        )[1]
        sources = view(
            doc,
            "card.sources",
            source=shown["source"]["file"],
            inputs=fmt.join([f"`{row['file']}`" for row in reads]),
        )
        recorded = view(
            doc, "card.newest", split=newest["split"], date=newest["date"], commit=newest["commit"]
        )
    else:
        sources = view(doc, "card.sources.alone", source=shown["source"]["file"])
        recorded = view(doc, "card.newest.alone", date=shown["date"])
    own = {
        "data": view(
            doc,
            "card.data",
            letters=shown["letters"],
            split=shown["split"],
            items=shown["items"],
            clusters=shown["clusters"],
        ),
        "protocol": view(
            doc,
            "card.protocol",
            count=deviation_count(doc),
            deviations=DEVIATIONS_ANCHOR,
            anchor=DATA_ANCHOR,
        ),
        "prereg": view(
            doc,
            "card.prereg",
            file=shown["prereg"]["file"],
            hash=shown["prereg"]["sha256"][:12],
            freeze=str(registered["freeze_sha"])[:12],
            pr=registered["freeze_pr"],
        ),
        "reads": view(doc, "card.reads", used=len(shown["reads_used"]), registered=shown["reads_registered"]),
        "intervals": view(doc, "card.intervals", anchor=STATISTICS_ANCHOR),
        "sources": sources,
        "newest": recorded,
    }
    return [
        list(common[key]) if key in common else [view(doc, f"card.{key}.label"), own[key]] for key in CARD
    ]


def deviation_count(doc: Mapping[str, Any]) -> int:
    """How many deviations from the pre-registration were recorded at the time (the deviations file's entries)."""
    return len(_final(doc)["deviations"])


def summary(doc: Mapping[str, Any]) -> list[Block]:
    """Section 1 with a final run: the pre-registration's README paragraph (its sentences, laid out as the registered
    ``readme_layout`` lays out the paragraph) and the final run's chart."""
    shown = _final(doc)
    paragraph = shown["layout"]["readme_layout"]["paragraph"]
    said = shown["sentences"]["readme"]
    texts = [sentence["text"] for slot in paragraph for sentence in said if sentence["slot"] == slot]
    return [Paragraph(" ".join(texts)), Chart("final"), _conditions(doc), _verdicts(doc)]


def _conditions(doc: Mapping[str, Any]) -> Table:
    """Each condition over the final run's reads: the mean of the exact dates right with its interval, each read's,
    the late or missed dates over the reads and the dates right in every read."""
    shown_ = _final(doc)
    rows = []
    for condition in doc["order"]:
        summary = shown_["conditions"][condition]
        mean, harmful = summary["mean_accuracy"], summary["harmful_per_read"]
        rows.append(
            [
                palette.LABELS[condition],
                f"{fmt.pct(mean['value'])} [{fmt.ci(mean['ci'])}]",
                " · ".join(fmt.kn(rate) for rate in summary["exact_per_read"]),
                f"{sum(int(rate['k']) for rate in harmful)}/{sum(int(rate['n']) for rate in harmful)}",
                fmt.kn(summary["pass_all"]),
            ]
        )
    header = [
        view(doc, "summary.col.condition"),
        view(doc, "summary.col.mean", level=_level(doc)),
        view(doc, "summary.col.reads"),
        view(doc, "summary.col.harm"),
        view(doc, "summary.col.all"),
    ]
    return Table(header, rows, view(doc, "summary.caption"))


def _level(doc: Mapping[str, Any]) -> str:
    return final._formatted(_final(doc)["settings"]["level"], "percent_number", WHERE)


def _margin(doc: Mapping[str, Any]) -> str:
    return final._formatted(_final(doc)["settings"]["noninferiority_margin"], "percent_number", WHERE)


def _bound(doc: Mapping[str, Any], low: float, high: float) -> str:
    """An interval in points, ``[lo, hi]``, or the view template that says no deadline differs (never 0 to 0)."""
    if low == 0 and high == 0:
        return view(doc, "interval.none")
    return f"[{points(low)}, {points(high)}]"


def _sentence_code(doc: Mapping[str, Any], slot: str) -> str:
    """The code of the registered sentence that says a slot's decision."""
    codes = [
        sentence["code"]
        for sentence in _final(doc)["sentences"]["page"]
        if sentence["slot"] == slot and sentence["code"].split(".")[1] not in _NOT_DECISIONS
    ]
    return f"`{codes[0]}`"


def _verdicts(doc: Mapping[str, Any]) -> Table:
    """The verdict table: each pre-registered comparison, in the registered order of its slot, with what it compares
    and how it is tested (view templates), its numbers, its role and the registered sentence that says its decision
    (the analysis's own decision code is never shown: ``level_within_noise`` or ``no_clear_difference`` beside an
    interval that excludes 0 would contradict the registered rules)."""
    shown_ = _final(doc)
    order = list(dict.fromkeys(sentence["slot"] for sentence in shown_["sentences"]["page"]))
    rows = [_verdict(doc, slot, *VERDICTS[slot]) for slot in order if slot in VERDICTS]
    header = [
        view(doc, f"verdict.col.{name}") for name in ("comparison", "test", "result", "role", "sentence")
    ]
    return Table(header, rows, view(doc, "verdict.caption"))


def _verdict(doc: Mapping[str, Any], slot: str, family: str, baseline: str) -> list[str]:
    shown_ = _final(doc)
    label = palette.LABELS[baseline]
    sentence = _sentence_code(doc, slot)
    roles = shown_["decision_roles"]
    if family == "noninferiority":
        bound = shown_["noninferiority"][pair_key(baseline)]
        key = finalcharts.DECISIONS[("F1_accuracy", baseline)]
        comparison = view(doc, "verdict.comparison.noninferiority", baseline=label, margin=_margin(doc))
        test = view(doc, "verdict.test.noninferiority", level=_level(doc))
        result: str = view(
            doc,
            "verdict.result.noninferiority",
            d=points(shown_["families"]["F1_accuracy"][pair_key(baseline)]["diff"]),
            level=_level(doc),
            bound=_bound(doc, bound["lo"], bound["hi"]),
            margin=_margin(doc),
        )
    elif family == "F3_stability":
        key = STABILITY
        rows = shown_["families"]["F3_stability"]
        comparison = view(doc, "verdict.comparison.stability", baseline=label)
        test = view(doc, "verdict.test.mcnemar")
        if rows is None:
            result = view(doc, "verdict.result.not_run")
        else:
            row = rows[pair_key(baseline)]
            result = view(doc, "verdict.result.stability", b=row["b"], c=row["c"], p=p_said(row["holm"]))
    else:
        row = shown_["families"][family][pair_key(baseline)]
        part = "accuracy" if family == "F1_accuracy" else "harm"
        comparison = view(doc, f"verdict.comparison.{part}", baseline=label)
        if (family, baseline) not in finalcharts.DECISIONS:
            # described, not tested: no role
            return [comparison, view(doc, "verdict.test.described"), shown(doc, row), NONE, sentence]
        key = finalcharts.DECISIONS[(family, baseline)]
        test = view(doc, "verdict.test.signflip")
        result = _result(doc, row)
    return [comparison, test, result, code(roles.get(key)), sentence]


def _result(doc: Mapping[str, Any], row: Mapping[str, Any]) -> str:
    """A tested comparison's numbers: its difference and interval, and its Holm p as the sentences print it."""
    return view(doc, "verdict.result", shown=shown(doc, row), p=p_said(row["holm"]))


def final_run(doc: Mapping[str, Any]) -> list[Block]:
    """Subsection 6.1 with a final run: its lead, then every registered page sentence in ``page_block`` order between
    the page's markers, one paragraph per slot, and nothing else between them."""
    blocks: list[Block] = [
        Subheading(view(doc, "results.final.heading", number=FINAL_SUBSECTION)),
        Paragraph(view(doc, "results.final.lead")),
        Marker(PAGE_BEGIN),
    ]
    slots: list[tuple[str, list[str]]] = []
    for sentence in _final(doc)["sentences"]["page"]:
        if slots and slots[-1][0] == sentence["slot"]:
            slots[-1][1].append(sentence["text"])
        else:
            slots.append((sentence["slot"], [sentence["text"]]))
    blocks += [Paragraph(" ".join(texts)) for _, texts in slots]
    blocks.append(Marker(PAGE_END))
    blocks.append(_reads(doc))
    if finalcharts.stable(doc):
        blocks += _chart(doc, "final-stability")
    blocks += _missing(doc)
    blocks += _sensitivities(doc)
    blocks += _newkinds(doc)
    return blocks


def _reads(doc: Mapping[str, Any]) -> Table:
    """Each read of the final run: per condition, the exact dates right and the late or missed ones."""
    shown_ = _final(doc)
    header = [view(doc, "results.final.reads.col.condition")]
    for read in shown_["reads_used"]:
        header += [
            view(doc, "results.final.reads.col.exact", read=read),
            view(doc, "results.final.reads.col.harm", read=read),
        ]
    rows = []
    for condition in doc["order"]:
        summary = shown_["conditions"][condition]
        cells = [palette.LABELS[condition]]
        for exact, harmful in zip(summary["exact_per_read"], summary["harmful_per_read"], strict=True):
            cells += [f"{fmt.kn(exact)} ({fmt.pct(exact['value'])})", fmt.kn(harmful)]
        rows.append(cells)
    return Table(header, rows, view(doc, "results.final.reads.caption"))


def _codes(values: Sequence[Any]) -> str:
    return ", ".join(f"`{value}`" for value in values) or NONE


def _missing(doc: Mapping[str, Any]) -> list[Block]:
    """The pre-registered reads not recorded, each with the kind and id of the deviation recorded at the time."""
    shown_ = _final(doc)
    if not shown_["reads_missing"]:
        return []
    rows = [
        [str(row["read"]), _codes(row["kinds"]), _codes(row["deviations"])] for row in shown_["reads_missing"]
    ]
    header = [view(doc, f"results.final.missing.col.{name}") for name in ("read", "kinds", "deviations")]
    lead = view(
        doc,
        "results.final.missing.lead",
        used=len(shown_["reads_used"]),
        registered=shown_["reads_registered"],
    )
    return [Paragraph(lead), Table(header, rows, view(doc, "results.final.missing.caption"))]


def _stability_cell(doc: Mapping[str, Any], rows: Mapping[str, Any] | None) -> str:
    if rows is None:
        return NONE
    row = rows[pair_key("llm_only")]
    return view(doc, "results.final.sens.stability", b=row["b"], c=row["c"], p=p_said(row["holm"]))


def _count(value: Any) -> str:
    return NONE if value is None else str(value)


def _sensitivities(doc: Mapping[str, Any]) -> list[Block]:
    """Each sensitivity analysis under its own label, beside the primary analysis and never in its place: the scored
    answers it changes (``items_changed``, counted over every condition, deadline and read), the deadlines it applies
    to (the disputed readings' ``tagged_items``; the ``items`` a same-day or same-version steadiness test runs on),
    each side's exact dates, exact dates against the model alone (its difference, interval and Holm p, never a
    decision code), steadiness against the model alone and the deviations it applies."""
    shown_ = _final(doc)
    conditions = shown_["conditions"]
    alike = view(doc, "results.final.sens.same")
    rows = [
        [
            view(doc, "results.final.sens.primary"),
            NONE,
            NONE,
            fmt.pct(conditions["ordnung"]["mean_accuracy"]["value"]),
            fmt.pct(conditions["llm_only"]["mean_accuracy"]["value"]),
            _result(doc, shown_["families"]["F1_accuracy"][pair_key("llm_only")]),
            _stability_cell(doc, shown_["families"]["F3_stability"]),
            NONE,
        ]
    ]
    for name, block in shown_["sensitivities"].items():
        primary = bool(block.get("same_as_primary"))
        changed = _count(block.get("items_changed"))
        items = _count(block.get("tagged_items", block.get("items")))
        if "not_run" in block:
            exact = [view(doc, "results.final.sens.not_run"), NONE]
        elif "conditions" in block:
            exact = [fmt.pct(block["conditions"][c]["mean_accuracy"]) for c in ("ordnung", "llm_only")]
        else:
            exact = [alike, alike] if primary else [NONE, NONE]
        if "F1_accuracy" in block:
            accuracy = _result(doc, block["F1_accuracy"][pair_key("llm_only")])
        else:
            accuracy = alike if primary else NONE
        if "F3_stability" in block:
            stability = _stability_cell(doc, block["F3_stability"])
        else:
            stability = alike if primary else NONE
        rows.append(
            [
                view(doc, f"results.final.sens.{name}"),
                changed,
                items,
                *exact,
                accuracy,
                stability,
                _codes(block.get("deviations") or []),
            ]
        )
    header = [
        view(doc, f"results.final.sens.col.{column}")
        for column in (
            "analysis",
            "changed",
            "items",
            "ordnung",
            "alone",
            "accuracy",
            "stability",
            "deviations",
        )
    ]
    return [
        Paragraph(view(doc, "results.final.sens.lead")),
        Table(header, rows, view(doc, "results.final.sens.caption")),
        *_offered_only(doc),
    ]


def _offered_only(doc: Mapping[str, Any]) -> list[Block]:
    """When every label the blind review corrected is an offered date, which is not scored, the sentence that says so:
    the label-corrected analysis then equals the primary by construction, and no scored deadline changed."""
    shown_ = _final(doc)
    block = shown_["sensitivities"].get("label_corrected")
    ids = list((block or {}).get("deviations") or [])
    corrected = [entry for entry in shown_["deviations"] if entry["id"] in ids]
    if not ids or len(corrected) != len(ids):
        return []
    if any(entry["items"] or not entry.get("offered") for entry in corrected):
        return []
    corrected_ids = fmt.join([f"`{value}`" for value in ids])
    return [Paragraph(view(doc, "results.final.sens.label_corrected.offered", deviations=corrected_ids))]


def _newkinds(doc: Mapping[str, Any]) -> list[Block]:
    """The letters of new kinds, read once and described: each condition's exact dates and late or missed ones, or
    the read not recorded with its deviation."""
    shown_ = _final(doc)
    newkinds = shown_["newkinds"]
    missing = newkinds.get("not_recorded")
    if missing is not None:
        return [
            Paragraph(
                view(
                    doc,
                    "results.final.newkinds.not_recorded",
                    read=missing["read"],
                    kinds=_codes(missing["kinds"]),
                    deviations=_codes(missing["deviations"]),
                )
            )
        ]
    rows = []
    for condition in doc["order"]:
        exact, harmful = (newkinds["conditions"][condition][key] for key in ("exact", "harmful"))
        rows.append(
            [
                palette.LABELS[condition],
                f"{fmt.kn(exact)} ({fmt.pct(exact['value'])}) [{fmt.ci(exact['ci'])}]",
                fmt.kn(harmful),
            ]
        )
    header = [
        view(doc, "results.final.newkinds.col.condition"),
        view(doc, "results.final.newkinds.col.exact", level=_level(doc)),
        view(doc, "results.final.newkinds.col.harm"),
    ]
    return [
        Paragraph(
            view(doc, "results.final.newkinds.lead", letters=newkinds["letters"], items=newkinds["items"])
        ),
        Table(header, rows, view(doc, "results.final.newkinds.caption")),
    ]


def _chart(doc: Mapping[str, Any], name: str) -> list[Block]:
    """A final chart and its table twin (the page puts the table behind the chart; the Markdown report shows both)."""
    header, rows = charts.table(name, doc)
    return [Chart(name), Table(header, rows, view(doc, f"chart.{name}.table"))]


def statistics(doc: Mapping[str, Any]) -> list[Block]:
    """Section 7's final run: how it was analysed, the forest of the pre-registered comparisons with its table, the
    non-inferiority bound against the agent and the stability test (the earlier held-out splits follow it)."""
    settings = _final(doc)["settings"]
    lead = view(
        doc,
        "stats.lead",
        draws=f"{int(settings['signflip_draws']):,}",
        resamples=f"{int(settings['resamples']):,}",
        seed=settings["seed"],
        margin=_margin(doc),
    )
    return [
        Paragraph(lead),
        *_chart(doc, "final-differences"),
        *_power(doc),
        _noninferiority(doc),
        *_stability(doc),
    ]


def _power(doc: Mapping[str, Any]) -> list[Block]:
    """Where each pre-registered power was simulated, beside the power the forest shows: the gap the earlier held-out
    splits showed, the power at half that gap and the smallest gap most simulated runs decide; then the
    pre-registration's own caveat on these figures, as registered."""
    shown_ = _final(doc)
    at = shown_.get("power_at")
    blocks: list[Block] = []
    if at:
        rows = []
        for family, part in finalcharts.FAMILIES:
            for baseline in finalcharts.baselines(doc):
                tested = (family, baseline) in finalcharts.DECISIONS or (
                    family,
                    baseline,
                ) == finalcharts.BOUNDED
                row = (at.get(family) or {}).get(pair_key(baseline))
                if not tested or not row:
                    continue
                rows.append(
                    [
                        palette.LABELS[baseline],
                        view(doc, f"chart.final-differences.measure.{part}"),
                        _points_or_none(row.get("gap")),
                        finalcharts.power(doc, family, baseline),
                        _pct_or_none(row.get("power_half_gap")),
                        _points_or_none(row.get("mdd")),
                    ]
                )
        if rows:
            header = [
                view(doc, f"stats.power.col.{column}")
                for column in ("pair", "measure", "gap", "power", "half", "mdd")
            ]
            blocks.append(Table(header, rows, view(doc, "stats.power.caption")))
    caveat = shown_.get("power_caveat")
    if caveat:
        blocks.append(
            Paragraph(view(doc, "stats.power.caveat", file=shown_["prereg"]["file"], caveat=caveat))
        )
    return blocks


def _points_or_none(value: Any) -> str:
    return NONE if value is None else points(float(value))


def _pct_or_none(value: Any) -> str:
    return NONE if value is None else final._formatted(value, "pct_whole", WHERE)


def _noninferiority(doc: Mapping[str, Any]) -> Table:
    """The non-inferiority bound against the agent: its margin, estimate, bound and errors, and the registered
    sentence that says its decision (the agent's; a pair no slot says has none)."""
    rows = [
        [
            palette.LABELS[pair.split("-vs-", 1)[1]],
            _margin(doc),
            points(block["estimate"]),
            _bound(doc, block["lo"], block["hi"]),
            str(block["errors"]["ours"]),
            str(block["errors"]["theirs"]),
            _sentence_code(doc, "agent") if pair == pair_key(final.AGENT) else NONE,
        ]
        for pair, block in _final(doc)["noninferiority"].items()
    ]
    header = [
        view(doc, "stats.noninferiority.col.bound", level=_level(doc))
        if column == "bound"
        else view(doc, f"stats.noninferiority.col.{column}")
        for column in ("pair", "margin", "estimate", "bound", "ours", "theirs", "sentence")
    ]
    return Table(header, rows, view(doc, "stats.noninferiority.caption"))


def _stability(doc: Mapping[str, Any]) -> list[Block]:
    """The stability test, Ordnung against each baseline: the deadlines whose date changed between reads for only one
    of the two, the difference with its Bonett–Price interval, the mid-p and its Holm adjustment, and for the model
    alone (the registered comparison) the registered sentence that says its decision."""
    shown_ = _final(doc)
    family = shown_["families"]["F3_stability"]
    if family is None:
        return [Paragraph(view(doc, "stats.stability.not_run"))]
    rows = []
    for baseline in finalcharts.baselines(doc):
        row = family[pair_key(baseline)]
        low, high = row["bonett_price"]
        difference = (
            NONE
            if row["diff"] is None or low is None or high is None
            else f"{points(row['diff'])} {_bound(doc, low, high)}"
        )
        rows.append(
            [
                palette.LABELS[baseline],
                str(row["n"]),
                str(row["b"]),
                str(row["c"]),
                difference,
                finalcharts.p_value(row["midp"]),
                finalcharts.p_value(row["holm"]),
                _sentence_code(doc, "stability") if baseline == "llm_only" else NONE,
            ]
        )
    header = [
        view(doc, "stats.stability.col.diff", level=_level(doc))
        if column == "diff"
        else view(doc, f"stats.stability.col.{column}")
        for column in ("pair", "n", "b", "c", "diff", "midp", "holm", "sentence")
    ]
    return [Table(header, rows, view(doc, "stats.stability.caption"))]


def pooled_heading(doc: Mapping[str, Any], key: str) -> Subheading:
    """The heading under which a section shows the earlier held-out splits after the final run."""
    return Subheading(view(doc, key))


def pooled_note(doc: Mapping[str, Any], *, above: bool = False) -> Paragraph:
    """The note that a section's numbers are the earlier held-out splits', as recorded and not pre-registered: it says
    the final run's numbers are above when the section shows them before it (``above``), else where they are."""
    if above:
        return Paragraph(view(doc, "pooled.note.above"))
    return Paragraph(view(doc, "pooled.note", results=RESULTS_ANCHOR, statistics=STATISTICS_ANCHOR))


def stress(doc: Mapping[str, Any]) -> Paragraph:
    """Where the final run's stress test is said (section 9's place for it)."""
    return Paragraph(view(doc, "robustness.stress", anchor=RESULTS_ANCHOR))


def _harmful(row: Mapping[str, Any]) -> bool:
    return bool(row["outcome"] == "missed" or row["direction"] == "late")


def gallery(doc: Mapping[str, Any]) -> list[Block]:
    """Section 11's final run: every late or missed date first (every condition and read), then Ordnung's other
    wrong dates, in the page's order of conditions; ids, reads and codes only, never a letter's words."""
    shown_ = _final(doc)
    rank = {condition: i for i, condition in enumerate(doc["order"])}
    chosen = sorted(
        (row for row in shown_["errors"] if _harmful(row) or row["condition"] == final.REFERENCE),
        key=lambda row: (
            not _harmful(row),
            rank[row["condition"]],
            row["read"],
            row["split"],
            row["entry_id"],
            row["item"],
        ),
    )
    if not chosen:
        return [Paragraph(view(doc, "gallery.none"))]
    rows = [
        [
            f"`{row['entry_id']}`",
            str(row["read"]),
            palette.LABELS[row["condition"]],
            f"`{row['family']}`",
            f"`{row['modality']}`",
            f"`{row['outcome']}`" + (f" `{row['direction']}`" if row["direction"] else ""),
            NONE if row["days_off"] is None else f"{row['days_off']:+d}".replace("-", fmt.MINUS),
            f"`{row['confidence']}`" if row["confidence"] else NONE,
            f"`{row['tier']}`",
            f"`{row['cause']}`" if row["cause"] else NONE,
        ]
        for row in chosen
    ]
    header = [
        view(doc, f"gallery.col.{column}")
        for column in (
            "letter",
            "read",
            "condition",
            "family",
            "modality",
            "outcome",
            "days",
            "confidence",
            "flag",
            "cause",
        )
    ]
    return [
        Paragraph(view(doc, "gallery.lead", split=shown_["split"])),
        Table(header, rows, view(doc, "gallery.caption")),
    ]


def limitations(doc: Mapping[str, Any]) -> list[str]:
    """Section 14 with a final run: what its numbers cannot say, and what the earlier splits' cannot. The reads measure
    run-to-run noise only when there are two or more (the registered ``limitations.reads`` is quiet with one); with one
    read it says that none was measured."""
    shown_ = _final(doc)
    reads = "limitations.reads" if int(shown_["reads"]) >= 2 else "limitations.reads.one"
    return [
        view(doc, "limitations.synthetic"),
        view(doc, "limitations.pooled", anchor=_anchor(doc, "provenance.title", PROVENANCE_SECTION)),
        view(doc, reads, reads=shown_["reads"], registered=shown_["reads_registered"]),
        view(doc, "limitations.labels"),
        view(doc, "limitations.kinds", anchor=RESULTS_ANCHOR),
        view(doc, "limitations.land", anchor=RESULTS_ANCHOR),
        view(doc, "limitations.ask", anchor=RESULTS_ANCHOR),
        view(doc, "limitations.model", model=shown_["model"]),
    ]


def _title(doc: Mapping[str, Any], key: str, number: int) -> str:
    return view(doc, key, number=number)


def _anchor(doc: Mapping[str, Any], key: str, number: int) -> str:
    return f"#{slug(_title(doc, key, number))}"


def appendix(doc: Mapping[str, Any]) -> list[Section]:
    """The sections a final run adds after section 15: its deviations and its provenance."""
    return [
        Section(_title(doc, "deviations.title", DEVIATIONS_SECTION), deviations(doc)),
        Section(_title(doc, "provenance.title", PROVENANCE_SECTION), provenance(doc)),
    ]


def _applies(doc: Mapping[str, Any], entry: Mapping[str, Any]) -> str:
    """What a deviation applies to: its split and read, how many letters or deadlines, or the paths it names."""
    parts: list[str] = []
    if entry["split"] is not None:
        parts.append(f"`{entry['split']}`")
    if entry["repeat"] is not None:
        parts.append(view(doc, "deviations.applies.read", repeat=entry["repeat"]))
    if entry["entries"] is not None:
        parts.append(view(doc, "deviations.applies.entries", count=entry["entries"]))
    if entry["items"]:
        parts.append(view(doc, "deviations.applies.items", count=entry["items"]))
    if entry.get("offered"):
        parts.append(view(doc, "deviations.applies.offered", count=entry["offered"]))
    parts += [f"`{path}`" for path in entry["paths"]]
    return "; ".join(parts) or view(doc, "deviations.not_recorded")


def deviations(doc: Mapping[str, Any]) -> list[Block]:
    """Section 16: every entry of the deviations file, as recorded at the time (never its account of what happened),
    or that there is none."""
    shown_ = _final(doc)
    entries = shown_["deviations"]
    file = shown_["files"]["deviations"]["file"]
    if not entries:
        return [Paragraph(view(doc, "deviations.none", file=file))]
    missing = view(doc, "deviations.not_recorded")
    rows = [
        [
            f"`{entry['id']}`",
            f"`{entry['kind']}`",
            _applies(doc, entry),
            entry["consequence"] or missing,
            entry["created_at"] or missing,
            view(doc, "deviations.comment", url=entry["issue_comment_url"])
            if entry["issue_comment_url"]
            else missing,
            f"`{str(entry['checkpoint_sha'])[:12]}`" if entry["checkpoint_sha"] else missing,
        ]
        for entry in entries
    ]
    header = [
        view(doc, f"deviations.col.{column}")
        for column in ("id", "kind", "applies", "consequence", "recorded", "comment", "checkpoint")
    ]
    return [
        Paragraph(view(doc, "deviations.lead", file=file, count=len(entries))),
        Table(header, rows, view(doc, "deviations.caption")),
        *_retakes(doc),
    ]


#: The split of the held-out Ask set's runs, as a deviation names it.
ASK_SPLIT = "ask-heldout"


def _retakes(doc: Mapping[str, Any]) -> list[Block]:
    """For a retake of a held-out Ask turn, what its registered first-attempt sensitivity is: the analysis computes it
    for the benchmark's reads only, so none is shown for Ask; and where the first attempts are published."""
    shown_ = _final(doc)
    ids = [
        entry["id"]
        for entry in shown_["deviations"]
        if entry["kind"] == "retake" and entry["split"] == ASK_SPLIT
    ]
    if not ids:
        return []
    where = shown_.get("retakes")
    key = "deviations.retake.ask" if where else "deviations.retake.ask.unpublished"
    values: dict[str, object] = {"ids": fmt.join([f"`{value}`" for value in ids])}
    if where:
        values["path"] = where
    return [Paragraph(view(doc, key, **values))]


def provenance(doc: Mapping[str, Any]) -> list[Block]:
    """Section 17: where the final run's numbers come from, each value a recorded field (and the hash of
    ``presentation.json`` as rendered, which the renderer computes and never stores)."""
    shown_ = _final(doc)
    prereg, registered, data = shown_["prereg"], shown_["prereg"]["registered"], shown_["prereg"]["data"]
    rows: list[list[str]] = [
        [view(doc, "provenance.prereg"), f"`{prereg['file']}`"],
        [view(doc, "provenance.prereg.hash"), f"`{prereg['sha256']}`"],
        [view(doc, "provenance.freeze"), f"`{registered['freeze_sha']}`"],
        [view(doc, "provenance.freeze_pr"), f"#{registered['freeze_pr']}"],
        [view(doc, "provenance.commit_a"), f"`{registered['commit_a']}`"],
        [view(doc, "provenance.planned_day"), str(registered["planned_day"])],
        [view(doc, "provenance.valid_until"), str(registered["valid_until"])],
        [view(doc, "provenance.manifest"), f"`{data['manifest_sha256']}`"],
        [view(doc, "provenance.tree"), f"`{data['tree_sha256']}`"],
    ]
    rows += [
        [view(doc, "provenance.blind", path=path), f"`{value}`"]
        for path, value in prereg["blind_writing"].items()
    ]
    rows.append(
        [view(doc, "provenance.source", file=shown_["source"]["file"]), f"`{shown_['source']['sha256']}`"]
    )
    for row in shown_["inputs"]:
        value = (
            view(doc, "provenance.input.value", sha=row["sha256"], date=row["date"], commit=row["commit"])
            if row["date"] and row["commit"]
            else f"`{row['sha256']}`"
        )
        rows.append([view(doc, "provenance.input", file=row["file"], role=row["role"]), value])
    rows += [
        [view(doc, "provenance.named", file=named["file"]), f"`{named['sha256']}`"]
        for named in shown_["files"].values()
        if named
    ]
    if shown_["phase2"]:
        rows += [
            [view(doc, "provenance.phase2.head"), f"`{shown_['phase2']['head']}`"],
            [view(doc, "provenance.phase2.tree"), f"`{shown_['phase2']['tree_sha256']}`"],
        ]
    rows.append([view(doc, "provenance.presentation", file=PRESENTATION), f"`{presentation_sha256(doc)}`"])
    header = [view(doc, "provenance.col.what"), view(doc, "provenance.col.value")]
    return [
        Paragraph(view(doc, "provenance.lead")),
        Table(header, rows, view(doc, "provenance.caption")),
    ]


def presentation_sha256(doc: Mapping[str, Any]) -> str:
    """The sha256 of ``presentation.json`` as rendered from ``doc`` (``model.dumps``, ``site.dumps``): computed, never
    stored in it."""
    rendered = json.dumps(doc, ensure_ascii=False, indent=1) + "\n"
    return hashlib.sha256(rendered.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------------------------------
# The report page
# --------------------------------------------------------------------------------------------------


def page_lede(doc: Mapping[str, Any]) -> str:
    """The report page's lede with a final run, with the count of deviations recorded at the time."""
    return view(doc, "site.lede", count=deviation_count(doc))


def page_description(doc: Mapping[str, Any]) -> str:
    """The report page's description (its ``<meta name="description">``) with a final run."""
    return view(doc, "site.description")


def _interval(doc: Mapping[str, Any], summary: Mapping[str, Any]) -> str:
    low, high = summary["mean_accuracy"]["ci"]
    return view(doc, "interval", level=_level(doc), lo=fmt.num(low), hi=fmt.num(high))


def _late_or_missed(summary: Mapping[str, Any]) -> dict[str, int]:
    """A condition's late or missed dates over the reads: ``k`` and ``n`` summed over every read."""
    rates = summary["harmful_per_read"]
    return {"k": sum(int(rate["k"]) for rate in rates), "n": sum(int(rate["n"]) for rate in rates)}


def page_tiles(doc: Mapping[str, Any]) -> list[tuple[str, str]]:
    """The report page's three headline tiles with a final run, ``(value, what it is)``: Ordnung's mean accuracy over
    the reads with its interval, its late or missed dates over the reads against the model alone's, and the model
    alone's mean accuracy with its interval."""
    conditions = _final(doc)["conditions"]
    ordnung, alone = conditions["ordnung"], conditions["llm_only"]
    return [
        (
            fmt.pct(ordnung["mean_accuracy"]["value"]),
            view(doc, "site.tile.exact", interval=_interval(doc, ordnung)),
        ),
        (fmt.of(_late_or_missed(ordnung)), view(doc, "site.tile.harm", alone=_late_or_missed(alone)["k"])),
        (
            fmt.pct(alone["mean_accuracy"]["value"]),
            view(doc, "site.tile.alone", interval=_interval(doc, alone)),
        ),
    ]


def page_footer(doc: Mapping[str, Any]) -> str:
    """The report page footer's sentence with a final run: the hash of ``presentation.json``, the one section 17
    lists."""
    return view(
        doc,
        "site.footer",
        sha=presentation_sha256(doc),
        anchor=_anchor(doc, "provenance.title", PROVENANCE_SECTION),
    )


def timeline_caption(doc: Mapping[str, Any]) -> str:
    """The timeline's "What this shows" with a final run: the final run's splits read under the pre-registration, with
    the count of deviations recorded at the time."""
    return view(doc, "chart.timeline.caption", count=deviation_count(doc))


def data_note(doc: Mapping[str, Any]) -> Paragraph:
    """Section 3's note with a final run: which rows of its timeline and table are the final run's, and that the earlier
    held-out splits' are as recorded, not pre-registered."""
    final_splits = [row["split"] for row in doc["splits"] if row["split"] in finalcharts.SPLITS]
    return Paragraph(view(doc, "data.note", splits=fmt.join(final_splits), results=RESULTS_ANCHOR))


def not_real(doc: Mapping[str, Any]) -> Paragraph | None:
    """Section 3's words on what the letters are not, with a final run whose new kinds were read: the rarer
    high-stakes kinds are in them, a small set (``None`` while they were not read: the words of before stay true)."""
    if "not_recorded" in _final(doc)["newkinds"]:
        return None
    return Paragraph(view(doc, "data.not_real", anchor=RESULTS_ANCHOR))


def _read_rows(doc: Mapping[str, Any], kind: str) -> list[Mapping[str, Any]]:
    rows: list[Mapping[str, Any]] = (_final(doc).get("replays") or {}).get(kind) or []
    return rows


def without_land(doc: Mapping[str, Any]) -> list[Block]:
    """Section 6.4's final run: each read of the final split replayed as the app counts before the person sets the
    sender's Land (``scripts/eval_without_land.py``, one file per read)."""
    reads = _read_rows(doc, "without_land")
    if not reads:
        return []
    rows = [
        [
            str(row["read"]),
            fmt.kn(row["with_land"]),
            f"{fmt.kn(row['without_land'])} ({fmt.pct(row['without_land']['value'])})",
            fmt.kn(row["with_suggestion"]),
            str(row["late"]),
            str(row["changed"]),
        ]
        for row in reads
    ]
    header = [
        view(doc, f"replays.without_land.col.{column}")
        for column in ("read", "with", "without", "suggested", "late", "changed")
    ]
    files = fmt.join([f"`{row['file']}`" for row in reads])
    return [
        Paragraph(view(doc, "replays.without_land.lead", split=_final(doc)["split"], files=files)),
        Table(header, rows, view(doc, "replays.without_land.caption")),
    ]


def ablation(doc: Mapping[str, Any]) -> list[Block]:
    """Section 8's final run: each read of the final split replayed with each of Ordnung's code checks switched off
    (``scripts/eval_ablate_checks.py``, one file per read)."""
    reads = _read_rows(doc, "ablation")
    if not reads:
        return []
    names = [row["name"] for row in reads[0]["rows"]]
    labels = {row["name"]: row["label"] for row in reads[0]["rows"]}
    by_read = [{row["name"]: row for row in read["rows"]} for read in reads]
    rows = []
    for name in names:
        cells = [labels[name]]
        for counts in by_read:
            row = counts.get(name)
            cells += [f"{row['right']}/{row['scored']}", str(row["late"])] if row else [NONE, NONE]
        rows.append(cells)
    header = [view(doc, "replays.ablation.col.configuration")]
    for read in reads:
        header += [
            view(doc, "replays.ablation.col.right", read=read["read"]),
            view(doc, "replays.ablation.col.late", read=read["read"]),
        ]
    files = fmt.join([f"`{read['file']}`" for read in reads])
    return [
        Paragraph(view(doc, "replays.ablation.lead", split=_final(doc)["split"], files=files)),
        Table(header, rows, view(doc, "replays.ablation.caption")),
    ]


def selective(doc: Mapping[str, Any]) -> list[Block]:
    """Section 10's final run: each condition's flags as a selective prediction, as the final analysis records them:
    on read 1's deadlines, and in the last column over the reads (each date wrong in any read counted once)."""
    flags = _final(doc).get("selective")
    if not flags:
        return []
    rows = [
        [
            palette.LABELS[condition],
            fmt.of(flags[condition]["please_check"]),
            fmt.of(flags[condition]["any_flag"]),
            fmt.kn(flags[condition]["unflagged_right"]),
            fmt.kn(flags[condition]["unflagged_harmful"]),
            f"{float(flags[condition]['aurc']):.4f} ({float(flags[condition]['excess']):.4f})",
            NONE if flags[condition]["auroc"] is None else f"{float(flags[condition]['auroc']):.2f}",
            NONE if flags[condition].get("over_reads") is None else fmt.of(flags[condition]["over_reads"]),
        ]
        for condition in doc["order"]
    ]
    header = [
        view(doc, f"selective.col.{column}")
        for column in (
            "condition",
            "please_check",
            "any_flag",
            "right",
            "harmful",
            "aurc",
            "auroc",
            "over_reads",
        )
    ]
    return [
        Paragraph(
            view(
                doc,
                "selective.lead",
                source=_final(doc)["source"]["file"],
                first=_final(doc)["reads_used"][0],
            )
        ),
        Table(header, rows, view(doc, "selective.caption")),
    ]


def cost(doc: Mapping[str, Any]) -> list[Block]:
    """Section 12's final run: each condition's cost per letter and per right date and its latency per letter (p50,
    p95 and mean) over the reads, as the final analysis records them."""
    costs = _final(doc).get("cost")
    if not costs:
        return []
    rows = [
        [
            palette.LABELS[condition],
            fmt.usd(costs[condition]["usd_per_letter"]),
            fmt.usd(costs[condition]["usd_per_right_date"]),
            *(fmt.seconds((costs[condition].get("latency_ms") or {}).get(key)) for key in LATENCY_FIELDS),
            str(costs[condition]["letters"]),
        ]
        for condition in doc["order"]
    ]
    header = [
        *(view(doc, f"cost.col.{column}") for column in ("condition", "letter", "right")),
        *(view(doc, "cost.col.latency", stat=stat) for stat in LATENCY_FIELDS),
        view(doc, "cost.col.letters"),
    ]
    return [
        Paragraph(view(doc, "cost.lead", source=_final(doc)["source"]["file"])),
        Table(header, rows, view(doc, "cost.caption")),
    ]


def _cause(doc: Mapping[str, Any], cause: str, count: int) -> str:
    """One cause of a missed reminder and its count: in a view template's words when it has one, else its code."""
    key = "e2e.cause." + cause.replace(":", "_").replace("-", "_")
    words = view(doc, key) if key in _final(doc)["views"]["templates"] else f"`{cause}`"
    return view(doc, "e2e.cause", cause=words, count=count)


def e2e(doc: Mapping[str, Any]) -> list[Block]:
    """Section 13's final run: from the letter file to the reminder on the final letters read once, by split, with
    why each obligation without a reminder in time got none (the end-to-end file's ``not_reminded``)."""
    shown_ = _final(doc).get("e2e")
    if not shown_ or not shown_.get("by_split"):
        return []
    rows = [
        [
            f"`{split}`",
            fmt.kn(block["reminded_in_time"]),
            "; ".join(_cause(doc, cause, count) for cause, count in block["not_reminded"].items()) or NONE,
        ]
        for split, block in shown_["by_split"].items()
    ]
    header = [view(doc, f"e2e.col.{column}") for column in ("split", "in_time", "causes")]
    return [
        Paragraph(view(doc, "e2e.lead", file=shown_["file"])),
        Table(header, rows, view(doc, "e2e.caption")),
    ]


def kind(doc: Mapping[str, Any], name: str) -> str:
    """What a results file of the final run is, on the history page (``ask-final``, ``stress``)."""
    return view(doc, f"history.kind.{name}")
