# zendesk-csat-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/zendesk-csat-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/zendesk-csat-doctor/issues)

A zero-dependency Python CLI that audits a Zendesk
satisfaction-ratings CSV export for the CSAT problems
that hide inside an average: invalid scores, the same
ticket rated twice, a team CSAT or response rate below
target, bad ratings with no comment or no reason,
agents whose CSAT trails the team, bad ratings
concentrated in one group, channel, or tag, ratings
that arrive more than 28 days after the ticket was
solved, offered ratings that expired unanswered,
offered ratings that carry a comment, rated tickets
with no assignee, bad-rated tickets with no follow-up
reply or reopen, exports with no ratings at all, and
samples too small to trust.

Zendesk satisfaction ratings are the standard CSAT
signal in Zendesk: a customer rates a solved ticket
good or bad, and Zendesk reports the share of good
ratings among rated tickets. Industry CSAT benchmarks
sit near 80 percent for support teams, and a team
that only watches the headline number misses the
agent who drags it down, the group where every bad
rating lands, and the bad ratings nobody ever
explained. Zendesk Explore reports CSAT inside the
paid dashboard, and the sibling tools audit SLA
policies, queue health, tickets, users, groups, views,
fields, rules, macros, and organizations, but no free
offline CLI audits a ratings export for duplicate
ratings, agent outliers, bad-rating concentration, and
missing follow-up, so finding them takes a per-rating
audit of the export.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install zendesk-csat-doctor
```

Or run it straight from the source checkout:

```bash
python3 zendesk_csat_doctor.py examples/sample.csv --as-of 2026-12-10
```

## Input format

A CSV export with a header row, one row per rating.
Required columns: `rating_id`, `ticket_id`, `score`,
`created_at`, `assignee`. Optional columns: `comment`,
`reason`, `group`, `channel`, `priority`, `tags`,
`ticket_created_at`, `ticket_solved_at`,
`first_reply_time_min`, `full_resolution_time_min`,
`requester`. A missing optional column skips the
checks that need it, with a note, and never fails the
run. A missing required column exits 2 naming the
column. Extra columns are ignored, so a full ratings
export works as-is. A UTF-8 BOM header, CRLF line
endings, and quoted commas inside comments all parse.

`score` must be `good`, `bad`, `offered`, or
`unoffered`, matched case-insensitively with
surrounding whitespace trimmed, so `Good`, `GOOD`,
and ` good ` all count as good. Any other value is an
`csat.invalid-score` error, and the row is left out of
the CSAT math. Numeric scales work only through
`--scale-map`, for example `1-3:bad,4-5:good`; without
it a numeric score is an invalid-score error telling
you to pass `--scale-map`, and with it a number
outside every range is an invalid-score error too.

The optional tickets file for the follow-up check has
columns `ticket_id`, `status`, `last_reply_at`, and
`reopened_at` (see `examples/tickets.csv`).

## Checks

| Code | Severity | What it means |
| ---- | -------- | ------------- |
| csat.invalid-score | error | score is not good, bad, offered, or unoffered, and not mapped by --scale-map |
| csat.duplicate-ticket | error | the same ticket_id was rated twice; only the latest rating counts in the math, both rows are listed |
| csat.low-score | warn below 85, error below 70 | team CSAT is below the line |
| csat.low-response-rate | warn below 20, error below 10 | response rate is below the line |
| csat.bad-without-comment | warning | more than 50 percent of bad ratings have no comment |
| csat.bad-without-reason | warning | a bad rating has no reason, only when the reason column is present |
| csat.agent-outlier | warning | an assignee with at least 10 rated tickets sits at least 15 points below team CSAT |
| csat.group-concentration | warning | a group, channel, tag, or assignee (per --group-by) has at least 5 bad ratings and a bad share of 50 percent or more |
| csat.late-rating | warning | a rating arrived more than 28 days after the ticket was solved |
| csat.offered-expired | info | an offered rating is more than 28 days old and still unanswered |
| csat.offered-with-comment | warning | an offered rating carries a comment |
| csat.unassigned-rated | warning | a rated ticket has no assignee |
| csat.bad-no-followup | warning | a bad-rated ticket has no later reply or reopen, only when --tickets is given |
| csat.no-ratings | warning | no rows are good or bad, so CSAT is n/a and the CSAT, agent-outlier, and group-concentration checks are skipped |
| csat.small-sample | info | fewer than 10 rated tickets |
| csat.malformed-row | error | a row has the wrong number of fields, so it was skipped |

CSAT is good divided by good plus bad, times 100.
The response rate is rated ratings (good plus bad)
divided by offered ratings (good, bad, or offered),
times 100, so unoffered rows never enter the
denominator. The by-assignee flag is OUTLIER for an
agent flagged by the outlier check, LOW when the
agent CSAT is below the warn line, and OK otherwise.
The verdict is FAIL when any error is found, WARN
when there are warnings but no errors, and PASS
otherwise.

## Flags

```text
positional ratings.csv
--json                  emit JSON instead of text
--check                 exit 1 if any error is found
--strict                with --check, also exit 1 on warnings
--out PATH              write the report to a file
--as-of YYYY-MM-DD      date to compare offered and late ratings
                        against (default: today)
