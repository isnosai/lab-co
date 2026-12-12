"""Read lab-core result directories.

Layout written by lab-core v1.4.0:
    results/<area>/<task>/<optional-scenario>/<model-config>/<timestamp>/
        config.json  transcript.jsonl  metrics.json  output/
        scores.json            (single judge)
        scores_dual.json       (dual judge: {"per_judge": {model: scores}, "dual_all_pass_rate": 0|.5|1, ...})
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Run:
    task: str
    config: str
    timestamp: str
    path: Path
    all_pass: float              # 0/1 single judge; 0/0.5/1 dual judge (mean of judges)
    criterion_frac: float        # fraction of criteria passed (mean over judges)
    n_criteria: int
    judges: list[str]
    # criterion id -> list of verdicts, one per judge ("pass" | "fail" | "error")
    verdicts: dict[str, list[str]] = field(default_factory=dict)
    reasoning: dict[str, list[str]] = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)


def _from_single(scores: dict) -> tuple[float, float, int, dict, dict]:
    n = scores.get("n_criteria") or 0
    frac = (scores.get("n_passed", 0) / n) if n else 0.0
    v, why = {}, {}
    for c in scores.get("criteria_results", []):
        v.setdefault(c["id"], []).append(c.get("verdict", "fail"))
        why.setdefault(c["id"], []).append(c.get("reasoning", ""))
    return (1.0 if scores.get("all_pass") else 0.0), frac, n, v, why


def load_run(run_dir: Path, results_root: Path) -> Run | None:
    rel = run_dir.relative_to(results_root).parts
    if len(rel) < 4:
        return None
    task, config, ts = "/".join(rel[:-2]), rel[-2], rel[-1]
    dual, single = run_dir / "scores_dual.json", run_dir / "scores.json"
    metrics = {}
    if (run_dir / "metrics.json").exists():
        metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    if dual.exists():
        agg = json.loads(dual.read_text(encoding="utf-8"))
        verdicts: dict[str, list[str]] = {}
        reasoning: dict[str, list[str]] = {}
        fracs, n = [], 0
        for _, s in agg["per_judge"].items():
            _, frac, n, v, why = _from_single(s)
            fracs.append(frac)
            for k, vs in v.items():
                verdicts.setdefault(k, []).extend(vs)
            for k, ws in why.items():
                reasoning.setdefault(k, []).extend(ws)
        return Run(task, config, ts, run_dir, float(agg["dual_all_pass_rate"]),
                   sum(fracs) / len(fracs), n, list(agg["per_judge"]), verdicts, reasoning, metrics)
    if single.exists():
        s = json.loads(single.read_text(encoding="utf-8"))
        ap, frac, n, v, why = _from_single(s)
        return Run(task, config, ts, run_dir, ap, frac, n, [s.get("judge_model", "?")], v, why, metrics)
    return None


def load_results(results_root: Path) -> list[Run]:
    results_root = Path(results_root)
    runs = []
    seen = set()
    for f in sorted(results_root.rglob("scores*.json")):
        d = f.parent
        if d in seen or f.name not in {"scores.json", "scores_dual.json"}:
            continue
        seen.add(d)
        run = load_run(d, results_root)
        if run:
            runs.append(run)
    return runs
