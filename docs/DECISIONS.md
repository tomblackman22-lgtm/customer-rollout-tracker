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

**Plan and marking method approved.** On 2026-12-09 the owner approved the Phase 0 plan
(data model, metric definitions, the definition of "stalled", scoring of flags, detector
signals) and the blind-marking method: a one-file local page that shows one timeline at a
time and exports the marks as a file. A chat template, with timelines pasted as text, was
the alternative; it was turned down because text timelines are hard to read and copying 30
marks out of chat invites mistakes.

The plan was a working file and was removed before publication (Phase 9). Its definitions
had already moved into [DATA.md](DATA.md), [METRICS.md](METRICS.md),
[EVALUATION.md](EVALUATION.md) and `heldout/MARKING.md`. Of its eight candidate detector
signals, six went into the rules (see EVALUATION.md); "invited users who never logged in" was not
needed, and "group spread" is in [IDEAS.md](IDEAS.md). The plan stays in the git history.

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

## Phase 2: SQL models and metrics

**Models are built as of a date, using what was known then.** Every SQL file reads one
`as_of` variable. A milestone counts from the day it was recorded, not the day it
happened, because a late record is invisible until it arrives. Phase 3 will rebuild the
same SQL as of earlier days, so the detector cannot see the future. Orders, logins and
tickets have no recording time in the data, so they count from the day they happened.

**A missing go-live is inferred from the first order.** About one site in fifty has no
go-live record but is clearly trading. Treating it as never live would hide it from every
live-site metric and from the detector. Its go-live date becomes the first order date,
marked "inferred", and it is left out of days to go-live and time to first order, where
the inferred date would make the figure meaningless.

**Only activity after go-live counts towards activation, weekly activity and retention.**
Logins during training show users were set up, not that the site uses the platform. The
hand-worked example includes a pre-go-live login that would otherwise bring activation
forward a day; removing the rule makes that test fail.

**Order rate vs expected waits for 28 live days.** A site live for ten days would
otherwise look like it is ordering at a third of its rate. The rate is blank until the
28-day window lies wholly after go-live.

**Retention uses weeks counted from go-live; weekly activity uses calendar weeks.** The
plan says "weekly active in their Nth week after go-live", which only makes sense counted
from each site's own go-live. Weekly activity for the team's review uses Monday to
Sunday. Both use the same test: at least 1 order and at least 2 users. A week only counts
once it has ended.

**The hand-worked example is small on purpose.** Four sites, eight weeks, every value
worked out by hand before the test was run. Each site is built to break one rule:
duplicates, a go-live recorded late, a missing go-live, a contract date that differs from
the group's. A deliberate break of the pre-go-live login rule made exactly one test fail.

**The documentation is tested against the SQL.** `tests/test_metric_docs.py` reads the
definitions table in `docs/METRICS.md` and fails if a metric names a model column or a test
that does not exist, or if a threshold in the SQL differs from the definition.

**Finding: adoption metrics barely move with stalls.** Activation, weekly activity and
retention are all above nine in ten on the development data, because the bar is low and
most stalls come months after go-live. They stay as definitions (the brief asks for them
and the weekly review will use them), but the detector will need order rate, logins and
milestones instead.

## Phase 3: at-risk detection on development data

**Features are built once, as of the last day, but each row only looks backwards.** Rebuilding
the models for every one of 546 days would take minutes per seed. Instead one SQL pass
computes each site-day from the rows before it, with milestones counted from the day they
were recorded. A test rebuilds as of three sample days and checks the rows match. Its
first failure was not a leak: a site whose contract was recorded late got extra pre-contract
rows counted as "silent". Silence now only counts once a site is known to be live.

**The detector is rules, not a model.** Each rule is a readable condition with a
plain-English reason, so the daily action list in Phase 5 can say why a site is on it, and
each development run can change exactly one thing. A trained model would have needed the
truth labels at run time and could not be tuned one logged step at a time.

**Every run is planned and logged before it runs.** `runs/detector_runs.yaml` holds each
run's change and expected effect; settings carry forward, so a run's settings are the
previous run's plus one change. When later code changed a rule's internals, every earlier
run was rerun and checked to give identical figures. CI now does this on every push.

**The scoring rule was kept as approved, though it is strict.** Only a site's first flag
counts. A site flagged by noise months before it stalls is a miss. Changing this after
seeing results would have flattered the detector, so the rule stayed and the detector
was made quieter instead (persistence, settling period, seasonal comparison).

**H2 is reported two ways.** The approved measure compares the detector's median warning
with the baseline's, but the baseline never catches onboarding stalls, so the two medians
cover different sites. `results/dev_evaluation.json` also gives the median gain on the
sites both catch. The approved measure stays the headline.

**Rules that mirror the planted scenarios are kept, and flagged as a risk.** The
notice-ticket, silence and group-billing rules each answer a pattern built into the
generator. They are reasonable in practice (a closure notice, a dead data feed, a
group-wide billing dispute), but the development data cannot show whether they
generalise. The held-out stories in Phase 4 are the test of that.

**Two failed runs are kept in the log.** r18 (any billing ticket) and r20 (three billing
tickets in a group) flagged hundreds of healthy sites. They stay in the log with their
results; r19 reverts r18, and r21 reshapes r20.

**`detector-v1` is run r21.** `config.yaml` names it as the frozen run. The git tag
`detector-v1` goes on the merge commit in `main`, before any held-out data exists.

## Phase 4: held-out evaluation

**The owner wrote the eight held-out stories; Claude chose the numbers.** The stories use
rough words ("a few weeks", "common"). Claude's reading, with every number it chose, is in
`heldout/READING.md`, written and committed before any held-out data was generated.

