#!/usr/bin/env python3
"""Offline checks for the coverage keys and the finished-text artifact check.

Every fixture here is invented. Tests labelled analog mirror a failure type from
an earlier pilot; they do not reproduce pilot text. The checks match declared
terms and sentences, so they cannot judge whether declared items are the right
ones or whether the text is true.
"""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("validate_evidence_v51_tests", ROOT / "scripts" / "validate_evidence.py")
ve = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ve)

CONFLICT_SENTENCE = "The notice gives March 3, the ledger gives April 9; the two dates conflict, so both are shown."
CLEAN = (
    "The late fee is $15 after the 30-day grace period.\n"
    "Confirmed funding is not stated in the sources.\n"
    + CONFLICT_SENTENCE + "\n"
    "The sources do not show a delivery record, so that status is unknown.\n"
)


def base_trace():
    return {
        "status": "complete",
        "decisions": [
            {
                "id": "D1",
                "decision": "Use the ledger totals for the grant summary.",
                "basis": "evidence",
                "evidence": ["S1"],
                "check": "Recount the ledger lines.",
                "check_status": "passed",
                "result": "Recount matched both ledger totals.",
            },
            {
                "id": "D2",
                "decision": "Quote the late fee from the renewal notice.",
                "basis": "evidence",
                "evidence": ["S2"],
                "check": "Compare the quoted amount with the notice text.",
                "check_status": "passed",
                "result": "Amount matched the notice text.",
            },
        ],
        "sources": [
            {"id": "S1", "url": "local://ledger/pine-street.csv", "title": "Pine Street ledger", "role": "evidence", "inspection": "local"},
            {"id": "S2", "url": "local://notice/renewal.txt", "title": "Renewal notice", "role": "evidence", "inspection": "opened"},
        ],
    }


def covered_trace():
    trace = base_trace()
    trace["required_items"] = [
        {"id": "late_fee", "terms": ["late fee", "$15"], "status": "present", "evidence": ["S2"]},
        {"id": "funding", "terms": ["confirmed funding"], "status": "unknown"},
    ]
    trace["conflicts"] = [
        {"id": "date", "terms": ["March 3", "April 9"], "status": "disclosed", "evidence": ["S1", "S2"]},
    ]
    trace["negative_claims"] = [
        {"id": "delivery", "terms": ["delivery record"], "status": "unknown"},
    ]
    return trace


def codes(issues):
    return [issue["code"] for issue in issues]


class CoverageStructureTests(unittest.TestCase):
    def test_trace_without_coverage_keys_is_unchanged(self):
        result = ve.validate_trace(base_trace())
        self.assertTrue(result["ok"], result["issues"])
        self.assertEqual(result["status"], "verified")
        self.assertEqual(ve.validate_artifact(CLEAN, base_trace()), [])

    def test_covered_trace_is_structurally_valid(self):
        result = ve.validate_trace(covered_trace())
        self.assertTrue(result["ok"], result["issues"])
        self.assertEqual(result["status"], "verified")

    def test_present_item_needs_inspected_evidence(self):
        trace = covered_trace()
        trace["required_items"][0]["evidence"] = []
        self.assertIn("required_item_without_inspected_evidence", codes(ve.validate_trace(trace)["issues"]))

    def test_sourced_negative_needs_inspected_evidence(self):
        trace = covered_trace()
        trace["negative_claims"] = [{"id": "refund", "terms": ["refund"], "status": "sourced", "evidence": []}]
        self.assertIn("negative_claim_without_inspected_evidence", codes(ve.validate_trace(trace)["issues"]))

    def test_conflict_needs_inspected_evidence(self):
        trace = covered_trace()
        trace["conflicts"][0]["evidence"] = []
        self.assertIn("conflict_without_inspected_evidence", codes(ve.validate_trace(trace)["issues"]))

    def test_malformed_items_are_rejected(self):
        trace = covered_trace()
        trace["required_items"] = [{"id": "x", "terms": [], "status": "present", "evidence": ["S2"]}]
        self.assertIn("invalid_required_item", codes(ve.validate_trace(trace)["issues"]))
        trace = covered_trace()
        trace["negative_claims"] = [{"id": "y", "terms": ["refund"], "status": "maybe"}]
        self.assertIn("invalid_negative_claim", codes(ve.validate_trace(trace)["issues"]))
        trace = covered_trace()
        trace["conflicts"] = "none"
        self.assertIn("invalid_conflicts", codes(ve.validate_trace(trace)["issues"]))


