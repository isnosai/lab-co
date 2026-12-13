"""Read lab-core result directories.

Layout written by lab-core v1.4.0 (harness/run.py, evaluation/run_eval.py):

    results/<run-id>/            default run-id: <task>/<model>[-<effort>]/<YYYYmmdd-HHMMSS>
        output/ workspace/       created first
        config.json              written once the sandbox is up: model, task, run_id, …
        transcript.jsonl
        metrics.json             written when the agent loop ends
        scores.json              single judge (dual grading renames it to scores_<judge>.json)
        scores_dual.json         dual judge: {"per_judge": {model: scores}, "dual_all_pass_rate": 0|.5|1}

Identity comes from config.json, not from path depth, so custom --run-id
values (shallower or deeper than the default) are read correctly. The config
label is the path between the task and the run directory when the run sits
under <task>/; otherwise the run-id's leading part ("exp-a/<ts>" -> "exp-a"),
or, for a one-part run-id, the model and effort as lab-core derives its
default run-id. When runs that share a label used different skill sets
(config.json "skills"), the label gets a " [skills: …]" suffix so that
experiments are never pooled by accident.

Runs that did not finish cleanly are never dropped silently (that would bias
every rate toward the runs that happened to complete). scan_results() returns
them as Incomplete records with a reason, and every CLI reports them:

    agent_incomplete     no metrics.json: the harness crashed or was killed, even if
                         someone graded the partial output afterwards
    ungraded             the agent finished but no scores file exists
    grading_incomplete   per-judge scores_<judge>.json exist but lab-core refused to
                         write scores_dual.json because some criteria could not be graded
    grading_errors       the scores file in use has n_grading_errors > 0 (an "error"
                         verdict is a judge failure, not an agent failure)
    corrupt_json         a run file is truncated, not valid JSON, or valid JSON that is not
                         the shape lab-core writes
    unrecognized_layout  looks like a run (output/ next to run files) but its task
                         cannot be determined

Which scores file counts: scores.json first, then scores_dual.json, the same
precedence as lab-core's evaluation/report.py. Dual grading renames
scores.json away, so a scores.json next to scores_dual.json was written by a
later single-judge re-grade.
"""

from __future__ import annotations

import json
import os
from collections import Counter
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


@dataclass
class Incomplete:
    task: str
    config: str
    timestamp: str
    path: Path
    reason: str


class _Corrupt(Exception):
    pass


def _read_json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise _Corrupt(p.name) from exc
    if not isinstance(d, dict):
        raise _Corrupt(p.name)
    return d


def _from_single(scores: dict) -> tuple[float, float, int, dict, dict]:
    n = scores.get("n_criteria") or 0
    frac = (scores.get("n_passed", 0) / n) if n else 0.0
    v, why = {}, {}
    for c in scores.get("criteria_results", []):
        v.setdefault(c["id"], []).append(c.get("verdict", "fail"))
        why.setdefault(c["id"], []).append(c.get("reasoning", ""))
    return (1.0 if scores.get("all_pass") else 0.0), frac, n, v, why


def _model_label(cfg: dict) -> str | None:
    """lab-core's default model directory: <model short name>[-<effort>]."""
    model = cfg.get("model")
    if not model:
        return None
    effort = cfg.get("reasoning_effort")
    return model.split("/")[-1].replace(".", "-") + (f"-{effort}" if effort else "")


_NOT_RUN_DIRS = {"output", "workspace"}  # agent-writable folders inside a run
_PRIVATE_DIRS = {"_blind_keys"}          # LAB-CO's own private files under results/
_SCORE_FILES = {"scores.json", "scores_dual.json"}


def _is_lab_core_config(p: Path) -> bool:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(d, dict) and ("run_id" in d or "task" in d)


def _is_lab_core_scores(p: Path) -> bool:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(d, dict) and ("criteria_results" in d or "per_judge" in d)


def _looks_like_run(d: Path, names: set[str], dirs: set[str]) -> bool:
    if "config.json" in names and _is_lab_core_config(d / "config.json"):
        return True
    # An archived run (no config.json, no output/) is still a run if its scores are lab-core's.
    if any(n in names and _is_lab_core_scores(d / n) for n in _SCORE_FILES):
        return True
    has_run_file = bool(names & (_SCORE_FILES | {"metrics.json"})) or any(
        n.startswith("scores_") and n.endswith(".json") for n in names)
    # Without config.json, only a folder that also has the agent's output/ is a run.
    # (Stray summaries such as results/scores_summary.json are not runs.)
    return "output" in dirs and (has_run_file or "workspace" in dirs)


def _run_dirs(root: Path) -> list[Path]:
    found, seen = [], set()
    for cur, dirnames, filenames in os.walk(root, followlinks=True):
        real = os.path.realpath(cur)
        if real in seen:          # symlink cycle or duplicate link
            dirnames[:] = []
            continue
        seen.add(real)
        d = Path(cur)
        rel_parts = d.relative_to(root).parts
        if _NOT_RUN_DIRS & set(rel_parts) or (rel_parts and rel_parts[0] in _PRIVATE_DIRS):
            dirnames[:] = []      # never look inside output/, workspace/ or LAB-CO's private folders
            continue
        if _looks_like_run(d, set(filenames), set(dirnames)):
            found.append(d)
    return sorted(found)