**Real-world context was used in general terms only.** The owner reviewed the first
reading against what he has seen of real rollouts. Claude revised three readings from that
context (Stories 1, 2 and 6) and recorded each change. The brief forbids anything from a
real employer or customer, so no real names, records, definitions or figures went into
the repo: the numbers are Claude's, rounded and invented. Claude built the detector, so it
changed the readings only where the context pointed, not towards what the detector would
catch.

**The held-out test was run once, then rerun twice to add explanations.** After the first
run Claude added a "why missed" summary to the results file and the held-out step to
`make reproduce`. Each rerun gave the same headline figures; the generator, detector and
settings did not change between runs. Nothing was tuned on the held-out results.

**The held-out result is a fail on H1 and H2, and stays reported as such.** Fixes for the
gaps it found (the 56-day wait on the ordering rule, small sites that stop dead, the group
billing rule) belong to a later detector version, judged on fresh held-out seeds.

**Blind-marking cut-offs moved after the trial.** The trial showed that a cut-off placed
before a stall could leave nothing to see, so such sites measured luck rather than
judgement. With the owner's approval the main pack's cut-offs now fall after the stall
date (7 to 28 days) or during the false-alarm event, and the main pack was redrawn from
sites nobody had seen. The scoring rules are unchanged. Details in `heldout/MARKING.md`.

**Main-pack marks are filed as an assistant marker.** The owner used an AI assistant to mark the main pack from screenshots, reviewing each
call and changing the ones he disagreed with. He said so when asked, before seeing any
main result, and chose to keep the marks and report them as an assistant marker rather
than re-mark. The marks file is kept byte-for-byte; the score is filed under `assistant`,
and the write-ups say the main result is not the owner's own judgement. The trial stays
the owner's.

## Phase 5: Daily action list

**The action list counts a flag as right if the site has stalled or stalls within 60
days.** The detector's scoring window also requires the stall to be at most 28 days old,
because it measures early warning. On the development seeds that window marked most
`low_rate` and `onboarding_stuck` flag days wrong, because they fall on sites that stalled
long before and are still flagged. Those sites still need action, so for the action list
they count as right. Decided on development data, before the held-out run.

**Rules are not weighted in the ranking.** Measured on development data, every rule's
flag days were 97% to 100% right, so weights would not change the order, and they would
carry the group billing rule's development score into the list. Ranking is by newness,
then expected weekly orders.

**New flags rank first.** Chosen before the held-out run so that an owner sees a new
problem on its first day rather than under long-running flags. On held-out data it costs a
few points of right flags in the top three on busy days, which `docs/ACTIONS.md` reports.


## Phase 6: Weekly review

**Each week is reviewed as it stood on its Sunday.** The models are rebuilt with the as-of
date set to the Sunday, and the frozen detector and the action list run on that build, so
nothing recorded later leaks into a review.

**The summary gets every figure worked out, and may not do arithmetic.** Changes and
percentages are computed in SQL and Python and handed to the model. The prompt tells it
to use numbers exactly as given. The checker then accepts a number only if the review's
figures hold it, so a number the model works out for itself is rejected even when right.

**A rejected summary falls back to the template.** The published review never shows an
unsupported number. The model's own rate, before the check, is reported separately.

**Known limit of the checker.** It asks whether a number is in the data, not whether it is
attached to the right figure: "3 sites are flagged" passes if 2 are flagged and 3 is some
other figure. Every trial summary was therefore also read by hand against the figures.

**The model runs at low effort.** The task is short writing from given numbers. The
trial cost per review is in `results/review_trial.json`.

**The checker was fixed after the trial (measurement rule 2).** The trial's one rejection
was "16 to 22 March": the checker read "22 March" as a date but "16" as a bare number. The
checker now reads the first day of a range as a date. The stored replies were re-checked
with no new calls; the results file keeps the count made at call time
(`unsupported_numbers_at_call_time`: 1) beside the re-checked count (0). A hand read of all
ten summaries against the figures found no wrong numbers.

**Trial and full run use different seeds.** The trial is seed 1, ten weeks spread from
March 2025 to the end of the data; the full run is seed 2, twelve weeks spread the same
way, three runs, so the full run is not tuned to weeks already read.

## Phase 7: Dashboard

**Static pages, no script.** Six HTML pages and one stylesheet in `docs/`, served by GitHub
Pages from that folder. With no JavaScript there is nothing to fail in the console, and the
pages open from the file system with the network off. `.nojekyll` makes Pages serve the
files as they are.

**Every page is built from committed results files.** The tracker's view of one sample
week is saved first to `results/dashboard.json` (site list, at-risk list, every owner's
action list, the weekly review). The evaluation page reads the held-out, marking, action
list and review results. The pages never read the data or the models directly, so the
dashboard always shows what the results files say.

**Every number carries its source.** Each value is written inside a tag naming the file
and field it came from and how it was formatted. The build re-reads every tag and fails if
the text differs from the source, or if any other digit appears in a page, apart from the
hypothesis names. The weekly summary, which is prose, is held to the same number check as
the weekly review instead.

**The sample week is the sample review's week.** Seed 2, the week from 29 June 2026, the
last week of the full review run, so the dashboard and `reviews/sample` agree. The action
list shown is the owner with the longest list that day.

**Nothing relies on colour.** At-risk sites say "At risk" in words with a warning sign;
verdicts are words in a box; the chart's two lines differ by solid and dashed stroke and
are labelled in text, with a table of every point beneath.

**The chart's scale starts at zero.** It makes the weekly changes look small, which is
honest: they are small against the number of live sites. The table gives the exact values.
