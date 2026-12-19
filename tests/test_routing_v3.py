#!/usr/bin/env python3
"""Offline routing checks for v3: open-ended artifact-creation intent and boundaries."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK_SCRIPT = ROOT / "hooks" / "bla-bla-bla-prompt.py"

_spec = importlib.util.spec_from_file_location("bla_bla_bla_prompt_hook_v3", HOOK_SCRIPT)
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)


def run_hook(prompt, cwd):
    payload = json.dumps(
        {
            "hook_event_name": "UserPromptSubmit",
            "prompt": prompt,
            "has_images": False,
        }
    ).encode("utf-8")
    return subprocess.run(
        [sys.executable, "-B", str(HOOK_SCRIPT)],
        input=payload,
        cwd=str(cwd),
        capture_output=True,
        timeout=10,
    )


CREATION_POSITIVES = [
    "Generate a campaign tagline for a new tea room.",
    "Generate a crest and motto for a sailing club.",
    "Generate a bedtime story opening about a brave tortoise.",
    "Generate a set of ten discussion prompts for a book club.",
    "Generate names for a new board game.",
    "Generate a color palette for an autumn menu.",
    "Generate a lesson sequence for a beginner pottery class.",
    "Generate a 6-panel comic storyboard about a lost robot.",
    "Generate a short jingle for a local radio spot.",
    "Generate a podcast intro script about urban gardening.",
    "Generate a three-minute toast for my sister’s wedding.",
    "Generate a moodboard for a mountain cabin interior.",
    "Generate a short film treatment about a midnight train.",
    "Generating a visual identity for a neighborhood bakery.",
    "Generating a set of taglines for a new tea shop.",
    "Generating a storyboard for an animated short about a fox.",
    "Generating a lookbook for a spring clothing line.",
    "Generating a workout progression for a beginner runner.",
    "Generating a title sequence concept for a short documentary.",
    "Generating a pattern for a knitted scarf.",
    "Can you generate a brand voice note for a pet bakery?",
    "Help me generate a mascot sketch for a math club.",
    "Could you create a motif for a ceramics studio?",
    "Please draft a naming set for a new board game.",
    "Let’s generate a tagline for our community radio show.",
    "Generate a short story about a fox.",
    "Generate a script about a lighthouse keeper.",
    "Generate a haiku about autumn.",
    "Generate a JSON summary with recommendations from these notes.",
    "Generate a CSV analysis with prioritized findings from the dataset.",
    "Write a Python script that designs a caching strategy for our service.",
    "Generate a schema and plan the migration for our data model.",
    "Review this.",
    "Critique this landing page.",
    "Can you give me feedback on this?",
    "Does version 3.2 of the library still support nested configs?",
    "Which releases include the incremental mode?",
    "What's the latest version of the helper library?",
    "What is the current release of the runtime?",
    "Is release 2.4 compatible with the LTS runtime?",
    "Create a PowerPoint presentation from these notes.",
    "Export this report to PDF.",
    "Improve the /api endpoint.",
    "Review the /docs guide.",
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

BOUNDARY_SKIPS = [
    # Direct technical/mechanical artifacts
    "Generate a JSON object with keys title and owner for Example Project.",
    "Generate a CSV of monthly totals from the table.",
    "Generate a regex that matches postal codes.",
    "Generate 10 random numbers.",
    "Generate a list of 10 random integers.",
    "Generate a list of the files in src.",
    "Create a list of folders in the workspace.",
    "Write a function to reverse a string.",
    "Create a Python class for users.",
    "Write a SQL query that returns active users.",
    "Generate a code snippet for sorting.",
    "Write a commit message for this diff.",
    "Generate a YAML config for the service.",
    "Create a schema for the events table.",
    "Generate a copy of the config.",
    "Generate a list of 100 random words.",
    # Exact copy/format controls
    "Write a short bio for Example Person, 3 sentences, mention X and Y.",
    "Generate a 20-word product description for Example Widget.",
    "Generate a poem in exactly four lines about the sea.",
    "Generate a 3-sentence summary of this meeting.",
    "Rewrite this paragraph in exactly two sentences.",
    "Return only the total: 19 + 23.",
    "Only reply with the three words.",
    "Format this JSON file.",
    "Sort these numbers in ascending order: 8, 2, 5.",
    "Translate 'Good morning' to Spanish.",
    "Convert 5 km to miles.",
    # Lookup
    "What is the capital of France?",
    "When was the bridge built?",
    "How many wheels does a bicycle have?",
    # Named specialists
    "Use the security-review skill to inspect this pull request.",
    "Use the pdf workflow to generate a summary.",
    "Follow the design-system workflow to create a token update.",
    # Opt-out
    "Don't use any skill; generate a slogan for our club.",
    "Without using any workflow, write a poem about the sea.",
    "Skip the skill and generate a mascot sketch for a math club.",
    # Explicit skill / slash
    "Use the bla-bla-bla skill. Generate a tagline for a new tea room.",
    "/bla-bla-bla generate a tagline for a new tea room.",
    "/other-tool generate a tagline for a new tea room.",
    # Existing unrelated controls
    "What time does the next train leave? See timetable.txt.",
    "Rename getUser to fetchUser in src/api.ts.",
    "Fix the typo in README.md.",
    "List the files in src.",
    "Hello",
    "",
]


class CreationIntentRoutingTests(unittest.TestCase):
    def test_open_ended_creation_imperatives_and_gerunds_route(self):
        for prompt in CREATION_POSITIVES:
            with self.subTest(prompt=prompt[:70]):
                self.assertTrue(hook.should_route(prompt), prompt)

    def test_boundaries_and_controls_stay_skipped(self):
        for prompt in BOUNDARY_SKIPS:
            with self.subTest(prompt=prompt[:70]):
                self.assertFalse(hook.should_route(prompt), prompt)

    def test_creation_payload_contract_and_no_prompt_echo(self):
        with tempfile.TemporaryDirectory() as cwd:
            for prompt in (
                "Generate a crest and motto for a sailing club.",
                "Generating a lookbook for a spring clothing line.",
            ):
                result = run_hook(prompt, cwd)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, b"")
                self.assertTrue(result.stdout.strip(), prompt)
                data = json.loads(result.stdout.decode("utf-8"))
                self.assertEqual(data["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
                context = data["hookSpecificOutput"]["additionalContext"]
                self.assertIn("bla-bla-bla-workflow-v5.1", context)
                self.assertNotIn(prompt, result.stdout.decode("utf-8"))
            self.assertEqual(list(Path(cwd).iterdir()), [])

    def test_boundary_payloads_emit_no_output(self):
        with tempfile.TemporaryDirectory() as cwd:
            for prompt in (
                "Generate a JSON object with keys title and owner for Example Project.",
                "Generate 10 random numbers.",
                "Write a short bio for Example Person, 3 sentences, mention X and Y.",
                "Use the pdf workflow to generate a summary.",
                "Don't use any skill; generate a slogan for our club.",
            ):
                result = run_hook(prompt, cwd)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, b"", prompt)
                self.assertEqual(result.stderr, b"", prompt)
            self.assertEqual(list(Path(cwd).iterdir()), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
