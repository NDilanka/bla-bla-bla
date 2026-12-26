# bla-bla-bla

> **Early experimental preview.** This is still being tested. It can miss details or get things wrong, so please check what it produces.

**Say what you want in your own words.** You don’t need specialist jargon or a perfectly written prompt. bla-bla-bla asks an agent to work out the goal behind a rough request and carry it through to a finished result.

For work that needs judgment, the skill asks the agent to start with the files and context you’ve given it, read the relevant sources, and ask only the questions that would change the outcome. Before handing over the work, the agent should check the result against your request and the evidence, then fix what it missed.

If a source says what happened but not who did it, the agent should describe the event without guessing who was responsible. If sources disagree, it should use the more authoritative one or flag the conflict. Simple mechanical tasks should stay simple.

## Test results

We compared the skill with ordinary prompting in blind tests on GPT-6.3 Astra in Codex. We tested v6 on one set of unseen tasks and v9 on another. Both matched ordinary prompting. Neither beat it. The skill is still experimental.

## Using it

If your agent accepts custom instructions, start with [SKILL.md](SKILL.md) or the shared workflow in [core/workflow.md](core/workflow.md). How the agent loads those instructions depends on the tool.

For Droid or Codex, download or clone this repository and open a terminal in the `bla-bla-bla` folder. You’ll need Python 3.8 or newer. Choose one installer per project and replace `../my-app` with the path to an existing project. Both installers work locally and leave your global settings alone.

### Droid

```sh
python project_install.py install --target "../my-app"
python project_install.py check --target "../my-app"
```

Open a new Droid session in the project and ask normally. A project hook in `.factory/` checks whether your request calls for the workflow. The installer won’t replace an existing `.factory/hooks.json`. That file contains local paths, so keep it out of Git.

To remove it, run this before moving the project or changing Python installations:

```sh
python project_install.py uninstall --target "../my-app"
```

### Codex CLI

```sh
python codex_skill_install.py install --target "../my-app"
python codex_skill_install.py check --target "../my-app"
```

Open Codex in the project. The skill appears under `.agents/skills/` as `write-plan-review-build-and-recommend-from-sources`. You can check for it with `/skills`. Codex decides when to use it. The installer also puts the helper files the workflow refers to in `.factory/skills/bla-bla-bla/`. It doesn’t install a hook.

To remove it, run this from the same copy of the repository:

```sh
python codex_skill_install.py uninstall --target "../my-app"
```

## Public references

The skill itself does not require an API key. Where available and permitted, it can optionally use [Context.dev](https://www.context.dev/) to look up public information while keeping private material out of searches. Context.dev provided the API credits used for this project.

Released under the [MIT License](LICENSE).
