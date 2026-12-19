# bla-bla-bla

> **Early experimental preview.** This is still being tested. It can miss details or get things wrong, so please check what it produces.

**Say what you want in your own words.** You don’t need specialist jargon or a perfectly written prompt. bla-bla-bla helps an agent understand the goal behind a rough request and carry it through to a finished result.

It starts with what is already in front of you and the context around the request. For work that needs judgment, it encourages the agent to look for and inspect useful references before starting substantive work, use methods that suit the task, and ask only the questions that would really change the outcome. Then it checks the actual result against the request and the evidence, and fixes what failed.

When something is unknown or cannot be checked, the agent should say so instead of making up an answer. If sources disagree, it works from the more authoritative one or flags the conflict. It also keeps working notes and internal remarks out of the final copy. The aim is to deliver the work you need, not merely rewrite your request or return a pile of suggestions. Simple mechanical tasks should stay simple.

## Using it

This is written as plain guidance, so it can be used with any agent or harness that accepts custom instructions. Start with [SKILL.md](SKILL.md) or the shared workflow in [core/workflow.md](core/workflow.md). Automatic activation is not available in every harness, and setup depends on the tools you use.

The skill itself does not require an API key. Where available and permitted, it can optionally use [Context.dev](https://www.context.dev/) to look up public information while keeping private material out of searches. Context.dev provided the API credits used for this project.

Released under the [MIT License](LICENSE).