--min-ratings N         fewer than this many rated tickets is a
                        small sample (default: 10)
--csat-warn PCT         warn when team CSAT is below this percent
                        (default: 85)
--csat-error PCT        error when team CSAT is below this percent
                        (default: 70)
--response-warn PCT     warn when the response rate is below this
                        percent (default: 20)
--response-error PCT    error when the response rate is below this
                        percent (default: 10)
--agent-min N           an assignee needs at least this many rated
                        tickets to be an outlier (default: 10)
--agent-gap PTS         an assignee this many CSAT points below the
                        team is an outlier (default: 15)
--bad-comment-warn PCT  warn when more than this percent of bad
                        ratings have no comment (default: 50)
--group-by FIELD        assignee, group, channel, or tag for the
                        group-concentration check (default: assignee)
--tickets PATH          optional tickets CSV for the
                        bad-no-followup check
--scale-map SPEC        map numeric scores, for example
                        1-3:bad,4-5:good
```

Exit codes: 0 pass, 1 findings fail under --check,
2 usage or file error (missing file, missing required
column, unreadable date, bad --scale-map).

After the headline, **By week** shows the trend from
oldest to newest. Each ticket counts once, in the
Monday-to-Sunday week of its latest rating's `created_at`.
Weeks with no good or bad ratings are omitted. Each
week uses the same CSAT and response-rate formulas as
the headline. With `--json`, the same rows appear in
`by_week`; `week_start` is the Monday date (YYYY-MM-DD).

## Example: sample file

`examples/sample.csv` has 31 rows: 28 rated tickets
(20 good, 8 bad), 1 offered, 1 unoffered, a duplicate
ticket, an agent outlier, a late rating, and several
bad ratings with no comment. Real output from running
`python3 zendesk_csat_doctor.py examples/sample.csv
--as-of 2026-12-10`:

```text
zendesk-csat-doctor 1.0.0
file: examples/sample.csv
rows read: 31
as-of: 2026-12-10
date range: 2026-10-01 to 2026-12-08

Headline:
offered            29
rated              28
good               20
bad                 8
unoffered           1
CSAT           71.43%
response rate  96.55%
verdict          FAIL

By week:
week start     rated  good   bad     CSAT response
2026-11-16         1     0     1    0.00%  100.00%
2026-11-30        25    18     7   72.00%  100.00%
2026-12-07         2     2     0  100.00%  100.00%

By assignee:
assignee       rated  good   bad     CSAT response flag   
Ben               10     5     5   50.00%  100.00% OUTLIER
Ana                8     7     1   87.50%   88.89% OK     
Carla              5     4     1   80.00%  100.00% LOW    
Dan                4     3     1   75.00%  100.00% LOW    
(unassigned)       1     1     0  100.00%  100.00% OK     

By group (bad count desc):
group          rated  good   bad bad share     CSAT
Support           21    13     8    38.10%   61.90%
Billing            7     7     0     0.00%  100.00%

