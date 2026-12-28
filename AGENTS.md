# Working on sophie-paper-research

A SOPHIE plugin (see README.md). Before any change:

1. Read sophie-code's `docs/DESIGN.md` §0, "Rules for changing SOPHIE": they apply here too. Tool replies say what comes
   next, tests are offline and independent of the machine, commit named files only on a green suite.
2. Read SOPHIE's own wiki page about this plugin (`how-it-works/paper-research` in `F:\workspace\sophie-wiki`) and update it
   when a change makes it wrong. How to build a plugin: `how-to-develop/research-plugins`.
3. Any research starts with the checklist in that wiki, `research/rules`.
4. Paper and book summaries live in the user's wiki, one copy. Generic pieces belong in sophie-code's core.
5. This repo has no progress file: record a change in sophie-code's `docs/PROGRESS.md`.
6. **This repo is public.** Before a push, check the diff for wiki text and private settings. Never publish either wiki.
