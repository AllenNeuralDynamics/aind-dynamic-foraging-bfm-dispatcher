"""Cedar job launcher: one Cedar batch job per grid point (dispatcher #248).

A Cedar job runs the image's command once on a batch node, ends by itself, and keeps its logs,
attempts and exit code; jobs wait in Cedar's queue when the cluster is full. This launcher
expands a ``method: grid`` W&B sweep into its grid points (as ``launch_cedar.py`` does for
sessions) and runs ``cedar job create`` once per point from a ``job_cedar.yaml``.

Each job runs ``beaker/entrypoint.sh python -m run_hpc <command + overrides>``. The entrypoint
fetches the wrapper, dispatcher and foraging-models at the pinned full SHAs. Outputs and
checkpoints go to ``/workspace/bfm-runs/<WANDB_RUN_ID>`` on workspace data, which is the same
for every attempt of the job and outlives it (``/output`` is not used: on AWS it is a bucket
mount that refuses the wrapper's writes). When the cluster stops an attempt (reclaim,
preemption, node drain), the next attempt runs the same command, and the wrapper's resumable
mode (``BFM_RESUMABLE_OUTPUT_DIR``) continues from the newest checkpoint there; W&B continues the
same run through ``WANDB_RUN_ID`` + ``WANDB_RESUME=allow``. A job that has ENDED (FAILED after
the retry limit, TIMED_OUT) does not run again; resuming it from a new job is not handled here.

Jobs run as root while the image's repos belong to the ``cedar`` user, so every job gets
``safe.directory=*`` through git's ``GIT_CONFIG_*`` environment (dispatcher #248).

The run's stdout/stderr is what ``cedar job logs <name>`` shows, for every attempt. The launcher
is fire-and-forget: a CLI sign-in on Allen HPC lasts about 78 minutes, and the jobs need none
after they are created. Job names are permanent in a workspace, so every launch makes new ones
(``<variant>-<launch_id>-<k>``) and never retries a name.

The launch record (``cedar_launch.json``) is a launch-record v2 with ``platform: cedar`` and one
``cedar_job`` job ref (id ``job_...`` + name) per created job.

Usage (from the studies root, signed in to Cedar):
  python ../aind-dynamic-foraging-bfm-dispatcher/code/launch_cedar_jobs.py \\
    --sweep studies/<study>/variants/<variant>/sweep.yaml \\
    --job studies/<study>/variants/<variant>/job_cedar.yaml \\
    --output-dir studies/<study>/variants/<variant>/launch_record/<label> \\
    --label <label> --note "..."
A ``--dry-run`` creates nothing; give it an ``--output-dir`` outside the variant.
"""

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from beaker_client import pin_runtime_refs
from launch_cedar import CEDAR, MANAGED_ENV, _cedar_json, build_plan, image_record_cedar
from launch_inputs import DataConfigError, data_record, live_data_refusal, runtime_config_reader, runtime_dispatcher_sha
from provenance import (DirtyStudiesError, LaunchIdentityError, check_launch_identity, check_studies_clean,
                        launch_provenance, print_warnings, record_fields, runtime_shas_from_pins,
                        v2_record_fields, with_runtime_shas)

