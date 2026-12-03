# AI-Powered Alumni Intelligence Tracker

A command-line prototype for the MBZUAI Academy. It scans a frozen article corpus or operator-configured public feeds, matches English and Arabic name variants against a roster, classifies milestones, and exports a source-linked HTML digest and review queue.

## Project and contributions

| Team member | Contribution |
| --- | --- |
| Abdullahi Alim | Project proposal, Academy use case, intended users and original evaluation objectives |

Abdullahi directed the tracker’s requirements for alumni matching, the source-linked review queue, and Academy follow-up. He supplied the pilot roster, checked pilot outputs against a colleague’s findings, rated record relevance, and identified the roster-change case that prompted the trial rule.

The prototype, synthetic inputs, tests, evaluation code and report draft were developed with AI assistance after the proposal. Evaluation labels were constructed with the fictional scenarios and have no independent human adjudication. The runnable demo and challenge cases are fictional. The public pilot evidence uses public sources and pseudonymous roster identifiers.

## Requirements and clean setup

Tested on Debian GNU/Linux 13.7 (x86-64), CPython 3.12.14. Use Python 3.12 or newer and a standard CPU laptop. The demo uses no GPU, packages, credentials, paid APIs or network. An ordinary browser opens the generated digest. The checkout runs in place. An isolated environment can be set up with:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m tracker
python -m unittest discover -s tests -v
python -m evaluation.run --output run/reproduced-results.json
diff -u evaluation/results.json run/reproduced-results.json
```

On Windows PowerShell, use `py -3.12 -m venv .venv`, substitute `.venv\Scripts\python.exe` for `python`, and use `Compare-Object (Get-Content evaluation/results.json) (Get-Content run/reproduced-results.json)` in place of `diff`. The core commands are also checked by Windows CI.

## Use

1. Run `python -m tracker` from the repository root. Open `run/digest.html` in your browser.
2. Inspect `run/queue.json` for uncertain cases. Inspect the original excerpt and source plus the roster evidence. For your own roster and feeds, evaluate the linked source before deciding.
3. Save decisions in JSON using `config/reviews.example.json` as a template. Each entry names a queued `pair_id`, uses `accepted` or `rejected`, and carries a decision note. Accepted cases must also specify an event category.
4. Run `python -m tracker --reviews config/reviews.example.json --output run/reviewed`. Compare the reviewed digest with the original. The included example deliberately demonstrates how one fictional career move passes human review. No review decisions are used in the reported automated comparison.

| Output | Contents |
| --- | --- |
| `digest.html` | Latest first, source-linked items, original excerpts, suggested follow-up |
| `events.json` | Digest records with machine-readable fields |
| `audit.json` | Every matched candidate, including rejected, queued and duplicate pairs |
| `queue.json` | Unresolved candidates and their evidence |
| `source_errors.json` | Per-feed request/parsing errors and malformed entries |
| `role_flags.json` | Review-only role-change signals from approved employer publishers |

An article with no roster name match creates no identity audit pair. A separate role check can still flag it. Deduplication merges accepted records for the same person and event class only when URL or normalized headline matches within the configured date window. It keeps the earliest record and links suppressed pairs in the audit. Cross-language and paraphrased duplicates can pass through.

## Configuration and live inputs

- See `python -m tracker --help` for all flags. The default files reproduce the frozen demo.
- The roster accepts JSON or UTF-8 CSV exported from a spreadsheet. The fields are `id,name,aliases,organizations,roles`. JSON uses lists for the last three. CSV uses pipe-separated values. Use persistent person IDs and only necessary professional identifiers. Optional `role_watch_domains` uses a list in JSON or pipe-separated exact employer publisher hostnames in CSV. The watch compares explicit appointment headlines from those hosts against roles on file. It writes a review flag without altering the roster or digest.
- The frozen article contract is JSON with `id,source,url,title,date,excerpt`. Dates use ISO `YYYY-MM-DD` and the window is inclusive. Keep article IDs unique and stable. Feed article IDs are derived from source URL.
- For live collection, copy `config/feeds.example.json` to `private/feeds.json` and replace placeholders with approved, publicly accessible RSS 2.0 or Atom URLs. Copy `config/demo.json` to `private/settings.json`, set the date range and remove the synthetic notice. Put a UTF-8 roster export at `private/roster.csv`. Then run `python -m tracker --roster private/roster.csv --config private/settings.json --feeds private/feeds.json --output run/live`. Only configured feed endpoints are requested. Their entries supply URLs, dates, headlines, and excerpts. The tracker uses dates in UTC for timestamped entries. Requests time out after 10 seconds. An exit code of 2 means there is partial data or a source/entry failure and output was still written. An exit code of 1 means input or output processing failed.
- Run offline against a frozen snapshot by passing `--articles` and omitting `--feeds`. Keep private inputs under `private/`. The model trains in memory from the versioned `data/training.json`; `--training` can point at a replacement corpus in the same format. Institutional hosting and live scheduling, email delivery, live K2 Horizon inference, JAIS access, and translation were not validated. There is no LinkedIn integration.

## Run history, model versions, and scheduling

Pass `--db run/tracker.sqlite3` to archive a run. The SQLite registry stores one version per distinct training snapshot and classifier implementation, a timestamped run row, and the five JSON outputs. Run metadata includes status, source mode, input fingerprint and the Git commit in GitHub Actions. A receipt links each exported run to its model version. Registry, run, and archive writes commit together. Partial feed runs retain available results and errors.

```sh
python -m tracker --db run/tracker.sqlite3 --output run/first
python -m tracker.store --db run/tracker.sqlite3
python -m tracker --db run/tracker.sqlite3 --model-version VERSION_ID --output run/replay
```

Use the version ID in `run/first/run_receipt.json`. It is derived from SHA-256 fingerprints of the classifier source and canonical training data. The registry keeps the training snapshot so replay does not depend on the current training file. Algorithm changes require the matching code revision. Add `--run RUN_ID` to the history command to read one run's archived results.

The [scheduled demo](https://github.com/abdullahialim/alumni-intelligence-tracker/actions/workflows/scheduled-demo.yml) is configured to run daily at 02:23 UTC (06:23 Dubai) and supports manual dispatch. It replays the fictional fixture twice, verifies the same saved version and outputs, then uploads the SQLite database and exports for 14 days. Each hosted execution has its own database. The schedule uses no real roster or credentials.

To schedule approved live feeds, use an Academy-managed scheduler, a persistent private database path, and a separate output directory for each run. For example, the scheduled task can invoke the following command from the repository root, substituting the date in the output directory:

```sh
python -m tracker --roster private/roster.csv --feeds private/feeds.json --config private/settings.json --lookback-days 7 --db private/tracker.sqlite3 --output private/runs/2026-12-03
```

`--lookback-days` is an inclusive UTC date window for feed mode. Keep the live database and exports private because archived evidence can include roster-linked information. A host that needs one shared history across runs must retain its database between executions.

## Optional K2 Horizon review suggestions

The tracker supports the [IFM K2 Horizon suite](https://ifm.ai/k2/press-release/) through a configured OpenAI-compatible chat endpoint. The example selects [IFM K2 Horizon 7B](https://huggingface.co/IFM/K2-Horizon-7B). It sends each unresolved article’s headline and excerpt once, adds a suggested category and exact supporting quote to the queue and audit, and leaves match decisions with the existing rules and human reviewer. Exact quote validation confirms the text occurs in the input. Reviewers still need to judge whether it supports the category. The request excludes the roster, identity evidence, and reviewer notes.

Get an approved hosted K2 Horizon endpoint or follow the model card’s serving guide. For a reproducible self-hosted starting point, the card lists SGLang with the K2 Horizon reasoning parser and revision `85d46bbaf6ecd844a8ef61991f6e492d4faf4179`. Model downloads and suitable accelerator hardware are required for self-hosting. A hosted endpoint may require a credential and usage charges. Use the model ID advertised by that endpoint, which may differ from the Hugging Face ID. The tracker does not download model weights.

When a local OpenAI-compatible server is listening on port 8000 with the example model ID, run:

```sh
python -m tracker --k2-horizon-config config/k2-horizon.example.json --output run/horizon
```

For a hosted server, copy the template to `private/k2-horizon.json`, set the full HTTPS chat-completions URL and model ID, and set `api_key_env` to an environment variable holding your key when required. Pass that file to `--k2-horizon-config`. An unavailable endpoint or invalid model answer leaves the case queued with an error and returns exit code 2 after writing the outputs. The adapter was tested with simulated responses. The submitted benchmark uses the offline path and makes no claim about live K2 Horizon performance.

## Project layout

- `tracker/__main__.py`: CLI, input selection, file outputs.
- `tracker/feeds.py`: RSS/Atom fetching and parsing with explicit error records.
- `tracker/horizon.py`: optional K2 Horizon chat adapter for review suggestions.
- `tracker/model.py`: bilingual text normalization and supervised milestone classifier.
- `tracker/core.py`: contextual identity gate, review decisions, deduplication and digest generation.
- `tracker/role_watch.py`: separate review-only route for employer appointments.
- `tracker/store.py`: SQLite model registry, run archive, and history inspection.
- `data/`: versioned synthetic roster, frozen articles and separate training text.
- `config/`: demo settings and source/review templates.
- `tests/`: unit and CLI integration tests.
- `evaluation/`: separately stored labels, metric implementation, frozen results and evaluation protocol.

## Evaluation

Read [evaluation/README.md](evaluation/README.md) for denominators, uncertainty, challenge design, and pilot evidence. Both matching methods share the same inputs, classifier, deduplication, and cutoff. On the original fictional cases, the updated context gate reaches 16/16 accepted-pair precision and surfaces 15/16 reference events. The old context gate scored 15/16 and 14/16. The rules were revised after reviewing two cases in that corpus.

GitHub Actions is configured to run the tests, compare committed benchmark results, and check the public pilot evidence on Ubuntu and Windows with Python 3.12 and 3.13. See the [workflow runs](https://github.com/abdullahialim/alumni-intelligence-tracker/actions/workflows/verify.yml) for actual CI status. To recalculate the public pilot tables, run:

```sh
python -m evaluation.audit_pilot --check
```

The pilot audit verifies classifier outputs from training-vocabulary token counts and recomputes summaries from recorded decisions. The private Academy roster and full frozen inputs are required to rerun identity linking from scratch.
