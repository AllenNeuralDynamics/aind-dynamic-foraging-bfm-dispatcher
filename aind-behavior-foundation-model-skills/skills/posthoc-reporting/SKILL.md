---
name: posthoc-reporting
description: Post-hoc analysis and reporting conventions for studies — the fixed report skeleton (Question, Answer findings, Methods, Results, Caveats), frontmatter claims tied to JSON pointers, uncertainty and estimand naming, the claims check before a report goes live, report files with YAML frontmatter and BEGIN/END result markers, JSON _meta blocks, launch_record results.md stubs, Makefile targets, cache .gitignore policy, one-producer-per-artifact, and running report generation locally rather than on HPC. Use when writing, editing or regenerating analysis reports, figures, or JSON summaries from finished W&B groups.
---

# Post-hoc analysis & reporting

This skill is the source of truth for analysis/reporting conventions (the one-line
rule lives in `AGENTS.md` §12). Full artifact contracts: `references/` here. Start a
report from the scaffolder (`make new-report`); never mirror an old report, whose
layout may predate these rules.

Studies live in **`aind-dynamic-foraging-bfm-studies`**, a sibling checkout of the
dispatcher (split out at tag `studies-split-v1`, dispatcher #124). Every `studies/...` path
below is relative to that repo's root; the launchers stay in the dispatcher.

**Field definitions live in the studies repo** — report frontmatter
([`schemas/report-frontmatter.v1.schema.json`](https://github.com/AllenNeuralDynamics/aind-dynamic-foraging-bfm-studies/blob/main/schemas/report-frontmatter.v1.schema.json)),
analysis `_meta` ([`schemas/meta.v2.schema.json`](https://github.com/AllenNeuralDynamics/aind-dynamic-foraging-bfm-studies/blob/main/schemas/meta.v2.schema.json)) and the
vocabulary ([`CONTEXT.md`](https://github.com/AllenNeuralDynamics/aind-dynamic-foraging-bfm-studies/blob/main/CONTEXT.md)). This skill keeps the rules and the why. Run
`make validate` at the studies root before a PR; CI's required `provenance` check runs the
same checker and fails on any new finding.

## Principles

1. **Reports are code** — committed, regenerable, diffable; changed only via their
   producer script (manual prose lives outside markers).
2. **One producer per artifact** — every figure/JSON is written by exactly one script.
3. **Caches are `.gitignore`'d** — anything re-derivable from W&B (per-subject pulls,
   `analysis/_cache_*.json`). Curated summary JSON and reports/figures are committed.
4. **Provenance lives inside the artifact** — JSON `_meta`, report frontmatter.
5. **Idempotent regeneration** — `make r<n>` twice produces identical files
   (see the caveats below: `_meta` timestamps and cross-machine figure bytes).
6. **Every claim points at a number** — a report's findings live in its frontmatter,
   each tied to a value in its JSON; prose explains them and adds none.
7. **A fresh reader checks the text** — before a report goes live, a new agent that
   did not write it compares every claim with the numbers.

## Report content (hard rules)

Why: a survey of all 46 reports (2026-10-28) found the script-written result blocks
matched their JSON, but the hand-written text did not hold still. Prose went stale after
a block was regenerated (13 r2 kept the pre-rescue "12% fail k̂"). Claims swung on
unchanged numbers (13 r1's account of the HB gain reversed about five times in 40 hours).
A producer printed a fixed conclusion on an `n/a` comparison (01 r7). Prose quoted
numbers with no source. The verdict lived in three places that disagreed. There were five
title styles, two templates and seven ways to write uncertainty.

The report's **first author** (the first entry in `authors`) approves; the rules below that
need a person's decision name that role.

These rules apply to reports with frontmatter `schema_version: 2`. A version-1 report
keeps the version-1 rules until its results, claims or result blocks change; that change
bumps it to 2 and brings it up to these rules. A typo, link or wording fix stays on version 1.
Never add a finding to `schemas/provenance-baseline.json` instead. The checker checks the
machine-checkable parts (`schemas/README.md`, "Version-2 reports"): it enforces the schema fields, claim pointers and stale generated verdicts, and prints a note (level
`info`, never fails CI) for a missing or out-of-order skeleton heading and for stale prose.

### Skeleton

Every report has these sections, in this order. `make new-report` writes them; the
template is in `references/report-contracts.md`.

1. `# r<n> — <the finding in a few words>`. The title states the result, not the topic.
   (The checker prints a note, never a CI failure, when the title or one of the seven `##`
   sections below is missing or out of order, or a claim section lacks its block or its
   caveats; extra `##` sections between them are allowed.)
2. `## Question`: the question in one or two sentences, why it matters, and what a reader needs
   to follow the report.
3. `## Answer`: first the high-level answer to the question in a few sentences, then numbered
   claims `Claim 1`, `Claim 2`, …, one line each, not too detailed. They summarise
   the report's argument at a high level: the headline first, then what supports it, then
   what limits it. Never in the order the analysis was done, and never one claim per
   figure by default. Merge claims that make the same point at different settings (for
   example "decoding works at K = 3" and "decoding works at K = 2–10" are one claim).
   About five at most; more claims need a new report. ("Claim", not "finding": a finding is
   what a review raises.)
4. `## Methods`: only what every claim shares: a script-written facts block (mice, sessions,
   split, seeds, model versions, interval type) read from the frozen inputs, then prose on the
   shared approach. An approach that the study's reports share lives once in the study README;
   the report says "as in the study methods, except …". A method only one claim uses goes
   under that claim.
5. `## Results`: one `### Claim k — <the claim, in full>` section per claim, so a reader can
   judge each claim in one place. Write it for a scientist outside the project who asks "I
   don't understand Claim k" — not as an audit trail in the order the work was done. In order:
   - **Why and how.** (a) The question: one sentence on what the claim answers and why it
     matters. (b) The manipulation: what was done, in two or three plain sentences, before any
     number. (c) The measure and its baseline: name the quantity, and point to its value with
     no manipulation (a row of the block's table).
   - its `result-k` block (producer-written): every figure that supports the claim, each with
     its legend (what is plotted, n, interval type) **and a "How to read it" sentence**, one
     clause per axis or direction ("up = more removed; left = worse prediction"). Then a table
     of conditions (the baseline, the test, every control) × measures, so the prose cites
     values instead of retyping them.
   - **What it shows.** What the figures show and why that supports the claim. Separate what
     holds by construction (true of any model, or forced by the method) from the informative
     comparison, and name the most likely misreading and why it is wrong. Cite numbers as
     "Claim k" or from the block; never retype them.
   - **Caveats.** What limits this claim only, or "None beyond the study caveats below."

   Plain words; at most one new term per sentence, defined where it first appears.

   Figures are numbered on their own
   (`Fig. 1`, `Fig. 2`, … in caption order, supplementary `Fig. S1`, …): a claim's section shows
   whichever figures it needs, so claim k and Fig. k need not match. Supplementary sections are
   `### Supp. 1 — …`, `Supp. 2`, … (never a bare `S1`, which collides with state names).
6. `## Caveats`: what limits several claims or the whole study, and the other explanations not
   ruled out. A caveat of one claim stays under that claim.
7. `## Next`: the next step and the open questions, or "none".
8. `## Provenance`: W&B groups, inputs, reproduce command.

The earlier layout (claims' interpretation in a `## What it means` section after Results) stays
valid until a report's next revision; a new version of a report moves to this one.

**Write for a reader who was not there.** A report is read by people (and agents) who never saw
the sessions that produced it. Never assume the reader knows the conversation, the plan
discussion, an issue thread or a session's shorthand: define every label, variant name, model
name and abbreviation in the report where it first appears (or link its glossary entry), say
what a comparison is between, and give the reason for a choice instead of "as discussed".
"The fix", "the new run", "variant B", "the usual split" mean nothing to a new reader.
Link every earlier report the text builds on, with the claim it uses (`as in [r1](r1-pilot.md),
Claim 2: ...`), and say in a clause what it showed; a bare "as in r1" is opaque (study 30 r2's
cold reader could not follow it).

### Claims and the verdict

- Each finding is a frontmatter claim with a JSON Pointer (RFC 6901, a path to one value)
  to the number that supports it:
  `claims: [{id: Claim1, text: "...", pointer: "analysis/r1_fit.json#/delta_ll/mean"}]`.
  An unresolved pointer is an error on a live report and a note on a draft, so a fresh
  scaffold passes before its producer has run.
- **The frontmatter claims are the only home of the verdict.** `make -C studies/<study>
  verdicts` writes them into a generated `<!-- BEGIN verdicts -->` block in INDEX.md (a
  table of every version-2 report: report, status, question, verdict) and in the README
  `## Verdict` (claims of live version-2 reports). Never edit those blocks by hand; the
  checker warns when they are out of date (`verdict-stale`).
- Prose explains the claims and adds no new ones. Cite a claim by its label ("Claim 2 shows"; claim id `Claim2`) and a figure as "Fig. 3"
  instead of retyping its number. A number you must write in prose comes from the
  report's JSON; an advisory note (`report-prose-number`, never fails CI) flags any
  decimal or percentage that matches nothing there. Write a true constant as inline code,
  or add it to `PROSE_CONSTANTS` in the checker.
- **A producer never prints a fixed conclusion sentence.** A verdict word is a JSON field
  that the code chooses from the numbers, and the claim points at it — as study 10 does:
  `"n/a" if stats["noninferior"] is None else ("non-inferior" if stats["noninferior"]
  else "not non-inferior")`. Handle the missing case first, so an unavailable comparison
  shows as `n/a`, never as a verdict.

### Numbers, uncertainty and names

- Every number carries n and an uncertainty: a 95% CI (a credible interval for a Bayesian
  fit) or the SEM. Name which one, and what n counts (mice, sessions, seeds). With one
  seed, write "single seed, no error bar".
- Name the estimand in full — the exact quantity, including how it is aggregated — with
  the `CONTEXT.md` glossary name, in table headers, claims and the JSON key or metadata:
  "held-out likelihood, trial-pooled" is not "held-out likelihood, per-subject median"
  (13 r1 and 13 r2 used one label for both).
- Explain a specialised term in one sentence where it first appears, and link its
  glossary entry.
- A number from another study is a named version from the registry in
  `studies/util/references.py`: `ref("gru_ceiling")` (the default) or
  `ref("gru_ceiling.v2_h128")`; pass its `.source` to `build_meta(inputs=...)` and its
  `.upstream` to the report's `upstream`, and print it with `.cite()`, e.g.
  "0.7282 (`gru_ceiling.v2_h128`)". A non-default version needs one line of why. Compare
  two numbers only if their conditions (protocol, model, mice, metric, split) match, or
  say that they do not. A new measurement gets a new name; never repoint an entry.

### Changing a report

- After a result block or its inputs change, re-read every hand-written sentence in the
  report, and every sibling report that says "same as r<n>". Then update
  `prose_reviewed: {date, blocks: {<block>: <sha256>}}`. The checker prints a
  note (`report-prose-stale`) when a block's digest differs, and prints the new digest to paste
  once you have re-read the prose.
- A `live` report's title and claims change only if the numbers changed, or a CHANGELOG
  entry gives the reason and the first author reviews it. Rewording counts as a change.
- A draft carries `draft_reason:` (one line, e.g. "k̂ rescue pending").
- **Draft → live** needs all eight: (1) the question in one sentence; (2) Answer findings
  that match the claims; (3) at least one figure; (4) n and uncertainty on every number;
  (5) caveats; (6) a next step; (7) terms explained; (8) readable without the sessions'
  context (above; the cold reader checks it). Then a claims check, then the first
  author's explicit go-ahead.

### Claims check

Run it before draft → live, and on any change to a live report's claims.

**The loop (studies#164, #167).** Each run costs ~10 min and ~180k tokens. One claims check,
run on the final text, then one re-run after fixes: usually two runs.

1. **Self-check** (you, same session, no agent): every caveat the study's PLAN or variant notes
   promise is in the report; every number or comparison in hand-written prose is cited by claim
   ID or computed by the producer into a block; each null or test matches the design
   (stratification, pairing); each figure caption states its n; README and PLAN are current.
2. **Technical review**: request Copilot on the PR and finish its rounds (issue-tracking skill),
   until no High is open. Copilot's fixes change code, JSON and figures, so they come first.
3. **The first author's content edits.** Everything the first author wants changed in the text
   goes in now, before the check, so the check reads the final text.
4. **Cold reader** (`references/cold-reader.md`): a fresh agent with no project context reads the
   report and lists where it could not follow (undefined terms, logic gaps, figures it could not
   read, likely misreadings). Fix what it lists, then say in the PR what changed. It asks "can a
   reader follow it?"; the claims check asks "is it true?". Cheap (~2 min, ~80k tokens for six
   claims); no record. **At most 2 passes per report version:** a second pass only if the fixes
   rewrote whole claim sections, and it reads only those, with the first pass's list. Then stop:
   a fresh reader always finds something. It also surfaces truth problems as confusion (study 30 r3: an r inflated
   by arbitrary sign order; a "none reaches" the figure contradicts), so it runs before the
   claims check.
5. **Claims check.** Add the `claims-check` label to the PR (the studies Claims check Action runs
   it and commits the record), or run it by hand as below.
6. **Fix every High and Medium finding**, answer every finding in the record, do the **author
   check** below, then **one re-run** (label again). Low findings may be closed with a reason.
   The re-run reviews only what changed (re-run mode, below).
7. **The first author sorts the findings and gives the go-ahead.** They may move a finding to
   another severity (the record's `Severity` column); they edit no text except to fix a High.

**Two reviewers, two jobs.** The claims check reviews a report's scientific facts: claims
against numbers, estimands, uncertainty, caveats. Copilot is the technical reviewer: code,
reproducibility, provenance, schemas (studies `.github/copilot-instructions.md` tells it so).
Do not take a wording change to a claim or to report prose from Copilot; that is the claims
check's call.

**Fix minimally**: delete or narrow a sentence rather than add one. New prose is where new
findings come from (r1's only blocking finding was in a caveat written while fixing the run
before). A comparison that must stay goes into a producer-written block.

**Author check before a re-run** (study 21, #206: run 3 raised two Mediums in text that run 2's
fixes had written, and one fixed sentence lived on in sibling reports):

1. Fixes delete or narrow text; a new sentence is the exception and needs a source.
2. List every hand-written sentence added or changed since the last record
   (`git diff --word-diff=plain <record's commit>..HEAD -- <report>`) and check each against
   the file or pointer it rests on.
3. Search the study's other reports (and any report that copied the sentence) for each changed
   sentence, and fix every copy in the same commit.

**Re-run mode (`claims-check/5`).** When the PR already has a record for the report, the
re-run gets that record's findings with your severity and answer, the word diff of the report
since the commit it checked, and the files it read that changed since (the Action builds this;
by hand, give the same, see the rubric's "How to run it"). It checks each `Fixed` answer
(`fix_checks`), reviews changed text in full, and raises only High-class findings on unchanged
text. A finding you answered keeps your severity unless its sentence or source changed. The new
record carries the previous record's files forward in the same sections (evidence under
`inputs`, code and reading context recorded but not checked), so a changes-only review that
cites fewer files still goes stale when that evidence changes.

- Launch a **new** agent with the Agent tool (general-purpose, Opus 5.6 at high effort),
  read-only, with
  `references/claims-check-rubric.md`. **Never `subagent_type: "fork"`:** a fork inherits
  the writing conversation, and the point is a reader who did not write the report.
- Give it a read-only checkout pinned to the report's commit, and as starting points the
  report, the diff against its last live version and the claim values at both commits. It
  follows the report's references itself. Commit messages, PR threads and notes are not
  evidence; the CHANGELOG is claims to check. Guards are in the rubric. Name **one output file** (scratch,
  not the repository): the rubric (`claims-check/5`) has it write its JSON + summary there,
  give every finding an id (`finding`, e.g. `C3.1`), its check (`item`, C0–C9) and a `severity`
  (High / Medium / Low), and reply with only the path and counts.
- **Commit a record of every run** (studies#160) with `studies/util/claims_check.py`
  `write_record(study, report, inputs=[...the starting points and every file a verdict cites...], rubric_version=...,
  model=..., prompt=Path(brief), response=Path(<reviewer's output file>), responses=...)`, or
  its CLI (`python studies/util/claims_check.py --report ... --inputs inputs.txt --response
  <file> ...`). Never retype the response: pass the reviewer's file. Pass the report only as `report`, never
  in `inputs`: it is keyed by its claims + body, so a `status` flip does not stale the record. Call it right after the run, before
  you edit anything, so its digests describe what the reviewer read. Files it opened but did not
  cite stay out of `inputs`: a record goes stale when the evidence a verdict rests on changes, not
  when an unrelated file does. It writes
  `analysis/provenance/claims_check_<rN>_<date>.md`: the prompt verbatim, the response
  verbatim (with their sha256), your answer to each finding, and the digests of the report's
  claims + body and of every input.
- Paste its summary in the PR as the review thread. Answer every finding: fix it, or say why
  not; put the same answers in the record's responses.
- **`make validate` enforces that the record is current and answered.** A live report with no
  record is an error; a record whose report content or inputs changed is a warning (CI fails);
  a claims-check/4 or later record with a finding id missing from its answers table fails a live report.
  So after fixing the findings, run the check again on the fixed report and commit a second
  record before draft → live. Changing only `status` or `prose_reviewed` does not make a
  record stale, and neither does a change to code alone: `.py` files are recorded under `code`,
  not checked, since a code change that alters a number or a sentence shows in the JSON body or
  the report text.
- **Round limit: at most 3 records per report per PR** (the Action enforces it). The re-run after
  fixes is normally the last. Fix **High** findings (the rubric's `severity`: a value that is not
  the quantity its claim names (C0), a claim contradicted or overstated (C1/C2), a wrong or
  unsourced number (C3), an estimand mix-up that changes what a claim means (C6), a verdict that
  contradicts its table (C9)) and **Medium** findings (a missing caveat, a number without n or
  uncertainty, a changed claim with no CHANGELOG entry; a missing caveat is Medium only if it changes how a reader takes a claim's value, direction or n). If the re-run raises a new High or Medium,
  fix it and run once more (the third record); leaving a Medium unfixed instead needs the first
  author's explicit exception, with the reason in its answer row and a linked issue. A new Low is
  answered in the record without another run. **Low** findings (wording, a stale sentence outside the claims) may be closed as won't-fix,
  with a one-line reason. Answer every finding by its id (`C3.1`) in the record's answers table:
  `| Finding | Severity | Response |`, the response starting with Fixed, Deferred or Won't fix.
- **A C0 High that needs a code fix** (the producer computes a different quantity than the claim
  names) changes code and JSON: one extra Copilot round on that fix is allowed past Copilot's
  limit, then the claims re-run.
- **Copilot after the claims check** (a round you had to request, e.g. after a CI fix): fix freely
  what leaves the record current: no change to the report's claims or text, nor to any checked
  input (a JSON body, a figure, a CSV, an upstream file); code and reading context are recorded,
  not checked, so a code tidy-up qualifies. Fix a finding that would change a checked digest only
  if it is High, with one claims re-run. Why: a reviewer always finds something and any edit
  stales the record, so without a stop rule the loop never ends. A later change to a live report
  starts the count again.
- **When versions stop.** A report goes live when its last claims check has no open High and no
  open Medium. Deferring a Medium is the first author's exception, with the reason in the record
  and an issue; a new revision opens only for such a kept Medium, new data, or a correction. Low
  findings never open one.
- Its output describes the report. It never feeds the frontmatter, INDEX or README.
- The **scientific review** is a different, advisory reviewer across reports (blind spots,
  scores, ideas). Keep the two apart; mixing the jobs makes the claims check miss more.

## Never retype another study's number (hard rule)

A comparison against another study (the GRU ceiling, the best RL baseline, another study's
curve) reads the number from that study's **committed JSON**. New code reads a named version
from `studies/util/references.py` (`ref(...)`, see "Numbers, uncertainty and names"); older
producers use the readers in `studies/util/cross_study.py`. Pass the **source JSON** (the
entry's `.source`, or the helper's matching `*_SOURCE` path; never the module) in
`build_meta(..., inputs=[...])`,
so a change to the number makes the artifact stale, and name the source in the report's `upstream`:
`{study, report}` for a result, `{study, wandb_group}` for raw data. The checker then warns
when that source is corrected, superseded or retracted (`report-upstream-stale`), or when the
declaration is missing (`report-upstream-undeclared`). Under the baseline ratchet that
warning fails CI, so a correction PR also regenerates or re-points the reports that depend on
it. A retyped constant (`GRU = {614: 0.7268}`) is invisible to every check; it is how two GRU
comparators (H128 0.7268, H256 0.7290) came to be quoted interchangeably until study 11
untangled them.

## Pin the W&B groups — never discover them live (hard rule)

A producer MUST read runs from a **declared allowlist** of W&B groups
(`WANDB_GROUPS = [...]` at module level, queried per group, as in
`studies/01-gru-scaling-law/analysis/nxd_scaling.py` / `freeze_nxd.py`). It must NOT query the whole
project and keep whatever matches its grid.

Why: a project-wide query silently absorbs **any** new run that happens to fit the
cell definition, so a report's numbers change when someone launches something
unrelated. This actually happened — `02-gru-scaling-law-ignore/analysis/scaling.py`
globbed the project, and a 200-step validation smoke run moved its published H16
mean from 0.71635 to 0.70348 (SEM 5.3e-5 → 1.3e-2) with no code change. Pinned
producers (studies 01/03/04) ignored the same run and reproduced exactly.

`_meta.wandb_groups` must be a subset of the declared allowlist — never a set
discovered from whatever the query returned, which makes a contaminated pull look
self-consistent.

## Freeze the numbers, key them by an immutable ID — never a live handle (hard rule)

A committed figure/table MUST be built from **frozen values in a committed file**
(CSV/JSON), read by an **offline** producer. The producer must NOT fetch from W&B,
cloud storage, or any live API on the reproducible path — W&B is a live view, not a
frozen store (runs get deleted, artifacts re-versioned, `:latest` re-pointed, tags
edited). A query is reproducible only until someone touches the project.

The run identifier is the provenance **key**, not the data. Record it *in the frozen
file* so each row is auditable and deterministically regenerable — but the committed
file, not the run, is the source of truth. Two columns per row:

- `wandb_run_id` — the run whose config (n / hidden / embed / seed …) fully identifies
  the cell. Human-readable, but a run alone is not enough: it can be deleted or its
  output artifact re-versioned.
- an **immutable digest** of the exact input used — the artifact `version_id` /
  content digest that produced the number. This is the authoritative key; `:latest`,
  a sweep-membership query, or a W&B group are NOT immutable and must never be the key.

**Never key a value by an ambiguous or mutable handle.** Three that have burned us:
- **Filename prefixes that look like IDs but aren't.** A producer hardcoded paths like
  `.../v833ecb41_subject_embeddings.pkl`; the same logical run was re-saved many times
  and the prefix->run mapping drifted, so re-running loaded *different data* — the figure
  "totally changed" with no code edit. Fix: read by immutable `version_id`, resolved via
  lineage, not by on-disk name.
- **Content that omits the swept axis.** The stage-1 embedding pickle records
  `n_subjects` + `embed_dim` but NOT `hidden_size`; the grid ran hidden {16,64}, so
  `(n, embed)` was not a unique key and pooling "all copies of a cell" silently mixed
  two widths — which manufactured a fake run-to-run "spread" (~0 for embed-4 where
  recovery saturates; up to 0.76 for embed-2 below the identifiability threshold). If
  content must be the key, ASSERT the discriminating config is present before trusting it.
- **A mean over ambiguous copies wearing one run's ID.** Averaging those mixed-width
  pickles and stamping the single canonical `run_id` on the mean implies run-specific
  precision that doesn't exist. Freeze ONE deterministic value per cell, keyed to the
  one immutable digest that produced it — don't average and relabel.

**State the absence of replicates.** Single seed per cell => no run-to-run variance =>
no error bars. Say so in the caption/Methods; never let a reader infer a band that was
never measured.

To refresh numbers: re-run extraction on an authenticated node and **overwrite the
committed file** — the git diff is the audit trail. The offline producer never changes.

## What "reproducible" actually means here (verified 2026-07-11)

- **Data (curated JSON/CSV) is exactly reproducible** — a re-run changes nothing but
  `_meta`. This is the thing to check: `git diff` the JSON, ignore `_meta`, expect zero.
- **`_meta.produced_at_pt` (and `studies_git_sha` / `studies_git_dirty`) change every
  run**, so regeneration always dirties the tree. A CI check cannot be a bare
  `git diff --exit-code` — it must ignore `_meta`.
- **Figures (SVG) regenerate byte-identically on one plotting stack**: `figure_style`
  fixes the SVG ids, drops the date and vendors its font. On another matplotlib version
  the bytes can still differ, and the legacy PNGs of studies 01–11 differ across machines
  (~6% of pixels): `environment.lock` pins the wrapper commit that produced the *metrics*,
  not matplotlib. An image diff after regenerating elsewhere is **not** evidence that
  results changed. CI ignores image bytes; confirm via the JSON.

## Run report generation LOCALLY, not on HPC

**A report producer runs in the local sandbox by default. Reaching for `sbatch` is the
error.** This follows from the freeze rule above rather than being a separate policy: a
producer on the reproducible path reads a committed CSV/JSON and touches no live service,
so it has nothing to gain from a compute node — and an `sbatch` round-trip adds queue wait,
a second checkout to keep in sync, and a log file to go fetch, in exchange for nothing.

The discriminator is **not** "does it read W&B" — it is whether the script needs something
the sandbox genuinely lacks. Three things do:

```bash
# scripts that need a node; everything else runs locally
grep -lE 'wandb\.Api\(|^\s*import wandb|from wandb|/allen/|BEAKER_TOKEN' analysis/*.py
```

- **The `wandb` Python SDK** — `wandb.Api()` cannot start in the sandbox (it spawns a
  `wandb-core` helper the sandbox blocks). Study 01's `freeze_per_subject.py`,
  `freeze_rl_baseline.py` (also `/allen`), `freeze_nxd.py`, `freeze_generative.py`;
  `mature_fewshot_curve.py`.
- **The `/allen` mount** — HPC-only (`freeze_rl_baseline.py`'s fallback).
- **Large artifact streaming** — `fetch_gru_history_patterns.py` (`BEAKER_TOKEN`, ~3.1 GB).

**Since dispatcher #177 every study's `make all` is offline, and CI enforces it**
(`scripts/check_regeneration.py` in the studies repo, no credentials). The live reads above
live only in `freeze-*` Makefile targets that write a committed frozen JSON — one row per kept
run, keyed by W&B run id plus the artifact digest (or the `/allen` file's sha256) where a
table was read — and the producers read only that file. A new producer that needs W&B
follows the same split: freeze script + offline producer.

Everything else is local, **including W&B reads over GraphQL.** `api.wandb.ai` + `requests`
works fine in the sandbox and only needs `WANDB_API_KEY` exported — that is what
`references/wandb-graphql-sandbox.md` is for. Study-02's `scaling.py` pulls W&B this way and
runs locally; study-01's `freeze_nxd.py` pulls the same kind of data through the SDK and
cannot.
**Same data, different route, different answer** — so read the import, don't assume from the
fact that a producer mentions W&B.

Pure formatters are the clear-cut local case: they read the frozen file and rewrite report
markers or redraw a figure (`update_final_report_nxd.py`, `update_r8.py`,
`pswitch_history_patterns.py`, `embedding_param_decode.py`; study-02's `update_reports.py`).

A refresh spans both classes — study-01's `make freeze` (node) rewrites the frozen JSONs,
then `make r7` (local) runs `nxd_scaling.py`, `rl_baseline.py` and
`update_final_report_nxd.py` offline — so the rule is per script, not per target. Run the extraction where it has to run, commit the frozen
file, and do the report step locally off that commit. That split is also what lets someone
without cluster access reproduce the report half.

## Layout (per study)

```
studies/<study>/
  Makefile                 # one PHONY target per report; `all` regenerates everything
  environment.lock         # pins the wrapper commit that PRODUCED the metrics
  CHANGELOG.md
  analysis/
    <producer>.py          # one script == one report block or one JSON producer
    <producer>.json        # carries _meta (via studies/util/_meta.py, pass study_root=)
    wandb_keys.py          # comment-only contract naming the exact W&B summary keys read
    fig_<slug>.svg         # paper style, written by studies/util/figure_style.save_figure
    slides/                # optional slide versions (style="slide"); reports embed the paper ones
    reports/
      INDEX.md             # one row per report
      r<n>-<slug>.md
    provenance/            # backfill history, metric caveats, etc.
```

Shared helpers live in `studies/util/` (`_meta.py`, `figure_style.py`) — reuse them,
never copy per-study. Commit derived outputs (JSON/CSV/SVG); gitignore only caches.

## Figures: paper-style SVG (hard rule)

Every figure is drawn with `studies/util/figure_style.py` and saved only through
`fs.save_figure(fig, HERE / "fig_<slug>.svg")`, which writes SVG (never PNG/PDF) and refuses
a file that would break in Illustrator. `make validate` and CI run `scripts/check_figures.py`
on every study except the legacy 01–11 (printed `EXEMPT` until redrawn).

- `fs.apply_paper_style()`: Nature style, 5–7 pt Arial, 8 pt bold panel letters
  (`fs.panel_label`), Okabe–Ito colours.
- Draw at print size and **size by content, not by column**: ≈15 mm per bar or violin,
  35–45 mm per scatter panel, + 18 mm per y axis (`fs.mm(fs.fit_width(groups=4), 55)`).
  At most 183 mm wide; any height (a prototype grid can be tall).
- No math text (`$...$`, default log ticks): it splits into one letter per text box. Use
  Unicode (σ, ρ, ², −, ≈), `fs.plain_log_axis(ax)` and `fs.num(x, "+.3f")` for a true minus.
- Slide versions: `fs.apply_slide_style()` and `save_figure(..., style="slide")`, in an
  `analysis/slides/` directory.
- Leave `plot_style.py` byte-for-byte alone: `build_meta` digests every imported
  `studies/util` module, so editing it marks the legacy producers' artifacts stale.

## Start a report from the scaffolder

```bash
make new-report STUDY=<study> SLUG=heldout-curve TITLE="Held-out vs D" [AUTHOR=han]
```

From the studies repo root. It takes the next free `r<n>` (counting Makefile targets too, so
a deleted draft's number is never reused) and writes `analysis/reports/r<n>-<slug>.md`
(draft frontmatter, a `result-1` block), a producer stub `analysis/r<n>_<slug_>.py` (the
slug with `-` turned into `_`, e.g. `r3_heldout_curve.py`; it writes `r3_heldout_curve.json`
and already calls `build_meta(..., code=[__file__])` + `write_artifact()`), the `r<n>`
Makefile target, and the INDEX row. Fill in the TODOs; add `r<n>` to `all` once the producer runs offline.
Add `tags: {model: [...], question: [...]}` for what the report does (values from the studies
repo's `schemas/tags.yaml`; a model only if this report trains or fits it). The atlas filters a
study by its own tags plus its reports', so a report doing a generative run or a methods check
is found even when the study's tags do not name it. A producer that writes the whole report
must write the tags too, or regeneration drops them.
Never copy an old report: its frontmatter may predate the schema.

## Contracts in brief (full templates: `references/report-contracts.md`)

- **Report** `r<n>-<slug>.md`: frontmatter per the schema — `status` is
  `draft | live | superseded | retracted`; `wandb_groups` are exact names, never globs;
  `inputs` are study-relative paths that exist, and commands or other studies' reports go
  in `upstream`; a report that amends an earlier one declares `corrects:` (the corrected
  report is never edited); `reproduce` is `make -C studies/<study> r<n>`. Script-owned
  `<!-- BEGIN result-N -->` / `<!-- END result-N -->` regions — anything inside is
  overwritten on regen; producers match marker pairs only. `schema_version: 2` adds
  `claims`, `draft_reason` (drafts) and `prose_reviewed` (see "Report content").
- **JSON** (`_meta` v2): write it with
  `build_meta(produced_by, WANDB_GROUPS, study_root=STUDY, code=[__file__], inputs=[...])`
  and `write_artifact(path, obj, outputs=[fig, "<report>.md#result-N", ...])` from
  `studies/util/_meta.py`. That records digests of the producer and the `studies/util`
  modules it imports (`_meta.py` itself is excluded: it shapes only `_meta`), of every
  committed input (a gitignored cache is never an input), and of every output — so the
  checker catches a stale figure, a hand-edited result block, or an input changed since
  the run. A freeze passes `kind="freeze"` and the external `sources` it read. Reproducible
  means *committed code + input bytes*; the whole-checkout `studies_git_dirty` flag is
  informational. Without `code=`, `build_meta` returns the v1 shape unchanged — leave
  frozen v1 outputs as they are and migrate a producer when you next touch it.
- **`launch_record/results.md`**: written once after the group settles —
  W&B group + project URL, Beaker exp id + resources, timestamps, status, headline
  metric, which reports it feeds.

## Multi-agent collaboration rules

- Never hand-edit inside a `live` report's markers — rerun its producer instead.
- One PR = one report or one producer change; don't silently shift another report's numbers.
- New analysis output ⇒ declare it: add to a report's `inputs:`, add `_meta`, add
  cache patterns to `.gitignore`.
- Never squash-merge (AGENTS.md §9); state assumptions in the PR body and cite the
  W&B groups that justify a changed claim.
- Reports use Seattle time and clickable W&B links (AGENTS.md §7).

## References (read on demand)

- `references/report-contracts.md` — full templates: the version-2 report skeleton and
  frontmatter, `_meta` JSON, `results.md` stub, Makefile convention, `.gitignore`
  policy, enforcement checklist.
- `references/cold-reader.md` — the cold-reader prompt (loop step 4): can a reader with no
  project context follow each claim?
- `references/claims-check-rubric.md` — what the claims check reviewer reads, checks and
  returns; give it to the new agent as its instructions.
- `references/wandb-graphql-sandbox.md` — pulling W&B data from the Claude Science
  sandbox where `wandb.Api()` can't run (GraphQL + `requests` recipe, deleteRun
  gotcha).