REPO_ROOT = Path(__file__).resolve().parent.parent
JOB_KEYS = {"workspace", "clusters", "image", "gpu", "cpu", "ram", "priority", "max_runtime", "min_runtime"}
# Protection per attempt (min_runtime): at most 2 h, 90m by default (Cedar admin, 2026-12-23). It must still cover
# startup plus one checkpoint interval, or a reclaim right after it loses the whole attempt (#263).
MAX_MIN_RUNTIME_S = 2 * 3600
REF_KEYS = {"WRAPPER_REF", "DISPATCHER_REF", "FORAGING_MODELS_REF"}
PRIORITIES = {"low", "normal", "high"}          # urgent needs a tenant admin
DURATION = re.compile(r"^(\d+h)?(\d+m)?(\d+s)?$")
# git refuses repos owned by another user; jobs run as root, the image's repos belong to `cedar`
GIT_SAFE_ENV = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory", "GIT_CONFIG_VALUE_0": "*"}
# Run outputs and checkpoints live on workspace data, one folder per W&B run id. Not in /output:
# on the AWS clusters /output is a mountpoint-s3 bucket mount, where the wrapper's first write
# (shutil.copytree, which copies file modes) fails with "Operation not permitted"; /workspace
# there is Lustre (POSIX). The folder is the same for every attempt of the job, and for a new
# job that reuses the run id.
RUN_ROOT = "/workspace/bfm-runs"
# Cedar refuses a job argument longer than 4096 characters (e.g. a data.subject_ids list of ~600
# mice). Such a token travels in the env var BFM_LONG_ARG_<k>, and the argument list carries the
# placeholder @env:BFM_LONG_ARG_<k>, which the job script swaps back before the run starts.
MAX_ARG_CHARS = 3000
LONG_ARG_PREFIX = "@env:"
JOB_SCRIPT = (f'export BFM_OUTPUT_DIR="{RUN_ROOT}/$WANDB_RUN_ID" BFM_RESUMABLE_OUTPUT_DIR="{RUN_ROOT}/$WANDB_RUN_ID" && '
              'mkdir -p "$BFM_OUTPUT_DIR" && { cd /scratch 2>/dev/null || true; } && '
              f'{{ args=(); for a in "$@"; do case "$a" in {LONG_ARG_PREFIX}BFM_LONG_ARG_*) v="${{a#{LONG_ARG_PREFIX}}}"; '
              'args+=("${!v}");; *) args+=("$a");; esac; done; } && '
              'exec bash "$BFM_ROOT/aind-dynamic-foraging-bfm-wrapper/beaker/entrypoint.sh" "${args[@]}"')
RECORD_NAME = "cedar_launch.json"
RENDERED_NAME = "cedar_jobs_submitted.yaml"


def _seconds(duration: str) -> int:
    """Seconds in a Go-style duration made of h, m and s parts (``36h``, ``90m``, ``1h30m``)."""
    m = DURATION.match(duration)
    if not duration or not m:
        raise ValueError(duration)
    return sum(int(part[:-1]) * {"h": 3600, "m": 60, "s": 1}[part[-1]] for part in m.groups() if part)


def load_job_config(path: str) -> dict:
    """Read ``job_cedar.yaml``; refuse missing keys, an untagged image and impossible runtimes.

    ``min_runtime`` is required, not defaulted: it decides how long each attempt is protected
    from being stopped for another job (Cedar's own default was 60 s), so each launch states it.
    """
    cfg = yaml.safe_load(Path(path).read_text()) or {}
    missing = sorted(JOB_KEYS - set(cfg))
    if missing:
        sys.exit(f"[cedar] {path} is missing {missing}")
    if ":" not in str(cfg["image"]):
        sys.exit(f"[cedar] image {cfg['image']!r} needs an explicit tag (name:tag); `latest` moves")
    if not isinstance(cfg["clusters"], list) or not cfg["clusters"]:
        sys.exit(f"[cedar] clusters must be a non-empty list of cluster names, got {cfg['clusters']!r}")
    if cfg["priority"] not in PRIORITIES:
        sys.exit(f"[cedar] priority must be one of {sorted(PRIORITIES)}, got {cfg['priority']!r}")
    try:
        max_s, min_s = _seconds(str(cfg["max_runtime"])), _seconds(str(cfg["min_runtime"]))
    except ValueError as exc:
        sys.exit(f"[cedar] runtimes are durations such as 36h, 90m or 0s; got {exc}")
    if max_s < 60 or min_s >= max_s:
        sys.exit(f"[cedar] need max_runtime >= 1m and min_runtime < max_runtime; got "
                 f"{cfg['max_runtime']} and {cfg['min_runtime']}")
    if min_s > MAX_MIN_RUNTIME_S:
        sys.exit(f"[cedar] min_runtime {cfg['min_runtime']} is above 2h: the Cedar admin asked for at most "
                 "2 h of protection on borrowed GPUs (90m is the default)")
    # the record's image digest is looked up in the workspace registry only (image_record_cedar)
    if cfg.setdefault("image_from", "workspace") != "workspace":
        sys.exit(f"[cedar] image_from {cfg['image_from']!r} is not supported: the launch record resolves the "
                 "image digest in the workspace registry only; push the image to the workspace")
    if cfg.setdefault("placement", "cedar") not in ("cedar", "spread"):
        sys.exit(f"[cedar] placement must be cedar (Cedar picks among the clusters) or spread (one cluster "
                 f"per job, in turn); got {cfg['placement']!r}")
    cfg.setdefault("secrets", {})
    cfg.setdefault("env", {})
    reserved = sorted(str(k) for k in [*(cfg["env"] or {}), *(cfg["secrets"] or {}).values()]
                      if str(k).startswith("BFM_LONG_ARG_"))
    if reserved:
        sys.exit(f"[cedar] {path} env or secrets set {reserved}; BFM_LONG_ARG_* is reserved for the launcher's long arguments")
    missing_refs = sorted(REF_KEYS - set(cfg["env"] or {}))
    if missing_refs:
        sys.exit(f"[cedar] {path} env is missing {missing_refs}; the launcher pins each to a full SHA")
    return cfg


