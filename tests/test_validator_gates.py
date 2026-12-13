"""Negative tests: each rigor gate must actually fire."""

import datetime as dt

from conftest import dump, load
from labco.validate import validate_task

TODAY = dt.date(2026, 12, 12)


def errs(task_id, d):
    return "\n".join(validate_task(task_id, d, today=TODAY).errors)


def test_clean_copy_passes(task_copy):
    tid, d = task_copy
    assert errs(tid, d) == ""


def test_holdout_task_in_public_repo_is_an_error(task_copy):
    tid, d = task_copy
    m = load(d / "metadata.co.json"); m["split"] = "holdout"; dump(d / "metadata.co.json", m)
    assert "leaks the test set" in errs(tid, d)


def test_validated_requires_two_lawyers_and_no_open_flags(task_copy):
    tid, d = task_copy
    m = load(d / "metadata.co.json")
    m["status"] = "validated"
    m["provenance"]["origin"] = "ai_drafted_lawyer_edited"
    m["reviews"] = [{"reviewer": "abogada-1", "reviewer_role": "lawyer", "date": "2026-12-10", "decision": "approve"}]
    dump(d / "metadata.co.json", m)
    e = errs(tid, d)
    assert ">= 2 distinct lawyers" in e
    assert "flagged for lawyer confirmation" in e


def test_ai_drafted_cannot_be_validated(task_copy):
    tid, d = task_copy
    m = load(d / "metadata.co.json")
    m["status"] = "validated"
    for cm in m["criteria_meta"].values():
        cm["needs_lawyer_confirmation"] = False
    m["reviews"] = [{"reviewer": f"abogado-{i}", "reviewer_role": "lawyer", "date": "2026-12-10", "decision": "approve"} for i in (1, 2)]
    dump(d / "metadata.co.json", m)
    assert "ai_drafted task cannot be 'validated'" in errs(tid, d)


def test_missing_pass_fail_language(task_copy):
    tid, d = task_copy
    t = load(d / "task.json"); t["criteria"][0]["match_criteria"] = "El memorando debe tener un resumen ejecutivo claro y completo."
    dump(d / "task.json", t)
    assert "PASA si" in errs(tid, d)


def test_undeclared_deliverable(task_copy):
    tid, d = task_copy
    t = load(d / "task.json"); t["criteria"][0]["deliverables"] = ["otro.docx"]
    dump(d / "task.json", t)
    assert "not declared in top-level deliverables" in errs(tid, d)


def test_extra_top_level_key_breaks_lab_compatibility(task_copy):
    tid, d = task_copy
    t = load(d / "task.json"); t["normative_cutoff"] = "2026-12-01"
    dump(d / "task.json", t)
    assert "Additional properties" in errs(tid, d)


def test_uncovered_issue(task_copy):
    tid, d = task_copy
    m = load(d / "metadata.co.json")
    for cm in m["criteria_meta"].values():
        if cm["issue"] == "I-03":
            cm["issue"] = "I-01"
    dump(d / "metadata.co.json", m)
    assert "I-03" in errs(tid, d)


def test_criteria_meta_out_of_sync(task_copy):
    tid, d = task_copy
    m = load(d / "metadata.co.json"); m["criteria_meta"].pop("C-010"); dump(d / "metadata.co.json", m)
    assert "out of sync" in errs(tid, d)


def test_doctrine_needs_a_source(task_copy):
    tid, d = task_copy
    m = load(d / "metadata.co.json"); m["criteria_meta"]["C-019"].pop("sources"); dump(d / "metadata.co.json", m)
    assert "requires at least one legal source" in errs(tid, d)


def test_future_cutoff(task_copy):
    tid, d = task_copy
    m = load(d / "metadata.co.json"); m["normative_cutoff"] = "2027-06-01"; dump(d / "metadata.co.json", m)
    assert "in the future" in errs(tid, d)


def test_real_looking_identifier_in_instructions(task_copy):
    tid, d = task_copy
    t = load(d / "task.json"); t["instructions"] += " Contacto: C.C. 79.845.123."
    dump(d / "task.json", t)
    assert "identifier_not_fictitious" in errs(tid, d)


def test_grading_material_inside_documents(task_copy):
    tid, d = task_copy
    (d / "documents" / "task.json").write_text("{}")
    assert "grading material must never sit inside documents/" in errs(tid, d)


