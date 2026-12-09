# Architecture

How the code is laid out, how data moves through it, and the checks that keep the results
honest. Everything is Python 3.12 with DuckDB. The metric logic is in plain `.sql` files,
and `rollout <command>` is the single entry point (`src/rollout/cli.py`).

## Data flow

```mermaid
flowchart TD
    subgraph Generator
        GEN[generator/build.py<br/>seeded scenarios] --> RAW[(data/raw/seed_n<br/>eight CSV tables)]
        GEN --> TRUTH[(data/truth/seed_n<br/>truth.json)]
    end
    subgraph Tracker[Tracker side: never reads the truth]
        RAW --> LOAD[tracker/load.py]
        LOAD --> SQL[tracker/sql/*.sql<br/>DuckDB models]
        SQL --> DET[tracker/detect.py<br/>detector-v1]
        DET --> ACT[actions.py<br/>daily action list]
        SQL --> REV[review/<br/>figures, tables, chart]
        DET --> REV
        ACT --> REV
        LLM[llm.py<br/>model summary] --> CHK[review/check.py<br/>number check]
        CHK --> REV
        SQL --> SNAP[dashboard/snapshot.py]
        DET --> SNAP
        ACT --> SNAP
    end
    subgraph Evaluation[Evaluation side: the only reader of the truth]
        TRUTH --> EVAL[evaluation/*.py]
        DET --> EVAL
        ACT --> EVAL
        REV --> EVAL
    end
    EVAL --> RES[(results/*.json)]
    SNAP --> RES
    RES --> PAGES[dashboard/pages.py<br/>docs/*.html]
    RES --> DOCS[README and docs/*.md]
```

## Folders

| Folder | What it holds |
|---|---|
| `src/rollout/generator/` | The seeded data generator: development scenarios (`build.py`), held-out scenarios from the owner's stories (`heldout.py`) and the stall labels (`label.py`). |
| `src/rollout/tracker/` | Loading, the SQL models and the detector. **Frozen at the `detector-v1` tag.** |
| `src/rollout/tracker/sql/` | Seven SQL files, run in order: staging, site status, site days, site weeks, site metrics, retention, daily features. |
| `src/rollout/actions.py` | The daily action list: ranking, reasons and next steps. |
| `src/rollout/review/` | The weekly review: figures as of the Sunday, tables, the SVG chart, the model summary and the number check. |
| `src/rollout/dashboard/` | The tracker's snapshot of the sample week, and the static pages with their own number check. |
| `src/rollout/evaluation/` | Scoring against the truth: development runs, the held-out test, blind marking, the action list and the weekly review. |
| `src/rollout/llm.py`, `costs.py` | The one place the model is called, and the cost ledger behind [COSTS.md](COSTS.md). |
| `runs/` | Detector settings for every run (`detector_runs.yaml`), stored model replies, and the cost ledger. |
| `results/` | Every figure the README, docs and dashboard quote. Committed, and rebuilt by `make reproduce`. |
| `heldout/` | The owner's stories, Claude's reading of them, and the blind-marking pages and marks. |
| `scripts/` | The figure check, the personal-data scan and the commit-identity check. |

Generated data (`data/`) is not committed. Each seed rebuilds byte for byte in about a
second, and a test checks that.

## Rules the code keeps

**The tracker never reads the truth.** `groundtruth.py` is the only code that touches the
truth files: the generator uses it to write them and the evaluation to read them. `tests/test_truth_isolation.py` fails if any
tracker-side module (tracker, actions, review, dashboard) imports the generator, the
evaluation or the truth reader, or mentions the truth file outside a docstring.

**No hindsight.** Features on a given day use only data recorded up to that day, and the
weekly review rebuilds the models as they stood on the Sunday. `tests/test_point_in_time.py`
rebuilds the models as of a sample day, with every later record cut away, and checks that
the features for that day are unchanged.

**The detector is frozen.** `src/rollout/tracker/` and `runs/detector_runs.yaml` must match
the `detector-v1` tag. The held-out test checks this before it runs and records the answer
in its results file. New tracker-side code goes outside the frozen folder (which is why
`actions.py`, `review/` and `dashboard/` sit where they do).

**Tests never call the network or the API.** The model is called only from `llm.py`. Its
replies are stored in `runs/`, so the review results are re-checked from them without a
key. Every paid call is written to the ledger, and a review run stops once the ledger total
reaches the cap in `config.yaml`.

## Checks that keep the numbers honest

| Check | Where | Fails when |
|---|---|---|
| Figure check | `scripts/check_numbers.py`, `make numbers` | A percentage or money figure in the README or `docs/*.md` has no source tag, or does not match its source. [COSTS.md](COSTS.md) must match a fresh render of the ledger. |
| Dashboard check | `dashboard/build.py`, run by `rollout dashboard` and the tests | Any number on a page does not match its source, or sits outside a source tag; a page loads a script or anything from the web; a page lacks the "Sample data" notice. |
| Summary check | `review/check.py` | A model summary holds a number the figures do not. The summary is then replaced by the template. |
| Reproduce | `make reproduce` in CI | Rebuilding everything from the seeds changes any file in `results/` or `docs/`. |
| Personal-data scan | `scripts/scan_personal.py` over the full history | A banned pattern appears in any file or commit. |
| Secret scan | Gitleaks over the full history | A key or token appears anywhere. |
| Commit identity | `scripts/check_commit_emails.py` | A commit uses an author email that is not on the allowed list. |

## CI

GitHub Actions runs five jobs on every push and pull request: lint, tests (which also run
the figure check and `make reproduce`), the secret scan, the personal-data scan and the
commit-identity check. None needs an API key. Every `make` target has a PowerShell
equivalent in `make.ps1`.
