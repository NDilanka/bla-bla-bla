# bla-bla-bla

> **Experimental preview.** Improved answers have not been demonstrated, and the checks can miss omissions or unsupported claims. Review the output yourself, and keep private data out of public searches.

> Can you make these cards look a little less boxy?

You probably know what you mean. You might not know the name of the CSS property, or that someone already picked a corner radius for every card in the app.

That’s the idea behind **bla-bla-bla**. It’s a skill for [Factory Droid](https://docs.factory.com/harness/skills). You describe the change in your own words. Droid looks at what’s already there, figures out which details matter, and does the work.

Say your design system already has a `--radius-card` token. For the request above, the change might be as small as this:

```css
.card {
  border-radius: var(--radius-card);
}
```

You didn’t have to say `border-radius`. And Droid didn’t have to make up a number.

## What changes on a bigger job?

Say you ask for a realistic car in Blender. I’d want Droid to look at the car from several angles before it starts modeling. Then I’d want it to render a plain gray version and check obvious things. Can you see the grille? Do the wheels fit inside the arches? Is the whole car in frame?

That’s the part we missed in an early test. The model built a grille, but the body hid it. A nicer paint job wasn’t going to fix that.

For a bigger job, the skill asks Droid to look for 12–20 possible references, then actually open and compare about 5–8 good ones. Those numbers are a guide. Three pages repeating the same press release still give you one source. A local code change might only need the existing code, the tests and a nearby example.

The point is to catch mistakes while they’re cheap to fix. Check the result, fix what failed, and check it again. If Droid can’t inspect something, it should tell you.

## Try it in one project

You’ll need Droid and Python 3.8 or newer. Download or clone this repo, then open a terminal in the `bla-bla-bla` folder. Replace `../my-app` with the path to the project where you want to use it.

```sh
python project_install.py install --target "../my-app" --dry-run
python project_install.py install --target "../my-app"
python project_install.py check --target "../my-app"
```

Use `python3` if that’s what you normally run. The first command just shows you what would change.

Open that project in a new Droid session and try something like:

> Can you make this signup page clearer without changing the copy?

There’s no special phrase to remember. A small local hook looks for requests that need a judgment call in your main Droid session. When it finds a match, it adds the same instructions you get by calling the skill yourself. Simple lookups and formatting jobs should pass straight through.

The hook can miss. You can also ask for the full skill by name:

> Use the bla-bla-bla skill. Help me figure out why people keep getting stuck on this form.

Just want a better prompt to take somewhere else?

> Use the bla-bla-bla skill. Prompt only: help me plan the launch of my first app.

## What gets installed?

The installer adds the skill, a Python hook, and a small record of what it installed under your project’s `.factory/` folder. It doesn’t change your global settings. If you already have a `.factory/hooks.json`, it stops rather than replacing it.

The hook reads your prompt locally. It doesn’t log it or send it anywhere. Droid still processes your request as usual.

The generated hook config contains paths specific to your machine. Keep it out of Git. If you’re moving the project or changing Python installations, uninstall first, then reinstall.

## Do I need a Context.dev key?

No. If you’ve set `CONTEXT_DEV_API_KEY` in Droid’s environment and allowed web searches, the skill can use [Context.dev](https://www.context.dev/) to check a public fact that might change the answer. For example, does the current version of a library still support the option you’re about to use?

The skill tells Droid to use only public search terms and to make at most two Context.dev searches per request. That’s an instruction, not a spending limit enforced by the provider. If you want to keep a task offline, say so. Droid can still use the files you gave it.

Context.dev provided the API credits used for this project.

## Remove it

From this repo’s folder, run:

```sh
python project_install.py uninstall --target "../my-app"
```

## Does it work?

We’re still testing it. We’ve seen the hook deliver instructions automatically. That doesn’t tell us whether the answer got better. In our first blind Blender comparison, neither result looked like the real car.

## License

[MIT](LICENSE)
