## Qué cambia / What changes

## Tipo / Type
- [ ] Nueva tarea (status `draft`)
- [ ] Revisión de abogado (entrada en `reviews`)
- [ ] Corrección de rúbrica → entrada en `CHANGELOG.md` (dataset)
- [ ] Código / tooling

## Lista de verificación
- [ ] La rama sale de `develop` y el PR va contra `develop` (o es `release/*`/`hotfix/*` contra `main`)
- [ ] `uv run labco-build-docs` y `uv run labco-validate` sin errores
- [ ] `uv run pytest` pasa
- [ ] Nada de material real de clientes, identificaciones reales ni tareas de holdout
