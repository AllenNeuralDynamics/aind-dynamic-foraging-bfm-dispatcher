"""Unit tests for code/launch_cedar_jobs.py: config, job argv, the in-job script, record.

No Cedar call is made: every ``cedar`` call goes through a fake ``run``. As in
test_cedar_launch.py, ``requests`` and ``beaker-py`` are stubbed so CI needs PyYAML alone.
"""

import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))

for _name in ("requests", "beaker"):
    if _name not in sys.modules:
        sys.modules[_name] = types.ModuleType(_name)
if not hasattr(sys.modules["beaker"], "Beaker"):
    sys.modules["beaker"].Beaker = object
    sys.modules["beaker"].Config = object

import launch_cedar_jobs as lj  # noqa: E402

SWEEP = """\
entity: NeuralDynamics
project: dfbfm_21-test
name: cedar-jobs
method: grid
command:
  - python
  - -m
  - run_hpc
  - data=synthetic
  - model.training.n_steps=2
  - ${args_no_hyphens}
parameters:
  seed:
    values: [0, 1]
"""

JOB = """\
workspace: dfbfm
clusters: [octo.hub-usw2-aws-h200-usw2d, octo.hub-usw2-aws-h200]
image: dfbfm-wrapper:20261109-wf390d4f
gpu: 1
cpu: gpu-share
ram: gpu-share
priority: normal
max_runtime: 36h
min_runtime: 2h
secrets:
  wandb-api-key-neuraldynamics: WANDB_API_KEY
env:
  WRAPPER_REF: main
  DISPATCHER_REF: main
  FORAGING_MODELS_REF: main
  WANDB_RUN_ID: must-be-dropped
  GIT_CONFIG_VALUE_0: must-be-replaced
"""


class Done:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


class CedarJobsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.variant = Path(self.tmp.name) / "studies" / "21-x" / "variants" / "cedar-jobs"
        self.variant.mkdir(parents=True)
        self.sweep = self.variant / "sweep.yaml"
        self.sweep.write_text(SWEEP)
        self.job_file = self.variant / "job_cedar.yaml"
        self.job_file.write_text(JOB)
        self.cfg = lj.load_job_config(str(self.job_file))

    def tearDown(self):
        self.tmp.cleanup()

    def plan(self):
        return lj.build_plan(str(self.sweep), self.cfg, "smoke", "first Cedar job launch", {})

    def refused(self, text):
        self.job_file.write_text(text)
        with self.assertRaises(SystemExit):
            lj.load_job_config(str(self.job_file))

    def test_config_refuses_missing_keys_and_bad_values(self):
        self.refused(JOB.replace("min_runtime: 2h\n", ""))       # min_runtime is required
        self.refused(JOB.replace(":20261109-wf390d4f", ""))
        self.refused(JOB.replace("priority: normal", "priority: urgent"))
        self.refused(JOB.replace("min_runtime: 2h", "min_runtime: 36h"))   # must be < max
        self.refused(JOB.replace("min_runtime: 2h", "min_runtime: 2h1m"))  # at most 2h (Cedar admin)
        self.refused(JOB.replace("max_runtime: 36h", "max_runtime: 1.5d"))
        self.refused(JOB.replace("  WRAPPER_REF: main\n", ""))            # every runtime ref is pinned
        self.refused(JOB + "image_from: tenant\n")                       # record resolves workspace images only
        self.refused(JOB.replace("clusters: [octo.hub-usw2-aws-h200-usw2d, octo.hub-usw2-aws-h200]",
                                 "clusters: octo.hub-usw2-aws-h200"))
        self.job_file.write_text(JOB.replace("min_runtime: 2h", "min_runtime: 0s"))
        self.assertEqual(lj.load_job_config(str(self.job_file))["min_runtime"], "0s")

    def test_durations(self):
        self.assertEqual(lj._seconds("1h30m"), 5400)
        self.assertEqual(lj._seconds("0s"), 0)
        for bad in ("", "90", "1d", "h"):
            with self.assertRaises(ValueError):
                lj._seconds(bad)

    def test_create_command(self):
        job = self.plan()["sessions"][0]
        cmd = lj.create_command(self.cfg, job)
        self.assertEqual(cmd[1:4], ["job", "create", job["name"]])
        self.assertEqual([cmd[i + 1] for i, t in enumerate(cmd) if t == "--cluster-name"], self.cfg["clusters"])
        for flag, value in (("--priority", "normal"), ("--max-runtime", "36h"), ("--min-runtime", "2h"),
                            ("--image-from", "workspace"), ("--secret", "wandb-api-key-neuraldynamics=WANDB_API_KEY")):
            self.assertEqual(cmd[cmd.index(flag) + 1], value)
        env = dict(cmd[i + 1].split("=", 1) for i, t in enumerate(cmd) if t == "--env")
        self.assertEqual(env["GIT_CONFIG_VALUE_0"], "*")
        self.assertEqual(env["GIT_CONFIG_KEY_0"], "safe.directory")
        self.assertNotEqual(env["WANDB_RUN_ID"], "must-be-dropped")
        self.assertEqual(env["WANDB_RESUME"], "allow")
        args = cmd[cmd.index("--command"):]
        self.assertEqual(args[:5], ["--command", "bash", "--arg=-c", f"--arg={lj.JOB_SCRIPT}", "--arg=bash"])
        self.assertEqual(args[5:], [f"--arg={t}" for t in job["run_cmd"]])
        self.assertIn("--arg=-m", args)                           # dash values keep the = form

    def test_job_script_exports_the_stable_output_and_passes_tokens_verbatim(self):
        root = Path(self.tmp.name)
        entry = root / "bfm" / "aind-dynamic-foraging-bfm-wrapper" / "beaker" / "entrypoint.sh"
        entry.parent.mkdir(parents=True)
        entry.write_text('echo "OUT=$BFM_OUTPUT_DIR RES=$BFM_RESUMABLE_OUTPUT_DIR"; printf "<%s>\\n" "$@"\n')
        env = {**os.environ, "WANDB_RUN_ID": "v-20261217-000000-abc", "BFM_ROOT": str(root / "bfm")}
        script = lj.JOB_SCRIPT.replace(lj.RUN_ROOT, str(root / "runs"))
        out = subprocess.run(["bash", "-c", script, "bash", "python", "-m", "run_hpc", "a=b c", "x=$HOME"],
                             env=env, capture_output=True, text=True, check=True).stdout
        run = root / "runs" / "v-20261217-000000-abc"
        self.assertIn(f"OUT={run} RES={run}", out)
        self.assertIn("<a=b c>\n<x=$HOME>", out)
        self.assertTrue(run.is_dir())
        self.assertNotIn("CEDAR_OUTPUTS_DIR", lj.JOB_SCRIPT)     # /output is a bucket mount on AWS
        # no output folder, no run: the entrypoint is never reached
        (root / "ro").write_text("a file, not a folder")
        bad = subprocess.run(["bash", "-c", lj.JOB_SCRIPT.replace(lj.RUN_ROOT, str(root / "ro")), "bash", "python"],
                             env=env, capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertNotIn("OUT=", bad.stdout)

    def test_long_tokens_travel_in_env_and_come_back_verbatim(self):
        long = "data.subject_ids=[" + ",".join(str(700000 + i) for i in range(700)) + "]"
        job = dict(self.plan()["sessions"][0])
        job["run_cmd"] = job["run_cmd"][:3] + [long, "seed=0", long + "x"]
        cmd = lj.create_command(self.cfg, job)
        args = [t[len("--arg="):] for t in cmd if t.startswith("--arg=")]
        self.assertTrue(all(len(a) <= lj.MAX_ARG_CHARS for a in args if a != lj.JOB_SCRIPT))
        self.assertIn("@env:BFM_LONG_ARG_0", args)
        self.assertIn("@env:BFM_LONG_ARG_1", args)
        env = dict(cmd[i + 1].split("=", 1) for i, t in enumerate(cmd) if t == "--env")
        self.assertEqual(env["BFM_LONG_ARG_0"], long)
        # the job script restores them in order
        root = Path(self.tmp.name)
        entry = root / "bfm" / "aind-dynamic-foraging-bfm-wrapper" / "beaker" / "entrypoint.sh"
        entry.parent.mkdir(parents=True)
        entry.write_text('printf "<%s>\\n" "$@"\n')
        script = lj.JOB_SCRIPT.replace(lj.RUN_ROOT, str(root / "runs"))
        run_env = {**os.environ, "WANDB_RUN_ID": "r", "BFM_ROOT": str(root / "bfm"),
                   "BFM_LONG_ARG_0": long, "BFM_LONG_ARG_1": long + "x"}
        tokens = lj.split_long_args(job["run_cmd"])[0]
        out = subprocess.run(["bash", "-c", script, "bash", *tokens], env=run_env,
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.splitlines()[-3:], [f"<{long}>", "<seed=0>", f"<{long}x>"])
        # a short literal that looks like a placeholder is carried too, and comes back unchanged
        tokens, env = lj.split_long_args(["a", "@env:BFM_LONG_ARG_0"])
        self.assertEqual(tokens, ["a", "@env:BFM_LONG_ARG_0"])
        self.assertEqual(env, {"BFM_LONG_ARG_0": "@env:BFM_LONG_ARG_0"})
        out = subprocess.run(["bash", "-c", script, "bash", *tokens], env={**run_env, **env},
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.splitlines()[-2:], ["<a>", "<@env:BFM_LONG_ARG_0>"])
        self.refused(JOB + "  BFM_LONG_ARG_0: reserved\n")
        self.refused(JOB.replace("wandb-api-key-neuraldynamics: WANDB_API_KEY", "some-secret: BFM_LONG_ARG_0"))

    def test_spread_placement_gives_each_job_one_cluster_in_turn(self):
        jobs = self.plan()["sessions"]
        self.assertEqual(lj.job_clusters(self.cfg, jobs[0]), self.cfg["clusters"])     # default: Cedar picks
        self.job_file.write_text(JOB + "placement: spread\n")
        cfg = lj.load_job_config(str(self.job_file))
        self.assertEqual([lj.job_clusters(cfg, j) for j in jobs],
                         [[cfg["clusters"][0]], [cfg["clusters"][1]]])
        self.refused(JOB + "placement: free-gpus\n")

    def test_create_job_fails_loudly_and_job_info_reads_id_and_cluster(self):
        job = self.plan()["sessions"][0]
        with self.assertRaises(RuntimeError):
            lj.create_job(self.cfg, job, run=lambda cmd, **kw: Done(9, stderr="no cluster can run the Job"))
        got = {"job": {"id": "job_01X", "cluster": {"name": "octo.hub-usw2-aws-h200"}}}
        info = lj.job_info(self.cfg, job, run=lambda cmd, **kw: Done(stdout=json.dumps(got)))
        self.assertEqual(info, {"id": "job_01X", "cluster": "octo.hub-usw2-aws-h200"})
        with self.assertRaises(RuntimeError):
            lj.job_info(self.cfg, job, run=lambda cmd, **kw: Done(stdout="{}"))

    def test_record_is_v2_cedar_with_one_job_ref_per_job(self):
        plan = self.plan()
        refs = [{"type": "cedar_job", "id": f"job_{i}", "name": j["name"], "cluster": "c"}
                for i, j in enumerate(plan["sessions"])]
        refs[1]["id"] = None                                      # attempted, never created
        sha = "a" * 40
        provenance = {"studies_git_commit": sha, "dispatcher_git_commit": sha, "wrapper_git_commit": sha,
                      "image": {"platform": "cedar", "name": self.cfg["image"], "digest": "sha256:" + "b" * 64}}
        out = self.variant / "launch_record" / "smoke"
        lj.save_record(str(self.sweep), str(self.job_file), plan, refs, out, provenance, None,
                       "smoke", "first Cedar job launch")
        rec = json.loads((out / lj.RECORD_NAME).read_text())
        self.assertEqual(rec["platform"], "cedar")
        self.assertEqual(rec["job_refs"], [{"type": "cedar_job", "id": "job_0", "name": plan["sessions"][0]["name"]}])
        self.assertEqual(rec["n_tasks"], 1)
        self.assertEqual([j["attempted"] for j in rec["jobs"]], [True, True])
        self.assertEqual(rec["manifests"], ["sweep.yaml", "job_cedar.yaml", lj.RENDERED_NAME])
        self.assertEqual(rec["mode"], "cedar-jobs")


if __name__ == "__main__":
    unittest.main()
