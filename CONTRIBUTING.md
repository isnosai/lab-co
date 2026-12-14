# Contributing / Cómo contribuir

## Tasks / Tareas (lawyers, professors, students)

1. Read the [Guía de autoría](docs/guia-de-autoria.es.md) and the [Protocolo de revisión](docs/protocolo-de-revision.es.md).
2. Open an issue with the **"Propuesta de tarea"** template: area, the associate task in one sentence, the planted issues, and the normative cutoff date. Agree on scope before writing.
3. Write sources under `authoring/…`, then `task.json` and `metadata.co.json` under `tasks/…`, with `status: draft`.
4. `uv run labco-build-docs && uv run labco-validate && uv run pytest` must pass.
5. Open a pull request. Two lawyers other than the author review it (see the protocol).

**Never commit real client material, real identifiers or holdout tasks.** Holdout tasks live in a private repository.

## Code / Código (engineers)

- Python ≥ 3.12, `uv`. Keep `task.json` 100% LAB-compatible: Colombian fields go in `metadata.co.json`.
- Any change that can move scores (validator gates excepted) needs an entry in `CHANGELOG.md` under harness, grading, dataset or adapter.
- Add tests: every new rigor gate needs a negative test in `tests/test_validator_gates.py`.

## Branches and releases / Ramas y versiones (gitflow)

| Branch | Purpose | Merges into |
|---|---|---|
| `main` | Released versions only; every commit on it is a tagged release (`vX.Y.Z`) | — |
| `develop` | Integration branch; default branch of the repository | `release/*` |
| `feature/<name>` | One change (task, fix, tooling), branched from `develop` | `develop`, by pull request |
| `release/X.Y.Z` | Freeze for a release: version bump, `CHANGELOG.md` section dated, docs | `main` (tagged `vX.Y.Z`) and back into `develop` |
| `hotfix/X.Y.Z` | Urgent fix to a release, branched from `main` | `main` (tagged) and `develop` |

- Never commit directly to `main` or `develop`; open a pull request. CI must be green.
- GitHub enforces this on `main` and `develop` (branch protection, administrators included): changes arrive only by pull request, the `validate` and `lab-core-compat` checks must pass on an up-to-date branch, review conversations must be resolved, and force pushes and branch deletion are blocked. / GitHub lo exige en `main` y `develop`: solo por pull request, con los checks en verde y sin force push.
- Versioning: **MAJOR** for a task-format or methodology break; **MINOR** for new tasks, new gates or any score-impacting change (a `CHANGELOG.md` entry under harness, grading, dataset or adapter); **PATCH** for fixes that cannot move scores.
- `CHANGELOG.md` keeps an `Unreleased` section; the release branch renames it to the version and date.
- Lawyer reviews of a task go in a `feature/` pull request like any other change.

## Credit / Créditos

Contributors are listed in `CONTRIBUTORS.md` with their consent. In `metadata.co.json`, reviewers appear under a stable handle.
