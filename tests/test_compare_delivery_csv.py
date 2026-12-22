"""Compatibility exercise for the standalone, read-only CSV example."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.compare_delivery_csv import compare, main
from tablebranch.demo import run_demo


SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "delivery-log.csv"
HEADER = "team,session,event_id,recipient,status\n"


class DeliveryCSV(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        run_demo(cls.root / "harbor")
        cls.database = cls.root / "harbor" / "campaign.sqlite"

    def sheet(self, rows):
        path = self.root / (self._testMethodName + ".csv")
        path.write_text(rows, encoding="utf-8-sig", newline="\r\n")
        return path

    def test_real_saved_play_matches_without_writes_or_body(self):
        sheet = self.sheet(SAMPLE.read_text(encoding="utf-8"))
        before = self.database.read_bytes(), sheet.read_bytes()
        report = compare(self.database, sheet, "heron", 5)
        self.assertFalse(report["needs_review"])
        self.assertEqual(report["rows"][0], {"line": 2, "result": "matched",
                                             "recipient": "recipient-01", "ledger_status": "unconfirmed"})
        self.assertEqual(report["rows"][-2]["corrects_line"], 5)
        self.assertEqual(report["rows"][-1]["corrects_line"], 6)
        self.assertEqual(report["ledger_without_match"], [])
        self.assertEqual(before, (self.database.read_bytes(), sheet.read_bytes()))
        output = json.dumps(report, ensure_ascii=False)
        for secret in ("서문", "동문", "서아", "은호", "seoa", "eunho", "event-26", "heron"):
            self.assertNotIn(secret, output)

    def test_false_confirmation_and_recipient_or_session_scope(self):
        sheet = self.sheet(HEADER + "heron,5,event-26,seoa,delivered\n"
                                    "heron,5,event-26,eunho,unconfirmed\n"
                                    "cormorant,5,event-27,seoa,delivered\n"
                                    "heron,4,event-27,seoa,delivered\n"
                                    "heron,5,event-27,private-person,delivered\n"
                                    "heron,5,event-09,seoa,delivered\n")
        report = compare(self.database, sheet, "heron", "5")
        self.assertTrue(report["needs_review"])
        self.assertEqual([row["result"] for row in report["rows"]],
                         ["status_mismatch", "no_matching_recipient_event", "wrong_team_or_session",
                          "wrong_team_or_session", "unknown_recipient", "no_matching_recipient_event"])
        self.assertEqual(report["rows"][0]["ledger_status"], "unconfirmed")
        self.assertTrue(all(row["ledger_status"] is None for row in report["rows"][1:]))
        self.assertNotIn("private-person", json.dumps(report))

    def test_duplicate_and_conflicting_rows_are_all_held(self):
        sheet = self.sheet(HEADER + "heron,5,event-29,seoa,corrected\n"
                                    "heron,5,event-29,seoa,corrected\n"
                                    "heron,5,event-28,seoa,delivered\n"
                                    "heron,5,event-28,seoa,unconfirmed\n"
                                    "heron,5,event-27,seoa,delivered\n"
                                    "heron,5,event-27,seoa,=PRIVATE()\n")
        report = compare(self.database, sheet, "heron", 5)
        self.assertEqual([row["result"] for row in report["rows"]],
                         ["duplicate_row", "duplicate_row", "conflicting_rows",
                          "conflicting_rows", "conflicting_rows", "invalid_status"])
        self.assertTrue(all(row["ledger_status"] is None for row in report["rows"]))
        self.assertNotIn("PRIVATE", json.dumps(report))

    def test_missing_cells_and_ledger_entries_need_review(self):
        sheet = self.sheet(HEADER + "heron,5,event-26,seoa\n"
                                    "heron,5,event-27,seoa,delivered\n")
        report = compare(self.database, sheet, "heron", 5)
        self.assertTrue(report["needs_review"])
        self.assertEqual(report["rows"][0]["result"], "invalid_column_count")
        self.assertEqual(report["rows"][1]["result"], "matched")
        self.assertEqual(sum(row["count"] for row in report["ledger_without_match"]), 6)

    def test_cli_failure_codes_and_redacted_errors(self):
        def run(path, team="heron", session="5", database=self.database):
            stdout, stderr = StringIO(), StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(["--db", str(database), "--csv", str(path),
                             "--team", team, "--session", session])
            self.assertEqual(stderr.getvalue(), "")
            return code, json.loads(stdout.getvalue())

        self.assertEqual(run(SAMPLE)[0], 0)
        self.assertEqual(run(SAMPLE, session="4")[0], 1)
        path = self.sheet(HEADER.rstrip() + ",private-email\n")
        self.assertEqual(run(path), (2, {"gm_only": True, "error": "invalid_header"}))
        path.write_bytes(b'\xff')
        self.assertEqual(run(path), (2, {"gm_only": True, "error": "unreadable_input_or_project"}))
        path.write_text(HEADER + 'heron,5,"unclosed')
        self.assertEqual(run(path), (2, {"gm_only": True, "error": "unreadable_input_or_project"}))
        path.write_text(HEADER)
        self.assertEqual(run(path), (2, {"gm_only": True, "error": "empty_csv"}))
        self.assertEqual(run(SAMPLE, "private-team")[1]["error"], "team_or_project_unavailable")
        self.assertEqual(run(SAMPLE, session="555")[1]["error"], "unknown_session")
        missing = self.root / "missing.sqlite"
        self.assertEqual(run(SAMPLE, database=missing)[0], 2)
        self.assertFalse(missing.exists())


if __name__ == "__main__":
    unittest.main()
