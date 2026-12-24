---
name: cedar-launch
description: Launch and monitor dynamic-foraging-bfm training on Cedar (the Allen compute environment that replaces Beaker in January 2027) — batch jobs with `cedar job create` (command, runtime limits, priority, root-user git fix, gpu-share sizing, logs/attempts/exit codes), the session-based `code/launch_cedar.py`, HPC sign-in with a Cedar token (CEDAR_TOKEN), workspace `dfbfm`, the image and its W&B secret. Use whenever creating, watching or debugging Cedar jobs or sessions, or planning the move of a launch from Beaker to Cedar.
---

# Launching on Cedar

Cedar is the Allen compute environment. **Beaker shuts down in January 2027, and our training
moves to Cedar** (dispatcher #248). Cedar runs two kinds of work:

- **A job** (`cedar job create`) runs the image's command once on a batch node and ends by
  itself. Cedar keeps its logs, attempts and exit code. Use jobs for training.
- **A session** (`cedar session create`) is an interactive container you SSH into. It keeps its
  GPU after your run ends, until `cedar session stop` or its `--max-live-time`. Use sessions for
  interactive work only.

Cedar's own docs are canonical for the CLI: start at the agent-docs index `llms.txt`
(`cedar agent-docs get --format json` prints its URL). The CLI moves fast and the docs can run
ahead of it (CLI 65cbd1c, 2026-12-16, has no `cedar cluster queue`), so check `--help`.

## Hard rules

1. **Every job gets `--command` and `--max-runtime`.** With no `--command` the image's own
   start-up runs; for our image that is Cedar's `/entrypoint.sh` → `sshd -D` (inferred, not
   tested), which never exits, so the job would hold a GPU for the 24 h default.
2. **Workspace `dfbfm`** (division neuraldynamics). It is the CLI default on HPC
   (`cedar config set default-workspace dfbfm`). The W&B key for `NeuralDynamics` is the
   workspace secret `wandb-api-key-neuraldynamics`
   (`--secret wandb-api-key-neuraldynamics=WANDB_API_KEY`).