class ArtifactCheckTests(unittest.TestCase):
    def test_clean_finished_text_passes(self):
        self.assertEqual(ve.validate_artifact(CLEAN, covered_trace()), [])

    def test_omitted_present_item_is_flagged(self):
        text = CLEAN.replace("The late fee is $15 after the 30-day grace period.\n", "The grace period is 30 days.\n")
        self.assertIn("required_term_missing", codes(ve.validate_artifact(text, covered_trace())))

    def test_unknown_item_stated_as_fact_is_flagged(self):
        text = CLEAN.replace("Confirmed funding is not stated in the sources.", "Confirmed funding is $1,310.")
        self.assertIn("required_item_asserted", codes(ve.validate_artifact(text, covered_trace())))

    def test_unknown_item_left_unmentioned_is_flagged(self):
        text = CLEAN.replace("Confirmed funding is not stated in the sources.\n", "")
        self.assertIn("required_item_not_disclosed", codes(ve.validate_artifact(text, covered_trace())))

    def test_bare_negative_is_flagged_when_declared_unknown(self):
        text = CLEAN.replace(
            "The sources do not show a delivery record, so that status is unknown.",
            "No delivery record is on file.",
        )
        self.assertIn("negative_claim_asserted", codes(ve.validate_artifact(text, covered_trace())))

    def test_conflict_with_one_side_is_flagged(self):
        text = CLEAN.replace(CONFLICT_SENTENCE, "The notice gives March 3.")
        self.assertIn("conflict_term_missing", codes(ve.validate_artifact(text, covered_trace())))

    def test_conflict_without_conflict_wording_is_flagged(self):
        text = CLEAN.replace(CONFLICT_SENTENCE, "The notice gives March 3 and the ledger gives April 9.")
        self.assertIn("conflict_not_disclosed", codes(ve.validate_artifact(text, covered_trace())))

    def test_resolved_conflict_with_reason_passes(self):
        trace = covered_trace()
        trace["conflicts"][0]["status"] = "resolved"
        text = CLEAN.replace(CONFLICT_SENTENCE, "April 9 is used because the ledger supersedes the March 3 notice date.")
        self.assertEqual(ve.validate_artifact(text, trace), [])

    def test_resolved_conflict_without_reason_is_flagged(self):
        trace = covered_trace()
        trace["conflicts"][0]["status"] = "resolved"
        text = CLEAN.replace(CONFLICT_SENTENCE, "The ledger date is April 9.")
        self.assertIn("conflict_not_resolved", codes(ve.validate_artifact(text, trace)))

    def test_internal_notes_are_flagged(self):
        text = CLEAN + "Late fee source [S2]. Rubric score: pass. TODO confirm the grace period.\n"
        found = codes(ve.validate_artifact(text, covered_trace()))
        self.assertIn("internal_note_source_id_marker", found)
        self.assertIn("internal_note_process_note", found)
        self.assertIn("internal_note_placeholder", found)

    def test_unknown_if_mentioned_passes_when_absent(self):
        trace = base_trace()
        trace["negative_claims"] = [{"id": "fee", "terms": ["late fee"], "status": "unknown_if_mentioned"}]
        self.assertEqual(ve.validate_artifact("The grace period is 30 days.\n", trace), [])

    def test_unknown_if_mentioned_flags_a_bare_assertion(self):
        trace = base_trace()
        trace["negative_claims"] = [{"id": "fee", "terms": ["late fee"], "status": "unknown_if_mentioned"}]
        self.assertIn("negative_claim_asserted", codes(ve.validate_artifact("No late fee applies this year.\n", trace)))

    def test_not_approved_wording_counts_as_unknown(self):
        trace = base_trace()
        trace["negative_claims"] = [{"id": "fee", "terms": ["late fee"], "status": "unknown_if_mentioned"}]
        self.assertEqual(ve.validate_artifact("A late fee was not approved, so none is set.\n", trace), [])

    def test_unresolved_conflict_in_copy_is_flagged(self):
        trace = base_trace()
        trace["conflicts"] = [{"id": "event", "terms": ["2026-01-17"], "status": "unresolved", "evidence": ["S1"]}]
        self.assertIn("conflict_term_in_copy", codes(ve.validate_artifact("The event is on 2026-01-17.\n", trace)))

    def test_unresolved_conflict_absent_from_copy_passes(self):
        trace = base_trace()
        trace["conflicts"] = [{"id": "event", "terms": ["2026-01-17"], "status": "unresolved", "evidence": ["S1"]}]
        self.assertEqual(ve.validate_artifact("The event date will be confirmed.\n", trace), [])