By channel (bad count desc):
channel        rated  good   bad bad share     CSAT
email             23    15     8    34.78%   65.22%
chat               5     5     0     0.00%  100.00%

Bad-rating reasons:
reason                         count
Slow response                      4
Rude agent                         1
Wrong answer                       1

Findings: 11 (1 errors, 9 warnings, 1 info)

ERROR [csat.duplicate-ticket] x2: ticket T-201 was rated 2 times, so only the latest rating counted in the CSAT math; keep one rating per ticket in the export
    rating R-001, ticket T-201, Ana, good
    rating R-002, ticket T-201, Ana, bad

WARNING [csat.low-score] x1: team CSAT is 71.43%, below the 85% warn line; read the bad-rating reasons and follow up the worst agents first
    rating R-029, ticket T-228, Dan, bad
    rating R-010, ticket T-209, Ben, bad
    rating R-011, ticket T-210, Ben, bad
    rating R-012, ticket T-211, Ben, bad
    rating R-002, ticket T-201, Ana, bad

WARNING [csat.bad-without-comment] x5: 62.5% of bad ratings have no comment, above the 50% line; ask for a reason on the rating form so bad ratings can be acted on
    rating R-029, ticket T-228, Dan, bad
    rating R-010, ticket T-209, Ben, bad
    rating R-011, ticket T-210, Ben, bad
    rating R-002, ticket T-201, Ana, bad
    rating R-013, ticket T-212, Ben, bad

WARNING [csat.bad-without-reason] x1: bad rating R-010 has no reason recorded, so nobody knows what went wrong; add a reason to the rating form
    rating R-010, ticket T-209, Ben, bad

WARNING [csat.bad-without-reason] x1: bad rating R-012 has no reason recorded, so nobody knows what went wrong; add a reason to the rating form
    rating R-012, ticket T-211, Ben, bad

WARNING [csat.agent-outlier] x1: Ben has CSAT 50.00% on 10 rated tickets, 21.43 points below the team 71.43%; coach this agent first
    rating R-010, ticket T-209, Ben, bad
    rating R-011, ticket T-210, Ben, bad
    rating R-012, ticket T-211, Ben, bad

WARNING [csat.group-concentration] x1: Ben has 5 bad ratings out of 10 rated (50.0% bad), so the problem is concentrated there, not spread across the team; look at that assignee first
    rating R-010, ticket T-209, Ben, bad
    rating R-011, ticket T-210, Ben, bad
    rating R-012, ticket T-211, Ben, bad

WARNING [csat.late-rating] x1: rating R-029 arrived 30 days after ticket T-228 was solved, past the 28-day window, so the customer rated a stale memory; send the rating request sooner
    rating R-029, ticket T-228, Dan, bad

INFO [csat.offered-expired] x1: offered rating R-030 is 69 days old and still unanswered, past the 28-day window; it no longer counts toward the response rate
    rating R-030, ticket T-229, Ana, offered

WARNING [csat.offered-with-comment] x1: offered rating R-030 carries a comment even though the customer never rated; read the comment, it may be feedback in disguise
    rating R-030, ticket T-229, Ana, offered

WARNING [csat.unassigned-rated] x1: rated ticket T-224 has no assignee, so the rating cannot be credited to anyone; assign the ticket before it is solved
    rating R-025, ticket T-224, (unassigned), good

Notes:
  - follow-up check skipped (no tickets file)
```

With `--tickets examples/tickets.csv` the same run
reports 14 findings instead of 11: three extra
`csat.bad-no-followup` warnings for tickets T-210,
T-212, and T-228, which have no later reply or
reopen. Tickets T-209, T-211, T-213, and T-223 are
not flagged, because each has a later reply or a
reopen after the rating. Ticket T-201 is not in the
tickets file, so it is skipped by the follow-up
check.

## Example: clean file

`examples/clean.csv` has 12 rated tickets (11 good,
1 bad) and passes with 0 findings. Real output from
running `python3 zendesk_csat_doctor.py
examples/clean.csv --as-of 2026-12-10 --check`
(exit code 0):

```text
zendesk-csat-doctor 1.0.0
file: examples/clean.csv
rows read: 12
as-of: 2026-12-10
date range: 2026-12-01 to 2026-12-08

