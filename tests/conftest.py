import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TASKS = ROOT / "tasks"
MA_TASK = "corporate-ma/revisar-cambio-de-control-adquisicion-sas/escenario-01"


@pytest.fixture
def task_copy(tmp_path):
    """A mutable copy of the M&A pilot task under tmp_path/tasks/..."""
    dst = tmp_path / "tasks" / MA_TASK
    shutil.copytree(TASKS / MA_TASK, dst)
    return MA_TASK, dst


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def dump(p: Path, d: dict) -> None:
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def make_run(root: Path, task: str, config: str, ts: str, verdicts_by_judge: dict, metrics: dict | None = None):
    """Write a fake lab-core run directory. verdicts_by_judge = {judge: {cid: 'pass'|'fail'}}."""
    run = root / task / config / ts
    (run / "output").mkdir(parents=True)
    (run / "workspace").mkdir()
    # what lab-core's harness writes: config.json at start, metrics.json at the end
    (run / "config.json").write_text(json.dumps({"task": task, "model": config, "run_id": f"{task}/{config}/{ts}"}))
    (run / "metrics.json").write_text(json.dumps(metrics or {}))
    per_judge = {}
    for judge, vs in verdicts_by_judge.items():
        n = len(vs)
        k = sum(v == "pass" for v in vs.values())
        per_judge[judge] = {
            "all_pass": k == n, "n_criteria": n, "n_passed": k, "judge_model": judge,
            "criteria_results": [{"id": c, "title": c, "verdict": v, "reasoning": f"{judge} says {v}"} for c, v in vs.items()],
        }
    if len(per_judge) == 1:
        (run / "scores.json").write_text(json.dumps(next(iter(per_judge.values()))))
    else:
        dual = sum(1.0 if s["all_pass"] else 0.0 for s in per_judge.values()) / len(per_judge)
        (run / "scores_dual.json").write_text(json.dumps({"per_judge": per_judge, "dual_all_pass_rate": dual, "all_pass": dual == 1.0}))
    return run