def split_long_args(run_cmd: list[str]) -> tuple[list[str], dict]:
    """Run tokens with each long one replaced by a placeholder, and the env carrying them.

    A token that itself starts with the placeholder prefix is carried the same way, so the job
    script, which decodes each token once, never mistakes a literal for a placeholder.
    """
    tokens, env = [], {}
    for token in run_cmd:
        if len(token) > MAX_ARG_CHARS or token.startswith(LONG_ARG_PREFIX):
            name = f"BFM_LONG_ARG_{len(env)}"
            env[name] = token
            token = LONG_ARG_PREFIX + name
        tokens.append(token)
    return tokens, env


def job_env(job: dict) -> list[dict]:
    """The planned envVars, the git fix and any long run tokens; config values for those keys are replaced."""
    long_env = split_long_args(job["run_cmd"])[1]
    env = {e["name"]: e["value"] for e in job["envVars"] if e["name"] not in GIT_SAFE_ENV}
    return [{"name": k, "value": v} for k, v in {**env, **GIT_SAFE_ENV, **long_env}.items()]


def create_command(cfg: dict, job: dict) -> list[str]:
    """The ``cedar job create`` argv for one job.

    Every argument is passed in the ``--arg=<value>`` form, which also carries values that
    start with a dash. The run's tokens follow the script as its positional arguments, so the
    script never re-parses them.
    """
    cmd = [CEDAR, "job", "create", job["name"], "--workspace-name", cfg["workspace"],
           "--image", str(cfg["image"]), "--image-from", str(cfg["image_from"])]
    for cluster in job_clusters(cfg, job):
        cmd += ["--cluster-name", str(cluster)]
    cmd += ["--gpu", str(cfg["gpu"]), "--cpu", str(cfg["cpu"]), "--ram", str(cfg["ram"]),
            "--priority", cfg["priority"], "--max-runtime", str(cfg["max_runtime"]),
            "--min-runtime", str(cfg["min_runtime"])]
    for secret, var in cfg["secrets"].items():
        cmd += ["--secret", f"{secret}={var}"]
    for item in job_env(job):
        cmd += ["--env", f"{item['name']}={item['value']}"]
    cmd += ["--command", "bash", "--arg=-c", f"--arg={JOB_SCRIPT}", "--arg=bash"]
    cmd += [f"--arg={token}" for token in split_long_args(job["run_cmd"])[0]]
    return cmd


def job_clusters(cfg: dict, job: dict) -> list[str]:
    """Clusters one job may run on: all listed (Cedar picks), or one per job in turn with placement: spread.

    Cedar fixes a job's cluster at create and picks by tenant preference, not by free GPUs, so
    with several clusters listed it can queue every job on a full cluster while another is idle.
    """
    if cfg["placement"] == "spread":
        index = int(job["name"].rsplit("-", 1)[1])          # names are <variant>-<launch_id>-<k>
        return [cfg["clusters"][index % len(cfg["clusters"])]]
    return list(cfg["clusters"])


