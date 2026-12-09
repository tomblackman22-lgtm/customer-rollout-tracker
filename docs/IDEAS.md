# Ideas

Good ideas that are out of scope for this build. Recorded here, not built.

- Score each site's risk as a probability with a calibrated model, instead of rules, once
  there is enough labelled data to fit and test one.
- A "what changed since yesterday" digest per owner, alongside the daily action list.
- Owner-facing "why this site is flagged" explanations in plain language on the dashboard.

- **Separate "check the data" items from "at risk".** A complete silence switches off the
  login and champion rules because it looks like a closure or a broken feed. The action
  list could still raise it as a different item ("no data from this site for 7 days:
  check the feed or ask if it is closed") instead of dropping it.
- **Group spread.** Flag a site when other sites in its group are already flagged. Not
  needed on the development data once group billing was in, but it may catch group-wide
  problems that do not start with billing tickets.
- **Score flag episodes, not only the first flag.** In practice a flag is reviewed and
  cleared, and a later one is a new warning. A second scoring view by episode would show
  how the detector behaves for a team that clears flags.
- **Make the summary cite its figures.** The number check cannot tell which figure a
  number belongs to. If the model tagged each number with the field it came from, the
  check could compare the number with that field alone, and the hand read would no longer
  be needed.