def _validated_ready(m):
    m["status"] = "validated"
    m["provenance"]["origin"] = "ai_drafted_lawyer_edited"
    for cm in m["criteria_meta"].values():
        cm["needs_lawyer_confirmation"] = False


def _rv(who, date, decision, role="lawyer", **extra):
    rv = {"reviewer": who, "date": date, "decision": decision, **extra}
    if role:
        rv["reviewer_role"] = role
    return rv


def gate(task_copy, reviews):
    tid, d = task_copy
    m = load(d / "metadata.co.json"); _validated_ready(m); m["reviews"] = reviews
    dump(d / "metadata.co.json", m)
    return errs(tid, d)


def test_two_current_lawyer_approvals_pass_the_gate(task_copy):
    e = gate(task_copy, [_rv("abogado-b", "2026-11-10", "request_changes"),
                         _rv("abogada-a", "2026-11-11", "approve"), _rv("abogado-b", "2026-11-12", "approve")])
    assert e == "", e


def test_withdrawn_approval_does_not_count(task_copy):
    e = gate(task_copy, [_rv("abogada-a", "2026-11-10", "approve"), _rv("abogado-b", "2026-11-11", "approve"),
                         _rv("abogado-b", "2026-11-12", "request_changes"),
                         _rv("abogada-a", "2026-11-13", "approve"), _rv("abogada-a", "2026-11-14", "approve")])
    assert "latest review is an approval (has 1)" in e and "outstanding objection" in e


def test_reviews_are_ordered_by_date_not_list_position(task_copy):
    e = gate(task_copy, [_rv("abogado-b", "2026-12-01", "request_changes"),
                         _rv("abogada-a", "2026-11-10", "approve"), _rv("abogado-b", "2026-11-11", "approve")])
    assert "(has 1)" in e and "'abogado-b' (request_changes" in e


def test_same_person_with_different_spelling_is_one_lawyer(task_copy):
    # NFC vs NFD accent, case and stray whitespace: still the same person.
    e = gate(task_copy, [_rv("Ana Pérez", "2026-11-10", "approve"),
                         _rv("  ana  pe\u0301rez ", "2026-11-11", "approve")])
    assert "(has 1)" in e


def test_later_objection_counts_whatever_role_it_is_filed_under(task_copy):
    e = gate(task_copy, [_rv("abogada-a", "2026-11-10", "approve"), _rv("abogado-b", "2026-11-11", "approve"),
                         _rv("abogado-b", "2026-11-12", "reject", role="engineer")])
    assert "(has 1)" in e and "outstanding objection" in e


def test_empty_reviewer_and_future_dates_are_refused(task_copy):
    e = gate(task_copy, [_rv("   ", "2026-11-10", "approve"), _rv("abogado-b", "2099-01-01", "approve")])
    assert "empty 'reviewer'" in e and "dated in the future" in e


def test_approval_that_still_flags_criteria_does_not_count(task_copy):
    e = gate(task_copy, [_rv("abogada-a", "2026-11-10", "approve", criteria_flagged=["C-019"]),
                         _rv("abogado-b", "2026-11-11", "approve")])
    assert "still flags criteria ['C-019']" in e and "(has 1)" in e


def test_standing_objection_before_two_approvals_blocks(task_copy):
    # B rejected and never re-reviewed; two later approvals do not erase it by themselves.
    e = gate(task_copy, [_rv("abogado-b", "2026-11-01", "reject"),
                         _rv("abogada-a", "2026-11-10", "approve"), _rv("abogada-c", "2026-11-11", "approve")])
    assert "'abogado-b' (reject" in e


def test_third_lawyer_can_overrule_with_a_reason(task_copy):
    reviews = [_rv("abogada-a", "2026-11-10", "approve"), _rv("abogado-b", "2026-11-11", "reject"),
               _rv("abogada-c", "2026-11-12", "approve", overrules=["abogado-b"],
                   notes="C-019: la tesis de B es minoritaria; se mantiene el criterio (sección 5).")]
    assert gate(task_copy, reviews) == ""


