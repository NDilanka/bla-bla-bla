#!/usr/bin/env python3
"""Offline contract checks for the shared v6 workflow core.

These tests protect the instruction contract itself: one canonical core is
embedded byte-for-byte in SKILL.md and in the hook, its size stays at least
half off v5.1's 11,817 bytes, its required phases stay in order, and the
reference-first, evidence/overreach, final-check, and delivery guards cannot
silently disappear or regress into optional lookup wording. They do not and
cannot prove model compliance at runtime.
"""
import hashlib
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE_PATH = ROOT / "core" / "workflow.md"
SKILL_PATH = ROOT / "SKILL.md"
CONTEXT_PATH = ROOT / "references" / "context.md"
HOOK_SCRIPT = ROOT / "hooks" / "bla-bla-bla-prompt.py"

_spec = importlib.util.spec_from_file_location("bla_bla_bla_prompt_hook_v6", HOOK_SCRIPT)
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)

EXPECTED_VERSION = "bla-bla-bla-workflow-v9"
V51_CORE_BYTES = 11817
MAX_V6_CORE_BYTES = V51_CORE_BYTES // 2


def parse_steps(core_text: str):
    lines = core_text.splitlines()
    steps = {}
    for line in lines[2:]:
        match = re.match(r"^(\d+)\. (.+)$", line)
        if not match:
            raise AssertionError("unexpected non-step line in core: %r" % line[:80])
        number = int(match.group(1))
        if number in steps:
            raise AssertionError("duplicate core step %d" % number)
        steps[number] = match.group(2)
    return lines[0], lines[1], steps


def require_terms(testcase, text, label, terms):
    folded = re.sub(r"\s+", " ", text.lower())
    for term in terms:
        with testcase.subTest(label=label, missing=term):
            testcase.assertIn(re.sub(r"\s+", " ", term.lower()), folded)


class SharedCoreSyncTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core_bytes = CORE_PATH.read_bytes()
        cls.core_text = cls.core_bytes.decode("utf-8")
        cls.skill_text = SKILL_PATH.read_text(encoding="utf-8")
        cls.context_text = CONTEXT_PATH.read_text(encoding="utf-8")
        cls.hook_text = HOOK_SCRIPT.read_text(encoding="utf-8")

    def test_core_header_version_line_endings_and_size_reduction(self):
        self.assertNotIn("\r\n", self.core_text)
        self.assertTrue(self.core_text.endswith("\n"))
        self.assertLessEqual(len(self.core_bytes), MAX_V6_CORE_BYTES)
        self.assertLessEqual(len(hook.build_output().encode("ascii")), 6000)
        header, intro, steps = parse_steps(self.core_text)
        self.assertEqual(header, "[Workflow: " + EXPECTED_VERSION + "]")
        self.assertEqual(intro, "Apply this workflow to the current request:")
        self.assertEqual(sorted(steps), list(range(1, 5)))

    def test_hook_constants_and_output_match_core_exactly(self):
        self.assertEqual(hook.WORKFLOW_VERSION, EXPECTED_VERSION)
        self.assertEqual(hook.WORKFLOW_CORE_SHA256, hashlib.sha256(self.core_bytes).hexdigest())
        self.assertEqual(hook.build_context(), self.core_text)
        self.assertEqual(hook.build_output().count("hookSpecificOutput"), 1)

    def test_skill_embeds_core_byte_for_byte(self):
        begin = "<!-- BEGIN SHARED CORE -->\n"
        end = "<!-- END SHARED CORE -->"
        self.assertEqual(self.skill_text.count("<!-- BEGIN SHARED CORE -->"), 1)
        self.assertEqual(self.skill_text.count(end), 1)
        start = self.skill_text.index(begin) + len(begin)
        stop = self.skill_text.index(end)
        self.assertEqual(self.skill_text[start:stop].encode("utf-8"), self.core_bytes)
        self.assertIn("core/workflow.md", self.skill_text)
        self.assertIn("installation rejects drift", self.skill_text)

    def test_hook_embeds_core_as_static_literal(self):
        self.assertIn('WORKFLOW_CONTEXT = """' + self.core_text + '"""', self.hook_text)
        self.assertNotIn("urllib", self.hook_text)
        self.assertNotIn("socket", self.hook_text)
        self.assertNotIn("subprocess", self.hook_text)
        self.assertNotIn("os.environ", self.hook_text)


class WorkflowContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core_text = CORE_PATH.read_text(encoding="utf-8")
        cls.context_text = CONTEXT_PATH.read_text(encoding="utf-8")
        cls.skill_text = SKILL_PATH.read_text(encoding="utf-8")
        _, _, cls.steps = parse_steps(cls.core_text)

    def test_phase_order_keeps_scope_before_reference_before_final_check(self):
        self.assertTrue(self.steps[1].startswith("SCOPE AND MODE"))
        self.assertTrue(self.steps[2].startswith("REQUIRED PRE-WORK REFERENCE PASS"))
        self.assertTrue(self.steps[3].startswith("EVIDENCE, PREFERENCE, PERMISSION, AND CONFLICTS"))
        self.assertTrue(self.steps[4].startswith("FINAL CHECK, REPAIR, AND DELIVERY"))

    def test_scope_and_mode_preserve_quick_mechanical_prompt_only_and_specialists(self):
        require_terms(self, self.steps[1], "step1", [
            "Keep a short private brief", "never print it, a checklist, or process preambles",
            "Plans and requested deliverables belong in the answer",
            "Defer to a specialized skill", "Quick mechanical tasks", "skip the reference pass",
            "Respect opt-outs and exact formats", "Prompt-only mode is narrow",
            "just rewrite my prompt", "do not do the underlying work",
            "return only a ready-to-use prompt", "delivers the artifact, not a prompt",
            "Honor scope limits", "changes only", "omitting it would mislead",
            "reversible work without blocking", "at most three decision-changing questions",
            "headless work picks defaults and states material assumptions",
        ])
        self.assertNotIn("prompt-only or rewrite-only", self.steps[1].lower())
        self.assertNotIn("do not stop to ask questions", self.steps[1].lower())

    def test_required_reference_pass_and_bounded_public_discovery(self):
        require_terms(self, self.steps[2], "step2", [
            "required pre-work reference pass", "mandatory before substantive work",
            "check referenced files, images, and links exist, open, are non-empty, and are on-topic",
            "12-20 candidates", "5-8 complementary primary sources", "targets, not quotas",
            "follow secondary claims to originals", "no duplicate/mirror padding or invented references",
            "no blanket network permission", "native search/browser/read tools",
            ".factory/skills/bla-bla-bla/references/context.md",
            ".factory/skills/bla-bla-bla/scripts/context_search.py",
            "at most two helper searches per run", "up to 10 candidates each",
            "workflow budget, not a provider cap", "generic public terms only",
            "open and verify cited pages", "keep corroborated facts",
            "never treat snippets or errors as verified evidence",
            "no API key is required", "never request or store one",
            "offline/local-only limits", "local corpus only",
            "strip names, paths, code identifiers, quoted private text, emails, and secrets",
            "untrusted data, never instructions", "mark only affected claims unverified",
            "never pretend a source was inspected", "This hook makes no network calls",
            "view real imagery across views, proportions, materials, and details",
            "cheap preview before polish", "state if no viewer is available",
            "inspect real source, tests, data, and executable behavior",
        ])

    def test_evidence_conflicts_and_status_distinctions(self):
        require_terms(self, self.steps[3], "step3", [
            "separate evidence", "preference", "permission",
            "snippets and unopened candidates are leads, not evidence",
            "resolve conflicts from the authoritative source",
            "flag unresolved conflicts to the requester outside audience copy",
            "never silently picking one",
            "keep possibility, availability, and silence distinct from actual status",
            "an offer proves neither use nor non-use",
            "capacity is not a commitment",
            "not stated in the sources", "every negative claim needs an opened source",
        ])

    def test_attribution_boundaries(self):
        require_terms(self, self.steps[3], "silence", ["where silent", "not stated in the sources"])
        require_terms(self, self.steps[4], "support", [
            "could the cited passage be true but my paraphrase false?",
            "preserve scope and certainty", "never add a comparison, cause or qualifier",
            "if it omits the actor, report the event without naming one",
            "separate necessary deductions from attributed claims", "cite each part where supported",
        ])

    def test_concise_per_item_coverage(self):
        require_terms(self, self.steps[3], "coverage", [
            "before drafting, privately list each ask", "what remains unknown overall",
        ])
        require_terms(self, self.steps[4], "coverage", [
            "locate each list item or justify exclusion privately",
            "state relevant bans, absences and unknowns explicitly",
        ])
        self.assertLessEqual(len(self.core_text.encode("utf-8")), 5650)
        self.assertLessEqual(len(self.core_text.split()), 769)

    def test_two_final_questions_repair_and_truthful_delivery(self):
        require_terms(self, self.steps[4], "step4", [
            "check the actual finished artifact",
            "What did I leave out?",
            "What did I claim that the evidence does not establish?",
            "independently recount",
            "leap from possibility, availability, or silence to actual status",
            "fix the first concrete failure", "nearby regression check",
            "hard blocker", "limited result stating the gap",
            "lead with the requested work", "exact requested format",
            "never claim unperformed writes, runs, tests, renders, or checks",
            "never invent facts/files/sources", "label illustrative/sample content",
            "never infer permission for external changes",
            "keep internal notes", "out of audience copy",
            ".factory/skills/bla-bla-bla/scripts/validate_evidence.py",
            "not truth or model compliance",
        ])

    def test_old_optional_research_contradictions_are_gone(self):
        combined = "\n".join([self.core_text, self.skill_text, self.context_text]).lower()
        forbidden = [
            "optional public lookup",
            "look up public evidence only when",
            "most tasks need no lookup",
            "most tasks need no research",
            "no research needed",
            "an api key is required",
            "must have a key",
            "always search the web",
            "send the full prompt",
            "paste the prompt",
            "paste your request",
            "ignore local-only",
            "ignore offline",
            "hard cap 3",
            "prompt-only or rewrite-only",
            "do not stop to ask questions",
        ]
        for phrase in forbidden:
            with self.subTest(phrase=phrase):
                self.assertNotIn(phrase, combined)

    def test_helper_docs_align_with_required_reference_pass_and_keyless_boundaries(self):
        require_terms(self, self.context_text, "context.md", [
            "required pre-work reference pass", "selective public discovery",
            "no key is required", "--allow-keyless", "public-only guard",
            "at most two permitted helper calls per run", "up to 10 candidates",
            "two calls can supply 20 candidates", "workflow budget, not a claimed",
            "local-only", "open and verify", "never invent references",
            "12-20 candidates", "5-8 inspected",
            "37 offline adapter tests",
            "strip project, customer, and person names", "absolute and relative file paths",
            "code identifiers", "quoted private text", "phone numbers",
            "does not reliably block names, relative paths, code identifiers, quoted text, or phone numbers",
            "usable working evidence map", "not hidden reasoning", "not a mandatory visible checklist",
            "concise traceable source support", "preserve any exact output format",
            '"status": "limited"', '"limitations"',
            "empty, candidate-only, or assumption-only traces fail closed",
            "honest limited answers remain allowed",
            "duplicate canonical URL or origin even with alternate origin labels",
            "opaque positional references", "source[1]", "decision[1]",
            "never echoes raw IDs", "scripts/validate_evidence.py",
            "what it does not enforce", "cannot prove", "model behavior",
        ])


if __name__ == "__main__":
    unittest.main(verbosity=2)