class WordingAndMarkerTests(unittest.TestCase):
    def test_did_not_approve_wording_counts_as_unknown(self):
        trace = base_trace()
        trace["negative_claims"] = [{"id": "fee", "terms": ["late fee"], "status": "unknown_if_mentioned"}]
        self.assertEqual(ve.validate_artifact("The board did not approve a late fee this year.\n", trace), [])

    def test_bare_no_applies_is_still_flagged_with_did_not_wording_present(self):
        trace = base_trace()
        trace["negative_claims"] = [{"id": "fee", "terms": ["late fee"], "status": "unknown_if_mentioned"}]
        self.assertIn("negative_claim_asserted", codes(ve.validate_artifact("No late fee applies this year.\n", trace)))

    def test_editor_note_marker_is_flagged(self):
        text = "Editor's note (not for members): the reminder omits the fee.\n"
        self.assertIn("internal_note_process_note", codes(ve.validate_artifact(text, base_trace())))

    def test_heading_alone_is_not_a_disclosure(self):
        trace = base_trace()
        trace["required_items"] = [{"id": "funding_total", "terms": ["funding"], "status": "unknown"}]
        self.assertIn("required_item_not_disclosed", codes(ve.validate_artifact("## Funding\n\nThe budget totals $2,650.\n", trace)))

class ScopeTests(unittest.TestCase):
    def test_changes_only_scope_needs_no_unchanged_fee(self):
        trace = base_trace()
        trace["required_items"] = [
            {"id": "deadline_change", "terms": ["March 31"], "status": "present"},
            {"id": "membership_year", "terms": ["April 1"], "status": "present"},
            {"id": "grace_period", "terms": ["14"], "status": "present"},
        ]
        text = (
            "Renewals now close on March 31.\n"
            "The membership year runs from April 1 to March 31.\n"
            "The grace period is 14 days after the deadline.\n"
        )
        self.assertEqual(ve.validate_artifact(text, trace), [])

    def test_changes_only_scope_still_flags_a_missing_change(self):
        trace = base_trace()
        trace["required_items"] = [{"id": "grace_period", "terms": ["14"], "status": "present"}]
        self.assertIn("required_term_missing", codes(ve.validate_artifact("Renewals now close on March 31.\n", trace)))

    def test_synthetic_analog_equipment_omission_is_flagged(self):
        trace = base_trace()
        trace["required_items"] = [{"id": "equipment", "terms": ["projector", "screen"], "status": "present"}]
        text = "The room seats 15 people and the venue fee is waived.\n"
        self.assertIn("required_term_missing", codes(ve.validate_artifact(text, trace)))

    def test_synthetic_analog_undisclosed_funding_total_is_flagged(self):
        trace = base_trace()
        trace["required_items"] = [{"id": "funding_total", "terms": ["funding"], "status": "unknown"}]
        text = "The budget table lists $2,650 in confirmed costs.\n"
        self.assertIn("required_item_not_disclosed", codes(ve.validate_artifact(text, trace)))


