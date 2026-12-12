import json

import numpy as np
import pytest

from conftest import MA_TASK, make_run
from labco import agreement, failures, stats
from labco.results import load_results


# ── stats ──────────────────────────────────────────────────────────

def test_wilson_reference_values():
    lo, hi = stats.wilson_ci(4, 40)
    assert lo == pytest.approx(0.0396, abs=1e-3) and hi == pytest.approx(0.2304, abs=1e-3)


def test_pass_at_k_and_pass_hat_k():
    assert stats.pass_at_k(5, 0, 3) == 0.0
    assert stats.pass_hat_k(5, 5, 3) == 1.0
    assert stats.pass_hat_k(5, 3, 3) == pytest.approx(1 / 10)
    assert stats.pass_at_k(5, 3, 3) == pytest.approx(1.0)


def test_mcnemar_exact():
    assert stats.mcnemar_exact(0, 0) == 1.0
    assert stats.mcnemar_exact(0, 6) == pytest.approx(2 * 0.5 ** 6)


def test_summary_and_compare_on_fake_results(tmp_path):
    res = tmp_path / "results"
    for i in range(10):
        task = f"area/t{i}/escenario-01"
        make_run(res, task, "agent-a", "ts1", {"j1": {"C-001": "pass", "C-002": "pass" if i < 6 else "fail"}})
        make_run(res, task, "agent-b", "ts1", {"j1": {"C-001": "pass", "C-002": "pass" if i < 2 else "fail"}})
    runs = load_results(res)
    a = stats.summarize([r for r in runs if r.config == "agent-a"])
    assert a["n_tasks"] == 10 and a["all_pass_rate"] == pytest.approx(0.6)
    assert a["criterion_pass_rate_pooled"] == pytest.approx(0.8)
    lo, hi = a["all_pass_ci95_wilson"]
    assert lo < 0.6 < hi
    cmp = stats.compare([r for r in runs if r.config == "agent-a"], [r for r in runs if r.config == "agent-b"])
    assert cmp["diff_a_minus_b"] == pytest.approx(0.4)
    assert cmp["discordant"] == {"a_pass_b_fail": 4, "a_fail_b_pass": 0}


def test_dual_judge_scores_half(tmp_path):
    res = tmp_path / "results"
    make_run(res, "area/t/escenario-01", "cfg", "ts", {"j1": {"C-001": "pass"}, "j2": {"C-001": "fail"}})
    (run,) = load_results(res)
    assert run.all_pass == 0.5 and run.verdicts["C-001"] == ["pass", "fail"]


# ── agreement ──────────────────────────────────────────────────────

def test_kappa_and_ac1():
    a = np.array([1, 1, 0, 0, 1, 0, 1, 1])
    assert agreement.cohen_kappa(a, a) == pytest.approx(1.0)
    b = np.array([1, 0, 0, 1, 1, 0, 1, 0])
    # po = 5/8; pa = 5/8, pb = 4/8 -> pe = 0.5 -> kappa = 0.25
    assert agreement.cohen_kappa(a, b) == pytest.approx(0.25)
    # prevalence paradox: high agreement, low kappa, AC1 stays high
    x = np.array([1] * 18 + [0, 1]); y = np.array([1] * 18 + [1, 0])
    assert agreement.cohen_kappa(x, y) < 0 < agreement.gwet_ac1(x, y)


def test_report_false_pass_and_rewrite_flags(tmp_path):
    rows = ["item_id,rater,verdict"]
    for i in range(10):
        item = f"t::C-001::run{i}"
        gold = "fail" if i < 5 else "pass"
        rows += [f"{item},abogada-1,{gold}", f"{item},abogado-2,{gold}", f"{item},judge:m,pass"]
    p = tmp_path / "v.csv"; p.write_text("\n".join(rows))
    rep = agreement.report(agreement.load_long([p]))
    j = rep["vs_lawyer_consensus"]["judge:m"]
    assert j["false_pass_rate"] == pytest.approx(1.0) and j["false_fail_rate"] == 0
    assert rep["criteria_to_rewrite"][0]["criterion"] == "t::C-001"


# ── failures (joins real task metadata) ────────────────────────────

def test_failure_report_uses_metadata(tmp_path):
    res = tmp_path / "results"
    cfg = json.loads((agreement.TASKS_DIR / MA_TASK / "task.json").read_text(encoding="utf-8"))
    verdicts = {c["id"]: "pass" for c in cfg["criteria"]}
    verdicts["C-017"] = "fail"   # plazo: 15-dic-2026 deadline
    verdicts["C-027"] = "fail"   # calculo: COP 308 millones
    make_run(res, MA_TASK, "agent", "ts", {"j1": verdicts, "j2": verdicts},
             metrics={"documents_read": 9, "total_documents": 11})
    a = failures.analyse(res, None)
    assert a["fail_rate_by_category"]["plazo"][0] > 0
    assert a["fail_rate_by_category"]["calculo"][0] > 0
    assert a["fail_rate_by_category"]["norma"][0] == 0
    md = failures.to_markdown(a, "agent")
    assert "Deadline skill" in md and "C-017" in md