Headline:
offered            12
rated              12
good               11
bad                 1
unoffered           0
CSAT           91.67%
response rate  100.00%
verdict          PASS

By week:
week start     rated  good   bad     CSAT response
2026-11-30        10     9     1   90.00%  100.00%
2026-12-07         2     2     0  100.00%  100.00%

By assignee:
assignee       rated  good   bad     CSAT response flag   
Ana               12    11     1   91.67%  100.00% OK     

By group (bad count desc):
group          rated  good   bad bad share     CSAT
Support           10     9     1    10.00%   90.00%
Billing            2     2     0     0.00%  100.00%

By channel (bad count desc):
channel        rated  good   bad bad share     CSAT
email              9     8     1    11.11%   88.89%
chat               3     3     0     0.00%  100.00%

Bad-rating reasons:
reason                         count
Slow response                      1

Findings: 0 (0 errors, 0 warnings, 0 info)

Notes:
  - follow-up check skipped (no tickets file)

All ratings clean.
```

## Example: warnings-only file

`examples/warnings-only.csv` has 10 rated tickets
(8 good, 2 bad) with CSAT 80.00 percent, below the
85 warn line and above the 70 error line. It reports
exactly 1 finding, a `csat.low-score` warning, and
passes `--check` with exit code 0 but fails
`--check --strict` with exit code 1.

## Edge cases and judgment calls

* Only the latest rating per ticket counts in the CSAT
  math. When two rows share a ticket id and a created
  date, the later row in the file wins. Both rows are
  listed in the duplicate-ticket finding.
* A bad rating with a whitespace-only comment counts
  as without comment. A good rating with no comment is
  never flagged.
* With zero rated tickets, CSAT is reported as n/a,
  not 0 percent, and the low-score, agent-outlier, and
  group-concentration checks are skipped. The run
  still exits 0 without --check.
* The response rate divides rated ratings by offered
  ratings (good, bad, or offered). Unoffered rows never
  enter the denominator. With nothing offered, the
  response rate is n/a.
* A ticket missing from the optional tickets file is
  skipped by the follow-up check, because absence from
  a partial export is not proof of no reply. A bad
  rating counts as followed up when the ticket has a
  last reply or a reopen dated after the rating.
* The unassigned bucket is never flagged as an agent
  outlier, since it is not an agent. It still appears
  in the by-assignee table and in the unassigned-rated
  check.
* The group-concentration check groups by the
  --group-by field. With --group-by tag, one rating
  can count toward several tags. When the group-by
  column is missing from the export, the check is
  skipped with a note.
* Boundary comparisons are strict, so a value exactly
  on a line passes it: CSAT exactly 85.0 percent passes
  the warn line, exactly 70.0 percent passes the error
  line, a response rate exactly 20.0 percent passes the
  warn line, exactly 10.0 percent passes the error
  line, a rating exactly 28 days after the ticket was
  solved is not late, and an agent with exactly 10
  rated tickets and a gap of exactly 15.0 points is
  flagged while 14.99 is not.
* An unreadable created, solved, or ticket created
  date exits 2, as does a missing file, a missing
  required column, and a bad --scale-map. A malformed
  row (wrong field count) is reported as a finding and
  skipped, and the rest of the export is still audited.
* An --as-of date in the future is not an error. An
  offered rating counts as expired only when it is
  more than 28 days before the as-of date.

## Tests

```bash
python3 -m unittest discover -s tests
```

The tests cover weekly trends and every boundary
case above: the CSAT and response-rate lines, the
28-day late-rating edge to the second, the zero-rated
n/a case, the small-sample info, the exact agent
minimum and gap, score normalization, whitespace-only
comments, duplicate-ticket math, the skipped-check
notes, --scale-map mapping and errors, BOM, CRLF, and
quoted commas, a future --as-of date, the tickets
follow-up check, and the exact counts of all three
example files.
