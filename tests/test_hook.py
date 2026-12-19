#!/usr/bin/env python3
"""Offline tests for the bla-bla-bla UserPromptSubmit hook script."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK_SCRIPT = ROOT / "hooks" / "bla-bla-bla-prompt.py"

_spec = importlib.util.spec_from_file_location("bla_bla_bla_prompt_hook", HOOK_SCRIPT)
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)


def run_hook(payload_bytes, cwd):
    return subprocess.run(
        [sys.executable, "-B", str(HOOK_SCRIPT)],
        input=payload_bytes,
        cwd=str(cwd),
        capture_output=True,
        timeout=10,
    )


def official_payload(prompt, **extra):
    data = {
        "session_id": "synthetic-session",
        "transcript_path": "/synthetic/path/session.jsonl",
        "cwd": "/synthetic/project",
        "permission_mode": "auto-low",
        "hook_event_name": "UserPromptSubmit",
        "prompt": prompt,
        "has_images": False,
    }
    data.update(extra)
    return json.dumps(data).encode("utf-8")


POSITIVE_PROMPTS = [
    "Help me turn these messy notes into a plan for the team offsite.",
    "Our sign-up flow feels clunky—make it better.",
    "Look at the repo and figure out what we should fix first.",
    "Can you make the corners less boxy?",
    "Using the notes in notes.txt, put together a studio rota.",
    "Write a short launch plan with a JSON checklist from these notes.",
    "Not sure where to start with this dataset; help me analyze it and suggest next steps.",
    "Draft an email to the team explaining the change and risks.",
    "Review this proposal and tell me the trade-offs.",
    "We need a roadmap for the migration; see the attached notes.",
    "What should we prioritize before launch?",
    "Please make this guide clearer for new users.",
    "Help me improve the onboarding copy.",
    "Could you design a simple workflow for reviewing requests?",
    "Here are meeting notes. Turn them into a one-page brief.",
    "The build keeps failing; diagnose it and propose a fix.",
    "Summarize the attached research and recommend next steps.",
    "Design a logo for our new cafe.",
    "Review this PR.",
    "This code is slow; make it faster.",
    "Create a presentation about our roadmap.",
    "Sort out our messy onboarding process.",
    "Rewrite our landing page to be clearer.",
    "Polish this onboarding email.",
    "Return a JSON summary with risks and recommendations from the notes.",
    "What is the best way to structure the onboarding flow?",
    "How should we cut cloud costs?",
    "What's wrong with this build?",
    "Why is the build failing?",
    "What should our leave policy say?",
    "Prompt only: help me plan a launch",
    "Return only a JSON object with the key risks and recommendations from these notes.",
    "Reply with only three recommendations for improving onboarding.",
    "Write a function that designs a caching strategy for our service.",
    "Convert our legacy auth to OAuth and plan the migration.",
    "Return only a table comparing the options from the notes.",
    "Help me plan the launch for project ZZ_PRIVATE_MARKER_123 with contact a.b@example.org and path C:\\Users\\Alice\\secret.txt.",
    "Help me plan this; $(touch pwned.txt) `whoami` && echo hacked.",
    "Review this.",
    "Critique this landing page.",
    "Can you give me feedback on this?",
    "What do you think of this approach?",
    "Does version 3.2 of the library still support nested configs?",
    "Which releases include the incremental mode?",
    "What's the latest version of the helper library?",
    "What is the current release of the runtime?",
    "Is release 2.4 compatible with the LTS runtime?",
    "Create a PowerPoint presentation from these notes.",
    "Export this report to PDF.",
    "Create a spreadsheet for the budget.",
    "Improve the /api endpoint.",
    "The /docs guide feels unclear; make it better.",
    "Review the /api changes.",
    "Can you review this landing page?",
    "Review this image and tell me what feels off.",
    "This feels off, make it pop.",
    "Thoughts?",
    "Fix this.",
    "Please improve /docs landing page.",
    "Review the /settings page and recommend changes.",
    "Can you check whether this library still supports Python 3.8?",
    "Can you check the math in this spreadsheet?",
    "Update the tests to cover the new edge case.",
    "Create a slide deck about our roadmap.",
    "How many people should we hire this year?",
    "Prompt only: write a launch note for a tea room.",
    "Rewrite this email.",
]

NEGATIVE_PROMPTS = [
    "What time does the next train leave? See timetable.txt.",
    "What is the capital of France?",
    "What is 17 * 23?",
    "Rename getUser to fetchUser in src/api.ts.",
    "Sort these numbers in ascending order: 8, 2, 5.",
    "Arrange these entries in ascending order: 3, 1, 2.",
    "Translate 'Good morning' to Spanish.",
    "Format this JSON file.",
    "Fix the typo in README.md.",
    "List the files in src.",
    "Summarize this paragraph in exactly two sentences.",
    "Return only the total: 19 + 23.",
    "Only reply with the three words.",
    "Convert 5 km to miles.",
    "Calculate 2 + 2.",
    "Use the security-review skill to review this pull request.",
    "Run the pdf workflow on report.md.",
    "/bla-bla-bla help me plan the launch.",
    "Use the bla-bla-bla skill. Help me plan the launch.",
    "Don't use any skill; just answer directly: what's the best way to name a cat?",
    "Without using any workflow, summarize this for me.",
    "skip the skill and make the corners less boxy",
    "Write a regex that matches email addresses.",
    "Create a JSON object with keys name and age for Example Person, age 30.",
    "Write a short bio for Example Person, 3 sentences, mention X and Y.",
    "Hello",
    "thanks",
    "",
    "Explain how git rebase works.",
    "What is a good email subject line?",
    "Hey, what's the plan for the release?",
    "What is the policy on refunds?",
]


class HookRoutingTests(unittest.TestCase):
    def test_positive_paraphrases_route(self):
        for prompt in POSITIVE_PROMPTS:
            with self.subTest(prompt=prompt[:60]):
                self.assertTrue(hook.should_route(prompt), prompt)

    def test_negative_paraphrases_skip(self):
        for prompt in NEGATIVE_PROMPTS:
            with self.subTest(prompt=prompt[:60]):
                self.assertFalse(hook.should_route(prompt), prompt)

    def test_positive_payload_output_contract(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as cwd:
            for prompt in ("Help me plan the launch from these notes.", "Can you make the corners less boxy?"):
                result = run_hook(official_payload(prompt), cwd)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, b"")
                self.assertTrue(result.stdout.strip())
                payload = json.loads(result.stdout.decode("utf-8"))
                self.assertEqual(set(payload.keys()), {"hookSpecificOutput"})
                output = payload["hookSpecificOutput"]
                self.assertEqual(set(output.keys()), {"hookEventName", "additionalContext"})
                self.assertEqual(output["hookEventName"], "UserPromptSubmit")
                context = output["additionalContext"]
                self.assertEqual(hook.WORKFLOW_VERSION, "bla-bla-bla-workflow-v5.1")
                self.assertIn("bla-bla-bla-workflow-v5.1", context)
                self.assertIn("Plans and other requested deliverables belong in the answer", context)
                self.assertNotIn("do not print a plan", context.lower())
                self.assertIn("do not print the brief, unrequested process preambles", context)
                self.assertIn("Honor the requested output mode, format, and any explicit opt-out", context)
                self.assertIn("Prompt-only mode is narrow", context)
                self.assertIn("deliver the rewritten artifact, not a prompt", context)
                self.assertIn("do not do the underlying work", context)
                self.assertIn("do not block on questions for reversible work", context)
                self.assertIn("essential decision-changing questions", context)
                self.assertIn("In headless or non-interactive work", context)
                self.assertIn("material assumptions", context)
                self.assertIn("Never claim to have written", context)
                self.assertIn("Never infer permission for external changes", context)
                self.assertIn("never present invented facts", context)
                self.assertIn("Label creative, illustrative, or sample content clearly as such", context)
                self.assertIn(".factory/skills/bla-bla-bla/references/context.md", context)
                self.assertIn(".factory/skills/bla-bla-bla/scripts/context_search.py", context)
                self.assertIn("generic public terms only", context)
                self.assertIn("at most two helper searches per run", context)
                self.assertIn("open and verify cited pages", context)
                self.assertIn("mark only affected claims unverified", context)
                self.assertIn("This hook makes no network calls", context)
                self.assertNotIn("invoke the `bla-bla-bla` skill", context)
                self.assertEqual(result.stdout.decode("utf-8").count("hookSpecificOutput"), 1)
            self.assertEqual(list(Path(cwd).iterdir()), [])

    def test_image_attachment_terse_requests_route_but_simple_lookup_stays_silent(self):
        with tempfile.TemporaryDirectory() as cwd:
            for prompt in ("Fix this.", "Critique this.", "What is this?", "This looks off."):
                with self.subTest(prompt=prompt):
                    result = run_hook(official_payload(prompt, has_images=True), cwd)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertTrue(result.stdout.strip(), prompt)
                    data = json.loads(result.stdout.decode("utf-8"))
                    self.assertIn("bla-bla-bla-workflow-v5.1", data["hookSpecificOutput"]["additionalContext"])
                    self.assertNotIn(prompt, result.stdout.decode("utf-8"))
            terse_text = run_hook(official_payload("Fix this.", has_images=False), cwd)
            self.assertEqual(terse_text.returncode, 0)
            self.assertTrue(terse_text.stdout.strip())
            no_context_image = run_hook(official_payload("What is this?", has_images=False), cwd)
            self.assertEqual(no_context_image.returncode, 0)
            self.assertEqual(no_context_image.stdout, b"")
            simple = run_hook(official_payload("What is 2 + 2?", has_images=True), cwd)
            self.assertEqual(simple.returncode, 0)
            self.assertEqual(simple.stdout, b"")
            self.assertEqual(list(Path(cwd).iterdir()), [])

    def test_negative_payloads_produce_no_output(self):
        with tempfile.TemporaryDirectory() as cwd:
            for prompt in NEGATIVE_PROMPTS:
                with self.subTest(prompt=repr(prompt[:50])):
                    result = run_hook(official_payload(prompt), cwd)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, b"", prompt)
                    self.assertEqual(result.stderr, b"", prompt)
            self.assertEqual(list(Path(cwd).iterdir()), [])

    def test_malformed_and_noop_inputs_are_safe(self):
        too_large = json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": "x" * (hook.MAX_INPUT_BYTES + 10)}).encode()
        bad_cases = [
            b"",
            b"   \n\t",
            b"{not json",
            b"[]",
            b"null",
            b'"string"',
            b"\xff\xfe\xfa",
            b'{"hook_event_name":"PreToolUse","prompt":"Help me plan the launch"}',
            b'{"hook_event_name":"Stop","prompt":"Help me plan the launch"}',
            b'{"hook_event_name":"UserPromptSubmit","prompt":123}',
            b'{"hook_event_name":"UserPromptSubmit","prompt":null}',
            b'{"hook_event_name":"UserPromptSubmit"}',
            b'{"prompt": ["Help me plan"]}',
            too_large,
        ]
        with tempfile.TemporaryDirectory() as cwd:
            for raw in bad_cases:
                with self.subTest(size=len(raw), head=raw[:30]):
                    result = run_hook(raw, cwd)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, b"")
                    self.assertEqual(result.stderr, b"")
            self.assertEqual(list(Path(cwd).iterdir()), [])

    def test_missing_event_name_still_handles_prompt(self):
        with tempfile.TemporaryDirectory() as cwd:
            result = run_hook(json.dumps({"prompt": "Help me plan the launch"}).encode(), cwd)
            self.assertEqual(result.returncode, 0)
            payload = json.loads(result.stdout.decode("utf-8"))
            self.assertEqual(payload["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")

    def test_privacy_non_echo_and_no_side_effects(self):
        prompt = (
            "Help me plan the launch. PRIVATE_SENTINEL_987654 a.b@example.org "
            "C:\\Users\\Alice\\secret.txt token=abcdef1234567890 $(touch pwned.txt) `whoami`"
        )
        with tempfile.TemporaryDirectory() as cwd:
            result = run_hook(official_payload(prompt), cwd)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stderr, b"")
            text = result.stdout.decode("utf-8")
            for sentinel in ("PRIVATE_SENTINEL_987654", "a.b@example.org", "Alice", "secret.txt", "abcdef1234567890", "pwned.txt", "whoami"):
                self.assertNotIn(sentinel, text)
            self.assertEqual(list(Path(cwd).iterdir()), [])

    def test_output_is_static_and_deterministic(self):
        with tempfile.TemporaryDirectory() as cwd:
            first = run_hook(official_payload("Help me plan the launch from notes.txt"), cwd)
            second = run_hook(official_payload("Can you make the corners less boxy?"), cwd)
            self.assertEqual(first.returncode, 0)
            self.assertEqual(second.returncode, 0)
            self.assertEqual(first.stdout, second.stdout)
            expected = hook.build_output().encode("utf-8")
            self.assertEqual(first.stdout, expected)
            self.assertIn(hook.WORKFLOW_VERSION.encode("utf-8"), first.stdout)
            self.assertNotIn(b"notes.txt", first.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
