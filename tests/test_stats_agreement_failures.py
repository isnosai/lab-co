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
    lo, hi = a["all_pass_ci95"]
    assert (lo, hi) == pytest.approx(stats.wilson_cc_ci(6, 10))
    cmp = stats.compare([r for r in runs if r.config == "agent-a"], [r for r in runs if r.config == "agent-b"])
    assert cmp["diff_a_minus_b"] == pytest.approx(0.4)
    assert cmp["diff_ci95_paired_t"] is None   # 10 tasks: below the 30-task bar
    assert cmp["p_value_sign_flip"] < 0.2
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
    j = rep["pooled"]["judges"]["judge:m"]
    assert j["false_pass_rate"] == pytest.approx(1.0) and j["false_fail_rate"] == 0
    assert rep["pooled"]["criteria_to_rewrite"][0]["criterion"] == "t::C-001"
    assert rep["blocked_tasks"] == ["t"] and rep["publishable_tasks"] == []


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


# ── intervals: degenerate, small-n, weighted, paired ───────────────

def test_all_fail_never_reports_a_zero_width_interval(tmp_path):
    res = tmp_path / "results"
    for i in range(12):
        make_run(res, f"area/t{i}/escenario-01", "cfg", "ts", {"j1": {"C-001": "fail", "C-002": "pass"}})
    s = stats.summarize(load_results(res))
    lo, hi = s["all_pass_ci95"]
    assert s["all_pass_rate"] == 0 and lo == 0 and hi > 0.2
    lo, hi = s["criterion_pass_rate_pooled_ci95"]
    assert lo < 0.5 < hi and "warning" not in s


def test_two_tasks_warn_and_admit_ignorance(tmp_path):
    res = tmp_path / "results"
    for i, v in enumerate(["pass", "fail"]):
        for ts in ("r1", "r2", "r3"):
            make_run(res, f"area/t{i}/escenario-01", "cfg", ts, {"j1": {"C-001": v}})
    s = stats.summarize(load_results(res))
    assert "2 task(s)" in s["warning"]
    lo, hi = s["all_pass_ci95"]
    assert lo < 0.1 and hi > 0.9
    assert s["pass^3"] == pytest.approx(0.5)


def test_pooled_interval_uses_effective_number_of_tasks():
    # One task with 200 criteria and eight with 1: n_eff ~ 1.08, not 9.
    w = np.array([200.0] + [1.0] * 8)
    r = np.array([0.5] + [1.0] * 8)
    lo, hi = stats.rate_ci(r, weights=w)
    n_eff = w.sum() ** 2 / (w ** 2).sum()
    assert n_eff < 1.1
    assert (lo, hi) == pytest.approx(stats.wilson_cc_ci(float((r * w).sum() / w.sum()) * n_eff, n_eff))
    assert hi - lo > stats.rate_ci(r)[1] - stats.rate_ci(r)[0]


@pytest.mark.parametrize("df,expected", [(5, 2.5706), (9, 2.2622), (19, 2.0930), (39, 2.0227), (200, 1.9719)])
def test_t_quantile_matches_tables(df, expected):
    assert stats.t_quantile(0.975, df) == pytest.approx(expected, abs=2e-3)


def test_compare_reports_t_interval_from_30_tasks(tmp_path):
    res = tmp_path / "results"
    for i in range(34):
        make_run(res, f"area/t{i}/escenario-01", "a", "ts", {"j1": {"C-001": "pass" if i < 16 else "fail"}})
        make_run(res, f"area/t{i}/escenario-01", "b", "ts", {"j1": {"C-001": "pass" if i < 6 else "fail"}})
    runs = load_results(res)
    c = stats.compare([r for r in runs if r.config == "a"], [r for r in runs if r.config == "b"])
    lo, hi = c["diff_ci95_paired_t"]
    assert lo < 10 / 34 < hi and lo > 0
    assert c["mcnemar_exact_p"] == pytest.approx(2 * 0.5 ** 10)


@pytest.mark.parametrize("k,n", [(0, 10), (1, 10), (5, 10), (10, 10), (2.5, 12), (0, 40), (39, 40)])
def test_continuity_corrected_wilson_contains_plain_wilson(k, n):
    lo, hi = stats.wilson_cc_ci(k, n)
    plo, phi = stats.wilson_ci(k, n)
    assert lo <= plo + 1e-12 and hi >= phi - 1e-12 and 0 <= lo <= hi <= 1
    if k == 0:
        assert lo == 0 and hi > 0.2 if n == 10 else hi > 0.05


def test_compare_withholds_interval_when_it_cannot_be_honest(tmp_path):
    res = tmp_path / "results"
    for i in range(12):   # fewer than 20 tasks
        make_run(res, f"area/t{i}/escenario-01", "a", "ts", {"j1": {"C-001": "pass" if i % 2 else "fail"}})
        make_run(res, f"area/t{i}/escenario-01", "b", "ts", {"j1": {"C-001": "fail"}})
    runs = load_results(res)
    c = stats.compare([r for r in runs if r.config == "a"], [r for r in runs if r.config == "b"])
    assert c["diff_ci95_paired_t"] is None and "only the p-values" in c["warning"]
    res2 = tmp_path / "results2"
    for i in range(25):  # enough tasks, identical outcomes
        for cfg in ("a", "b"):
            make_run(res2, f"area/t{i}/escenario-01", cfg, "ts", {"j1": {"C-001": "fail"}})
    runs = load_results(res2)
    c = stats.compare([r for r in runs if r.config == "a"], [r for r in runs if r.config == "b"])
    assert c["diff_ci95_paired_t"] is None and "no variation" in c["warning"]


@pytest.mark.parametrize("k,n", [(0.05, 10), (0.01, 40), (0.07, 5), (9.95, 10), (39.99, 40)])
def test_corrected_wilson_always_contains_the_estimate(k, n):
    lo, hi = stats.wilson_cc_ci(k, n)
    assert lo <= k / n <= hi