class NoteSectionTests(unittest.TestCase):
    def test_requester_note_is_excluded_from_copy_checks(self):
        text = "# Copy\n" + CLEAN + "\n# Requester note\nSource [S2] says the date conflicts.\n"
        copy = ve._copy_text(text, "Requester note")
        self.assertEqual(ve.validate_artifact(copy, covered_trace()), [])

    def test_internal_note_in_copy_is_still_flagged_with_note_heading(self):
        text = "# Copy\n" + CLEAN + "Late fee source [S2].\n# Requester note\nDetails for the requester.\n"
        copy = ve._copy_text(text, "Requester note")
        self.assertIn("internal_note_source_id_marker", codes(ve.validate_artifact(copy, covered_trace())))

    def test_note_heading_match_is_case_insensitive(self):
        text = "Copy line.\n## REQUESTER NOTE\nSecret [S1] detail.\n"
        self.assertNotIn("[S1]", ve._copy_text(text, "requester note"))

    def test_unresolved_conflict_only_in_requester_note_passes(self):
        trace = base_trace()
        trace["conflicts"] = [{"id": "event", "terms": ["2026-01-17"], "status": "unresolved", "evidence": ["S1"]}]
        text = "The event date will be confirmed.\n## Requester note\nThe charter date 2026-01-17 is in the past.\n"
        self.assertEqual(ve.validate_artifact(ve._copy_text(text, "Requester note"), trace), [])
        self.assertIn("conflict_term_in_copy", codes(ve.validate_artifact(text, trace)))


class CommandLineTests(unittest.TestCase):
    def run_cli(self, trace, text, extra=()):
        with tempfile.TemporaryDirectory() as tmp:
            trace_path = Path(tmp) / "trace.json"
            artifact_path = Path(tmp) / "final.md"
            trace_path.write_text(json.dumps(trace), encoding="utf-8")
            artifact_path.write_text(text, encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = ve.main([str(trace_path), "--artifact", str(artifact_path), *extra])
        return code, out.getvalue()

    def test_clean_run_exits_zero_and_reports_verified(self):
        code, out = self.run_cli(covered_trace(), CLEAN)
        payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "verified")

    def test_failed_run_exits_one_and_echoes_no_values(self):
        text = CLEAN.replace("The late fee is $15 after the 30-day grace period.\n", "")
        code, out = self.run_cli(covered_trace(), text)
        payload = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "insufficient")
        self.assertIn("required_term_missing", codes(payload["issues"]))
        for value in ("$15", "April 9", "March 3", "late fee"):
            self.assertNotIn(value, out)

    def test_note_heading_flag_moves_requester_note_out_of_copy(self):
        trace = base_trace()
        trace["conflicts"] = [{"id": "event", "terms": ["2026-01-17"], "status": "unresolved", "evidence": ["S2"]}]
        text = "The event date will be confirmed.\n# Requester note\nThe charter date 2026-01-17 is in the past.\n"
        code, _ = self.run_cli(trace, text, ("--note-heading", "Requester note"))
        self.assertEqual(code, 0)
        code, _ = self.run_cli(trace, text)
        self.assertEqual(code, 1)

    def test_missing_artifact_is_invalid_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace_path = Path(tmp) / "trace.json"
            trace_path.write_text(json.dumps(covered_trace()), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = ve.main([str(trace_path), "--artifact", str(Path(tmp) / "missing.md")])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue())["status"], "invalid_input")


