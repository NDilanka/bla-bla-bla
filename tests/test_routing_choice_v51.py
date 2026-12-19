#!/usr/bin/env python3
"""Offline routing checks for choosing between options (invented prompts).

The choice rule was tuned on the first group only. The held-out group was
written before the rule was run on it. Known misses are asserted as current
behaviour, so a routing change fails here and needs review.
"""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("bla_bla_bla_prompt_hook_v51_choice", ROOT / "hooks" / "bla-bla-bla-prompt.py")
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)

TUNING_CHOICE = [
    "Which of these two vendors should we pick for the pilot?",
]
JUDGMENT_CONTROLS = [
    "Can you sort out why our onboarding emails keep getting ignored?",
    "Make a plan for moving our team's wiki to a new tool.",
    "Help me figure out what to put in the tutoring grant summary.",
    "Review this draft and tell me what feels off about the tone.",
    "Prompt only: turn my rough idea for a community garden app into a prompt.",
    "Our renewal notice looks off, can you improve it?",
]
HELD_OUT_CHOICE = [
    "Would you go with Notion or Obsidian for our team notes?",
    "Should we hire a contractor or do the migration in-house?",
    "Which option is best for a small nonprofit site, WordPress or Squarespace?",
    "Which of the three logo concepts should we use for the fundraiser?",
    "Is Rust or Go better for a small command-line tool?",
    "We have two quotes for the roof repair. Which one should we accept?",
    "Which is the better long-term choice: leasing the van or buying it?",
    "Between the two venues, which one fits our group better?",
]
KNOWN_HELD_OUT_MISSES = {"Between the two venues, which one fits our group better?"}

NEGATIVE_LOOKUP_AND_OPT_OUT = [
    "What is the capital of Portugal?",
    "Rename the file draft_v2.md to final.md",
    "Translate this sentence into Spanish: the meeting moved to noon.",
    "Convert 12 miles to kilometers.",
    "Sort these words alphabetically: pear, apple, fig.",
    'Format this JSON: {"a":1}',
    "/help",
    "Use the spreadsheet skill to fix the totals.",
    "Do not use the bla-bla-bla skill, just answer directly: how many days are in a leap year?",
    "Generate 5 random integers between 1 and 9.",
    "How many days are in a leap year?",
    "What is the boiling point of water in Fahrenheit or Celsius?",
    "Which one is the capital of Peru?",
    "Do not use the bla-bla-bla skill. Which of these two designs should we go with?",
    "Pick a random number between 1 and 9.",
    "Convert 3 cups to milliliters.",
    "Is 17 prime or composite?",
    "Translate 'good morning' into French or German.",
    "Which of these numbers is prime: 4, 7, or 9?",
    "Use the spreadsheet skill to choose between these two budgets.",
]


class ChoiceRoutingTests(unittest.TestCase):
    def test_tuning_and_judgment_controls_route(self):
        for prompt in TUNING_CHOICE + JUDGMENT_CONTROLS:
            with self.subTest(prompt=prompt):
                self.assertTrue(hook.should_route(prompt))

    def test_held_out_choice_prompts_route_except_known_miss(self):
        for prompt in HELD_OUT_CHOICE:
            with self.subTest(prompt=prompt):
                if prompt in KNOWN_HELD_OUT_MISSES:
                    self.assertFalse(hook.should_route(prompt))
                else:
                    self.assertTrue(hook.should_route(prompt))

    def test_lookup_and_opt_out_controls_stay_quiet(self):
        for prompt in NEGATIVE_LOOKUP_AND_OPT_OUT:
            with self.subTest(prompt=prompt):
                self.assertFalse(hook.should_route(prompt))

    def test_routed_output_carries_current_core(self):
        self.assertIn("bla-bla-bla-workflow-v5.1", hook.build_output())


if __name__ == "__main__":
    unittest.main(verbosity=2)
