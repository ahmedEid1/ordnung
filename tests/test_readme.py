"""README.md, which is also the PyPI page: short, its sections in their order, one diagram (a Mermaid flowchart,
which PyPI shows as a link to it on GitHub), code lines that fit GitHub's column, nothing folded, the oldest Python
pyproject.toml allows, an install that says what it needs and names no tag, an Evaluation section that is the
generated block alone, the privacy statement SPEC §1 asks for, and a link to the licences.

Most of the rest of what README states is pinned where the fact lives (``tests/test_docs_claims.py``,
``test_summary.py``, ``test_release_workflow.py`` and the others that read it).
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

from ordnung.secretary.triggers import Ledger
from test_ci_workflow import _workflow

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
#: The README is the PyPI page and the first thing a visitor reads: what does not fit is in docs/guide.md.
MAX_LINES = 250
#: SPEC §1's lead to its privacy statement, which is in italics after it.
SPEC_PRIVACY = "**Honest privacy statement (use this wording everywhere):** *"
#: A command line that installs Ordnung with pipx or uv.
_INSTALL = re.compile(r"\b(?:pipx|uv tool) install\b")


def _readme() -> str:
    return README.read_text(encoding="utf-8")


def _flat(text: str) -> str:
    """``text`` with every run of whitespace as one space."""
    return " ".join(text.split())


def _plain(text: str) -> str:
    """``text`` flat, with each Markdown link as its words (``[uv](https://…)`` reads ``uv``)."""
    return _flat(re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text))


def _unbold(text: str) -> str:
    """``text`` with its Markdown bold (``**words**``) as the words alone; nothing else changes."""
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text)


def _section(heading: str) -> str:
    """README's ``## heading``, up to the next ``## `` heading."""
    return _readme().split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0]


def test_the_readme_is_under_its_limit() -> None:
    """README.md is the PyPI page and the first thing a visitor reads: what does not fit is in docs/guide.md."""
    lines = _readme().splitlines()
    assert len(lines) < MAX_LINES, f"README.md has {len(lines)} lines; move the detail to docs/guide.md"


def test_the_evaluation_section_is_the_generated_block_alone() -> None:
    """The Evaluation section is its heading and the block ``python -m evals.summary`` writes, nothing else: no
    lead, no note and no bullet typed beside it. The block is one paragraph: at most one picture (the small chart,
    in light and dark) and one line, with no number outside the picture's alt text."""
    from evals.summary import BEGIN, END

    section = _section("Evaluation")
    assert section.strip().startswith(BEGIN) and section.strip().endswith(END), section
    block = section.split(BEGIN, 1)[1].split(END, 1)[0].strip()
    assert block and "\n\n" not in block, block
    assert block.count("<picture>") <= 1 and "<details>" not in block
    assert len(block.splitlines()) <= 2, block
    assert "%" not in re.sub(r'\balt="[^"]*"', "", block), block


_MERMAID = re.compile(r"^```mermaid\n(.*?)^```$", re.M | re.S)


def test_the_readme_s_one_diagram_is_a_mermaid_flowchart_of_a_letter_s_way() -> None:
    """README draws one diagram, a Mermaid flowchart (GitHub draws it in light and dark), of a letter's way through
    Ordnung's parts: from the letter to Claude, the checks and the rules engine, the database on the computer and
    what the person uses. No drawn picture of it beside it, and no file of one left in docs/assets. PyPI draws no
    Mermaid: there the block is a link to the diagram on GitHub (tests/test_release_workflow.py)."""
    readme = _readme()
    (diagram,) = _MERMAID.findall(readme)
    assert diagram.startswith("flowchart "), diagram
    for part in (
        "watched folder",
        "Ingest",
        "hidden-text check",
        "Claude Code",
        "no tools · JSON schema",
        "Verify",
        "Rules engine",
        "SQLite",
        "127.0.0.1",
        "Ask",
        "read-only MCP tools",
    ):
        assert part in diagram, part
    assert "pipeline-" not in readme
    assert not list((ROOT / "docs" / "assets").glob("pipeline-*"))
    assert "## How it works\n\n```mermaid\n" in readme


