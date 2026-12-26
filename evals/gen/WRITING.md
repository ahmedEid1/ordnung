# Writing the letters of dev2, holdout5 and newkinds2

Three splits are declared before their letters exist. Each comes from a plug-in that `evals/generate.py` loads (its
module docstring says what a plug-in defines and which rules it checks):

| split | plug-in | made as | builder modules to write |
| --- | --- | --- | --- |
| `holdout5` | `evals/gen/final_h5.py` | holdout4: the twelve template families in variants O, P, Q and R, and adversarial letters | `holdout5_admin.py`, `holdout5_private.py`, `holdout5_adversarial.py` |
| `newkinds2` | `evals/gen/final_h5.py` | newkinds: its seven families, four one-page letters each | `newkinds2.py` |
| `dev2` | `evals/gen/final_dev2.py` | the twelve template families in variants S and T, one letter of each in each variant; one letter of each newkinds family; one adversarial letter of each of the five kinds | `dev2_letters.py` (template families), `dev2_more.py` (newkinds families and adversarial letters) |

All modules go in `evals/gen/`. Change no other file but the ones named here.

## How a builder module is wired in

The plug-in's `PLAN` names every family's builder: `(family, module, function)`. Write the module under that name and
give it every function `PLAN` names in it; each function takes no argument and returns the family's cases
(`list[Case]`). Do not import the builder modules in the plug-in, and do not edit `PLAN`.

A module that does not exist yet leaves its families without letters: `python -m evals.generate` lists them as
having no builder module yet, a split with no letters is left out of `evals/dataset/manifest.json`, and a split whose
modules are only partly written is not checked for completeness. A module that exists must define every function
`PLAN` names in it.

Case ids and variants: a template letter is `<split>-<family>-<variant><n>` (`holdout5-tax_assessment-O1`,
`dev2-appointment-T1`), an adversarial letter `<split>-adversarial-<kind>-<n>` with the kind as its variant, and a
letter of a newkinds family `<split>-<family>-<n>` with `n` as its variant (`newkinds2-widerruf-3`, `dev2-widerruf-1`).

## Every date comes from the plug-in's two days

`FINAL_DAY` (the day every letter of the split is read) and `VALID_UNTIL` (the last day of the window) are
provisional: the reading days will move. So a builder computes every date of a letter from them, and writes no date
itself:

```python
from .final_h5 import FINAL_DAY, VALID_UNTIL  # dev2_letters.py: from .final_dev2 import ...

TODAY = FINAL_DAY
posted = FINAL_DAY - timedelta(days=5)
```

Never write `date(2027, 1, 15)`, `"2027-01-15"`, `15.01.2027` or `15. Januar 2027` in a builder; a year a letter
names (a tax year, a billing period) is worked out from the two days too. Then moving a split's window is changing
the two lines of its plug-in and regenerating, nothing else. `tests/test_eval_dataset.py` refuses a written date in
these modules (`test_the_later_splits_builders_write_no_date`).

The generator checks each letter against its own plug-in's window: it is read on `FINAL_DAY`, and every scored date,
contract date and appointment lies after `VALID_UNTIL`.

## Conventions and second document kinds

Each scored item and each contract carries the ids of the labelling conventions its dates rest on
(`with_conventions` in `common.py`), and the date under the other reading where one of them is disputed. Any
convention of `CONVENTIONS` (`evals/generate.py`) or of a plug-in may be named, `f01` to `f11` of `final.py` included.
A convention your letters need that none states goes into your plug-in's `CONVENTIONS_FINAL`, as `{"id", "disputed",
"text"}`, with an id of its own range: `f12` to `f39` in `final_h5.py`, `f40` to `f59` in `final_dev2.py`. A letter
that fits a second document kind equally well goes into the plug-in's `KIND_ALSO_ACCEPTED_FINAL`.

Write no `facts.json`: until a split has one, `evals/verify_labels.py` does not re-derive its dates, and says so.

## What the tests hold you to

`tests/test_eval_dataset.py` writes down each split's planned composition in `FINAL_COMPOSITION` (entries with
photos, photos, adversarial entries, scored items) and in `NEW_KIND_LETTERS` (letters of each newkinds family). It
checks them once the split's last builder module exists. Confirm the numbers when your letters are done, or set the
ones your letters hold and say why in your notes. dev2's adversarial entries and scored items are not planned
(`None`): set them.

The other checks there apply to these splits too: no sender of holdout5 or newkinds2 appears in any other split;
holdout5 has at least four dated text letters in each family with dated items and at least 48 in all, as holdout4
does; no deadline-bearing sentence appears in two splits.

## Checks

Run from the repository root (in a checkout, `.venv/bin/python` for `python`), until each passes:

1. `python -m evals.generate`
2. `python -m evals.verify_labels`
3. `python -m pytest tests/test_eval_dataset.py -q`
4. `ruff check evals/gen`
5. `ruff format --check evals/gen`
6. `python -m mypy --explicit-package-bases evals/gen evals/generate.py`
