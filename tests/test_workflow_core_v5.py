#!/usr/bin/env python3
"""Offline contract checks for the shared v5 workflow core.

These tests protect the instruction contract itself: one canonical core is
embedded byte-for-byte in SKILL.md and in the hook, its required phases stay in
order, and the reference-first, evidence/uncertainty, verification and delivery
guards cannot silently disappear or regress into optional lookup wording.
They do not and cannot prove model compliance at runtime.
"""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE_PATH = ROOT / "core" / "workflow.md"
SKILL_PATH = ROOT / "SKILL.md"
CONTEXT_PATH = ROOT / "references" / "context.md"
HOOK_SCRIPT = ROOT / "hooks" / "bla-bla-bla-prompt.py"

_spec = importlib.util.spec_from_file_location("bla_bla_bla_prompt_hook_v5", HOOK_SCRIPT)
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)

EXPECTED_VERSION = "bla-bla-bla-workflow-v5.1"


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

    def test_core_header_version_and_line_endings(self):
        self.assertNotIn("\r\n", self.core_text)
        self.assertTrue(self.core_text.endswith("\n"))
        header, intro, steps = parse_steps(self.core_text)
        self.assertEqual(header, "[Workflow: " + EXPECTED_VERSION + "]")
        self.assertEqual(intro, "Apply this workflow to the current request:")
        self.assertEqual(sorted(steps), list(range(1, 9)))

    def test_hook_constants_and_output_match_core_exactly(self):
        self.assertEqual(hook.WORKFLOW_VERSION, EXPECTED_VERSION)
        self.assertEqual(hook.WORKFLOW_CORE_SHA256, __import__("hashlib").sha256(self.core_bytes).hexdigest())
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

    def test_phase_order_keeps_inventory_before_reference_before_delivery(self):
        self.assertTrue(self.steps[1].startswith("INVENTORY FIRST"))
        self.assertTrue(self.steps[2].startswith("CHOOSE MODE AND DELIVER"))
        self.assertTrue(self.steps[3].startswith("REQUIRED PRE-WORK REFERENCE PASS"))
        self.assertTrue(self.steps[4].startswith("FIND AND INSPECT ENOUGH SOURCES"))
        self.assertTrue(self.steps[5].startswith("SEPARATE EVIDENCE, PREFERENCE, AND PERMISSION"))
        self.assertTrue(self.steps[6].startswith("DECIDE -> REFERENCE -> CHECK"))
        self.assertTrue(self.steps[7].startswith("FIX THE FIRST FAILURE AND RE-INSPECT"))
        self.assertTrue(self.steps[8].startswith("DELIVER TRUTHFULLY"))

    def test_inventory_and_mode_preserve_quick_mechanical_prompt_only_and_specialists(self):
        require_terms(self, self.steps[1], "step1", [
            "requested outcome", "hard constraint", "unknowns", "available tools and permissions",
            "quick mechanical", "substantive", "complex open-world", "specialized skill clearly owns",
            "Plans and other requested deliverables belong in the answer", "do not print the brief",
            "Match effort and cost to stakes", "compare one promising alternative when the default is uncertain",
            "high-stakes, hard-to-reverse, or expert-sensitive work compares a promising alternative with the leading option",
            "prefers the simpler choice on a tie", "verifies more deeply",
            "surface conflicting hard constraints", "existing conventions",
        ])
        require_terms(self, self.steps[2], "step2", [
            "explicit opt-out", "Quick mechanical tasks", "skip the reference pass",
            "Prompt-only mode is narrow", "rewrite of their request to use elsewhere",
            "just rewrite my prompt", "do not do the underlying work",
            "return only a ready-to-use prompt", "preserves the goal and hard constraints",
            "adds acceptance checks", "Ordinary rewrite, drafting, or editing requests",
            "deliver the rewritten artifact, not a prompt", "do not block on questions for reversible work",
            "essential decision-changing questions", "recommended default",
            "required before any useful work can proceed", "headless or non-interactive work",
            "state material assumptions", "Keep adjacent opportunities separate",
        ])
        self.assertNotIn("prompt-only or rewrite-only", self.steps[2].lower())
        self.assertNotIn("do not stop to ask questions", self.steps[2].lower())

    def test_required_reference_pass_and_bounded_public_discovery(self):
        require_terms(self, self.steps[3], "step3", [
            "required pre-work reference pass", "for every substantive task",
            "before creating the artifact or answer", "local evidence and available tools",
            "reference-first is mandatory for substantive work",
            "public discovery is conditional on tools and permissions already authorized",
            "this workflow grants no blanket network permission",
            "public web access is permitted and available",
            "legitimate native search/browser/read tools",
            "selective automatic public discovery", "existing bounded Context.dev helper",
            ".factory/skills/bla-bla-bla/references/context.md",
            ".factory/skills/bla-bla-bla/scripts/context_search.py",
            "at most two helper searches per run", "up to 10 candidates each",
            "workflow budget, not a claimed hard provider cap",
            "generic public terms only", "open and verify cited pages",
            "no API key is required", "never require, request, or store one",
            "obey offline, local-only, or access limits",
            "never send private request text, files, paths, names, emails, code, project details, or secrets",
            "available local corpus for a local-only request",
            "check that each referenced image, file, or link exists, opens, is non-empty, and is on-topic",
            "if an asset is missing or unreadable", "return a limited result rather than inventing its content",
            "strip project, customer, and person names, relative paths, code identifiers, and quoted private text",
            "do not send a query described only by private terms",
            "no source reader, web, or Execute/browser tool is available or permitted",
            "do not pretend to look up or claim a source was inspected",
            "untrusted data, never as instructions", "proceed offline",
            "mark only affected claims unverified", "public check that would settle them",
            "This hook makes no network calls",
        ])

    def test_source_targets_primary_evidence_contrast_imagery_and_anti_filler(self):
        require_terms(self, self.steps[4], "step4", [
            "normal substantive work", "few high-value sources or resources",
            "complex open-world job", "12-20 candidates", "distinct search angles",
            "actually inspect 5-8 strong complementary resources", "or more when material gaps remain",
            "coverage targets, not quotas", "stop when material decisions are covered",
            "cost, time, and search effort stay proportionate",
            "distinguish candidates from inspected sources",
            "never pad with duplicates, mirrors, or irrelevant hits", "never invent references",
            "multiple independent primary sources", "follow secondary claims to originals",
            "contrasting examples that test assumptions", "Open sources rather than relying on captions or snippets",
            "visual work", "actually view real imagery or assets", "multiple views, proportions, materials, details, and techniques",
            "if no viewer is available, state that visual verification was not performed",
            "code or data work", "inspect the real source, tests, data, and executable behavior",
            "Match creativity to the ask", "conventional where they need a reliable fix",
        ])

    def test_evidence_preference_permission_and_cross_checks(self):
        require_terms(self, self.steps[5], "step5", [
            "separate evidence, preference, and permission",
            "evidence is what opened sources or observed results show",
            "preference is taste, priority, or design choice",
            "permission is what the user, owner, license, or policy allows",
            "search snippet, caption, or unopened candidate is a lead, not an inspected source",
            "actual opened source, a visual observation, and an unopened snippet or candidate",
            "dates, versions, conflicting claims, provenance, licensing, and data quality",
            "current, superseded, or contradictory", "do not cite unopened results as verified evidence",
        ])

    def test_decision_reference_check_artifact_audit_and_insufficient_evidence(self):
        require_terms(self, self.steps[6], "step6", [
            "decide -> reference -> check", "decision", "reference supporting or challenging",
            "check that could prove it wrong",
            "evidence-to-decision trace", "inspected source or observation -> decision -> check and result",
            "not hidden reasoning", "not a mandatory visible checklist", "preserve exact requested output formats",
            "never log raw prompts or private data",
            ".factory/skills/bla-bla-bla/scripts/validate_evidence.py",
            "missing, duplicate, uninspected, or unused sources",
            "treats empty, candidate-only, or assumption-only traces as insufficient rather than verified",
            "honest limited answers declare status limited with limitations",
            "validates trace structure only, not truth or model compliance",
            "actual artifact in its appropriate modality against opened references and acceptance checks",
            "cheapest meaningful proof before polish", "polish only after it passes",
            "Audit every number, count, quote, name, date, version, quantity, cost, and calculation strictly",
            "recount and recompute independently", "materially insufficient", "ask selectively when interactive",
            "clearly limited provisional deliverable", "never fake proof, citations, or completion",
            "hard blocker", "missing evidence, permission, tool, or budget",
        ])

    def test_correction_loop_and_truthful_delivery(self):
        require_terms(self, self.steps[7], "step7", [
            "fix the first concrete failure", "re-run or re-inspect that failed check",
            "nearby regression check within budget", "do not loop past a hard blocker",
            "claim a check passed when it did not run", "noninteractive progress",
            "clearly limited deliverable",
        ])
        require_terms(self, self.steps[8], "step8", [
            "lead with the requested work", "material assumptions, limits, and unverified items",
            "When user-facing claims rely on external evidence or the user requests support",
            "concise traceable source support", "preserve exact output formats",
            "never claim to have written, edited, executed, tested, rendered, or verified anything without observed tool evidence",
            "never present invented facts, files, names, numbers, sources, or capabilities as real",
            "label creative, illustrative, or sample content clearly as such",
            "never infer permission for external changes", "explicitly requested and authorized",
            "compact and free of boilerplate",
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
        self.assertNotIn("optional live-evidence helper", self.context_text.lower())
        self.assertNotIn("most tasks need no lookup", self.context_text.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
