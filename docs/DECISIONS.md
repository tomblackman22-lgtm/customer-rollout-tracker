# Decisions

Each entry: the decision, the reason, and what was considered instead. Newest last.

## Phase 0: setup

**Commit identity.** All commits use the owner's GitHub no-reply address, set in the
repo's local git config. Merges are done locally and pushed, not with GitHub's merge
button, so GitHub never writes a commit with another address. CI checks the author and
committer email of every commit. On the previous project, merges made on the website were
recorded under a personal address, and the fix needed a history rewrite.

**Personal-data scan without writing the personal data down.** The scan's extra strings
(the owner's personal email address and employer names) are stored as a GitHub Actions
secret, `PII_PATTERNS`, and locally in a git-ignored `.personal-patterns` file. A pattern
list committed to the repo would itself publish the strings it is meant to keep out. The
scan never prints what it matched for those strings, and CI fails if the secret is
missing. Built-in checks cover email addresses outside an allow-list, Windows user paths
and UK postcode patterns. The scan reads every file version and every commit message in
the history on each run, so the Phase 9 full-history check runs continuously.
Considered: storing hashes of the strings in the repo. Rejected because a short string
like a company name can be recovered from its hash by guessing.

**Secret scan.** Gitleaks 8.30.1, downloaded as the release binary in CI and run over the
full history. The binary is used rather than the GitHub Action, which needs a licence key
for some account types and adds a dependency. Actions are pinned to commit SHAs.

**Line endings.** `.gitattributes` forces LF for all text, including CSV, so data files
hash the same on Windows and Linux and the "same seed gives identical data" test is
meaningful on both.

**API key.** The code reads `ANTHROPIC_API_KEY`, then `ROLLOUT_ANTHROPIC_KEY`. The Claude
desktop app removes `ANTHROPIC_API_KEY` from the shells it starts (found on the previous
project; still true here: other user variables reach the shell and that one does not). A
project-specific name keeps the key in the environment without a key file on disk.
`ANTHROPIC_BASE_URL` is set in this environment to the public endpoint, so it changes
nothing.

**Model.** `claude-opus-5-5`, set in `config.yaml`, checked against Anthropic's model
documentation on 2026-12-09: current Opus model, $4 per million input tokens and $20 per
million output tokens. Thinking cannot be switched off on this model; effort is the
control, and its default is `medium`. The preflight call uses `low`.

**Costs traced to a ledger.** Every paid call appends a line to `runs/ledger.jsonl`
(model, tokens, cost) before the caller sees the reply. `docs/COSTS.md` is generated from
the ledger, and CI fails if the two disagree. The preflight refuses to run once the ledger
reaches the cap in `config.yaml`. Exchange rate fixed at 0.79 pounds per dollar, as on the
previous project.

**Resumable paid runs.** `rollout.resumable.ResumableRun` appends each finished item to a
JSONL file as soon as it completes and skips recorded items on restart. A test simulates a
failure part-way through and checks nothing is redone. The previous project lost a run at
row 18 when credit ran out.

**Figures in documents trace to files.** A figure is followed by a source tag such as
`<!-- src: results/x.json#h1.recall pct -->`; CI checks the value matches the file at the
precision shown. Untagged percentages and money amounts fail the build, except in this
file and `docs/IDEAS.md`, which record research and ideas rather than results. Whole
numbers without a unit (days, site counts) are not forced to carry tags, because most are
design parameters, not results; any that are results will be tagged when written.

**Windows equivalents.** `make.ps1` runs every Makefile target, for example
`powershell -File make.ps1 check`.

**Plan and marking method approved.** On 2026-12-09 the owner approved `docs/PLAN.md` (data
model, metric definitions, the definition of "stalled", scoring of flags, detector signals)
and the blind-marking method: a one-file local page that shows one timeline at a time and
exports the marks as a file.

## Phase 1: synthetic data

**Determinism.** Every random choice comes from a `random.Random` seeded with a string
such as `"3:simulate:142"`. Python hashes string seeds with SHA-512, so results do not
depend on the platform or on `PYTHONHASHSEED`. Each site has its own stream, so changing
one site's scenario does not reshuffle every other site. CSVs are written with LF endings
and fixed column order. A test generates the same seed twice and compares every byte,
ground truth included.

**Data files are not committed.** One seed is about 20 MB and rebuilds in about a second,
so the repo holds the generator and a summary (`results/data_summary.json`), not the data.

**Labels come from the definition, not the scenario.** The generator plants scenarios,
then applies the approved definition of "stalled" to each site's clean event stream. On
seed 11 a `temporary_dip` site meets the definition because its slow start ran into the
Christmas dip; it stays labelled stalled. Forcing labels to match the plan would hide
exactly the kind of case a real team gets wrong. A test requires every planned stall to
meet the definition and allows at most three unplanned stalls per seed.

**A stall needs at least 14 days of recovery check.** The definition says a stall does not
recover in the 28 days after the low window. Near the end of the data fewer than 28 days
remain. With 14 or more days left, the label uses the days available; with fewer, the site
is undecided and is left out of scoring. Without this, every stall in the last eight weeks
of data would be undecided. Onboarding sites still waiting at the end, for at least 15 of
the 30 days, are also undecided.

**Generator settings live in `config.yaml`.** The figure-tracing check failed on the first
draft of `docs/DATA.md` because rates such as "orders fall to 30%" were constants in the
code, not in a file a figure can point to. They moved to `generator.params`; regenerating
all five seeds afterwards gave byte-identical files.

**The tracker's isolation from ground truth is tested two ways.** A static check parses
every tracker module and fails on an import of the generator, ground-truth or evaluation
modules, or the word "truth" in any string other than a docstring. A runtime check loads
the tracker's data with the truth folder deleted. Planting a forbidden import and a truth
path in `tracker/load.py` made the static check fail with three findings, as it should.

**Planted stalls are clear-cut.** Every planned stall ends well below a quarter of the
contracted rate, so the development data tests timing and false alarms more than
borderline judgement. Borderline cases are left for the owner's held-out stories, so the
detector is not tuned on them.

**Same seed, same bytes, on every platform.** The first commit of the generator wrote its
JSON files with the platform's line endings, so a seed gave different bytes on Windows and
Linux; git's line-ending warning caught it before review. All writes now force LF, a test
fails on any carriage return in generated files, and `tests/expected_seed11_sha256.json`
holds the hashes of seed 11 made on Windows, which CI must reproduce on Linux.
