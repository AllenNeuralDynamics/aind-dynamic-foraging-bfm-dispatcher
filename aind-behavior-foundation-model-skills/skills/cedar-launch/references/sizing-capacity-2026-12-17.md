# Sizing, capacity and resubmits on Cedar (study 21 launch, 2026-12-17)

Study 21 (`21-gru-main-model`, studies PR #199) launched 80 GRU training jobs on the two usw2 H200
clusters with `launch_cedar_jobs.py`. These are the lessons, with the evidence.

## 1. Host RAM limits a job, not GPU memory

- Every job gets a whole H200 (141 GB). JAX reserves 75% of it at start, so W&B shows
  `system.gpu.0.memoryAllocated` ≈ 75% for every run, small or large (Beaker and Cedar alike).
  GPU memory never limited a GRU run.
- What kills a job and what blocks scheduling is the **pod's host CPU/RAM request**. Cedar
  enforces RAM as a hard limit: the 3 H256 D=614 runs at `ram: gpu-share` (249.5 GiB) were killed
  ~285 s into setup at ~254 GB RSS — `cedar job get`: `statusDetail` "a container was killed for
  running out of memory (exit code 137)", status FAILED. **An OOM kill is not retried.** In W&B
  the run shows `crashed`, no training step, `system.proc.memory.rssMB` at the limit.
- The peak is in **setup** (pre-training evaluation and state-space plots, first ~5–15 min), not
  in training, where RSS drops to ~15 GiB.

## 2. Peak host RAM by width H and training mice D

GRU recipe of studies 18/21 (3-way, one-hot, batch 2048). Cedar = study 21 (E=8, log(1+k));
Beaker = study 18 (E=4, k/K), same H200 hardware. GiB, range over seeds/folds.

| H \ D | 10 | 30 | 100 | 300 | 614 (full pool) |
|---|---:|---:|---:|---:|---:|
| 16 (Beaker) | 11–13 | 12–14 | 13–14 | 21–24 | 42–43 (Cedar 42) |
| 64 (Beaker) | 24 | 24–25 | 26 | 47–54 | 102 (Cedar 103) |
| 128 (Cedar) | 6 | 8–11 | 27–32 | 79–93 (Beaker 79–94) | 182 |
| 256 (Cedar) | 6 | 14 | 46–56 | 152–174 (Beaker 124–173) | 341–342 (Beaker 307–343) |

The ~610-mouse cross-fit pool-fold models (H256) peaked at 206–340 GiB on Beaker. Study 18's H256 *grid*
runs at D 10–100 peaked at 66–68 GiB on Beaker, unlike its cross-fit models at the same D (7–52 GiB)
and study 21 on Cedar (6–56); the cause is not known, and 96Gi covers both. Study 19's
2-way H128 D=614 run peaked at 153–155 GiB on Beaker (fewer trials than 3-way). Memory grows with
both H and D, roughly as their product.

## 3. Sizing rule

- `--cpu/--ram gpu-share` on an H200 node = 23.7 CPU / 249.5 GiB (one-eighth of a 192-vCPU,
  2-TiB node), the same as Beaker's AWS H200 bundle (24 CPU, 250 GiB); Beaker's on-prem H200
  bundle was 28 CPU / 378 GiB, which is why study 18's full-size runs never hit this.
- **Request about 1.3× the peak** from the table, and round to a few classes:
  96Gi / 16 CPU (peak ≤ ~70 GiB), `gpu-share` (≤ ~190 GiB), and ~445Gi / 24 CPU for H256 at
  D=614 and the ~610-mouse H256 pool folds (peak 342). Study 21's D=614 rescue used 370Gi, chosen
  before the peak was measured: it fit, but with only 8% headroom; its pool folds used 440Gi.
- **Asking above the share strands GPUs**: a node whose RAM is booked by a few 370Gi jobs cannot
  take another job even with free GPUs. **Asking below the share packs denser.** Size each launch,
  not each study: split a grid into launches by memory class (one `job_cedar_*.yaml` each).
- Symptom of stranding: queued jobs show `statusDetail` **"no node could be found to run the
  Pod"** while the web UI shows idle GPUs. Note GPUs held by jobs still in setup also look idle.

## 4. Counting capacity

- `cedar cluster usage <cluster>` lags or under-counts our own jobs (it showed `neuraldynamics
  0.09` while 21 of our jobs ran on usw2d) because it is an average over `--window` (default 24 h),
  not current use; on 2026-12-20 it showed neuraldynamics 41 of usw2d's 40 GPUs while ~20 were
  free. Count ours with
  `cedar job list --workspace-name dfbfm --all` (the default page is 20 rows, so without `--all`
  counts are wrong) and the hardware with
  `cedar cluster nodes list --cluster-name <c> --all --include-metrics` (usw2d: 5 batch nodes × 8
  H200; aws-h200: 2 nodes × 8, one of them a session node). The CLI does not show per-node GPU
  allocation.
- Only the two usw2 H200 clusters have batch nodes. `octo.hub-usc1-gcp-a100` and
  `octo.hub-usw2-aws-cpu-large` refuse jobs ("no batch nodes to run the Job"); they run sessions.
- Cedar picks a cluster by tenant preference, not by free GPUs, and fixes it at create: with both
  H200 clusters listed, all 60 grid jobs went to the full aws-h200 while usw2d had idle GPUs. Pin
  the cluster per job file, or use `placement: spread`.
- It happened again on 2026-12-20 (study 21 scoring, a hand-run `cedar job create` copied from the
  skill's recipe, which then listed both clusters): 44 of 45 jobs went to aws-h200, whose batch
  queue was full (pod events: `OverLimit: cedar-octo-hub-usw2-aws-h200 quota has reached the
  allowable limit of GPUs. Limit is 8 GPUs, currently 8 GPUs allocated`), and 31 waited ~2 h while
  usw2d had idle H200s. Stopped and recreated on usw2d only, a test job started in 5 s and 27 of
  the other 30 at once (`studies/21-gru-main-model/variants/crossfit-scoring/notes.md`).

## 5. Concurrency: there is no cap

Cedar has no per-workspace concurrency limit. A queued job takes the next GPU that frees, so a
deep queue ends up holding most of a cluster (study 21: 35 of usw2d's 40 H200s). Capping means
holding jobs back and submitting in waves, and every submit needs a ~78-minute HPC sign-in.
Agree the trade-off with the user before queueing more than ~20 jobs: their call on study 21 was
to queue everything rather than sign in per wave. Other divisions keep their allotment: on usw2d
everything we run is borrowed from biodesign (allotted 40) and reclaimable after `min_runtime`.

## 6. Stop and resubmit (moves, rescues, re-sizing)

- `cedar job stop` on a QUEUED job loses nothing and ends it STOPPED. A stopped or failed job
  cannot be restarted (names are permanent): resubmit as a **new launch** of the same variant,
  with a sweep copied from the original and only the grid narrowed (check `command` is identical),
  and a job file that differs only in the changed resource. Set its `WRAPPER_REF`, `DISPATCHER_REF`
  and `FORAGING_MODELS_REF` to the **resolved** SHAs of the original launch (`jobs[].envVars` in its
  `cedar_jobs_submitted.yaml`), not to the original `job_config.env`, which may hold a branch name
  the launcher would re-resolve to newer code. The new launch gets its own W&B group.
- Write an **intervention record** (`studies/util/launch_record.py::write_intervention`,
  `platform="cedar"`, `cedar_job` refs; kind `rescue`, `tier-change` or `resubmit`) mapping each
  old task to its new task by grid point, from both launches' `cedar_jobs_submitted.yaml`. Map
  from the **latest** job of each grid point (a point can have been moved twice), and never
  rewrite an existing record (a writer re-run restamps `_meta`).
- Before a stop loop, check `cedar auth whoami` and each job's status; skip anything not QUEUED.
  With an expired token `cedar job get` returns nothing, and a loop that stops blindly would act on
  stale assumptions.
- The launcher refuses a dirty study folder, so commit each launch record before the next launch.

## 7. Resume tests (2026-12-17, study 21 smoke recipe, aws-h200)

- `/output` is a mountpoint-s3 bucket: the wrapper's first write (`shutil.copytree`) failed with
  "Operation not permitted" (try 1, FAILED in 33 s). Runs now live in
  `/workspace/bfm-runs/<WANDB_RUN_ID>` (Lustre). usw2d and aws-h200 mount separate Lustre file systems that
  show the same workspace files (synced, lag unknown): keep every attempt of a run on one cluster, and
  never write one run folder from both clusters at once.
- Same container: SIGKILL after the step-1000 checkpoint, rerun into the same folder → "Resuming
  from checkpoint … (step 1000)", same W&B run, finished.
- New Pod: job A stopped after step 1000; job B with the same `WANDB_RUN_ID` resumed in a fresh Pod
  from the image and finished. Not yet observed: Cedar's own requeue after a reclaim.
- Startup ~2 min with the image cached; 1,000 H64 steps ~4 min on an H200. W&B steps logged between
  the last checkpoint and the kill stay from the lost attempt; judge completion from W&B.

## 8. Carried over from Beaker (beaker-launch)

- **Right-size to the bundle** (there: extra RAM grabbed extra GPUs; here: it strands them).
- **Don't let one study serialize itself** on one cluster while another sits idle; check where
  your own jobs already are before the next launch.
- **Splitting a grid across clusters correlates cluster with the split axis**: split by an axis
  you can afford to alias (study 21 kept each width's curve on one GPU type), and say so in the notes.
- **`min_runtime` should cover the first checkpoint**: study 18's first 10k-step checkpoint took up
  to 5.1 h for H256 D=614 on Beaker H200s (most runs 0.6–2.5 h); study 21 used 6 h.
  *Superseded 2026-12-23: at most 2 h, 90m by default (Cedar admin); space checkpoints to fit (SKILL.md).*
- **Exit status is not completion**: reconcile against W&B (`heldout/final/*`, last step).
- **Pin full SHAs, compose Hydra overrides before a big launch, probe an untried cluster/image with
  one job** before a grid.
