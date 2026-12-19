#!/usr/bin/env python3
"""Offline tests for scripts/validate_evidence.py.

No network calls, no environment reads, no real project files. Each test uses
synthetic trace JSON in temporary directories.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import validate_evidence as ve  # noqa: E402

SCRIPT = SCRIPTS / "validate_evidence.py"


def source(sid, **extra):
    base = {"id": sid, "title": "Source " + sid, "inspection": "opened", "role": "evidence"}
    base.update(extra)
    return base


def decision(did, evidence, **extra):
    base = {
        "id": did,
        "decision": "A material decision with polished prose.",
        "basis": "evidence",
        "evidence": list(evidence),
        "check": "Run the stated check on the actual artifact.",
        "check_status": "passed",
        "result": "Observed result matched the checked acceptance condition.",
    }
    base.update(extra)
    return base


def codes(result):
    return [item["code"] for item in result["issues"]]


def run_cli(path):
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT), str(path)],
        capture_output=True,
        text=True,
        timeout=10,
    )


class EvidenceTraceContractTests(unittest.TestCase):
    def test_valid_complete_trace_passes_as_verified(self):
        trace = {
            "status": "complete",
            "decisions": [
                decision("D1", ["S1", "S2"]),
                decision("D2", ["S3"]),
                decision("D3", [], basis="preference", check_status="not_applicable", result="Preference recorded; no measurable check."),
                decision("D4", [], basis="permission", check_status="not_applicable", result="Permission checked against user constraint."),
            ],
            "sources": [
                source("S1", url="https://example.org/a", inspection="opened"),
                source("S2", url="https://example.org/b", inspection="visual"),
                source("S3", path="local/notes.md", inspection="local"),
                source("C1", url="https://example.org/candidate", inspection="snippet", role="candidate"),
            ],
        }
        result = ve.validate_trace(trace)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["issue_count"], 0)
        self.assertEqual(result["counts"]["inspected_evidence_sources"], 3)
        self.assertEqual(result["counts"]["inspected_evidence_linked_to_decision"], 3)
        self.assertEqual(result["counts"]["candidate_sources"], 1)

    def test_empty_candidate_only_and_assumption_only_traces_fail_closed(self):
        cases = {
            "empty": {"decisions": [], "sources": []},
            "candidate_only": {
                "decisions": [decision("D1", ["C1"])],
                "sources": [source("C1", url="https://example.org/lead", inspection="snippet", role="candidate")],
            },
            "all_assumption": {
                "decisions": [
                    decision("D1", [], basis="assumption", check_status="blocked", result="Not run: no source reader available."),
                ],
                "sources": [],
            },
        }
        for label, trace in cases.items():
            with self.subTest(case=label):
                result = ve.validate_trace(trace)
                self.assertFalse(result["ok"], result)
                self.assertEqual(result["status"], "insufficient")
                self.assertIn("insufficient_evidence", codes(result))
        self.assertIn("missing_decisions", codes(ve.validate_trace(cases["empty"])))
        self.assertIn("uninspected_source", codes(ve.validate_trace(cases["candidate_only"])))
        self.assertIn("unresolved_check", codes(ve.validate_trace(cases["all_assumption"])))

    def test_missing_basis_evidence_and_check_fields_fail_even_with_good_prose(self):
        trace = {
            "decisions": [
                {
                    "id": "D1",
                    "decision": "This confident, detailed paragraph sounds thoroughly researched and cites general best practice in prose.",
                    "evidence": [],
                    "check": "",
                    "check_status": "",
                    "result": "",
                },
                {
                    "id": "D2",
                    "decision": "Another polished paragraph whose check has a status but no observed result.",
                    "basis": "evidence",
                    "evidence": ["S1"],
                    "check": "Inspect the rendered output.",
                    "check_status": "passed",
                    "result": "",
                },
                {
                    "id": "D3",
                    "decision": "A third paragraph with no usable evidence list.",
                    "basis": "evidence",
                    "evidence": "not-a-list",
                    "check": "Recount the figures.",
                    "check_status": "passed",
                    "result": "Count verified.",
                },
            ],
            "sources": [source("S1", url="https://example.org/a")],
        }
        result = ve.validate_trace(trace)
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "insufficient")
        for code in (
            "missing_basis",
            "missing_evidence",
            "missing_check",
            "missing_check_status",
            "missing_check_result",
            "invalid_evidence_list",
        ):
            self.assertIn(code, codes(result))

    def test_complete_trace_rejects_unresolved_blocked_or_failed_checks(self):
        for status in ("failed", "blocked", "not_run", "partial"):
            with self.subTest(check_status=status):
                trace = {
                    "decisions": [decision("D1", ["S1"], check_status=status, result="Observed result: still failing.")],
                    "sources": [source("S1", url="https://example.org/a")],
                }
                result = ve.validate_trace(trace)
                self.assertFalse(result["ok"], result)
                self.assertEqual(result["status"], "insufficient")
                self.assertIn("unresolved_check", codes(result))

    def test_honest_limited_trace_is_allowed_but_never_reported_as_verified(self):
        trace = {
            "status": "limited",
            "limitations": ["No source reader or public web tool was available; figures remain unverified."],
            "decisions": [
                decision(
                    "D1",
                    [],
                    basis="assumption",
                    check="Check public registry values when a reader is available.",
                    check_status="blocked",
                    result="Not run: no source reader available in this environment.",
                )
            ],
            "sources": [],
        }
        result = ve.validate_trace(trace)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["status"], "limited")
        self.assertEqual(result["issue_count"], 0)

        no_limits = dict(trace)
        no_limits.pop("limitations")
        bad = ve.validate_trace(no_limits)
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["status"], "insufficient")
        self.assertIn("missing_limitations", codes(bad))

        limited_candidate = {
            "status": "limited",
            "limitations": ["Only a search lead was available."],
            "decisions": [decision("D1", ["C1"])],
            "sources": [source("C1", url="https://example.org/lead", inspection="snippet", role="candidate")],
        }
        bad_candidate = ve.validate_trace(limited_candidate)
        self.assertFalse(bad_candidate["ok"])
        self.assertIn("uninspected_source", codes(bad_candidate))

    def test_duplicate_canonical_url_is_detected_despite_alternate_origin_labels(self):
        trace = {
            "decisions": [decision("D1", ["S1"]), decision("D2", ["S2"])],
            "sources": [
                source("S1", url="https://www.Example.org/doc/?b=2&a=1#frag", origin="site-alpha"),
                source("S2", url="https://example.org/doc?a=1&b=2", origin="site-beta"),
            ],
        }
        result = ve.validate_trace(trace)
        self.assertFalse(result["ok"], result)
        duplicate = [item for item in result["issues"] if item["code"] == "duplicate_source"]
        self.assertEqual(len(duplicate), 1, result)
        self.assertEqual(duplicate[0]["match"], "canonical_url")
        self.assertEqual(duplicate[0]["source"], "source[2]")
        self.assertEqual(duplicate[0]["duplicate_of"], "source[1]")

        origin_dup = {
            "decisions": [decision("D1", ["S1", "S2"])],
            "sources": [
                source("S1", url="https://example.org/one", origin="https://www.Mirror.example/"),
                source("S2", url="https://example.org/two", origin="https://mirror.example"),
            ],
        }
        result2 = ve.validate_trace(origin_dup)
        self.assertFalse(result2["ok"])
        self.assertTrue(
            any(item["code"] == "duplicate_source" and item.get("match") == "origin" for item in result2["issues"]),
            result2,
        )

    def test_missing_reference_duplicate_id_and_unused_source_use_opaque_refs(self):
        trace = {
            "decisions": [decision("D1", ["S1", "does-not-exist"])],
            "sources": [
                source("S1", url="https://example.org/a"),
                source("S2", url="https://example.org/b", inspection="opened"),
                source("S1", url="https://example.org/duplicate-id"),
            ],
        }
        result = ve.validate_trace(trace)
        self.assertFalse(result["ok"])
        self.assertIn("missing_source", codes(result))
        self.assertIn("duplicate_source_id", codes(result))
        unused = [item["source"] for item in result["issues"] if item["code"] == "unused_source"]
        self.assertEqual(unused, ["source[2]"])
        self.assertIn("source[1]", [item.get("duplicate_of") for item in result["issues"] if item["code"] == "duplicate_source_id"])
        self.assertNotIn("does-not-exist", json.dumps(result))
        self.assertNotIn("S1", json.dumps(result))
        self.assertNotIn("S2", json.dumps(result))

    def test_invalid_trace_fields_never_echo_raw_ids_titles_or_private_text(self):
        secrets = [
            "PRIVATE_ID_SENTINEL",
            "private.person@example.org",
            "PRIVATE_TITLE_SENTINEL",
            "PRIVATE_ROLE_SENTINEL",
            "PRIVATE_INSPECTION_SENTINEL",
            "PRIVATE_BASIS_SENTINEL",
            "PRIVATE_STATUS_SENTINEL",
            "PRIVATE_PROSE_SENTINEL",
        ]
        trace = {
            "status": "PRIVATE_STATUS_SENTINEL",
            "decisions": [
                {
                    "id": "PRIVATE_ID_SENTINEL",
                    "decision": "PRIVATE_PROSE_SENTINEL",
                    "basis": "PRIVATE_BASIS_SENTINEL",
                    "evidence": "not-a-list",
                    "check": "PRIVATE_PROSE_SENTINEL",
                    "check_status": "PRIVATE_STATUS_SENTINEL",
                    "result": "",
                },
                {
                    "id": "PRIVATE_ID_SENTINEL",
                    "decision": "Another private.person@example.org paragraph.",
                    "basis": "evidence",
                    "evidence": ["missing-private-id"],
                    "check": "PRIVATE_PROSE_SENTINEL",
                    "check_status": "passed",
                    "result": "PRIVATE_PROSE_SENTINEL",
                },
                "not-an-object",
            ],
            "sources": [
                {
                    "id": "PRIVATE_ID_SENTINEL",
                    "title": "PRIVATE_TITLE_SENTINEL",
                    "role": "PRIVATE_ROLE_SENTINEL",
                    "inspection": "PRIVATE_INSPECTION_SENTINEL",
                },
                {"id": "missing-identity-private.person@example.org", "inspection": "opened"},
                {"title": "PRIVATE_TITLE_SENTINEL", "inspection": "opened"},
                "not-an-object",
            ],
        }
        result = ve.validate_trace(trace)
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "insufficient")
        serialized = json.dumps(result)
        for secret in secrets + ["missing-private-id", "missing-identity-private.person@example.org"]:
            with self.subTest(secret=secret):
                self.assertNotIn(secret, serialized)
        for code in (
            "invalid_status",
            "duplicate_decision_id",
            "invalid_basis",
            "invalid_evidence_list",
            "missing_check_result",
            "invalid_check_status",
            "missing_source",
            "invalid_decision",
            "invalid_source_role",
            "missing_source_id",
            "invalid_source",
        ):
            self.assertIn(code, codes(result))
        # All references in output are opaque positional labels.
        for issue in result["issues"]:
            for key in ("source", "duplicate_of", "decision"):
                if key in issue:
                    self.assertRegex(issue[key], r"^(source|decision)\[\d+\]$")

    def test_missing_source_identity_and_non_object_trace(self):
        trace = {
            "decisions": [decision("D1", ["S1"])],
            "sources": [{"id": "S1", "inspection": "opened"}],
        }
        result = ve.validate_trace(trace)
        self.assertFalse(result["ok"])
        self.assertIn("missing_source_identity", codes(result))
        invalid = ve.validate_trace(["not", "an", "object"])
        self.assertFalse(invalid["ok"])
        self.assertEqual(invalid["status"], "insufficient")
        self.assertEqual(invalid["issues"][0]["code"], "invalid_trace")


class EvidenceTraceCliTests(unittest.TestCase):
    def test_cli_exit_codes_statuses_and_output_privacy(self):
        good = {
            "decisions": [decision("D1", ["S1"])],
            "sources": [source("S1", url="https://example.org/a")],
        }
        limited = {
            "status": "limited",
            "limitations": ["No reader available."],
            "decisions": [decision("D1", [], basis="assumption", check_status="blocked", result="Not run: no reader.")],
            "sources": [],
        }
        bad = {
            "decisions": [{"id": "PRIVATE_CLI_ID_SENTINEL", "decision": "PRIVATE_CLI_PROSE_SENTINEL", "basis": "evidence", "evidence": [], "check": "done", "check_status": "passed", "result": "ok"}],
            "sources": [],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            good_path = root / "good.json"
            limited_path = root / "limited.json"
            bad_path = root / "bad.json"
            broken_path = root / "broken.json"
            good_path.write_text(json.dumps(good), encoding="utf-8")
            limited_path.write_text(json.dumps(limited), encoding="utf-8")
            bad_path.write_text(json.dumps(bad), encoding="utf-8")
            broken_path.write_text("{not json", encoding="utf-8")

            result = run_cli(good_path)
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["status"], "verified")

            result = run_cli(limited_path)
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["status"], "limited")

            result = run_cli(bad_path)
            self.assertEqual(result.returncode, 1, result.stderr)
            payload = json.loads(result.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["status"], "insufficient")
            self.assertNotIn("PRIVATE_CLI_PROSE_SENTINEL", result.stdout)
            self.assertNotIn("PRIVATE_CLI_ID_SENTINEL", result.stdout)

            result = run_cli(broken_path)
            self.assertEqual(result.returncode, 2, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["error"], "invalid_input")
            self.assertEqual(payload["status"], "invalid_input")

            result = run_cli(root / "missing.json")
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(json.loads(result.stdout)["error"], "invalid_input")


if __name__ == "__main__":
    unittest.main(verbosity=2)
