"""Grade runs with lab-core's evaluator plus one documented compatibility patch.

    python -m labco.grade --task <task> --run-id <run-id> [run_eval flags]

Why: lab-core 1.4.0 sends `temperature` (0.0) to Claude judges it believes accept it,
including the standard LAB judge claude-sonnet-4-6. As of 2026-12-13 the Anthropic API
rejects that field for claude-sonnet-4-6 ("400 temperature: Extra inputs are not
permitted"), so every criterion becomes a grading error and no run can be graded.
No lab-core release fixes it (latest: v1.4.0, checked 2026-12-13).

The patch: Claude *judges* send no `temperature` (the API default applies). Nothing else
changes: same judge models, prompts, schema, retries and dual-judge aggregation, and the
agent adapters are untouched. Consequence: the Sonnet judge is no longer sampled at
temperature 0, so its verdicts can vary between gradings of the same output. LAB-CO
already treats judge variance as a measured quantity (dual judges, agreement gates,
methodology §6.2), and the CHANGELOG records the patch.

Remove this module once lab-core ships a fix, and log that removal in the CHANGELOG too.
"""

from __future__ import annotations

PATCH_ID = "labco-judge-no-anthropic-temperature-v1"


def apply_patch() -> None:
    from lab_core.evaluation import judge
    judge.anthropic_temperature_body = lambda model, temperature: {}


def main() -> None:
    apply_patch()
    print(f"[labco.grade] lab-core judge patch active: {PATCH_ID}")
    from lab_core.evaluation import run_eval
    run_eval.main()


if __name__ == "__main__":
    main()
