# Cold reader

A cold reader asks whether a reader with no project context can follow a report. It does not
check whether the claims are true; that is the claims check (`claims-check-rubric.md`). Run it
after the first author's content edits and before the claims check (SKILL.md, the loop, step 4).
From study 30 (2026-12-22): on r3 it listed about 70 items over six claims in ~2 min and ~80k
tokens; most were readability, and five were truth problems that surfaced as confusion.

## How to run it

Launch a **new** agent with the Agent tool (`subagent_type: "general-purpose"`, never `"fork"`:
a fork knows the conversation, which is what the reader must not). Give it the prompt below with
the placeholders filled in, and name one output file in the study's scratch, never the
repository. Choose the reader to match the study: a scientist in the report's field who knows
the general methods but has never seen this project.

Then fix what it lists. Rewrite for the reader (SKILL.md, Results: question, manipulation,
measure and baseline, how to read the figure, built-in vs informative, likely misreading); do
not answer it by adding caveats. A figure legend is producer-written: change the producer. A
point that is really a truth problem (a number the figure contradicts, a statistic the method
inflates) is fixed like a claims-check High. In the PR, say in a few lines what the cold reader
found and what changed. No record is kept.

**At most 2 passes per report version.** Like any fresh reviewer, a cold reader always finds
something, so the list never reaches zero. The second pass is only for fixes that rewrote whole
claim sections (not a few sentences): give it the first pass's list and only the rewritten
sections, and ask whether each listed point is now clear and whether the new text adds a
problem. Then stop; the claims check comes next. A pass that lists only "sentences I read
twice" is done: those are style, not blockers. A new version of the report (new data, a changed
claim) starts the count again.

## Prompt

```text
You are a cold reader: <a scientist in the report's field, e.g. "a neuroscientist who studies
decision making and knows recurrent networks and hidden Markov models in general">, but you
have never seen this project. Read one report and say where you could not follow it. You are
not checking whether the claims are true; you are checking whether a reader can understand them.

Read this file:
  <report path>
You may also open a file the report links to explicitly for a definition or a method (the
study README's methods, a CONTEXT.md glossary entry), one link deep. Open nothing else, and do
not search the repository: no notes, plans, issues or other reports it does not link.
You may also look at the figures it embeds (SVGs in <analysis dir>): render each with
  rsvg-convert -z 2 <svg> -o <scratch png>
and read the PNG. Ignore the YAML frontmatter.

For each `### Claim k` section, and for Question/Answer/Methods as one unit, list:
1. terms or symbols used before they are defined, or never defined (a working link to a
   definition counts as defined; say if you needed one for something a sentence could say);
2. steps of the logic you could not follow, or had to guess;
3. places where a figure legend did not tell you how to read the figure;
4. anything you would likely misread, and what you thought it meant;
5. sentences you had to read twice.
Quote the exact words each time. Be specific and brief; skip praise. If a section has no
problems, write "none". End with the 3 changes that would help a reader most.

Write your answer to <output file> and reply with only that path.
```