def test_the_readme_s_python_version_is_the_oldest_pyproject_allows() -> None:
    """The install names the oldest Python that pyproject.toml's ``requires-python`` allows, which is the oldest CI
    tests (the backend job's Pythons are two lists, a pull request's and every other event's: tests/test_ci_workflow.py
    says why a pull request tests the oldest in the lowest versions' job alone)."""
    jobs = _workflow()["jobs"]
    on_pull_request, versions = (
        json.loads(listed)
        for listed in re.findall(r"'(\[[^']*\])'", jobs["backend"]["strategy"]["matrix"]["python"])
    )
    (lowest,) = [
        s["with"]["python-version"] for s in jobs["lowest"]["steps"] if "setup-uv" in s.get("uses", "")
    ]
    assert sorted({lowest, *on_pull_request}) == versions, "a pull request tests every Python main does"
    oldest = versions[0]
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["requires-python"] == f">={oldest}"
    assert f"You need Git, Python {oldest} or newer," in _plain(_readme())


def test_the_readme_names_git_and_uv_or_pipx_before_its_first_install_line() -> None:
    """Ordnung installs from its Git repository with uv or pipx, so a reader learns what to have first."""
    lines = _readme().splitlines()
    first = next(number for number, line in enumerate(lines) if _INSTALL.search(line))
    before = _plain("\n".join(lines[:first]))
    assert re.search(r"\bGit\b", before), "say that Git is needed before the first install line"
    assert re.search(r"\buv\b", before) and "pipx" in before, "say uv or pipx before the first install line"
    assert "git+https://github.com/ahmedEid1/ordnung" in lines[first]


def test_the_readme_installs_no_tag() -> None:
    """No release has a tag on GitHub yet: an install line names the repository, and docs/guide.md's *Updating*
    says how to install a release by its tag (``@vX.Y.Z``)."""
    install_lines = [line for line in _readme().splitlines() if _INSTALL.search(line)]
    assert install_lines
    assert [line for line in install_lines if "@v" in line] == []


def test_the_guide_s_scam_caption_says_where_the_dates_show_and_what_brings_the_reminders_back() -> None:
    """SPEC §21 "Scam checks": a flagged letter's dates still show on its page and in the warning, *I checked —
    it's genuine* brings its to-dos back, and it never gets a GiroCode (``Ledger.scam_checked``). The guide's tour
    says so under its picture (README's caption is a few words)."""
    guide = (ROOT / "docs" / "guide.md").read_text(encoding="utf-8")
    cells = [cell.split("</td>", 1)[0] for cell in guide.split("<td")[1:]]
    (caption,) = [_flat(cell) for cell in cells if 'src="assets/scam.png"' in cell]
    for words in (
        "Its dates still show on its page and in the warning",
        "stay off Today, the calendar and the notification until you choose <i>I checked — it's genuine</i>",
        "it never gets a GiroCode",
    ):
        assert words in caption, words
    scam = _flat((ROOT / "docs" / "SPEC.md").read_text(encoding="utf-8"))
    scam = scam.split("**Scam checks (code, not model).**", 1)[1].split("**GiroCode (EPC-QR).**", 1)[0]
    for words in (
        "its dates still show on its page",
        'and in the warning ("It asks you to act by …")',
        "*I checked — it's genuine* dismisses the warning",
        "(`Ledger.scam_checked`), its to-dos count again",
        "but never get a GiroCode",
    ):
        assert words in scam, words
    assert hasattr(Ledger, "scam_checked")
    readme_cells = [cell.split("</td>", 1)[0] for cell in _readme().split("<td")[1:]]
    (short,) = [_flat(cell) for cell in readme_cells if 'src="docs/assets/scam.png"' in cell]
    assert "don't pay" in short and "genuine" not in short  # nothing that needs the guide's words to be true


def test_the_architecture_s_trust_boundaries_name_the_phone_s_listener() -> None:
    """The browser talks to Ordnung on ``127.0.0.1``; phone access, once it is turned on, adds a second listener
    on one home-network address that answers only paired phones (docs/architecture.md's *Phone → Ordnung* row,
    ADR 0017), and calendar sync and the sync folder get only what the person chose and ciphertext."""
    architecture = _flat((ROOT / "docs" / "architecture.md").read_text(encoding="utf-8"))
    phone_row = "| Phone → Ordnung (home network, opt-in) | A second uvicorn server in the same process"
    assert phone_row in architecture
    assert "bound to one home-network IPv4 address of the computer, never `0.0.0.0`" in architecture
    assert "discreet by default (dates, times and alarms — no titles, names or amounts)" in architecture
    assert "| Ordnung → sync folder (opt-in) | Only ciphertext is written" in architecture
    assert "Loopback only (`serve` and `demo` refuse a `--host` other than `127.0.0.1`" in architecture


