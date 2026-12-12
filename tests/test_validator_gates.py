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
