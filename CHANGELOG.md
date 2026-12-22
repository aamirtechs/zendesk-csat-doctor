# Changelog

## Unreleased

* Show weekly CSAT and response rates after the headline
  and in the JSON `by_week` list, counting each ticket
  once in the week of its latest rating.

## 1.0.0 - 2026-12-10

Initial release.

* Zendesk satisfaction-ratings audit over a ratings CSV
  export: invalid scores, duplicate tickets, team CSAT
  below the warn and error lines, response rate below
  the warn and error lines, bad ratings with no comment
  or no reason, agent outliers, bad-rating concentration
  by assignee, group, channel, or tag, ratings more than
  28 days after the ticket was solved, offered ratings
  expired unanswered, offered ratings carrying a comment,
  rated tickets with no assignee, bad-rated tickets with
  no follow-up reply or reopen, exports with no ratings
  at all, and samples too small to trust.
* Headline table (offered, rated, good, bad, unoffered,
  CSAT percent, response rate percent, verdict), a
  by-assignee table with a flag of OK, LOW, or OUTLIER,
  by-group and by-channel tables sorted by bad count
  descending, a bad-rating reasons table, and a findings
  list with severity, check code, count, a one-line fix,
  and up to five example rows.
* Score normalization is case-insensitive with
  whitespace trimmed, so Good, GOOD, and " good " all
  count as good. Numeric scales work only through
  --scale-map, for example 1-3:bad,4-5:good; without it
  a numeric score is an invalid-score error naming the
  fix.
* Judgment calls, all documented in the README edge
  cases: only the latest rating per ticket counts in the
  CSAT math, and both rows are listed in the duplicate
  finding; a bad rating with a whitespace-only comment
  counts as without comment, while a good rating with no
  comment is never flagged; CSAT is reported as n/a, not
  0 percent, when there are no rated tickets, and the
  CSAT, agent-outlier, and group-concentration checks
  are skipped then; the response rate divides rated
  ratings by offered ratings (good, bad, or offered),
  so unoffered rows never enter the denominator; a
  ticket missing from the optional tickets file is
  skipped by the follow-up check, because absence from
  a partial export is not proof of no reply; the
  unassigned bucket is never flagged as an agent
  outlier; and boundary comparisons are strict, so a
  CSAT exactly on a line passes it.
* Boundary rules are inclusive: CSAT exactly 85.0
  percent passes the warn line and exactly 70.0 percent
  passes the error line; a response rate exactly 20.0
  percent passes the warn line and exactly 10.0 percent
  passes the error line; a rating exactly 28 days after
  the ticket was solved is not late, 28 days plus 1
  second is; an agent with exactly 10 rated tickets and
  a gap of exactly 15.0 points is flagged, 14.99 is not.
* Data quality checks: invalid scores, malformed rows,
  missing required columns, and unreadable created,
  solved, or ticket created dates all exit 2. UTF-8 BOM
  headers, CRLF line endings, and quoted commas inside
  comments all parse.
* Text and --json output, --out file output, --as-of,
  --min-ratings, --csat-warn, --csat-error,
  --response-warn, --response-error, --agent-min,
  --agent-gap, --bad-comment-warn, --group-by,
  --tickets, and --scale-map flags, and a --check CI
  gate that exits 1 on errors (and on warnings with
  --strict).
* Zero dependencies, Python 3.9 or newer.
