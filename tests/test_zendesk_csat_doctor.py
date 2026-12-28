"""Tests for zendesk_csat_doctor."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

import zendesk_csat_doctor as doctor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

HEADER = ("rating_id,ticket_id,score,created_at,assignee,"
          "comment,reason,group,channel,priority,tags,"
          "ticket_created_at,ticket_solved_at,"
          "first_reply_time_min,full_resolution_time_min,"
          "requester")


def rating(rating_id, ticket_id, score, created, assignee,
           comment="", reason="", group="Support",
           channel="email", solved=None, tags=""):
    """Build one CSV row dict with sensible defaults."""
    solved = solved or created
    return {
        "rating_id": rating_id,
        "ticket_id": ticket_id,
        "score": score,
        "created_at": created,
        "assignee": assignee,
        "comment": comment,
        "reason": reason,
        "group": group,
        "channel": channel,
        "priority": "normal",
        "tags": tags,
        "ticket_created_at": created,
        "ticket_solved_at": solved,
        "first_reply_time_min": "30",
        "full_resolution_time_min": "180",
        "requester": "user@example.com",
    }


def to_csv(rows, header=HEADER):
    """Render row dicts as CSV text."""
    import csv as csv_module
    output = io.StringIO()
    writer = csv_module.DictWriter(
        output, fieldnames=header.split(","))
    writer.writeheader()
    for row in rows:
        writer.writerow({key: row.get(key, "")
                         for key in header.split(",")})
    return output.getvalue()


def good_rows(count, assignee="Ana", start=1, day="2026-12-01",
              group="Support"):
    """Build count good ratings with comments."""
    rows = []
    for index in range(count):
        rows.append(rating(
            "G-%03d" % (start + index),
            "T-G%03d" % (start + index), "good",
            "%s 09:00" % day, assignee, comment="Good",
            group=group))
    return rows


def bad_rows(count, assignee="Ana", start=1, day="2026-12-01",
             comment="Bad", reason="Slow response",
             group="Support"):
    """Build count bad ratings with a comment and reason."""
    rows = []
    for index in range(count):
        rows.append(rating(
            "B-%03d" % (start + index),
            "T-B%03d" % (start + index), "bad",
            "%s 09:00" % day, assignee, comment=comment,
            reason=reason, group=group))
    return rows


class CliTestCase(unittest.TestCase):
    """Base case that runs the CLI against temp CSV files."""

    def setUp(self):
        self.temp_files = []

    def tearDown(self):
        for path in self.temp_files:
            if os.path.exists(path):
                os.unlink(path)

    def write_file(self, content, suffix=".csv"):
        """Write content to a temp file and return its path."""
        handle = tempfile.NamedTemporaryFile(
            mode="w", suffix=suffix, delete=False,
            encoding="utf-8", newline="")
        handle.write(content)
        handle.close()
        self.temp_files.append(handle.name)
        return handle.name

    def run_cli(self, argv):
        """Run main(argv) and return (exit code, stdout, stderr)."""
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = doctor.main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def run_text(self, content, extra_args=None):
        """Run the CLI on CSV text and return (code, stdout)."""
        path = self.write_file(content)
        code, stdout, _stderr = self.run_cli(
            [path, "--as-of", "2026-12-10"] + (extra_args or []))
        return code, stdout

    def findings_for(self, content, extra_args=None):
        """Run the CLI on CSV text and return parsed JSON."""
        path = self.write_file(content)
        code, stdout, _stderr = self.run_cli(
            [path, "--as-of", "2026-12-10", "--json"]
            + (extra_args or []))
        return code, json.loads(stdout)


class BoundaryTests(CliTestCase):
    """Boundary cases from the spec, one test each."""

    def test_csat_exactly_85_passes_warn(self):
        rows = good_rows(17) + bad_rows(3, start=100)
        code, report = self.findings_for(to_csv(rows))
        self.assertEqual(code, 0)
        self.assertEqual(report["csat"], 85.0)
        codes = [item["code"] for item in report["findings"]]
        self.assertNotIn("csat.low-score", codes)

    def test_csat_just_below_85_warns(self):
        rows = good_rows(17) + bad_rows(3, start=100)
        code, report = self.findings_for(
            to_csv(rows), ["--csat-warn", "85.01"])
        codes = [item["code"] for item in report["findings"]]
        self.assertIn("csat.low-score", codes)
        low = [item for item in report["findings"]
               if item["code"] == "csat.low-score"][0]
        self.assertEqual(low["severity"], "warning")

    def test_csat_exactly_70_passes_error(self):
        rows = good_rows(7) + bad_rows(3, start=100)
        code, report = self.findings_for(to_csv(rows))
        self.assertEqual(report["csat"], 70.0)
        low = [item for item in report["findings"]
               if item["code"] == "csat.low-score"]
        self.assertEqual(len(low), 1)
        self.assertEqual(low[0]["severity"], "warning")

    def test_csat_just_below_70_errors(self):
        rows = good_rows(7) + bad_rows(3, start=100)
        code, report = self.findings_for(
            to_csv(rows), ["--csat-error", "70.01"])
        low = [item for item in report["findings"]
               if item["code"] == "csat.low-score"]
        self.assertEqual(len(low), 1)
        self.assertEqual(low[0]["severity"], "error")

    def test_response_rate_exactly_20_passes_warn(self):
        rows = good_rows(1)
        rows.append(rating("O-1", "T-O1", "offered",
                           "2026-12-01 09:00", "Ana"))
        rows.append(rating("O-2", "T-O2", "offered",
                           "2026-12-01 09:00", "Ana"))
        rows.append(rating("O-3", "T-O3", "offered",
                           "2026-12-01 09:00", "Ana"))
        rows.append(rating("O-4", "T-O4", "offered",
                           "2026-12-01 09:00", "Ana"))
        code, report = self.findings_for(to_csv(rows))
        self.assertEqual(report["response_rate"], 20.0)
        codes = [item["code"] for item in report["findings"]]
        self.assertNotIn("csat.low-response-rate", codes)

    def test_response_rate_exactly_10_passes_error(self):
        rows = good_rows(1)
        for index in range(9):
            rows.append(rating("O-%d" % index,
                               "T-O%d" % index, "offered",
                               "2026-12-01 09:00", "Ana"))
        code, report = self.findings_for(to_csv(rows))
        self.assertEqual(report["response_rate"], 10.0)
        low = [item for item in report["findings"]
               if item["code"] == "csat.low-response-rate"]
        self.assertEqual(len(low), 1)
        self.assertEqual(low[0]["severity"], "warning")

    def test_response_rate_below_10_errors(self):
        rows = good_rows(1)
        for index in range(10):
            rows.append(rating("O-%d" % index,
                               "T-O%d" % index, "offered",
                               "2026-12-01 09:00", "Ana"))
        code, report = self.findings_for(to_csv(rows))
        self.assertAlmostEqual(report["response_rate"], 9.09,
                               places=2)
        low = [item for item in report["findings"]
               if item["code"] == "csat.low-response-rate"]
        self.assertEqual(len(low), 1)
        self.assertEqual(low[0]["severity"], "error")

    def test_late_rating_exactly_28_days_not_late(self):
        rows = [rating("R-1", "T-1", "good",
                       "2026-11-29 00:00", "Ana",
                       comment="Good",
                       solved="2026-11-01 00:00")]
        code, report = self.findings_for(to_csv(rows))
        codes = [item["code"] for item in report["findings"]]
        self.assertNotIn("csat.late-rating", codes)

    def test_late_rating_28_days_plus_1_second_is_late(self):
        rows = [rating("R-1", "T-1", "good",
                       "2026-11-29 00:00:01", "Ana",
                       comment="Good",
                       solved="2026-11-01 00:00")]
        code, report = self.findings_for(to_csv(rows))
        codes = [item["code"] for item in report["findings"]]
        self.assertIn("csat.late-rating", codes)

    def test_zero_rated_tickets_prints_na(self):
        rows = [rating("O-1", "T-O1", "offered",
                       "2026-12-01 09:00", "Ana"),
                rating("U-1", "T-U1", "unoffered",
                       "2026-12-01 09:00", "Ana")]
        code, text = self.run_text(to_csv(rows))
        self.assertEqual(code, 0)
        self.assertIn("n/a", text)
        self.assertIn("csat.no-ratings", text)
        code, report = self.findings_for(to_csv(rows))
        codes = [item["code"] for item in report["findings"]]
        self.assertNotIn("csat.low-score", codes)
        self.assertNotIn("csat.agent-outlier", codes)
        self.assertNotIn("csat.group-concentration", codes)

    def test_one_rated_ticket_small_sample_no_outlier(self):
        rows = good_rows(1)
        code, report = self.findings_for(to_csv(rows))
        codes = [item["code"] for item in report["findings"]]
        self.assertIn("csat.small-sample", codes)
        self.assertNotIn("csat.agent-outlier", codes)
        small = [item for item in report["findings"]
                 if item["code"] == "csat.small-sample"][0]
        self.assertEqual(small["severity"], "info")

    def test_agent_exactly_10_rated_gap_exactly_15_flagged(self):
        rows = good_rows(10, assignee="Ben", start=1)
        rows[0]["score"] = "bad"
        rows[1]["score"] = "bad"
        rows[2]["score"] = "bad"
        rows = good_rows(10, assignee="Ana", start=100) + rows
        code, report = self.findings_for(to_csv(rows))
        self.assertEqual(report["csat"], 85.0)
        outliers = [item for item in report["findings"]
                    if item["code"] == "csat.agent-outlier"]
        self.assertEqual(len(outliers), 1)
        self.assertIn("Ben", outliers[0]["message"])

    def test_agent_gap_14_99_not_flagged(self):
        rows = good_rows(10, assignee="Ben", start=1)
        rows[0]["score"] = "bad"
        rows[1]["score"] = "bad"
        rows[2]["score"] = "bad"
        rows = good_rows(10, assignee="Ana", start=100) + rows
        code, report = self.findings_for(
            to_csv(rows), ["--agent-gap", "15.01"])
        codes = [item["code"] for item in report["findings"]]
        self.assertNotIn("csat.agent-outlier", codes)

    def test_agent_below_min_not_flagged(self):
        rows = good_rows(9, assignee="Ben", start=1)
        for row in rows:
            row["score"] = "bad"
        rows = good_rows(11, assignee="Ana", start=100) + rows
        code, report = self.findings_for(to_csv(rows))
        codes = [item["code"] for item in report["findings"]]
        self.assertNotIn("csat.agent-outlier", codes)

    def test_score_values_normalize(self):
        rows = [rating("R-1", "T-1", "Good",
                       "2026-12-01 09:00", "Ana",
                       comment="Good"),
                rating("R-2", "T-2", "GOOD",
                       "2026-12-01 09:00", "Ana",
                       comment="Good"),
                rating("R-3", "T-3", " good ",
                       "2026-12-01 09:00", "Ana",
                       comment="Good")]
        code, report = self.findings_for(to_csv(rows))
        self.assertEqual(report["csat"], 100.0)
        codes = [item["code"] for item in report["findings"]]
        self.assertNotIn("csat.invalid-score", codes)

    def test_bad_whitespace_comment_counts_as_without(self):
        rows = bad_rows(3, comment="   ", start=1)
        rows[2]["comment"] = "Real comment"
        code, report = self.findings_for(to_csv(rows))
        without = [item for item in report["findings"]
                   if item["code"]
                   == "csat.bad-without-comment"]
        self.assertEqual(len(without), 1)
        self.assertEqual(without[0]["count"], 2)

    def test_bad_whitespace_comment_at_threshold_passes(self):
        rows = bad_rows(2, comment="   ", start=1)
        rows[1]["comment"] = "Real comment"
        code, report = self.findings_for(to_csv(rows))
        codes = [item["code"] for item in report["findings"]]
        self.assertNotIn("csat.bad-without-comment", codes)

    def test_good_without_comment_never_flagged(self):
        rows = [rating("R-1", "T-1", "good",
                       "2026-12-01 09:00", "Ana", comment=""),
                rating("R-2", "T-2", "bad",
                       "2026-12-01 09:00", "Ana",
                       comment="Bad", reason="Slow response")]
        code, report = self.findings_for(to_csv(rows))
        codes = [item["code"] for item in report["findings"]]
        self.assertNotIn("csat.bad-without-comment", codes)

    def test_duplicate_ticket_latest_counts(self):
        rows = [rating("R-1", "T-1", "good",
                       "2026-12-01 09:00", "Ana",
                       comment="Good"),
                rating("R-2", "T-1", "bad",
                       "2026-12-03 09:00", "Ana",
                       comment="Bad", reason="Slow response"),
                rating("R-3", "T-2", "good",
                       "2026-12-02 09:00", "Ana",
                       comment="Good")]
        code, report = self.findings_for(to_csv(rows))
        self.assertEqual(report["csat"], 50.0)
        dup = [item for item in report["findings"]
               if item["code"] == "csat.duplicate-ticket"]
        self.assertEqual(len(dup), 1)
        self.assertEqual(dup[0]["severity"], "error")
        self.assertEqual(dup[0]["count"], 2)
        example_ids = [item["rating_id"]
                       for item in dup[0]["examples"]]
        self.assertEqual(example_ids, ["R-1", "R-2"])

    def test_tickets_absent_note(self):
        rows = good_rows(1)
        code, text = self.run_text(to_csv(rows))
        self.assertIn("follow-up check skipped (no tickets "
                      "file)", text)

    def test_missing_optional_columns_skip_with_note(self):
        header = "rating_id,ticket_id,score,created_at,assignee"
        content = (header + "\n"
                   "R-1,T-1,good,2026-12-01 09:00,Ana\n"
                   "R-2,T-2,bad,2026-12-01 09:00,Ana\n")
        code, text = self.run_text(content)
        self.assertEqual(code, 0)
        self.assertIn("bad-without-comment check skipped "
                      "(no comment column)", text)
        self.assertIn("bad-without-reason check skipped "
                      "(no reason column)", text)
        self.assertIn("late-rating check skipped "
                      "(no ticket_solved_at column)", text)

    def test_scale_map_maps_numeric_scores(self):
        rows = [rating("R-1", "T-1", "3",
                       "2026-12-01 09:00", "Ana",
                       comment="Bad", reason="Slow response"),
                rating("R-2", "T-2", "4",
                       "2026-12-01 09:00", "Ana",
                       comment="Good"),
                rating("R-3", "T-3", "0",
                       "2026-12-01 09:00", "Ana"),
                rating("R-4", "T-4", "6",
                       "2026-12-01 09:00", "Ana")]
        code, report = self.findings_for(
            to_csv(rows), ["--scale-map", "1-3:bad,4-5:good"])
        self.assertEqual(report["csat"], 50.0)
        invalid = [item for item in report["findings"]
                   if item["code"] == "csat.invalid-score"]
        self.assertEqual(len(invalid), 2)

    def test_numeric_score_without_scale_map_errors(self):
        rows = [rating("R-1", "T-1", "4",
                       "2026-12-01 09:00", "Ana",
                       comment="Good")]
        code, report = self.findings_for(to_csv(rows))
        invalid = [item for item in report["findings"]
                   if item["code"] == "csat.invalid-score"]
        self.assertEqual(len(invalid), 1)
        self.assertIn("pass --scale-map", invalid[0]["message"])

    def test_bom_crlf_quoted_commas_parse(self):
        content = ("\ufeff" + HEADER + "\r\n"
                   'R-1,T-1,good,2026-12-01 09:00,Ana,'
                   '"Fixed it, thanks!",,Support,email,normal,,'
                   '2026-11-30 08:00,2026-11-30 12:00,30,180,'
                   'user@example.com\r\n'
                   'R-2,T-2,bad,2026-12-01 09:00,Ana,'
                   '"Still broken, see ticket",Slow response,'
                   'Support,email,normal,,2026-11-30 08:00,'
                   '2026-11-30 12:00,30,180,user@example.com\r\n')
        code, report = self.findings_for(content)
        self.assertEqual(report["rows_read"], 2)
        self.assertEqual(report["csat"], 50.0)
        codes = [item["code"] for item in report["findings"]]
        self.assertNotIn("csat.invalid-score", codes)

    def test_future_as_of_no_expired_offered(self):
        rows = [rating("O-1", "T-O1", "offered",
                       "2026-12-09 09:00", "Ana")]
        path = self.write_file(to_csv(rows))
        code, stdout, _stderr = self.run_cli(
            [path, "--as-of", "2027-01-01", "--json"])
        report = json.loads(stdout)
        codes = [item["code"] for item in report["findings"]]
        self.assertNotIn("csat.offered-expired", codes)
        self.assertEqual(code, 0)


class CheckTests(CliTestCase):
    """One test per remaining check."""

    def test_invalid_score_value(self):
        rows = [rating("R-1", "T-1", "meh",
                       "2026-12-01 09:00", "Ana")]
        code, report = self.findings_for(to_csv(rows))
        invalid = [item for item in report["findings"]
                   if item["code"] == "csat.invalid-score"]
        self.assertEqual(len(invalid), 1)
        self.assertEqual(invalid[0]["severity"], "error")

    def test_bad_without_reason_per_row(self):
        rows = [rating("R-1", "T-1", "bad",
                       "2026-12-01 09:00", "Ana",
                       comment="Bad", reason=""),
                rating("R-2", "T-2", "bad",
                       "2026-12-01 09:00", "Ana",
                       comment="Bad", reason="Slow response")]
        code, report = self.findings_for(to_csv(rows))
        missing = [item for item in report["findings"]
                   if item["code"] == "csat.bad-without-reason"]
        self.assertEqual(len(missing), 1)

    def test_reason_map_merges_with_existing_label(self):
        rows = bad_rows(1, reason="took too long")
        rows += bad_rows(1, start=2, reason="Slow response")
        args = ["--reason-map", "took too long:Slow response"]
        code, report = self.findings_for(to_csv(rows), args)
        self.assertEqual(code, 0)
        self.assertEqual(report["bad_reasons"], [
            {"reason": "Slow response", "count": 2}])
        code, text = self.run_text(to_csv(rows), args)
        self.assertRegex(text, r"(?m)^Slow response +2$")
        self.assertNotIn("took too long", text)

    def test_reason_map_only_changes_the_reasons_table(self):
        rows = bad_rows(1, reason="  SLOW ")
        rows += bad_rows(1, start=2, reason="Late")
        rows += bad_rows(1, start=3, reason="Slow delivery")
        rows += bad_rows(1, start=4, reason=" ")
        content = to_csv(rows)
        path = self.write_file(content)
        args = [path, "--as-of", "2026-12-10", "--json"]
        _, before, _ = self.run_cli(args)
        code, after, _ = self.run_cli(args + [
            "--reason-map",
            " slow : Slow response , LATE:Slow response"])
        self.assertEqual(code, 0)
        expected = json.loads(before)
        expected["bad_reasons"] = [
            {"reason": "Slow response", "count": 2},
            {"reason": "Slow delivery", "count": 1}]
        self.assertEqual(json.loads(after), expected)

    def test_last_mapping_wins_without_chaining(self):
        code, report = self.findings_for(
            to_csv(bad_rows(1, reason="slow")),
            ["--reason-map", "slow:Wait,SLOW:Late,Late:Other"])
        self.assertEqual(code, 0)
        self.assertEqual(report["bad_reasons"], [
            {"reason": "Late", "count": 1}])

    def test_group_concentration_by_group(self):
        rows = bad_rows(5, assignee="Ana", start=1,
                        group="Billing")
        rows += good_rows(5, assignee="Ana", start=100,
                          )
        for row in rows[5:]:
            row["group"] = "Billing"
        rows += good_rows(5, assignee="Ben", start=200)
        code, report = self.findings_for(
            to_csv(rows), ["--group-by", "group"])
        concentrated = [item for item in report["findings"]
                        if item["code"]
                        == "csat.group-concentration"]
        self.assertEqual(len(concentrated), 1)
        self.assertIn("Billing", concentrated[0]["message"])

    def test_group_concentration_below_thresholds_passes(self):
        rows = bad_rows(4, assignee="Ana", start=1)
        rows += good_rows(6, assignee="Ana", start=100)
        code, report = self.findings_for(
            to_csv(rows), ["--group-by", "group"])
        codes = [item["code"] for item in report["findings"]]
        self.assertNotIn("csat.group-concentration", codes)

    def test_offered_expired_info(self):
        rows = [rating("O-1", "T-O1", "offered",
                       "2026-10-01 09:00", "Ana")]
        code, report = self.findings_for(to_csv(rows))
        expired = [item for item in report["findings"]
                   if item["code"] == "csat.offered-expired"]
        self.assertEqual(len(expired), 1)
        self.assertEqual(expired[0]["severity"], "info")

    def test_offered_with_comment_warns(self):
        rows = [rating("O-1", "T-O1", "offered",
                       "2026-12-01 09:00", "Ana",
                       comment="Please call me")]
        code, report = self.findings_for(to_csv(rows))
        flagged = [item for item in report["findings"]
                   if item["code"]
                   == "csat.offered-with-comment"]
        self.assertEqual(len(flagged), 1)

    def test_offered_without_comment_passes(self):
        rows = [rating("O-1", "T-O1", "offered",
                       "2026-12-01 09:00", "Ana")]
        code, report = self.findings_for(to_csv(rows))
        codes = [item["code"] for item in report["findings"]]
        self.assertNotIn("csat.offered-with-comment", codes)

    def test_unassigned_rated_warns(self):
        rows = [rating("R-1", "T-1", "good",
                       "2026-12-01 09:00", "",
                       comment="Good")]
        code, report = self.findings_for(to_csv(rows))
        flagged = [item for item in report["findings"]
                   if item["code"] == "csat.unassigned-rated"]
        self.assertEqual(len(flagged), 1)

    def test_bad_no_followup_with_tickets_file(self):
        rows = [rating("R-1", "T-1", "bad",
                       "2026-12-02 09:00", "Ana",
                       comment="Bad", reason="Slow response"),
                rating("R-2", "T-2", "bad",
                       "2026-12-02 09:00", "Ana",
                       comment="Bad", reason="Slow response"),
                rating("R-3", "T-3", "bad",
                       "2026-12-02 09:00", "Ana",
                       comment="Bad", reason="Slow response")]
        tickets = ("ticket_id,status,last_reply_at,reopened_at\n"
                   "T-1,solved,2026-12-03 09:00,\n"
                   "T-2,solved,,2026-12-04 09:00\n"
                   "T-3,solved,,\n")
        tickets_path = self.write_file(tickets)
        code, report = self.findings_for(
            to_csv(rows), ["--tickets", tickets_path])
        flagged = [item for item in report["findings"]
                   if item["code"] == "csat.bad-no-followup"]
        self.assertEqual(len(flagged), 1)
        self.assertIn("T-3", flagged[0]["message"])

    def test_bad_no_followup_missing_ticket_skipped(self):
        rows = [rating("R-1", "T-99", "bad",
                       "2026-12-02 09:00", "Ana",
                       comment="Bad", reason="Slow response")]
        tickets = ("ticket_id,status,last_reply_at,reopened_at\n"
                   "T-1,solved,2026-12-03 09:00,\n")
        tickets_path = self.write_file(tickets)
        code, report = self.findings_for(
            to_csv(rows), ["--tickets", tickets_path])
        codes = [item["code"] for item in report["findings"]]
        self.assertNotIn("csat.bad-no-followup", codes)

    def test_malformed_row_reported_and_skipped(self):
        content = (HEADER + "\n"
                   "R-1,T-1,good,2026-12-01 09:00,Ana,Good,,"
                   "Support,email,normal,,2026-11-30 08:00,"
                   "2026-11-30 12:00,30,180,user@example.com\n"
                   "R-2,T-2,bad\n"
                   "R-3,T-3,good,2026-12-01 09:00,Ana,Good,,"
                   "Support,email,normal,,2026-11-30 08:00,"
                   "2026-11-30 12:00,30,180,user@example.com\n")
        code, report = self.findings_for(content)
        self.assertEqual(report["rows_read"], 2)
        malformed = [item for item in report["findings"]
                     if item["code"] == "csat.malformed-row"]
        self.assertEqual(len(malformed), 1)


class ExitCodeTests(CliTestCase):
    """Exit codes and file errors."""

    def test_missing_required_column_exits_2(self):
        content = ("rating_id,ticket_id,score,created_at\n"
                   "R-1,T-1,good,2026-12-01 09:00\n")
        path = self.write_file(content)
        code, stdout, stderr = self.run_cli([path])
        self.assertEqual(code, 2)
        self.assertIn("assignee", stderr)

    def test_missing_file_exits_2(self):
        code, stdout, stderr = self.run_cli(["no-such-file.csv"])
        self.assertEqual(code, 2)
        self.assertIn("cannot read", stderr)

    def test_unparseable_created_date_exits_2(self):
        rows = [rating("R-1", "T-1", "good",
                       "not-a-date", "Ana")]
        path = self.write_file(to_csv(rows))
        code, stdout, stderr = self.run_cli([path])
        self.assertEqual(code, 2)
        self.assertIn("created_at", stderr)

    def test_unparseable_solved_date_exits_2(self):
        rows = [rating("R-1", "T-1", "good",
                       "2026-12-01 09:00", "Ana",
                       solved="not-a-date")]
        path = self.write_file(to_csv(rows))
        code, stdout, stderr = self.run_cli([path])
        self.assertEqual(code, 2)
        self.assertIn("ticket_solved_at", stderr)

    def test_check_fails_on_error_only(self):
        rows = [rating("R-1", "T-1", "meh",
                       "2026-12-01 09:00", "Ana")]
        path = self.write_file(to_csv(rows))
        code, _out, _err = self.run_cli(
            [path, "--as-of", "2026-12-10", "--check"])
        self.assertEqual(code, 1)

    def test_strict_fails_on_warnings(self):
        path = os.path.join(REPO, "examples",
                            "warnings-only.csv")
        code, _out, _err = self.run_cli(
            [path, "--as-of", "2026-12-10", "--check",
             "--strict"])
        self.assertEqual(code, 1)
        code, _out, _err = self.run_cli(
            [path, "--as-of", "2026-12-10", "--check"])
        self.assertEqual(code, 0)

    def test_strict_passes_on_info_only(self):
        rows = good_rows(1)
        path = self.write_file(to_csv(rows))
        code, _out, _err = self.run_cli(
            [path, "--as-of", "2026-12-10", "--check",
             "--strict"])
        self.assertEqual(code, 0)

    def test_out_writes_file(self):
        source = os.path.join(REPO, "examples", "clean.csv")
        out_path = os.path.join(
            tempfile.gettempdir(), "csat-out.txt")
        self.temp_files.append(out_path)
        code, _out, _err = self.run_cli(
            [source, "--as-of", "2026-12-10", "--out",
             out_path])
        self.assertEqual(code, 0)
        with open(out_path, encoding="utf-8") as handle:
            self.assertIn("All ratings clean.", handle.read())

    def test_bad_reason_map_exits_2(self):
        path = self.write_file(to_csv(bad_rows(1)))
        for spec in ("slow", " :Slow response", "slow: ", "a:b,"):
            with self.subTest(spec=spec):
                code, stdout, stderr = self.run_cli(
                    [path, "--reason-map", spec])
                self.assertEqual(code, 2)
                self.assertEqual(stdout, "")
                self.assertIn("--reason-map", stderr)

    def test_bad_scale_map_exits_2(self):
        rows = good_rows(1)
        path = self.write_file(to_csv(rows))
        code, stdout, stderr = self.run_cli(
            [path, "--scale-map", "1-3:great"])
        self.assertEqual(code, 2)


class ExampleFileTests(CliTestCase):
    """The shipped example files behave as documented."""

    def test_sample_counts(self):
        path = os.path.join(REPO, "examples", "sample.csv")
        code, stdout, _stderr = self.run_cli(
            [path, "--as-of", "2026-12-10", "--json"])
        report = json.loads(stdout)
        self.assertEqual(report["rows_read"], 31)
        self.assertEqual(report["rated"], 28)
        self.assertEqual(report["good"], 20)
        self.assertEqual(report["bad"], 8)
        self.assertEqual(report["csat"], 71.43)
        self.assertEqual(report["response_rate"], 96.55)
        self.assertEqual(len(report["findings"]), 11)
        self.assertEqual(report["errors"], 1)
        self.assertEqual(report["warnings"], 9)
        self.assertEqual(report["infos"], 1)
        self.assertEqual(report["verdict"], "FAIL")

    def test_unmatched_reason_map_keeps_sample_counts(self):
        path = os.path.join(REPO, "examples", "sample.csv")
        code, stdout, _ = self.run_cli([
            path, "--as-of", "2026-12-10", "--json",
            "--reason-map", "took too long:Slow response"])
        self.assertEqual(code, 0)
        reasons = json.loads(stdout)["bad_reasons"]
        self.assertEqual(sum(r["count"] for r in reasons), 6)
        self.assertEqual(reasons[0], {
            "reason": "Slow response", "count": 4})

    def test_sample_with_tickets_adds_three_followups(self):
        path = os.path.join(REPO, "examples", "sample.csv")
        tickets = os.path.join(REPO, "examples", "tickets.csv")
        code, stdout, _stderr = self.run_cli(
            [path, "--as-of", "2026-12-10", "--json",
             "--tickets", tickets])
        report = json.loads(stdout)
        self.assertEqual(len(report["findings"]), 14)
        flagged = [item for item in report["findings"]
                   if item["code"] == "csat.bad-no-followup"]
        self.assertEqual(len(flagged), 3)

    def test_clean_has_zero_findings(self):
        path = os.path.join(REPO, "examples", "clean.csv")
        code, stdout, _stderr = self.run_cli(
            [path, "--as-of", "2026-12-10", "--json", "--check"])
        report = json.loads(stdout)
        self.assertEqual(code, 0)
        self.assertEqual(len(report["findings"]), 0)
        self.assertEqual(report["csat"], 91.67)
        self.assertEqual(report["verdict"], "PASS")

    def test_warnings_only_counts(self):
        path = os.path.join(REPO, "examples",
                            "warnings-only.csv")
        code, stdout, _stderr = self.run_cli(
            [path, "--as-of", "2026-12-10", "--json"])
        report = json.loads(stdout)
        self.assertEqual(len(report["findings"]), 1)
        self.assertEqual(report["errors"], 0)
        self.assertEqual(report["warnings"], 1)
        self.assertEqual(report["csat"], 80.0)
        self.assertEqual(report["verdict"], "WARN")


if __name__ == "__main__":
    unittest.main()