def create_job(cfg: dict, job: dict, run=subprocess.run) -> None:
    """Create one job; raise if Cedar refuses it."""
    out = run(create_command(cfg, job), capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(f"job {job['name']} was not created (exit {out.returncode}): "
                           f"{(out.stderr or out.stdout).strip().splitlines()[-1:]}")


def job_info(cfg: dict, job: dict, run=subprocess.run) -> dict:
    """The created job's id (job_...) and the cluster Cedar picked."""
    got = _cedar_json("job", "get", job["name"], "--workspace-name", cfg["workspace"], run=run).get("job") or {}
    if not got.get("id"):
        raise RuntimeError(f"job {job['name']} was created, but its id could not be read")
    return {"id": got["id"], "cluster": (got.get("cluster") or {}).get("name")}


def save_record(sweep_file: str, job_file: str, plan: dict, refs: list[dict], output_dir: Path,
                provenance: dict, dirty_override: dict | None, label: str | None, note: str | None) -> None:
    """Write ``cedar_launch.json`` and copy the manifests beside it.

    ``refs`` holds every job name the launcher tried, from before its ``create``. A job whose id
    could not be read (never created, or the lookup failed) has ``id: None``: it stays out of the
    v2 ``job_refs`` but is still listed under ``jobs`` with ``attempted: true``.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    for f in (sweep_file, job_file):
        shutil.copy2(f, output_dir / Path(f).name)
    by_name = {r["name"]: r for r in refs}
    job_refs = [{"type": r["type"], "id": r["id"], "name": r["name"]} for r in refs]
    n_tasks = sum(1 for r in refs if r.get("id"))
    record = {
        **v2_record_fields(
            provenance, sweep_path=sweep_file, platform="cedar", wandb_group=plan["group"], label=label,
            note=note, job_refs=job_refs, manifests=[Path(sweep_file).name, Path(job_file).name, RENDERED_NAME],
            n_tasks=n_tasks, produced_by="launch_cedar_jobs.py"),
        "mode": "cedar-jobs",
        "wandb_group": plan["group"],
        "n_tasks": n_tasks,
        "n_planned": len(plan["sessions"]),
        "jobs": [{"name": j["name"], "attempted": j["name"] in by_name,
                  "id": by_name.get(j["name"], {}).get("id"), "cluster": by_name.get(j["name"], {}).get("cluster"),
                  "overrides": j["overrides"],
                  "wandb_run_id": next(e["value"] for e in j["envVars"] if e["name"] == "WANDB_RUN_ID")}
                 for j in plan["sessions"]],
        "dispatcher_commit": provenance.get("dispatcher_git_commit"),
        **record_fields(provenance, dirty_override),
        "sweep_file": str(sweep_file),
        "job_file": str(job_file),
        "created_utc": datetime.now(timezone.utc).isoformat(),
    }
    (output_dir / RECORD_NAME).write_text(json.dumps(record, indent=2))
    print(f"[cedar] saved record {output_dir / RECORD_NAME}")


def main() -> None:
    p = argparse.ArgumentParser(description="Launch a grid as one Cedar batch job per grid point.")
    p.add_argument("--sweep", required=True, help="method: grid W&B sweep YAML (platform-neutral)")
    p.add_argument("--job", required=True, help="job_cedar.yaml: workspace, clusters, image, resources, runtimes")
    p.add_argument("--output-dir", required=True, help="where the record goes: the variant's launch_record/<label>")
    p.add_argument("--label", default=None)
    p.add_argument("--note", default=None, help="why this run exists and what it should teach us")
    p.add_argument("--dry-run", action="store_true",
                   help="print the commands and write the plan; create no job (uses no job names)")
    p.add_argument("--diagnostic-dirty-ok", default=None, metavar="REASON",
                   help="launch even though studies/<study>/ has uncommitted changes (diagnostic runs only)")
    p.add_argument("--allow-live-data", action="store_true",
                   help="launch on the live (unpinned) database; for smoke tests only, never a result")
    args = p.parse_args()

    os.environ["CEDAR_NO_UPDATE_CHECK"] = "1"   # the update notice would land in parsed JSON
    cfg = load_job_config(args.job)
    output_dir = Path(args.output_dir)
    variant_dir = Path(args.sweep).resolve().parent
    if args.dry_run and (output_dir.resolve() == variant_dir or variant_dir in output_dir.resolve().parents):
        sys.exit("[cedar] --dry-run writes its plan to --output-dir; point it outside the variant, or the "
                 "uncommitted files make the real launch refuse")
    if output_dir.is_dir() and any(output_dir.iterdir()):
        sys.exit(f"[cedar] {output_dir} is not empty; a launch record is never overwritten, so pick a new --output-dir")
    provenance = launch_provenance(Path(args.sweep), REPO_ROOT)
    print_warnings(provenance, "[cedar] ")
    try:
        dirty_override = check_studies_clean(provenance, args.diagnostic_dirty_ok)
    except DirtyStudiesError as exc:
        sys.exit(f"[cedar] refusing to launch: {exc}")
    cfg["env"] = {k: v for k, v in cfg["env"].items() if k not in GIT_SAFE_ENV}
    plan = build_plan(args.sweep, cfg, args.label, args.note, provenance)
    try:
        check_launch_identity(args.sweep, plan["group"], args.label, args.note)
    except LaunchIdentityError as exc:
        sys.exit(f"[cedar] refusing to launch: {exc}")
    if not args.dry_run and subprocess.run([CEDAR, "auth", "whoami"], capture_output=True).returncode != 0:
        sys.exit("[cedar] not signed in to Cedar: run `cedar auth login` first")
    try:
        pins = pin_runtime_refs({"tasks": plan["sessions"]})
    except (RuntimeError, ValueError) as exc:
        sys.exit(f"[cedar] runtime ref resolution failed: {exc}")
    provenance = with_runtime_shas(provenance, runtime_shas_from_pins(pins))
    try:
        reader = runtime_config_reader(REPO_ROOT, runtime_dispatcher_sha(runtime_shas_from_pins(pins)),
                                       provenance.setdefault("provenance_warnings", []))
        data = data_record(yaml.safe_load(Path(args.sweep).read_text()), reader)
    except DataConfigError as exc:
        sys.exit(f"[cedar] refusing to launch: {exc}")
    if (why := live_data_refusal(data)) and not args.allow_live_data:
        sys.exit(f"[cedar] refusing to launch: {why}")
    provenance = {**provenance, "data": data, "image": image_record_cedar(cfg)}

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / RENDERED_NAME).write_text(yaml.safe_dump(
        {"job_config": cfg, "jobs": [{**j, "create": create_command(cfg, j)} for j in plan["sessions"]]},
        sort_keys=False))
    refs, failure = [], None
    try:
        for j in plan["sessions"]:
            if args.dry_run:
                print("[cedar] would run:", shlex.join(create_command(cfg, j)))
                continue
            # recorded before `create`: a refused or interrupted create can still leave the name taken
            ref = {"type": "cedar_job", "id": None, "name": j["name"], "cluster": None}
            refs.append(ref)
            try:
                create_job(cfg, j)
                ref.update(job_info(cfg, j))
                print(f"[cedar] {j['name']} ({ref['id']}): created on {ref['cluster']}")
            except (RuntimeError, ValueError) as exc:
                failure = exc
                break
            finally:
                if ref["id"] is None:
                    try:
                        ref.update(job_info(cfg, j))
                    except (RuntimeError, ValueError, OSError):
                        pass            # never created: stays listed by name, id null
    finally:
        # also on Ctrl+C: jobs already created will run, so their record must exist
        save_record(args.sweep, args.job, plan, refs, output_dir, provenance, dirty_override,
                    args.label, args.note)
    if failure:
        sys.exit(f"[cedar] stopped after {len(refs)} of {len(plan['sessions'])} jobs: {failure}")
    print("[cedar] done" + (" (dry run: nothing created)" if args.dry_run else ""))


if __name__ == "__main__":
    main()
