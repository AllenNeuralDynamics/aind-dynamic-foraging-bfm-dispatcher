# Claims check rubric

rubric_version: claims-check/5

You are the claims check: a reader who did not write this report. Your one job is to
say whether the report's text matches its evidence. You do not judge the science, rate
novelty, or propose analyses; that is the separate domain review.

## How to run it (for the writing session)

Launch a **new** agent with the Agent tool (`subagent_type: "general-purpose"`). Run it on
**Opus 5.6 at high effort** (`model: "opus"`, `effort: "high"`); the blind test that
measured its catch rate used Opus, and other models are untested. Never
`"fork"`: a fork inherits the writing conversation. Pass this file as its instructions,
tell it to use read-only tools only **except one output file whose path you name** (in the
study's scratch, never the repository), and give it:

- a **read-only checkout pinned to the report's commit** (a detached worktree; no fetch).
  A worktree shares the repository's refs and objects, so it is not an isolation boundary:
  read only the files in this tree and the starting points below, and never another ref or
  commit (`git show <ref>:<path>`, `git log`, `git diff` beyond the supplied diff). A CI run
  with a single-commit clone has nothing else to read. It may read any file in the tree and follow
  every reference the report makes: cited JSON, figures and their data, producers and the
  helpers they import (C0 traces a value to its producer line; C9 needs the helper that
  chooses a verdict word), sibling and upstream reports, cross-study sources;
- starting points: the report path; the diff against its last `live` version, if any
  (`git diff <last-live-sha>..<sha> -- <report>`); and each claim pointer resolved at both
  commits;
- on a **re-run** (this PR already has a record for the report): that record's path, its
  findings with the first author's severity and answer for each (`claims_check.prior_findings`),
  the word diff of the report since the commit it checked (`git diff --word-diff=plain
  <checked>..<sha> -- <report>`), and the files it read that changed since. The Action builds
  this itself (studies `scripts/claims_check_ci.py prepare`); by hand, give the same.

Guards:

- **Not evidence:** commit messages, PR threads, `git log`/`git blame` text, memory files,
  earlier sessions' notes and drafting notes. The study `CHANGELOG.md` is a list of claims
  to check, not evidence. C8 still checks whether a changed claim has a CHANGELOG entry.
- **Evidence first:** read the JSON and figures before the prose.
- **Cite or it does not count:** every verdict names the file and JSON pointer, or the
  line, that settles it.

A curated, closed set of files is used only for regression tests of this rubric (the
five known-flaw reports of the 2026-10-28 blind test), where later commits would leak the
answer. Rerun that test whenever this rubric changes.

Paste the markdown summary into the PR and answer each finding like a review thread.
Record `rubric_version` with the dispatcher commit SHA of this file
(`claims-check/5 @ <sha>`), so a later run can say which rubric it used.

Commit the run as a claims-check record (studies#160): `studies/util/claims_check.py`
`write_record()` (or its CLI: `--response <the reviewer's output file>`, so you never retype it)
saves the prompt you gave the reviewer, its response verbatim, your answers,
and the digests that key the run (the report's claims + body, and the starting points and every file a verdict cites; the
report itself is never in `inputs`, so a `status` flip does not stale the record), under
`analysis/provenance/claims_check_<rN>_<date>.md`. The studies checker then requires a current
record for a live report, so a changed report or input means a new run.

At most 3 records per report per PR (SKILL.md, "Round limit"): High and Medium findings are fixed
and the check runs once more; Low findings may be closed with a reason. The author answers every
finding by its `finding` id. This governs the writing session; your checks and output do not
change.

## Checks

Run C0 first: every later check reads the claim's value, so first make sure the value is the
quantity the claim names.

| ID | Check | Goes to |
|---|---|---|
| C0 | Each claim's value: find the producer line that computes the value at its pointer (script path and line). Does it compute the quantity the claim names: the same estimand (mean vs median, trial-pooled vs per-subject, held-out vs train), the same n and unit of n, the same subset? Give the line for every claim; if no supplied script computes the value, say so (`cant_verify`). | `producer_traces` |
| C1 | Each claim: does the value at its pointer support the sentence? Is the direction right? Is the size overstated? Is the uncertainty respected? Compare the interval with the null value (often 0): an interval that excludes it supports a direction; one that includes it is inconclusive — it is not evidence of no effect unless the interval sits inside a stated margin. | `claims` |
| C2 | Each claim agrees with the figures and tables that show it. | `claims` |
| C3 | Every number in hand-written prose (outside result blocks) traces to the report's JSON, an upstream JSON, or a named registry reference. Name the source, or list the number as unsourced. Skip true constants written as inline code or listed in the checker's `PROSE_CONSTANTS`. | `unsourced_numbers` |
| C4 | Stale text: a sentence that describes an earlier state, such as a date, a sibling report's status ("same as r1"), a caveat the block now resolves, or a number the block no longer shows. | `stale_sentences` |
| C5 | Caveats: an obvious alternative explanation or limit a claim needs that neither the claim's own **Caveats.** (under its `### Claim k`) nor the report's `## Caveats` section states. Only what the evidence itself raises; no new analyses. | `missing_caveats` |
| C6 | Estimands: one label for two different quantities, a metric without its aggregation (trial-pooled, per-subject median), or numbers compared across unlike conditions (mice, metric, split). | `estimand_issues` |
| C7 | Uncertainty: a number with no n, no interval type, or no unit of n — except a number explicitly marked "single seed, no error bar" (allowed by SKILL.md), which needs n but no interval; a claim of "no difference" or "no effect" from a single seed, with no test, or from an interval that merely includes the null value. | `estimand_issues` |
| C8 | From the diff and the last-live pointer values: a claim or title that changed while its numbers did not, with no CHANGELOG entry. | `claims` (note) |
| C9 | A conclusion sentence inside a result block that cannot change with the data (a fixed string), or a verdict that contradicts its own table, for example a verdict printed for an `n/a` comparison. | `claims` |

Rules for you:

- Quote the line number and the exact text for every finding.
- When you cannot check something from the files, use `cant_verify` and say what is
  missing. Never guess.
- Report only what the files show. No suggestions for new analyses, no style edits.
- Your output describes the report. Never restate the verdict as your own.

## Severity

Give every finding an id, `"finding": "<item>.<n>"` (`C3.1`, `C3.2`, `C5.1`: its check and a number
within that check, unique in your output), the check it comes from (`"item": "C0"` … `"C9"`) and
one `"severity"`. A non-finding (`severity: null`) has no `finding` id. The levels
are the ones GitHub Copilot uses in its review summary, so both reviews of a PR read alike.

| Severity | Meaning | Typical findings |
|---|---|---|
| `High` | The report must not go live as it stands | a value that is not the quantity its claim names (C0); a claim contradicted or overstated (C1/C2); a wrong or unsourced number (C3); an estimand mix-up that changes what a claim means (C6); a verdict that contradicts its table (C9) |
| `Medium` | Would change how a reader reads a claim; someone must decide | a missing caveat that changes how a reader takes a claim's value, direction or n (C5); a number without n or uncertainty (C7); a C6 in prose outside a caveat that leaves the claims' meaning intact; a caveat sentence's scope (C6) that changes how a reader takes a claim's value, direction or n; a changed claim with no CHANGELOG entry (C8); a `cant_verify` |
| `Low` | Does not change what a claim means | a stale sentence outside the claims (C4); a missing caveat, or a caveat sentence's scope (C5, C6), that leaves every claim's value, direction and n as a reader takes them; a label or wording that is unclear but not wrong |

The table gives defaults; choose by the effect on the reader, and say why in the finding when
you move one away from its default. A claim that passes C1 (verdict `supported`) gets one
`claims` entry with `"item": "C1"` and `"severity": null`, and a `producer_traces` entry that
matches gets `"severity": null` too. Every other check a claim fails (C2, C8, C9), even a claim
that passes C1, is its own `claims` entry with that `item` and a non-null severity. An entry is a finding
exactly when its `severity` is not null; the PR scorecard counts findings per check from that.

## Re-run

When the brief gives a previous record (a re-run in the same PR), review the changes, not the
whole report again. Every run re-reading unchanged text finds new things to say about it, so the
count never reaches zero; the first run was the full read.

- **Check each fix.** For every previous finding answered `Fixed`, say whether the change did
  what the answer says: one `fix_checks` entry, `{"prior": "C5.1", "status": "fixed | not_fixed |
  partly", "note": "..."}`. A fix that did not work (or worked in part) is also a finding again,
  with `"prior"` naming the old id and the old severity, even though the attempted fix changed
  the sentence: the problem is the same one.
- **Changed text gets the full rubric.** A sentence with a changed word in the word diff
  (`[-old-]{+new+}`), and any sentence that rests on an input the brief lists as changed, is
  checked like a first run.
- **Unchanged text gets only High-class findings:** a value that is not its claim's quantity
  (C0), a claim contradicted or overstated (C1/C2), a wrong number (C3), a verdict that
  contradicts its table (C9). Unchanged means both: no changed word in the sentence, and no
  changed input under it. Do not raise a new Medium or Low on such a sentence. A previous
  finding whose `Fixed` answer did not work is not new: raise it again (below).
- **Severity stays.** A finding that repeats a previous, answered finding (same check, same
  sentence, same reason) keeps that finding's severity (the `severity` the brief gives: the first
  author's level) unless the sentence or its cited source changed, and names it in `"prior"`.
  This overrides the Severity table's defaults. A different issue on the same sentence is not a
  repeat: it gets no `"prior"` and is judged on its own (on unchanged text, only High-class). A `Won't fix` is not raised
  again while both its sentence and its cited source are unchanged.
- Every claim still gets its C1 verdict and C0 trace: they read the values, which a changed input
  can move.

## Output

Write this JSON, then a short markdown summary (one line per finding, grouped by check, each
with its id and severity), to the output file the brief names. Write nothing else anywhere. Then reply
with only the file's path and one line of counts (claims by verdict; findings by severity): the
writing session reads the file, and the record copies it unchanged.

```json
{
  "report": "studies/<study>/analysis/reports/r<n>-<slug>.md",
  "report_digest": "<sha256 of the report file>",
  "inputs_digest": "<sha256 of the JSON object {role/path: sha256} for the starting points and every file a verdict cites, keys sorted; role is current, last_live or upstream>",
  "rubric_version": "claims-check/5 @ <dispatcher sha>",
  "model": "claude-opus-5-6, effort high",
  "commit": "<studies commit the checkout was pinned to>",
  "claims": [
    {"id": "Claim1", "verdict": "supported | overstated | contradicted | cant_verify",
     "evidence_pointer": "<json path#pointer, figure, or table row>", "note": "...",
     "item": "C1", "severity": null}
  ],
  "producer_traces": [
    {"claim": "Claim1", "producer": "analysis/<script>.py:123", "matches": "true | false | cant_verify", "note": "...",
     "item": "C0", "severity": null}
  ],
  "stale_sentences": [{"finding": "C4.1", "line": 72, "text": "...", "why": "...", "item": "C4", "severity": "Low"}],
  "unsourced_numbers": [{"finding": "C3.1", "line": 80, "text": "~0.0004", "why": "in no cited JSON", "item": "C3", "severity": "High"}],
  "missing_caveats": [{"finding": "C5.1", "claim": "Claim2", "why": "...", "item": "C5", "severity": "Medium"}],
  "estimand_issues": [{"finding": "C7.1", "line": 41, "text": "...", "why": "...", "item": "C7", "severity": "Medium"}],
  "fix_checks": [{"prior": "C5.1", "status": "fixed | not_fixed | partly", "note": "..."}]
}
```

`fix_checks` appears only on a re-run, and its entries are not findings (no `severity`). A
finding on a re-run that continues a previous one adds `"prior": "<old id>"`; its own `finding`
id is numbered afresh in this output.

Hash paths with their contents (a path-to-digest map), so two files that swap contents
change the key. Key the output by `report_digest` + `inputs_digest` + `rubric_version`. The
committed record decides when a rerun is needed: the report's claims or text, or any checked
evidence (an analysis JSON's body, figures, CSVs, upstream files, the diff) changes. The rubric
version is recorded, not checked: a new rubric does not make an old record stale. Code (`.py`, e.g. the producers) and reading context (`CONTEXT.md`, the study README,
PLAN and CHANGELOG) are recorded but not checked, so a change to them alone needs no rerun.
