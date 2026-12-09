.PHONY: check lint test scan emails numbers data models evaluate heldout actions review dashboard reproduce preflight costs

# Everything CI runs that needs no API key.
check: lint test scan emails numbers

lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .

test:
	uv run --locked pytest

scan:
	uv run --locked python scripts/scan_personal.py --history

emails:
	uv run --locked python scripts/check_commit_emails.py

numbers:
	uv run --locked python scripts/check_numbers.py

# Generate the development data, then build the SQL models on it.
data:
	uv run --locked rollout generate

models:
	uv run --locked rollout models

# Score every logged detector run on the development seeds.
evaluate:
	uv run --locked rollout evaluate-dev --all

# The held-out test: generate the held-out seeds, run the frozen detector and the baseline once.
heldout:
	uv run --locked rollout evaluate-heldout

# The daily action lists, measured on the held-out seeds (and the dev seeds for comparison).
actions:
	uv run --locked rollout evaluate-actions

# Rebuild everything from the seeds and fail if a committed results file or page changes.
reproduce: data models evaluate heldout actions review dashboard
	git diff --exit-code -- results/ docs/

# The weekly summary: trial (10 weeks) and full run (12 weeks, three runs). Stored replies
# in runs/review_<stage>.jsonl are re-checked for free; missing ones need an API key.
review:
	uv run --locked rollout evaluate-review

# The static dashboard in docs/ (GitHub Pages), from the results files, with its number check.
dashboard:
	uv run --locked rollout dashboard

# Paid: one minimal model call. Needs an API key.
preflight:
	uv run --locked rollout preflight

costs:
	uv run --locked rollout costs
