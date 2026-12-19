# Ordnung's documents

Every document, by who it is for and the question it answers. The [README](../README.md) says what Ordnung is, how
to try it and how it is measured; start there.

**In one minute**

- **To install, run and update Ordnung,** and to know its limits: the [guide](guide.md).
- **To know what leaves your computer:** [privacy.md](privacy.md).
- **To check how a date is worked out, rule by rule:** [deadline-rules.md](deadline-rules.md).
- **To see how often its dates are right:** the [evaluation report](evals.md).
- **To change the code:** [CONTRIBUTING.md](../CONTRIBUTING.md), then [architecture.md](architecture.md).
- **To report a vulnerability:** [SECURITY.md](../SECURITY.md), privately.

## Using Ordnung

- [guide.md](guide.md): how do I install, run and update it, what does it do, which environment variables does it
  read, and what are all its limitations?
- [privacy.md](privacy.md): what is stored where, what does each feature send, and what do I do if my computer is lost
  or stolen?

## Checking the AI

- [evals.md](evals.md): how often are its deadlines right? The report of this version's held-out run, written from
  its protocol and its results files, its limitations, and [how to check it](evals.md#reproduce) with no API key.
- [0.4.0's evaluation](https://github.com/ahmedEid1/ordnung/blob/46af6ec8b5684d811309e6f595baa23e667b349b/docs/evals.md):
  its pre-registered final run, every earlier run, the Ask benchmark and the stress test, kept unchanged at the
  commit that holds them, with
  [its pre-registration](https://github.com/ahmedEid1/ordnung/blob/46af6ec8b5684d811309e6f595baa23e667b349b/evals/preregistration/final-0.4.0.md),
  registered on [issue #54](https://github.com/ahmedEid1/ordnung/issues/54) before any final recording.
- [evals/README.md](../evals/README.md): the benchmark code: what is measured, where each part lives, and how do I run
  it?

## How it is built

- [architecture.md](architecture.md): what are the components, the trust boundaries, the data model and the testing
  strategy?
- [decisions/README.md](decisions/README.md): why is it built this way? The design decisions, each with its status.
- [SPEC.md](SPEC.md): what does each module do? For someone changing it.
- [deadline-rules.md](deadline-rules.md): which rule does the engine apply, and what is its source? Every rule.

## Working on Ordnung

- [CONTRIBUTING.md](../CONTRIBUTING.md): how do I set up a checkout, which checks do I run, and how are changes
  written?
- [releasing.md](releasing.md): how is a release made, and what is the one-time setup for PyPI?
- [SECURITY.md](../SECURITY.md): how do I report a vulnerability privately?
- [CHANGELOG.md](../CHANGELOG.md): what changed in each version?

## Licences

Ordnung is MIT licensed ([LICENSE](../LICENSE)). Postcode data © [GeoNames](https://www.geonames.org/),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), reduced to the states of each postcode
([`LICENSE-GeoNames.txt`](../src/ordnung/rules/data/LICENSE-GeoNames.txt)). The drafted letters' DejaVu fonts come
with their own licence ([`LICENSE-DejaVu.txt`](../src/ordnung/drafts/fonts/LICENSE-DejaVu.txt)). The web app bundles
open-source packages and the Inter and Fraunces fonts under their own licences (MIT, ISC and the SIL Open Font
License 1.1); their notices ship with it in
[`THIRD-PARTY-NOTICES.txt`](../src/ordnung/web/dist/THIRD-PARTY-NOTICES.txt), written when the web app is built. The
Python packages Ordnung runs on are not bundled: pip installs each with its own licence.