def _identity(d: Path, root: Path, cfg: dict | None) -> tuple[str, str, str] | None:
    rel = d.relative_to(root).as_posix()
    task = (cfg or {}).get("task")
    if task:
        if rel.startswith(task + "/"):
            middle = rel[len(task) + 1:].split("/")
            label = "/".join(middle[:-1]) or _model_label(cfg) or "unknown"
            return task, label, middle[-1]
        parts = rel.split("/")
        return task, "/".join(parts[:-1]) or _model_label(cfg) or "unknown", parts[-1]
    parts = rel.split("/")
    if len(parts) >= 4:            # default layout, no config.json to read
        return "/".join(parts[:-2]), parts[-2], parts[-1]
    return None


def _load(d: Path, ident: tuple[str, str, str], metrics: dict) -> Run | Incomplete:
    task, config, ts = ident
    single, dual = d / "scores.json", d / "scores_dual.json"
    if single.exists():
        s = _read_json(single)
        if s.get("n_grading_errors"):
            return Incomplete(task, config, ts, d, "grading_errors")
        ap, frac, n, v, why = _from_single(s)
        return Run(task, config, ts, d, ap, frac, n, [s.get("judge_model", "?")], v, why, metrics)
    if dual.exists():
        agg = _read_json(dual)
        verdicts: dict[str, list[str]] = {}
        reasoning: dict[str, list[str]] = {}
        fracs, n = [], 0
        for _, s in agg["per_judge"].items():
            if s.get("n_grading_errors"):
                return Incomplete(task, config, ts, d, "grading_errors")
            _, frac, n, v, why = _from_single(s)
            fracs.append(frac)
            for k, vs in v.items():
                verdicts.setdefault(k, []).extend(vs)
            for k, ws in why.items():
                reasoning.setdefault(k, []).extend(ws)
        return Run(task, config, ts, d, float(agg["dual_all_pass_rate"]),
                   sum(fracs) / len(fracs), n, list(agg["per_judge"]), verdicts, reasoning, metrics)
    if any(d.glob("scores_*.json")):
        return Incomplete(task, config, ts, d, "grading_incomplete")
    return Incomplete(task, config, ts, d, "ungraded")


def scan_results(results_root: Path) -> tuple[list[Run], list[Incomplete]]:
    """Every run under results_root: complete ones as Run, the rest as Incomplete."""
    root = Path(results_root)
    runs: list[Run] = []
    incomplete: list[Incomplete] = []
    skills: dict[Path, tuple[str, ...] | None] = {}
    for d in _run_dirs(root):
        rel = d.relative_to(root).as_posix()
        try:
            cfg = _read_json(d / "config.json") if (d / "config.json").exists() else None
        except _Corrupt:
            incomplete.append(Incomplete("?", "?", rel, d, "corrupt_json"))
            continue
        sk = (cfg or {}).get("skills")
        skills[d] = tuple(sorted(sk)) if isinstance(sk, list) else None
        ident = _identity(d, root, cfg)
        if ident is None:
            incomplete.append(Incomplete("?", "?", rel, d, "unrecognized_layout"))
            continue
        try:
            if not (d / "metrics.json").exists():
                incomplete.append(Incomplete(*ident, d, "agent_incomplete"))
                continue
            metrics = _read_json(d / "metrics.json")
            item = _load(d, ident, metrics)
        except (_Corrupt, KeyError, TypeError, ValueError, ZeroDivisionError, AttributeError):
            incomplete.append(Incomplete(*ident, d, "corrupt_json"))
            continue
        (runs if isinstance(item, Run) else incomplete).append(item)
    # Same label, different skill sets: different experiments. Never pool them silently.
    # Unknown skill sets (no config.json) never trigger a split: a crashed run must not rename
    # its whole configuration. When a split happens, an unknown run joins the most common set.
    by_label: dict[str, Counter] = {}
    for item in [*runs, *incomplete]:
        sk = skills.get(item.path)
        if sk is not None:
            by_label.setdefault(item.config, Counter())[sk] += 1
    for item in [*runs, *incomplete]:
        known = by_label.get(item.config)
        if known and len(known) > 1:
            sk = skills.get(item.path)
            if sk is None:
                sk = known.most_common(1)[0][0]
            item.config += f" [skills: {','.join(sk) if sk else 'none'}]"
    return runs, incomplete


def load_results(results_root: Path) -> list[Run]:
    """Completed runs only. Prefer scan_results() in anything that reports numbers."""
    return scan_results(results_root)[0]


def describe_incomplete(incomplete: list[Incomplete]) -> str:
    """One-paragraph warning for CLIs; empty string when nothing is missing."""
    if not incomplete:
        return ""
    by = Counter((i.config, i.reason) for i in incomplete)
    lines = [f"WARNING: {len(incomplete)} run(s) excluded because they did not finish cleanly "
             "(rates below cover completed runs only):"]
    lines += [f"  {cfg}: {n} {reason}" for (cfg, reason), n in sorted(by.items())]
    return "\n".join(lines)