def test_the_readme_s_privacy_says_spec_s_statement_and_what_stays_off() -> None:
    """SPEC §1's honest privacy statement ("use this wording everywhere"), then the features that send anything
    beyond Claude, each off until it is turned on, as docs/privacy.md's table says."""
    privacy = _unbold(_plain(_section("Privacy")))
    spec = _flat((ROOT / "docs" / "SPEC.md").read_text(encoding="utf-8"))
    statement = spec.split(SPEC_PRIVACY, 1)[1].split("*", 1)[0]
    assert privacy.startswith(statement)
    stay_off = "Phone access, calendar sync and sync between your computers stay off until you turn them on."
    assert stay_off in privacy
    table = (ROOT / "docs" / "privacy.md").read_text(encoding="utf-8")
    for row in (
        "| Calendar sync (only if you connect a calendar) |",
        "| Phone access (only if you turn it on) |",
        "| Hand-off sync between your computers (only if you set it up) |",
    ):
        assert row in table, row
    assert "(docs/privacy.md#if-your-computer-is-lost-or-stolen)" in _section("Privacy")


#: README's headings in their order: what Ordnung is and what it does first (the idea, the pictures), how to install
#: it and what leaves the computer, then how it works and how it is measured, its limits and the documents.
#: docs/SPEC.md §19 gives the same order; release notes link *Install and run*.
SECTIONS = [
    "## The model reads, code computes",
    "## What it does",
    "## Install and run",
    "## Privacy",
    "## How it works",
    "## Evaluation",
    "## Limitations",
    "## Documentation",
]


def _outside_code(text: str) -> str:
    """``text`` without its fenced code blocks."""
    return re.sub(r"^```.*?^```", "", text, flags=re.M | re.S)


def test_the_readme_s_sections_keep_their_order() -> None:
    """The order is the page's design: a visitor sees what Ordnung is and does, how to try it and what leaves their
    computer before the engineering, the evaluation and the limits."""
    headings = [line for line in _outside_code(_readme()).splitlines() if re.match(r"#{1,6} ", line)]
    assert headings == SECTIONS
    spec = _flat((ROOT / "docs" / "SPEC.md").read_text(encoding="utf-8"))
    contract = spec.split("## 19. Docs contract", 1)[1].split("**The guide**", 1)[0]
    names = [heading.lstrip("# ").lower() for heading in SECTIONS if heading.startswith("## ")]
    found = [contract.lower().find(f"*{name}*") for name in names]
    assert -1 not in found and found == sorted(found), list(zip(names, found))


#: The widest line a README code block may have, in characters. GitHub shows a README in a column 830 px wide on a
#: desktop (a 1280 px window); a code block has 16 px of padding each side and a monospace font at 13.6 px whose
#: characters are at most 8.2 px wide (SF Mono, Menlo and Liberation Mono at 0.6 em; Consolas is narrower): 97 fit.
#: A line beyond that is cut off and scrolls sideways.
CODE_LINE_MAX = 90


def test_no_readme_code_line_is_wider_than_github_s_column() -> None:
    """Every line of a fenced code block fits GitHub's desktop column, with room to spare for the widest font."""
    blocks = re.findall(r"^```[a-z]*\n(.*?)^```", _readme(), re.M | re.S)
    assert blocks
    wide = [line for block in blocks for line in block.splitlines() if len(line) > CODE_LINE_MAX]
    assert not wide, wide


def test_nothing_in_the_readme_is_folded_and_it_links_the_licences() -> None:
    """A fold hides what a reader must see, and PyPI shows every fold closed: the README folds nothing; what needs a
    fold is in the docs. The licences, GeoNames' credit among them (CC BY 4.0), are one link away, in the doc map
    (tests/test_docs_claims.py checks the credit there)."""
    from evals.summary import BEGIN, END

    readme = _readme()
    assert "<details" not in readme and "<summary" not in readme
    assert BEGIN in readme and END in readme
    assert "[Licences](docs/README.md#licences)" in readme
    assert "\n## Licences\n" in (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