3. **Image tags are explicit and immutable** (`dfbfm-wrapper:<YYYYMMDD>-w<sha7>`, built by the
   wrapper's `cedar/build_and_push.sh`). The launcher pins the wrapper, dispatcher and
   foraging-models refs to full SHAs at run time, as on Beaker.
4. **Jobs run as root; the image's repos belong to `cedar`.** Until the image trusts them, pass
   `--env GIT_CONFIG_COUNT=1 --env GIT_CONFIG_KEY_0=safe.directory --env GIT_CONFIG_VALUE_0=*`,
   or every git call in `beaker/entrypoint.sh` fails with "dubious ownership" (exit 128).
5. **Names are permanent in a workspace**, for jobs and sessions, even after they end. Never
   retry a name; make a new one.
6. **Jobs run only on the two usw2 H200 clusters** (`octo.hub-usw2-aws-h200`,
   `octo.hub-usw2-aws-h200-usw2d`): only they have batch nodes. `octo.hub-usc1-gcp-a100` and
   `octo.hub-usw2-aws-cpu-large` refuse jobs ("no batch nodes to run the Job", 2026-12-17) and run
   sessions only. CPU sessions go on `octo.hub-usw2-aws-cpu-large`, never `octo.hub-usw2-aws-cpu`
   (Cedar admin, 2026-11-15: one node, 20 GB disk).
7. Never run training on the HPC login node; the `cedar` CLI itself only submits.

## Sign in (HPC)

The CLI is `~/.cedar/cedar` (shared home, every node). `cedar auth whoami` checks the sign-in.

**Use a Cedar token, not the device-code login.** On HPC there is no keychain, so `cedar auth
login` lasts one access token, about 78 minutes (AllenOCTO/cedar#544). Instead, the CLI reads a
Cedar token from `CEDAR_TOKEN` (AllenOCTO/cedar#546; Cedar docs "Create and revoke a Cedar token").
On Allen HPC, `~/.bashrc` exports `CEDAR_TOKEN` from a mode-600 file, so every shell, Claude session
and launcher is signed in without a code. Use the `science` role: it creates and stops jobs and
sessions, pushes and pulls images, and reads most else, but changes no workspace settings and
cannot manage tokens. A token lives at most 90 days; `cedar token list` shows its expiry and last use.

- Never print a token's secret, put it in a repo, a log or a chat.
- `cedar token create/list/revoke` need the interactive sign-in: unset the token for those calls
  (`env -u CEDAR_TOKEN cedar ...`).
- Rotate before expiry: create the new token and write it to a new file. Check the NEW token, not
  the exported one: `CEDAR_TOKEN="$(cat <new file>)" cedar auth whoami`. Then swap the file.
  Swapping does not change shells that are already running: every shell, monitor loop and Claude
  session started before the swap still holds the old value. Restart them (or re-export from the
  file) before you `cedar token revoke` the old id, or they lose access at the revoke.
- Device-code fallback (token missing or expired): an expired `CEDAR_TOKEN` stays exported and the
  CLI keeps using it, even after a device-code sign-in. So first move the token file away (then
  `~/.bashrc` stops exporting it in new shells) and run every Cedar call with
  `env -u CEDAR_TOKEN` (or `unset CEDAR_TOKEN` in that shell). Start the sign-in with
  `echo | env -u CEDAR_TOKEN ~/.cedar/cedar auth login > log 2>&1 &` in the background, give the
  user the one-time code from the log and https://login.microsoft.com/device; a login typed by the
  user from chat hangs. Start one only when the user asks.

Update the CLI with `curl -fsSL https://api.cedarai.org/install.sh | sh -s -- -y --no-modify-path`
(`-y`: no terminal).

## Create a job (verified recipe)

```bash
cedar job create <new-name> --workspace-name dfbfm \
  --image dfbfm-wrapper:20261109-wf390d4f --image-from workspace \
  --cluster-name octo.hub-usw2-aws-h200-usw2d \
  --gpu 1 --cpu gpu-share --ram gpu-share --priority normal --max-runtime 1h \
  --env GIT_CONFIG_COUNT=1 --env GIT_CONFIG_KEY_0=safe.directory --env GIT_CONFIG_VALUE_0=* \
  --command bash --arg=-c \
  --arg 'exec bash /opt/bfm/aind-dynamic-foraging-bfm-wrapper/cedar/smoke.sh'
```

- **Give one `--cluster-name`**, the one with free GPUs ("Size, place and count"). The flag repeats, but
  Cedar fixes a job's cluster at create, by tenant preference rather than free GPUs, and never moves
  a queued job.
- `--cpu/--ram gpu-share` takes the GPU's share of the node: 23.7 CPU / 249.5 GiB (`255483Mi`) on an H200.
  That is too little for the largest GRU runs (H256, D=614: RSS ~254 GB → OOM-killed, exit 137).
  **An OOM kill is not retried: the job ends FAILED.** An explicit `--cpu 24 --ram 370Gi` is
  accepted on an H200 job and scheduled within seconds on `usw2d` (2026-12-17).
- `--priority` is required: `low` for sweeps, `normal` for most work, `high` only when the team
  agreed. It orders jobs only inside our division.
- Write an argument that starts with a dash as `--arg=-c`.
- `/output` (`$CEDAR_OUTPUTS_DIR`) is the job's durable folder, the same for every attempt, but on
  the AWS clusters it is a **mountpoint-s3 bucket mount**: `shutil.copytree` (file modes) fails
  there with "Operation not permitted" (2026-12-17). Write runs to `/workspace` (Lustre on AWS).
  `/scratch` is lost with the Pod. `--secret`, `--env`, `--data-pointer` work as for sessions.
- The command returns at once; the job is `CREATED`, then `QUEUED`, `PENDING` (image pull) and
  `RUNNING`, and ends `SUCCEEDED`, `FAILED`, `TIMED_OUT` or `STOPPED`.

## Size, place and count (read before a launch of more than a few jobs)

`references/sizing-capacity-2026-12-17.md` has the evidence; the rules:

1. **Host RAM limits a job, not GPU memory.** Size `ram` to ~1.3× the run's peak host RSS (table
   by width and number of mice in the reference): above the GPU share (249.5 GiB) strands GPUs
   on the node, below it packs denser. Split a grid into launches by memory class.
2. **Find free GPUs, then pin the cluster** (per job file, or `placement: spread`); Cedar's own pick
   ignores free GPUs. Create one job on the cluster you choose; if it is `RUNNING` within a minute,
   put the launch there, and send what exceeds its free GPUs to the other cluster explicitly.
   `octo.hub-usw2-aws-h200` has one batch node, so its batch queue holds at most 8 GPUs in total.
3. **Count with `cedar job list --workspace-name dfbfm --all`** and
   `cedar cluster nodes list --cluster-name <c> --all --include-metrics`. `cluster usage` is a
   24-hour average (`--window`), not free GPUs now.
4. **There is no concurrency cap**: queued jobs take every GPU that frees. Agree with the user how
   many to queue; holding jobs back means a sign-in per wave.
5. **Moving or re-sizing queued jobs** = stop (nothing lost while QUEUED), resubmit as a new launch
   with a narrowed copy of the sweep, and write an intervention record.
6. **Check placement after a launch and at every status check.** A job `QUEUED` on one cluster
   while the other has room wastes GPUs; move it (rule 5). `cedar job pod-events <name>` says why
   it waits: `OverLimit ... Limit is 8 GPUs` (that cluster's queue is full) or `no node could be
   found` (no node fits its request).

## Watch a job

```bash
cedar job list --workspace-name dfbfm --all   # every job (the default page is 20 rows)
cedar job get <name> --format json         # fields under "job": status, exitCode, statusDetail, attempt
cedar job events <name>                    # each status change, per attempt
cedar job pod-events <name>                # image pull, scheduling
cedar job logs <name> [-f]                 # stdout of every attempt
cedar job attempts <name>                  # node, times and exit code per attempt
cedar job stop <name>
cedar cluster usage <cluster>              # allotment vs 24 h average use per division (not free GPUs)
```

With the device-code fallback a sign-in expires in about 78 minutes, so poll from a background loop that ends with the job,
and stop when the token expires rather than starting a sign-in yourself.

## Preemption and resume (plan for it)

Each cluster has one queue per division. neuraldynamics is allotted **1 GPU** on
`octo.hub-usw2-aws-h200`; anything above that runs on borrowed GPUs, which another division can
reclaim once the job's minimum runtime has passed (`effectiveMinRuntime` was 60 s on
2026-12-16). A stopped job gets `SIGTERM`, 30 s, then a kill, and runs again from the start in
a new attempt. So a real training job must save checkpoints to `/output`, resume from them, and
exit **143** on `SIGTERM` (exit 0 ends the job `SUCCEEDED`). Set `min_runtime` to **90m** by default
and **never above 2h** (Cedar admin, 2026-12-23; `launch_cedar_jobs.py` refuses more). It must still cover
startup plus one checkpoint interval, or a reclaim right after it loses the whole attempt: space checkpoints
to fit (study 21 at D=614: startup 4-24 min, 5k-step intervals 26-57 min, so 90m). Change a live job with
`cedar job set-min-runtime <job> 90m`. Resume from
`/workspace/bfm-runs/<run id>` was tested on 2026-12-17, in the same container and in a new Pod
with the same run id (`references/sizing-capacity-2026-12-17.md` §7); Cedar's own requeue after a
reclaim has not been observed yet. First job tests: `references/job-test-2026-12-16.md`.

## The launchers

- **`code/launch_cedar_jobs.py`** (dispatcher #248): one **job** per grid point of a
  `method: grid` sweep, from a per-variant `job_cedar.yaml` (`workspace`, `clusters` list,
  `image`, `gpu`, `cpu`, `ram`, `priority`, `max_runtime`, `min_runtime`, and `env` with
  `WRAPPER_REF`, `DISPATCHER_REF`, `FORAGING_MODELS_REF`, all required; optional `secrets`, and
  `image_from` (only `workspace`, so the record can resolve the image digest)). `placement: spread` gives
  each job one listed cluster in turn: Cedar fixes a job's cluster at create and picks by tenant
  preference, not free GPUs, so with the default (`cedar`) all 60 jobs of study 21's grid queued
  on a full cluster while the other had idle H200s (2026-12-17). With `spread` Cedar has no
  fallback, so every listed cluster must be able to run the job (batch nodes, GPU type, RAM). A run argument over 3000
  characters (Cedar's limit is 4096, e.g. a `data.subject_ids` list) travels in an env var
  `BFM_LONG_ARG_<k>` and is restored by the job script. It adds the git fix and the W&B/meta env, runs
  `beaker/entrypoint.sh` with outputs in `/workspace/bfm-runs/<WANDB_RUN_ID>` (resumable mode,
  same folder every attempt), and writes a launch-record v2 with `cedar_job` refs. Use it for training.
  Resume across attempts is designed in but not yet proven with our runtime, and a job that
  ENDED (FAILED, TIMED_OUT) cannot be resumed by a new job yet: judge completion from W&B,
  not from job status.
- **`code/launch_cedar.py`** (dispatcher #219): one **session** per grid point, run started over
  ssh; a session needs a free GPU at create (1-min start limit) and keeps it after the run ends.
  Kept for interactive needs; its docstring is the reference.

## References

- `references/job-test-2026-12-16.md` — the first two job tests: what failed, what passed,
  timings, and what is still untested.
- `references/sizing-capacity-2026-12-17.md` — study 21's 80-job launch: host RAM by width and
  mice, OOM and stranding symptoms, counting capacity, no concurrency cap, stop-and-resubmit with
  intervention records, the resume tests, and the Beaker lessons that carry over.