class V6ImprovedCheckTests(unittest.TestCase):
    def test_digit_boundary_catches_omitted_number_despite_time_or_larger_number(self):
        trace = base_trace()
        trace["required_items"] = [{"id": "cap", "terms": ["15"], "status": "present", "evidence": ["S1"]}]
        # 15:00 and $150 and 2015 must NOT satisfy capacity "15"
        text = "The room must be vacated by 15:00. Budget from 2015 was $150.\n"
        self.assertIn("required_term_missing", codes(ve.validate_artifact(text, trace)))
        self.assertEqual(ve.validate_artifact(text + "Room capacity is 15 people.\n", trace), [])

    def test_numeric_and_currency_equivalence_avoids_false_alarms(self):
        trace = base_trace()
        trace["required_items"] = [
            {"id": "fee", "terms": ["$15"], "status": "present", "evidence": ["S2"]},
            {"id": "total", "terms": ["2,650"], "status": "present", "evidence": ["S1"]},
        ]
        # Equivalent formatting ($15.00 and 2650) and markdown bolding should pass
        text = "The fee is **$15.00** and the confirmed total is `2650`.\n"
        self.assertEqual(ve.validate_artifact(text, trace), [])
        # Wrong decimal ($15.50) must still fail
        bad = "The fee is **$15.50** and the confirmed total is `2650`.\n"
        self.assertIn("required_term_missing", codes(ve.validate_artifact(bad, trace)))

    def test_date_term_ending_in_digit_does_not_match_longer_day(self):
        trace = base_trace()
        trace["required_items"] = [{"id": "d", "terms": ["March 3"], "status": "present", "evidence": ["S2"]}]
        self.assertIn("required_term_missing", codes(ve.validate_artifact("Deadline is March 31.\n", trace)))
        self.assertEqual(ve.validate_artifact("Notice date is March 3.\n", trace), [])

    def test_multi_term_unknown_avoids_unrelated_single_term_collision(self):
        trace = base_trace()
        trace["required_items"] = [
            {"id": "match", "terms": ["matching", "2,000"], "status": "unknown_if_mentioned"},
        ]
        # Unrelated sentence with "2,000" only should NOT falsely trigger
        clean = "Last year's unrelated budget was $2,000.\n"
        self.assertEqual(ve.validate_artifact(clean, trace), [])
        # Sentence with both terms and no unknown wording MUST trigger
        bad = "The matching contribution of $2,000 covers supplies.\n"
        self.assertIn("required_item_asserted", codes(ve.validate_artifact(bad, trace)))
        # Sentence with both terms and pending/not approved wording passes
        ok = "A matching contribution of $2,000 is pending and not yet approved.\n"
        self.assertEqual(ve.validate_artifact(ok, trace), [])

    def test_overreach_negation_inside_unconfirmed_sentence_is_caught(self):
        trace = base_trace()
        trace["required_items"] = [{"id": "fund", "terms": ["funding"], "status": "unknown"}]
        # Mixed "Unconfirmed:" label + bare factual negation overreach must be caught
        bad = "- **Unconfirmed funding total:** No approved funding source covers the $5,050 total.\n"
        self.assertIn("required_item_asserted", codes(ve.validate_artifact(bad, trace)))
        # Clean unknown wording passes
        ok = "- **Unconfirmed funding total:** Confirmed funding is not stated in the sources.\n"
        self.assertEqual(ve.validate_artifact(ok, trace), [])

    def test_overreach_nonexistence_in_unknown_negative_is_caught_while_clean_passes(self):
        trace = base_trace()
        trace["negative_claims"] = [{"id": "rec", "terms": ["delivery"], "status": "unknown_if_mentioned"}]
        bad1 = "Unconfirmed: no delivery receipts exist yet.\n"
        bad2 = "No vendor is selected, so the clinic has no delivery process yet.\n"
        self.assertIn("negative_claim_asserted", codes(ve.validate_artifact(bad1, trace)))
        self.assertIn("negative_claim_asserted", codes(ve.validate_artifact(bad2, trace)))
        # Clean phrasings must NOT falsely trigger
        for clean in (
            "Whether delivery receipts exist is unknown.\n",
            "There is no evidence about delivery records in the supplied files.\n",
            "Delivery tracking is not yet decided because no vendor has been selected.\n",
            "There is no after-hours staff coverage; delivery tracking is unknown.\n",
        ):
            with self.subTest(clean=clean):
                self.assertEqual(ve.validate_artifact(clean, trace), [])

    def test_expanded_uncertainty_phrasings_pass_without_false_alarm(self):
        trace = base_trace()
        trace["required_items"] = [{"id": "f", "terms": ["funding"], "status": "unknown"}]
        for line in (
            "Total funding is still pending.\n",
            "Total funding is to be confirmed.\n",
            "Total funding is unavailable in the supplied files.\n",
            "Total funding has not yet been decided.\n",
        ):
            with self.subTest(line=line):
                self.assertEqual(ve.validate_artifact(line, trace), [])

    def test_leaked_html_comment_workflow_banner_and_self_check_are_flagged(self):
        text = "Clean copy.\n<!-- internal draft comment -->\n[Workflow: bla-bla-bla-workflow-v6]\nFinal artifact check: passed.\n"
        found = codes(ve.validate_artifact(text, base_trace()))
        self.assertIn("internal_note_placeholder", found)
        self.assertIn("internal_note_process_note", found)

    def test_table_separator_lines_do_not_trigger_claim_checks(self):
        trace = base_trace()
        trace["required_items"] = [{"id": "f", "terms": ["funding"], "status": "unknown"}]
        text = "| Item | Status |\n|---|---|\n| Funding | Unknown |\n"
        self.assertEqual(ve.validate_artifact(text, trace), [])

if __name__ == "__main__":
    unittest.main(verbosity=2)