def test_overrule_needs_a_reason(task_copy):
    e = gate(task_copy, [_rv("abogada-a", "2026-11-10", "approve"), _rv("abogado-b", "2026-11-11", "reject"),
                         _rv("abogada-c", "2026-11-12", "approve", overrules=["abogado-b"])])
    assert "without a reason in 'notes'" in e


def test_a_party_to_the_dispute_cannot_be_the_third_lawyer(task_copy):
    # A had already approved when B objected: A cannot overrule B.
    e = gate(task_copy, [_rv("abogada-a", "2026-11-10", "approve"), _rv("abogado-b", "2026-11-11", "reject"),
                         _rv("abogada-a", "2026-11-12", "approve", overrules=["abogado-b"], notes="no estoy de acuerdo"),
                         _rv("abogada-c", "2026-11-13", "approve")])
    assert "'abogado-b' (reject" in e


def test_overrule_must_come_after_the_objection(task_copy):
    e = gate(task_copy, [_rv("abogada-a", "2026-11-10", "approve"),
                         _rv("abogada-c", "2026-11-11", "approve", overrules=["abogado-b"],
                             notes="Supero por anticipado cualquier objeción de B."),
                         _rv("abogado-b", "2026-11-12", "reject")])
    assert "'abogado-b' (reject" in e


def test_review_rules_also_run_on_draft_tasks(task_copy):
    tid, d = task_copy
    m = load(d / "metadata.co.json"); m["reviews"] = [_rv("abogada-a", "2099-01-01", "approve")]
    dump(d / "metadata.co.json", m)
    assert "dated in the future" in errs(tid, d)


# ── adversarial review, round 2 ────────────────────────────────────

def test_reviewer_role_is_required(task_copy):
    # An objection filed without a role used to be ignored when the person never filed as lawyer.
    e = gate(task_copy, [_rv("abogada-a", "2026-11-10", "approve"), _rv("abogada-c", "2026-11-11", "approve"),
                         _rv("abogado-b", "2026-11-12", "reject", role=None)])
    assert "reviewer_role" in e


def test_original_approver_cannot_launder_into_third_lawyer(task_copy):
    # A approved, then switched to request_changes; B objected; A approves again "overruling" B.
    e = gate(task_copy, [_rv("abogada-a", "2026-11-10", "approve"),
                         _rv("abogada-a", "2026-11-11", "request_changes"),
                         _rv("abogado-b", "2026-11-12", "reject"),
                         _rv("abogada-a", "2026-11-13", "approve", overrules=["abogado-b"],
                             notes="Se mantiene el criterio por las razones del memorando."),
                         _rv("abogada-c", "2026-11-14", "approve")])
    assert "'abogado-b' (reject" in e


def test_same_day_approval_counts_as_concurrent_with_the_objection(task_copy):
    e = gate(task_copy, [_rv("abogado-b", "2026-11-12", "reject"),
                         _rv("abogada-a", "2026-11-12", "approve", overrules=["abogado-b"],
                             notes="Se mantiene el criterio por las razones del memorando."),
                         _rv("abogada-c", "2026-11-13", "approve")])
    assert "'abogado-b' (reject" in e


def test_overrule_reason_must_be_substantive(task_copy):
    e = gate(task_copy, [_rv("abogada-a", "2026-11-10", "approve"), _rv("abogado-b", "2026-11-11", "reject"),
                         _rv("abogada-c", "2026-11-12", "approve", overrules=["abogado-b"], notes=".")])
    assert "without a reason" in e


def test_separator_variants_are_the_same_person(task_copy):
    # "abogado-b" and "abogado b" are one person: they cannot overrule themselves.
    e = gate(task_copy, [_rv("abogada-a", "2026-11-10", "approve"), _rv("abogado-b", "2026-11-11", "reject"),
                         _rv("abogado b", "2026-11-12", "approve", overrules=["abogado-b"],
                             notes="Retiro mi objeción y la supero yo mismo.")])
    assert "overrules its own objection" in e
    e2 = gate(task_copy, [_rv("abogado_b", "2026-11-10", "approve"), _rv("Abogado.B", "2026-11-11", "approve")])
    assert "(has 1)" in e2


def test_accent_variants_are_the_same_person(task_copy):
    e = gate(task_copy, [_rv("Ana María", "2026-11-10", "approve"), _rv("Ana Maria", "2026-11-11", "approve")])
    assert "(has 1)" in e
