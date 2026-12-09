# Playbook

How a rollout team would run on this tracker: the daily and weekly rhythm, who acts on
which flag, how thresholds are set and reviewed, and when to stop trusting a signal.

This is a proposal written alongside a tool tested only on synthetic data. Treat it as a
starting point for a team to adapt, not as practice proven on a real rollout.

## Who is who

- **Owners** each look after a set of sites. A large customer group has one owner; small
  groups are shared out to balance the load. Owners act on the daily action list.
- **The rollout lead** runs the weekly review, owns the thresholds and decides when a rule
  changes.
- **Support** fixes tickets. Owners chase support; the tracker does not.

## The daily rhythm

Each morning, every owner opens their action list (`rollout actions`, or the Action list
page of the dashboard).

1. **Work from the top.** Sites flagged for the first time this week come first, then the
   sites with the most orders at stake. A site flagged for weeks stays on the list,
   marked "flagged since", but sits below new problems.
2. **Do the next step shown, or record why not.** Each item has one reason and one next
   step, taken from the most specific rule that fired (see the table below).
3. **Do not clear a flag by hand.** A flag clears when the data recovers. If the owner
   knows a flag is wrong (a planned closure, say), they raise a `notice` ticket, which is
   the signal the rules already respect, and tell the lead.

Lists are short on this data: owners usually have one or two sites a day. On a day with
more than five, the owner should tell the lead the same morning instead of working
through them alone.

## The weekly rhythm

On Monday the lead reads the weekly review with the owners (`rollout review`, or the
Weekly review page).

1. **Headline figures and the 12-week chart.** Is the gap between live and active sites
   growing? That gap is where stalls sit.
2. **The row for each owner.** Whose flags rose this week, and are they the same kind?
   Several flags of one kind for one owner usually mean one cause.
3. **Sites flagged for more than four weeks.** Decide for each: escalate to the customer's
   head office, accept it as a slow site and record why, or close it out.
4. **The written summary.** Read it as a pointer to what changed, not as the record. Every
   number in it has passed the number check, but a check cannot say whether the number is
   attached to the right thing (see [REVIEW.md](REVIEW.md)). If the summary and the tables
   disagree, the tables are right.

## Who acts on which flag

The rules are listed most specific first. When several fire, the first one sets the reason
and next step shown. The next steps are fixed in `src/rollout/actions.py`.

| Flag | What it means | Who acts | Next step |
|---|---|---|---|
| Onboarding stuck | Not live, and no new onboarding step for 28 days | Owner | Book the next onboarding step with the site and agree a date |
| Lead user gone | The most active user has not logged in for 14 days | Owner | Find out whether they left or moved; agree a new lead and book their training |
| Ticket burst | 3 or more high-severity tickets in 14 days | Owner with support | Go through the open tickets with support and give the site a fix date |
| Group billing | Billing tickets at half or more of a group's live sites | Lead, with the group's owner | Raise it once with the group's head office and support, not site by site |
| Login drop | Logins in the last two weeks below half the four weeks before | Owner | Ask the site lead why users have stopped logging in, and offer a refresher session |
| Ordering low | Orders below half the usual level for its size, and falling against its own recent rate | Owner | Call the site lead to find out why ordering is low, and agree one change to try this week |

Group billing goes to the lead because it is one problem across many sites; owners
chasing it site by site waste the customer's time and their own.

## How thresholds are set and reviewed

The current thresholds are those of `detector-v1` (run `r21` in
`runs/detector_runs.yaml`). They were tuned on synthetic data, so a real team should
expect to change them.

- **One change at a time, planned first.** Write down the change and what it should do
  before running it, as in [EVALUATION.md](EVALUATION.md). Change one setting per run.
- **Judge a change on sites it was not tuned on.** Keep back some groups or a later period,
  and score the new version there. Keep the old version's result alongside; do not
  overwrite it.
- **Review every quarter, and after any big change in the rollout**: a new kind of
  customer, a new integration, or a seasonal pattern the data has not seen.
- **Keep a log of flags owners say were wrong, with the reason.** That log is the best
  evidence for the next change. A run of "wrong" flags with the same reason points at one
  rule.

## When to stop trusting a signal

Stop acting on a rule, and tell the lead, when any of these happen:

- **It fires on most of a group at once with no matching complaint.** On the held-out data
  the group billing rule did exactly this, on ordinary billing tickets in large groups.
- **Owners mark most of its flags as wrong for a month.** The rule is measuring something
  other than a stall.
- **The data behind it changes.** A new login system, a feed that drops days, or a change in
  how orders are recorded all shift the rule's baseline. Pause the rule until a few weeks
  of new data have built up.
- **It goes quiet when it should not.** If a known problem site is not flagged, check
  whether a switch-off condition (a notice ticket, or a complete silence) is hiding it. On
  the held-out data, small sites that stopped dead were missed this way.

And stop trusting the tracker as a whole for a site when a person reading its chart sees
something the rules do not. In the blind marking, a person caught sites whose logins looked
healthy but whose orders never started; the rules could not see them
([HELDOUT.md](HELDOUT.md)). The tracker narrows where to look. It does not replace looking.
